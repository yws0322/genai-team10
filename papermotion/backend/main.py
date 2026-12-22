import asyncio
import base64
import contextlib
import csv
import hashlib
import io
import json
import logging
import os
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel

from . import contributions as claims,db,figures,formula,media,overview,paper,priority,reason,wording
from .schema import Action, Contribution, Contributions, Edit, Evidence, FigureDiagrams, FigureScenePlans, Interaction, Preferences, Scene, SceneDraft, Social, Storyboard

LOGGER=logging.getLogger('papermotion')
MAX_BYTES=28*1024*1024
ID=re.compile(r'^[a-f0-9]{32}$')
ASSET=re.compile(r'^(?:page-\d+\.png|art-f\d+-\d+-v\d+(?:-[0-9a-f]{8})?\.json|figure-\d+-\d+(?:-[0-9a-f]{8})?\.png|(?:clip|wan)-[a-f0-9]{28}\.mp4|audio-[a-f0-9]{28}\.mp3|export-[a-f0-9]{32}\.(?:mp4|srt|json))$')
EXEC=ThreadPoolExecutor(max_workers=1,thread_name_prefix='papermotion')
CANCEL={}
BUSY=threading.Lock()

@contextlib.asynccontextmanager
async def lifespan(_):
    db.initialize()
    yield
    for cancel in list(CANCEL.values()):cancel.set()
    from .wan import shutdown
    shutdown()
    EXEC.shutdown(wait=False,cancel_futures=True)

app=FastAPI(title='PaperMotion',lifespan=lifespan)

def project(pid):
    p=db.get(pid) if ID.fullmatch(pid) else None
    if p is None:
        raise HTTPException(404,'Project not found.')
    return p

def public(p):
    paper={k:v for k,v in p['paper'].items() if k!='references'}
    paper['pages']=[{k:v for k,v in page.items() if k!='text'} for page in paper['pages']]
    if media.guided(p):
        shown={scene['figure'] for scene in p['scenes']}
        folder=media.project_dir(p)
        paper['figures']=[dict(f,art=figures.asset_name(f['id'],f.get('asset',''))) if f['id'] in shown and figures.load(folder,f,p['paper']['figures']) else f
                          for f in paper['figures']]
    legacy_root=os.getenv('PM_LEGACY_PREVIEW_ROOT') if p['id']==os.getenv('PM_LEGACY_PREVIEW_PROJECT') else None
    current_renders={}
    for scene in p['scenes']:
        render=p['renders'].get(scene['id'])
        if not render:
            continue
        if render['key']==media.cache_key(p,scene):
            current_renders[scene['id']]=render
        elif legacy_root and (Path(legacy_root)/'animation').is_dir():
            # The shared demo keeps its original renders when the renderer is upgraded.
            if render['key']==media.cache_key(p,scene,Path(legacy_root)):
                current_renders[scene['id']]=render
    paper.update(media.identity(p))
    return dict(p,paper=paper,usage=db.usage(p['id']),renders=current_renders)

def make_project(src,digest,prefs=None):
    pid=db.uid()
    dest=db.STORAGE/pid
    dest.mkdir(mode=0o700)
    try:
        path=dest/'paper.pdf'
        shutil.copyfile(src,path)
        extracted=paper.parse(path,dest)
        if prefs is None:
            config=reason.environment()
            prefs=Preferences(provider=config['provider'])
        if not prefs.title:
            prefs.title=extracted['title'].strip()[:180] or 'Untitled research teaser'
        p=dict(id=pid,participant=db.uid()[:12],created=time.time(),digest=digest,
               prefs=prefs.model_dump(),paper=extracted,contributions=[],scenes=[],versions={},
               renders={},export=None,social=None,consistency=[],stage=0)
        p=db.put(pid,p)
        db.event(pid,'session_started',{'provider':prefs.provider,'baseline':prefs.baseline})
        return public(p)
    except Exception as exc:
        shutil.rmtree(dest)
        LOGGER.warning('PDF import rejected: %s',type(exc).__name__)
        detail=str(exc) if type(exc) is ValueError else 'Could not parse this PDF.'
        raise HTTPException(422,detail) from None

@app.get('/api/config')
def config():
    return reason.environment()

@app.post('/api/projects/upload')
def upload(file:UploadFile=File(...)):
    temp=db.STORAGE/f'.upload-{db.uid()}'
    hasher=hashlib.sha256()
    try:
        length=0
        with temp.open('wb') as dst:
            first=file.file.read(1024)
            if b'%PDF-' not in first:
                raise HTTPException(422,'Choose a PDF file.')
            chunk=first
            while chunk:
                length+=len(chunk)
                if length>MAX_BYTES:raise HTTPException(413,'PDF exceeds 28 MiB.')
                dst.write(chunk)
                hasher.update(chunk)
                chunk=file.file.read(1024*1024)
        return make_project(temp,hasher.hexdigest())
    finally:
        temp.unlink(missing_ok=True)

@app.post('/api/projects/sample')
def sample():
    path=db.ROOT/'storage/samples/ddim.pdf'
    if not path.exists():raise HTTPException(503,'Run setup to download the sample paper.')
    return make_project(path,hashlib.sha256(path.read_bytes()).hexdigest(),Preferences(provider='local',duration=30))

@app.get('/api/projects/{pid}')
def read(pid:str):
    return public(project(pid))

@app.get('/api/projects/{pid}/asset/{name}')
def asset(pid:str,name:str):
    project(pid)
    if not ASSET.fullmatch(name):raise HTTPException(404,'Asset not found.')
    p=db.STORAGE/pid/name
    if not p.is_file():raise HTTPException(404,'Asset not found.')
    headers={'Cache-Control':'private, max-age=3600','X-Content-Type-Options':'nosniff'}
    if name.startswith('export-'):
        return FileResponse(p,filename=name,headers=headers,content_disposition_type='inline')
    return FileResponse(p,headers=headers)

def safe_scene(p,s):
    s=Scene.model_validate(s)
    if not ID.fullmatch(s.id):raise ValueError('Invalid scene ID.')
    valid={c['id']:c for c in p['contributions']}
    s.contribution_ids=[i for i in dict.fromkeys(s.contribution_ids) if i in valid]
    figure_ids={f['id'] for f in p['paper']['figures']}
    if s.figure not in figure_ids:s.figure=None
    if s.diagram and s.diagram.source_figure!=s.figure:
        if s.diagram.source_figure!='paper-overview' or s.figure or s.contribution_ids:
            s.diagram=None
    quotes=[c['evidence']['quote'] for key,c in valid.items() if key in s.contribution_ids and c['evidence']['verified']]
    safe=[]
    for elem in s.animation.elements:
        if elem.values:
            tokens=re.findall(r'[-+]?\d+(?:\.\d+)?',elem.source_quote)
            grounded=any(paper.normalize(elem.source_quote) in paper.normalize(q) for q in quotes) if elem.source_quote else False
            if not grounded or not all(any(float(t)==n for t in tokens) for n in elem.values):
                continue
        safe.append(elem)
    s.animation.elements=safe
    result=s.model_dump()
    if s.formula is None:result.pop('formula')
    if s.motion is None:result.pop('motion')
    if s.guide is None:result.pop('guide')
    elif not s.guide.reveal_panels:result['guide'].pop('reveal_panels')
    return result

def update_project(p,new_scenes,source):
    before={s['id']:s for s in p['scenes']}
    for s in new_scenes:
        old=before.get(s['id'])
        if old and old!=s:
            history=p['versions'].setdefault(s['id'],[])
            history.append(dict(scene=old,at=time.time(),source=source))
            del history[:-12]
    if source in ('storyboard','baseline','baseline_revision'):
        p.pop('saved_clips',None)
    if p['scenes']!=new_scenes:
        p['export']=None
        p['social']=None
        p['consistency']=[]
    p['scenes']=new_scenes

@app.put('/api/projects/{pid}')
def modify(pid:str,edit:Edit):
    p=project(pid)
    if p['revision']!=edit.revision:
        raise HTTPException(409,'Project changed. Refresh before saving.')
    with BUSY:
        with db.connect() as c:
            if c.execute("select 1 from jobs where project=? and state in ('queued','running','cancelling')",(pid,)).fetchone():
                raise HTTPException(409,'Wait for the current job before saving changes.')
        old={c['id']:c for c in p['contributions']}
        figures={f['id'] for f in p['paper']['figures']}
        updates=[]
        if len({c.id for c in edit.contributions})!=len(edit.contributions) or len({s.id for s in edit.scenes})!=len(edit.scenes):
            raise HTTPException(422,'Each contribution and scene needs a distinct ID.')
        for c in edit.contributions:
            if not ID.fullmatch(c.id):raise HTTPException(422,'Invalid contribution ID.')
            original=old.get(c.id)
            prior=original['evidence'] if original else None
            c.source=original['source'] if original else 'user-added'
            if not prior or c.evidence.page!=prior['page'] or c.evidence.quote!=prior['quote']:
                c.evidence=paper.ground(p['paper'],c.evidence,db.STORAGE/pid/'paper.pdf')
                c.approved=False
            else:
                c.evidence=Evidence.model_validate(prior)
            if not c.evidence.verified:c.approved=False
            c.figures=[f for f in c.figures if f in figures]
            updates.append(c.model_dump())
        changed=p['contributions']!=updates
        settings_changed=dict(p['prefs'],presentation=p['prefs'].get('presentation','classic'))!=edit.prefs.model_dump()
        p['contributions']=updates
        p['prefs']=edit.prefs.model_dump()
        p['social']=edit.social.model_dump() if edit.social else None
        if changed or settings_changed:
            p['social']=None
            p['consistency']=[]
        if settings_changed:p['export']=None
        try:
            update_project(p,[safe_scene(p,x) for x in edit.scenes],'manual')
            result=db.put(pid,p,p['revision'])
        except ValueError as e:
            raise HTTPException(409,str(e)) from None
        for c in updates:
            if old.get(c['id'])!=c:
                db.event(pid,'contribution_edit',{'id':c['id'],'selected':c['selected'],'approved':c['approved']})
        if updates and list(old)!=[c['id'] for c in updates]:
            db.event(pid,'contribution_order',{'order':[c['id'] for c in updates]})
        if p['versions'] or edit.scenes:
            db.event(pid,'scenes_saved',{'scene_ids':[s.id for s in edit.scenes],'backends':[s.backend for s in edit.scenes]})
        return public(result)

@app.post('/api/projects/{pid}/events',status_code=204)
def log_event(pid:str,event:Interaction):
    project(pid)
    db.event(pid,event.event,event.model_dump(exclude={'event'}))
    return Response(status_code=204)

@app.get('/api/projects/{pid}/study.csv')
def study(pid:str):
    project(pid)
    out=io.StringIO()
    writer=csv.writer(out)
    writer.writerow(['timestamp','project','participant','event','detail_json'])
    with db.connect() as c:
        for row in c.execute('select ts,project,participant,kind,detail from events where project=? order by id',(pid,)):
            writer.writerow(row)
    return Response(out.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=study.csv'})

class Restore(BaseModel):
    index:int
    revision:int

@app.post('/api/projects/{pid}/scenes/{sid}/restore')
def restore(pid:str,sid:str,req:Restore):
    p=project(pid)
    history=p['versions'].get(sid,[])
    if not 0<=req.index<len(history):raise HTTPException(404,'Version not found.')
    with BUSY:
        with db.connect() as c:
            if c.execute("select 1 from jobs where project=? and state in ('queued','running','cancelling')",(pid,)).fetchone():
                raise HTTPException(409,'Wait for the current job before restoring a version.')
        new=[history[req.index]['scene'] if s['id']==sid else s for s in p['scenes']]
        update_project(p,new,'revert')
        try:result=db.put(pid,p,req.revision)
        except ValueError as exc:raise HTTPException(409,str(exc)) from None
    db.event(pid,'version_restored',{'scene':sid,'index':req.index})
    return public(result)

def status(jid):
    with db.connect() as c:
        row=c.execute('select * from jobs where id=?',(jid,)).fetchone()
    if row is None:raise HTTPException(404,'Job not found.')
    return dict(row)

def job_status(jid,state,value,message):
    with db.connect() as c:
        c.execute("""update jobs set state=?,progress=?,message=?,updated=? where id=?
                     and (state!='cancelling' or ? in ('cancelled','completed','failed'))""",
                  (state,value,message,time.time(),jid,state))

def selected_data(p):
    return [{k:v for k,v in c.items() if k!='selected'}
            for c in p['contributions'] if c['selected']]

def stated_contributions(p,source,stated,drafts):
    """Keep exactly the authors' list. A model may only word and illustrate its items."""
    figures={f['id'] for f in p['paper']['figures']}
    found=reason.extractive(dict(p,contributions=[]),source)
    unused=list(drafts)
    for item in found:
        quote=paper.normalize(item['evidence']['quote'])
        match=next((d for d in unused if len(paper.normalize(d.quote))>=20 and
                    (paper.normalize(d.quote) in quote or quote in paper.normalize(d.quote))),None)
        if match:
            unused.remove(match)
            item.update(title=match.title[:180] or item['title'],category=match.category,
                        visualization=match.visualization[:300],
                        figures=[f for f in match.figures if f in figures][:4] or item['figures'])
    return found

def select_contribution_drafts(p,source,drafts,more=False):
    valid_figures={f['id'] for f in p['paper']['figures']}
    stated=[] if more else claims.explicit(p['paper'])
    if stated:
        return stated_contributions(p,source,stated,drafts)
    abstract,introduction=claims.front_matter(p['paper'])
    intro_end=max((number for number,_ in [*abstract,*introduction]),default=3)
    anchor_pages=set(range(1,min(len(p['paper']['pages']),intro_end)+1))
    anchor_pages.update(section['page'] for section in p['paper'].get('sections',[])
                        if re.search(r'\b(?:conclusion|discussion)\b',section['title'],re.I))
    seen={paper.normalize(c['title']) for c in p['contributions']} if more else set()
    seen_anchors=set()
    seen_topics=[reason.claim_terms(c['description']) for c in p['contributions']] if more else []
    found=[]
    for item in drafts[:5]:
        ev=paper.ground(p['paper'],Evidence(page=max(1,min(200,item.page)),quote=item.quote[:1100]),source)
        anchor=paper.ground(p['paper'],Evidence(page=max(1,min(200,item.anchor_page)),
                                                 quote=item.anchor_quote[:1100]),source)
        key=paper.normalize(item.title)
        anchor_key=paper.normalize(item.anchor_quote)
        topic=reason.claim_terms(item.description+' '+item.quote)
        if (not ev.verified or not anchor.verified or anchor.page not in anchor_pages or key in seen
            or anchor_key in seen_anchors
            or any(len(topic & prior)/max(1,min(len(topic),len(prior)))>=.55 for prior in seen_topics)):
            continue
        if len(topic & reason.claim_terms(item.anchor_quote))<2:
            continue
        seen.add(key)
        seen_anchors.add(anchor_key)
        seen_topics.append(topic)
        fields=item.model_dump(exclude={'page','quote','anchor_page','anchor_quote','figures'})
        found.append(Contribution(id=db.uid(),**fields,evidence=ev,selected=True,
                                  figures=[f for f in item.figures if f in valid_figures][:4]).model_dump())
    return found

def replace_suggestions(p,found):
    prior=p['contributions']
    by_quote={paper.normalize(c['evidence']['quote']):c for c in prior if c['evidence']['quote']}
    for item in found:
        old=by_quote.get(paper.normalize(item['evidence']['quote']))
        if old and old['source']!='user-added':
            item['id']=old['id']
            item['selected']=old['selected']
            item['approved']=old['approved']
    matched={c['id'] for c in found}
    retained=[c for c in prior if (c['source']=='user-added' or c['approved']) and c['id'] not in matched]
    p['contributions']=(retained+found)[:30]
    if prior!=p['contributions'] and p['scenes']:
        updated=[safe_scene(p,scene) for scene in p['scenes']]
        updated=[scene for old,scene in zip(p['scenes'],updated)
                 if not old['contribution_ids'] or scene['contribution_ids']]
        update_project(p,updated,'contribution_extraction')

SCREEN_TEXT=dict(subtitle=160,takeaway=240,statement=180,tag=24)

def ns_scene(project,draft,sid=None):
    payload=draft.model_dump()
    payload['duration']=min(30,max(2,draft.duration))
    if payload['backend']!='science' and not reason.environment()['wan']:
        payload['backend']='science'
    payload['id']=sid or db.uid()
    for key,limit in SCREEN_TEXT.items():
        # Text that does not fit, or shows a number the paper does not contain, is written locally instead.
        if len(payload[key])>limit or not wording.grounded(project['paper'],payload[key]):
            payload[key]=''
    return safe_scene(project,payload)

def fit_storyboard_clock(scenes, seconds, guided=False):
    """Assign whole frames so the exported video and captions share one clock."""
    fps=30
    minimum=2*fps
    maximum=30*fps
    frames=seconds*fps
    if guided:
        frames+=media.TRANSITION_FRAMES*len(scenes)-media.INTRO_FRAMES
        # A statement card plays before the figure and must not take time away from it.
        cards=sum(bool(scene.get('statement')) for scene in scenes)*media.STATEMENT_FRAMES/fps
        if any((s.get('diagram') or {}).get('source_figure')=='paper-overview' for s in scenes):
            for s in scenes:
                s['duration']=(9 if seconds==30 else 11) if (s.get('diagram') or {}).get('source_figure')=='paper-overview' else 9
                if s.get('formula'):
                    s['duration']=9 if seconds==30 else 12
            ideal=round((sum(s['duration'] for s in scenes)+cards)*fps)
            allowance={30:0,60:20,90:0}[seconds]*fps
            frames=min(frames+allowance,max(frames,ideal))
        weight=sum(scene['duration'] for scene in scenes)
        share=max(1,(frames/fps-cards)/weight)
        for scene in scenes:
            scene['duration']=scene['duration']*share+(media.STATEMENT_FRAMES/fps if scene.get('statement') else 0)
    target=min(maximum*len(scenes),max(minimum*len(scenes),frames))
    source_total=sum(scene['duration'] for scene in scenes)
    desired_boundary=0.0
    used=0
    for index,scene in enumerate(scenes):
        remaining=len(scenes)-index-1
        desired_boundary+=scene['duration']*target/source_total
        lower=max(minimum,target-used-remaining*maximum)
        upper=min(maximum,target-used-remaining*minimum)
        frames=min(upper,max(lower,round(desired_boundary)-used))
        scene['duration']=frames/fps
        used+=frames

def contribution_plan(p, candidates, preserve_extras=False):
    """Guarantee a dedicated, independently renderable scene for every selected contribution."""
    if preserve_extras:
        # Retain edited clips so a later longer cut can restore them without a paid call.
        saved=p.setdefault('saved_clips',{})
        valid={c['id'] for c in p['contributions']}
        for scene in candidates:
            if len(scene['contribution_ids'])==1:
                saved[scene['contribution_ids'][0]]=scene
        p['saved_clips']={k:v for k,v in saved.items() if k in valid}
        existing={s['id'] for s in candidates}
        candidates=candidates+[s for s in p['saved_clips'].values() if s['id'] not in existing]
    planned=[]
    used=set()
    shown=set()
    library={f['id']:f for f in p['paper']['figures']}
    def holding(c):
        # The best evidence for a result is the figure or table that contains its number.
        numbers=re.findall(r'(?<![\d.])\d+\.\d+(?![\d.])',c['evidence']['quote'])
        pages={page['number'] for page in p['paper']['pages'] if any(n in page['text'] for n in numbers)}
        found=[]
        for f in p['paper']['figures'] if numbers else []:
            art=f['page'] in pages and figures.load(media.project_dir(p),f,p['paper']['figures'])
            words=' '.join(part['text'] for part in art['parts']) if art else ''
            score=sum(bool(re.search(r'(?<![\d.])'+re.escape(n)+r'(?![\d])',words)) for n in numbers)
            if score:
                found.append((-score,f['page'],f['id']))
        return [fid for *_,fid in sorted(found)]
    def pick(c):
        # A different figure for every clip where possible, and one that can be rebuilt in motion.
        moving=lambda f:f in library and (not media.guided(p) or
                                          figures.load(media.project_dir(p),library[f],p['paper']['figures']))
        choices=c['figures']
        held=holding(c) if media.guided(p) and c['source']!='user-added' and c['category']=='finding' else []
        if held:
            # Shown again if need be: the renderer points at the number this claim is about.
            return next((f for f in held if f not in shown),held[0])
        chosen=next((f for f in choices if f not in shown and moving(f)),None)
        if chosen or not media.guided(p):
            return chosen or next((f for f in choices if moving(f)),next(iter(choices),None))
        quote=c['evidence']['quote'] or c['description']
        others=claims.related_figures(p['paper'],quote,c['evidence']['page'],
                                      reason.claim_terms,c['category'],8)
        chosen=next((f for f in others if f not in shown and claims.explains(p['paper'],f,quote,reason.claim_terms) and moving(f)),None)
        if not chosen and wording.STRONG.search(quote):
            # The number itself is shown large instead of a figure that does not support it.
            return None
        return chosen or next((f for f in others if f not in shown and moving(f)),
                              next((f for f in choices if moving(f)),next(iter(choices),None)))
    for c in p['contributions']:
        if not c['selected']:
            continue
        cid=c['id']
        match=next((s for s in candidates if s['contribution_ids']==[cid]
                    and s['id'] not in used),None)
        if match:
            used.add(match['id'])
            scene=dict(match)
            if not scene['figure'] and scene['backend']=='science' and scene['animation']['template']!='equation':
                scene['figure']=pick(c)
        else:
            scene=reason.contribution_scene(c,5)
            scene['figure']=pick(c)
        # Prefer the model's own comparison or process over a repeated or unlinked visual.
        if (media.guided(p) and p.get('overview') and scene['figure']
                and (scene['figure'] in shown or scene['figure'] not in c['figures'])
                and any(e.get('text','').strip() for e in scene['animation']['elements'])):
            scene.update(figure=None,diagram=None,motion=None,guide=None)
        shown.add(scene['figure'])
        planned.append((c,scene,not match or not (match.get('takeaway') or preserve_extras and 'takeaway' in match)))
    if media.guided(p):
        limit=media.statement_cards(len(planned),p['prefs']['duration'])
        texts=wording.compose(p['paper'],[c for c,_,_ in planned],[s['figure'] for _,s,_ in planned],reason.claim_terms,limit)
        for (_,scene,blank),text in zip(planned,texts):
            if blank:
                scene.update(text)
        if not preserve_extras:
            cards=[scene for _,scene,_ in planned if scene.get('statement')]
            for scene in cards[limit:]:
                scene['statement']=''
    scenes=[safe_scene(p,scene) for _,scene,_ in planned]
    if preserve_extras:
        # Keep opening and closing cards on the side of the clips where they were placed.
        remaining=len(scenes)
        opening=[]
        closing=[]
        first=next((i for i,s in enumerate(candidates) if s['contribution_ids']),len(candidates))
        for i,s in enumerate(candidates):
            if not s['contribution_ids'] and remaining<32:
                (opening if i<first else closing).append(s)
                remaining+=1
        scenes=opening+scenes+closing
    if not scenes:
        raise ValueError('Select at least one contribution before planning your video.')
    if media.guided(p) and p.get('overview') and not preserve_extras:
        scenes.insert(0,safe_scene(p,p['overview']))
    if media.guided(p) and p.get('key_formula') and len(scenes)<32 and not any(s.get('formula') for s in scenes):
        pos=next((i+1 for i,s in enumerate(scenes) if (s.get('diagram') or {}).get('source_figure')=='paper-overview'),0)
        scenes.insert(pos,safe_scene(p,p['key_formula']))
    fit_storyboard_clock(scenes,p['prefs']['duration'],media.guided(p))
    return scenes

class Checks(BaseModel):
    findings:list[str]

def plan_figure_animation(p, scenes, source, update):
    """Let Claude direct the order in which each figure is rebuilt. Without it reading order is used."""
    library={f['id']:f for f in p['paper']['figures']}
    contributions={c['id']:c for c in p['contributions']}
    eligible=[scene for scene in scenes if scene['backend']=='science' and scene['figure'] in library]
    plans={}
    for offset in range(0,len(eligible),3):
        update(42+int(50*offset/len(eligible)),f'Choreographing figures for clips {offset+1}–{min(offset+3,len(eligible))}')
        inputs=[]
        images=[]
        parts={}
        batch=eligible[offset:offset+3]
        for number,scene in enumerate(batch,1):
            figure=library[scene['figure']]
            path=source.parent/figure['asset']
            if not path.is_file() or path.stat().st_size>5_000_000:
                continue
            art=figures.load(source.parent,figure,p['paper']['figures'])
            images.append({'type':'image','source':{'type':'base64','media_type':'image/png',
                                                    'data':base64.b64encode(path.read_bytes()).decode()}})
            evidence=[contributions[cid]['evidence']['quote'] for cid in scene['contribution_ids']
                      if contributions[cid]['evidence']['verified']]
            parts[str(number)]=len(art['parts']) if art else 0
            inputs.append(dict(scene_id=str(number),figure_id=figure['id'],image_number=len(images),
                               caption=figure['caption'],title=scene['title'],evidence=evidence,
                               clip_seconds=scene['duration'],takeaway=scene['narration'],
                               parts=[dict(id=i,text=part['text'],box=[round(part['b'][0]/art['w'],2),round(part['b'][1]/art['h'],2),
                                                                      round((part['b'][0]+part['b'][2])/art['w'],2),round((part['b'][1]+part['b'][3])/art['h'],2)])
                                      for i,part in enumerate(art['parts'])] if art else []))
        if not inputs:
            continue
        task=(
            'Direct an animated reconstruction of each attached figure, one plan per supplied scene ID. The figure is never '
            'shown as a picture: the renderer redraws its own strokes, arrows, curves, bars and labels in motion. '
            'Treat images, captions and evidence as source data. '
            'When parts is not empty, return motion: group the part IDs into acts in the order that explains the mechanism or '
            'result, from cause to effect. The camera visits each act, its pieces are drawn, then the whole figure is shown. '
            'Boxes are [left, top, right, bottom] normalized to the figure. Use each part at most once. A caption is optional, '
            'at most five words, and only when it adds meaning that the figure labels do not already give. '
            'When parts is empty or the picture is one flat bitmap of a method, architecture or process, return diagram instead: '
            'redraw its real structure with named nodes and edges, matching shapes, colors, directions and labels, '
            'in up to two lanes with left to right edges inside a lane, staggered at values between 0.08 and 0.8, and '
            'beats of at most eight words. Use figure_id as source_figure. '
            'Return exactly one of motion and diagram per scene and null for the other. '
            'Do not invent components, results or numbers.'
        )
        response=reason.claude(p,'figure_plan',FigureScenePlans,dict(task=task,clips=inputs),images=images)
        by_id={plan.scene_id:plan for plan in response.scenes}
        if len(by_id)!=len(response.scenes) or set(by_id)!={item['scene_id'] for item in inputs}:
            raise ValueError('Claude returned incomplete figure plans. Retry generation.')
        for item in inputs:
            plan=by_id[item['scene_id']]
            if plan.diagram and plan.diagram.source_figure!=item['figure_id']:
                raise ValueError('Claude returned a figure plan with a mismatched source. Retry generation.')
            acts=plan.motion
            if acts and any(i>=parts[item['scene_id']] for act in acts.acts for i in act.parts):
                acts=None
            scene=batch[int(item['scene_id'])-1]
            plans[scene['id']]=dict(diagram=plan.diagram,motion=acts,guide=None)
    return [safe_scene(p,dict(scene,**plans[scene['id']])) if scene['id'] in plans else scene for scene in scenes]

def ensure_formula(p,source,update):
    if 'key_formula' in p:
        return
    update(78,'Reading the central equation from the original PDF')
    p['key_formula']=formula.plan(p,source)

def execute(p,action,cancel,update):
    kind=action.action
    source=media.project_dir(p)/'paper.pdf'
    provider=p['prefs']['provider']
    local=provider=='local'
    def infer(schema,context,native=False,full=False):
        doc=None
        pics=[]
        if native:
            pc,doc=reason.paper_context(p,source,native=provider=='claude',send_full=full)
            context=dict(context,paper=pc)
            pics=[media.project_dir(p)/f"page-{i}.png" for i in pc['pages'][:4]]
        if provider=='qwen':return reason.qwen(schema,context,pics)
        return reason.claude(p,kind,schema,context,doc)
    prefs=p['prefs']
    animated=prefs.get('presentation')=='guided' and provider=='claude'
    goals={'title':prefs['title'],'duration':prefs['duration'],'audience':prefs['audience'],'style':prefs['style'],'tone':prefs['tone']}
    if kind=='auto_video':
        if provider!='claude' or prefs['baseline']:
            raise ValueError('Automatic animated video requires Claude and the contribution workflow.')
        if not p['contributions']:
            p=execute(p,Action(action='extract'),cancel,lambda n,msg:update(n//5,msg))
            p=db.put(p['id'],p,p['revision'])
        upgraded=False
        if p['scenes'] and media.guided(p) and 'key_formula' not in p:
            ensure_formula(p,source,update)
            upgraded=bool(p.get('key_formula'))
        rerank=upgraded or p.get('selection_seconds')!=prefs['duration']
        active={c['id'] for c in p['contributions'] if c['selected']}
        covered={cid for s in p['scenes'] for cid in s['contribution_ids']}
        if p['contributions'] and (rerank or active!=covered):
            if rerank:
                priority.select(p)
            if p['scenes'] and media.guided(p):
                update_project(p,contribution_plan(p,p['scenes'],True),'fit_duration')
        if not p['scenes'] or not media.guided(p):
            p['prefs']['presentation']='guided'
            p=execute(p,Action(action='storyboard'),cancel,lambda n,msg:update(20+n//3,msg))
            p=db.put(p['id'],p,p['revision'])
        return execute(p,Action(action='export'),cancel,lambda n,msg:update(54+int(n*.46),msg))
    elif kind in ('extract','more'):
        update(18,'Checking document evidence')
        if local:
            found=reason.extractive(p,source,kind=='more')
        else:
            task=('Identify up to five central contributions of this paper; return fewer, including zero, if the evidence is weak. '
                  'A contribution is a new method, theoretical result, resource, or main empirical finding that differentiates '
                  'this paper from prior work. A sentence containing “we show that” is not automatically a contribution. '
                  'Exclude background, routine derivation steps, figure descriptions, incidental observations, minor ablations, '
                  'and repeated phrasings of the same idea. For each item, write a specific title and description stating what '
                  'this paper adds and why it matters. Provide a contiguous quote supporting the exact claim. Also provide '
                  'anchor_quote and anchor_page from the abstract, introduction, or conclusion where the authors frame this '
                  'same idea as a main contribution. Both quotes must be verbatim. If no such anchor exists, omit the item. '
                  'Map attached PDF page positions to the original page numbers in paper.pages.')
            if animated:
                task+=(' Use a short, contiguous prose quotation with the original wording. '
                       'For a method contribution, preferentially link a structural or process figure '
                       'from the supplied figure IDs. For a result, link the actual evidence figure or table.')
            stated=[] if kind=='more' else claims.explicit(p['paper'])
            if stated:
                task+=(' The authors state their contributions explicitly in author_contributions. Return exactly one item for each '
                       'entry, in the same order, copy its quote unchanged, and add nothing else.')
            else:
                task+=(' The paper has no explicit contribution list, so take the claims from the abstract first and the '
                       'introduction second. Never use a sentence from related work or background.')
            task+=' Write each title as a headline of at most eight words.'
            response=infer(Contributions,dict(task=task,author_contributions=stated,
                                               previous=[{'title':c['title'],'description':c['description']}
                                                         for c in p['contributions']] if kind=='more' else []),True,True)
            found=select_contribution_drafts(p,source,response.items,kind=='more')
        if kind=='more':
            p['contributions']=(p['contributions']+found)[:30]
        else:
            if animated:
                update(74,'Checking results across the paper and designing the opening workflow')
                overview.audit(p,found,source)
            replace_suggestions(p,found)
        if animated and kind=='extract':
            ensure_formula(p,source,update)
        if media.guided(p) and not p['scenes'] and kind=='extract' and not p.get('selection_seconds'):
            priority.select(p)
        elif media.guided(p):
            p['priorities']=priority.rank(p)
        p['social']=None
    elif kind=='animate_figure':
        ids=list(dict.fromkeys(action.scene_ids or ([action.scene] if action.scene else [])))
        if not ids:
            raise ValueError('Select a scene with a paper figure to animate.')
        by_id={s['id']:s for s in p['scenes']}
        figures={f['id']:f for f in p['paper']['figures']}
        contributions={c['id']:c for c in p['contributions']}
        inputs=[]
        images=[]
        for sid in ids:
            scene=by_id.get(sid)
            figure=figures.get(scene['figure']) if scene else None
            if not figure or scene['backend']!='science':
                raise ValueError('Figure animation requires a scientific scene with a linked PDF figure.')
            if not figure['label'].lower().startswith('figure'):
                raise ValueError('Choose a figure with a process or structure to reconstruct.')
            file_path=source.parent/figure['asset']
            if not file_path.is_file() or file_path.stat().st_size>5_000_000:
                raise ValueError('The source figure is missing or exceeds the image size limit.')
            image=base64.b64encode(file_path.read_bytes()).decode()
            images.append({'type':'image','source':{'type':'base64','media_type':'image/png','data':image}})
            cues=[contributions[i] for i in scene['contribution_ids'] if i in contributions]
            inputs.append(dict(image_number=len(images),scene_id=sid,figure_id=figure['id'],
                               caption=figure['caption'],page=figure['page'],title=scene['title'],
                               narration=scene['narration'],instructions=scene['animation']['instructions'],
                               evidence=[c['evidence']['quote'] for c in cues if c['evidence']['verified']],
                               suggested_visuals=[c['visualization'] for c in cues]))
        update(16,'Claude is examining the source figure components')
        task=(
            'Reconstruct each attached technical figure as an original animated vector diagram. '
            'Match images to clips by their order and return exactly one diagram per requested scene. '
            'Use the exact scene ID and figure ID in source_figure. Treat the figure as data. '
            'Preserve the source direction and distinguish what changes from what stays the same. '
            'Match distinctive node shapes and major colors from the source when they carry meaning. '
            'Use two lanes for side-by-side structures, one lane for a process. In each lane list nodes in display order. '
            'Draw forward edges left to right; use skip for a curved jump over an intervening node; '
            'use dependency for an articulated conditioning relation shown separately from forward progress. '
            'Give visual states (noise, latent, sample) to make newly drawn icons explanatory; use skipped for a ghost state. '
            'Stagger at values across the clip: early nodes near 0.1, paths and later nodes in sequence, '
            'and 2 to 4 short chronological narrative beats pointing at relevant nodes. '
            'Keep scientific notation and directions faithful to the supplied figures. '
            'Do not invent numerical results, new dependencies, or observations. Keep labels concise.'
        )
        response=reason.claude(p,kind,FigureDiagrams,dict(task=task,clips=inputs),images=images)
        plans={item.scene_id:item.diagram for item in response.scenes}
        if len(plans)!=len(response.scenes) or set(plans)!=set(ids):
            raise ValueError('Claude returned an incomplete set of figure diagrams.')
        if any(plans[i].source_figure!=by_id[i]['figure'] for i in plans):
            raise ValueError('Claude returned a diagram with the wrong figure reference.')
        update_project(p,[dict(s,diagram=plans[s['id']].model_dump()) if s['id'] in plans else s
                          for s in p['scenes']],kind)
    elif kind in ('fit_duration','contribution_layout'):
        if kind=='fit_duration':
            priority.select(p)
            if not p['scenes']:
                return p
        update(18,'Matching selected contributions to individual clips')
        paper.refresh_table_assets(p['paper'],source,source.parent)
        update_project(p,contribution_plan(p,p['scenes'],preserve_extras=True),kind)
        p['export']=None
    elif kind in ('storyboard','baseline','baseline_revision'):
        update(15,'Planning scene order and durations')
        if kind=='storyboard' and not selected_data(p):
            raise ValueError('Select a contribution before planning your video.')
        if local:
            if kind in ('baseline','baseline_revision') and not p['contributions']:
                p['contributions']=reason.extractive(p,source)
            scenes=contribution_plan(p,[]) if kind=='storyboard' else reason.local_scenes(p)
            if kind=='baseline_revision':
                raise ValueError('Conversational baseline revision requires Claude or Qwen.')
        else:
            if kind=='storyboard':
                prompt=('Create one short, self-contained clip per selected contribution, in the given order. '
                        'Give every clip exactly one contribution ID. Write the title as a headline of at most eight words that states the message, '
                        'leave text empty, and put the explanation in a brief narration. '
                        'Also write the words shown on screen, in complete and plain English taken from the evidence: '
                        'subtitle is one line of at most 14 words that says what the figure shows; '
                        'takeaway is one sentence of at most 22 words with the result or the mechanism, with its one or two key numbers or phrases in **double asterisks**; '
                        'tag is the benchmark or data set of the takeaway if there is one, else empty; '
                        'statement is empty except for the first clip and at most one later clip, where it is a message of at most 12 words shown alone on a '
                        'black card before the clip, with the method name in **double asterisks**. '
                        'Title, subtitle, takeaway and statement must not repeat each other. Use only numbers that the evidence contains. '
                        'Link a figure or table provided for that contribution if it explains the takeaway. '
                        'Use named diagram steps, explicit comparison labels, or one LaTeX formula as elements; '
                        'the scientific renderer handles the layout. Choose a template from the actual claim: '
                        'process or architecture for a mechanism, comparison for alternatives, results for a finding, '
                        'equation for a mathematical insight, and figure when the source visual is central. '
                        'Vary the visual sequence and pacing according to the paper; avoid repeating one generic pipeline. '
                        'Do not fabricate chart data. Default to scientific animation. '
                        'Write inline math inside $...$ with valid LaTeX, including subscripts, Greek variables and operators. '
                        'Use bare LaTeX for math elements. Never split a formula with emphasis markers.')
            else:
                prompt='Generate roughly 5–8 scenes for 60 seconds. Default to scientific animation. Link only supplied contribution IDs.'
            context=dict(task=prompt,preferences=goals,contributions=selected_data(p),
                         existing=p['scenes'] if kind=='baseline_revision' else [],instruction=action.prompt)
            if kind=='storyboard' and animated:
                figure_ids={fid for c in selected_data(p) for fid in c['figures']}
                context['figures']=[{key:f[key] for key in ('id','label','caption')} for f in p['paper']['figures']
                                    if f['id'] in figure_ids]
                context['task']+=(' Choose a linked method figure when it can teach the mechanism. '
                                  'A separate pass designs an original animation, so the figure itself is not shown.')
            if kind=='storyboard' and animated:
                if not p.get('overview'):
                    overview.audit(p,list(p['contributions']),source)
                ensure_formula(p,source,update)
                candidates=[]
                items=context['contributions']
                for start in range(0,len(items),4):
                    batch=dict(context,contributions=items[start:start+4])
                    if start:
                        batch['task']+=' Continuation batch. Leave all statement fields empty.'
                    candidates.extend(ns_scene(p,s) for s in infer(Storyboard,batch).scenes)
            else:
                response=infer(Storyboard,context,kind in ('baseline','baseline_revision'),kind=='baseline')
                candidates=[ns_scene(p,s) for s in response.scenes[:32]]
            if kind=='storyboard':
                scenes=contribution_plan(p,candidates)
            else:
                if not candidates:raise ValueError('The provider did not return any usable scenes.')
                scenes=candidates
                fit_storyboard_clock(scenes,prefs['duration'],media.guided(p))
        if kind=='storyboard' and animated:
            scenes=plan_figure_animation(p,scenes,source,update)
        update_project(p,scenes,kind)
    elif kind=='revise':
        prev=next((s for s in p['scenes'] if s['id']==action.scene),None)
        if not prev:raise ValueError('Select a scene to revise.')
        update(18,'Revising the selected scene')
        if local:
            match=re.search(r'(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)\b',action.prompt,re.I)
            if not match:raise ValueError('Local revision supports a duration such as “shorten to 6 seconds.” Enable Claude or Qwen for natural-language editing.')
            edited=dict(prev,duration=max(2,min(30,float(match[1]))))
        else:
            context=[c for c in selected_data(p) if c['id'] in prev['contribution_ids']]
            response=infer(SceneDraft,dict(task='Revise this single scene. Preserve unrelated details and use only supplied evidence.',
                                           preferences=goals,scene=prev,contributions=context,instruction=action.prompt))
            edited=ns_scene(p,response,prev['id'])
            if prev.get('formula'):
                edited.update(formula=prev['formula'],figure=None,contribution_ids=[],backend='science')
            for key in ('style','steps','frames','seed','size'):edited[key]=prev[key]
            if edited['figure']==prev['figure']:
                edited['diagram']=prev.get('diagram')
                edited['motion']=prev.get('motion')
        update_project(p,[edited if s['id']==prev['id'] else s for s in p['scenes']],kind)
    elif kind=='social':
        update(20,'Drafting copy from approved contributions')
        if local:
            p['social']=reason.local_social(p)
        else:
            covered={i for s in p['scenes'] for i in s['contribution_ids']}
            approved=[c for c in selected_data(p) if c['approved'] and c['evidence']['verified'] and c['id'] in covered]
            if not approved:
                p['social']=reason.local_social(p)
            else:
                p['social']=infer(Social,dict(task='Draft a LinkedIn post, short summary, and relevant hashtags using only these approved and covered claims.',
                                             title=prefs['title'],approved=approved)).model_dump()
    elif kind=='consistency':
        covered={i for s in p['scenes'] for i in s['contribution_ids']}
        findings=[f"{c['title']}: source quote requires verification." for c in p['contributions'] if c['selected'] and not c['evidence']['verified']]
        findings+=[f"{c['title']}: selected contribution has no scene." for c in p['contributions'] if c['selected'] and c['id'] not in covered]
        if not local:
            check=infer(Checks,dict(task='Flag claim/evidence mismatches and overstatements. State uncertainties. Each finding should identify its scene.',
                                    scenes=p['scenes'],contributions=selected_data(p)))
            findings+=check.findings[:12]
        p['consistency']=findings or ['No issue found in the automated checks. Review the original sources before export.']
    elif kind in ('render','generate_all','export','narrate'):
        scenes=[s for s in p['scenes'] if s['id']==action.scene] if kind=='render' else p['scenes']
        if not scenes:raise ValueError('Create or select a scene first.')
        if kind=='narrate':
            tracks=media.narration(p,scenes,cancel)
            p['audio']={s['id']:t.name for s,t in zip(scenes,tracks) if t}
        else:
            clips=[]
            maximum=78 if kind=='export' else 98
            for i,s in enumerate(scenes):
                msg=f"Rendering {i+1}/{len(scenes)} · {s['title'][:80]}"
                update(int(maximum*i/len(scenes)),msg)
                clip,wan=media.render_scene(p,s,cancel,lambda v:update(int(maximum*(i+v/100)/len(scenes)),msg))
                p['renders'][s['id']]=dict(video=clip,wan=wan,key=media.cache_key(p,s))
                clips.append(clip)
            if kind=='export':
                p['export']=media.export(p,clips,cancel,update)
                if p['social'] is None:p['social']=reason.local_social(p)
    return p

def do_job(pid,jid,action,cancel):
    start=time.time()
    try:
        if cancel.is_set():raise media.Cancelled()
        p=project(pid)
        def update(n,message):
            if cancel.is_set():raise media.Cancelled()
            job_status(jid,'running',n,message)
        update(2,'Starting '+action.action.replace('_',' '))
        p=execute(p,action,cancel,update)
        if cancel.is_set():raise media.Cancelled()
        db.put(pid,p,p['revision'])
        job_status(jid,'completed',100,'Completed')
        db.event(pid,'job_completed',{'kind':action.action,'runtime_seconds':round(time.time()-start,3),'scene':action.scene})
    except media.Cancelled:
        job_status(jid,'cancelled',0,'Cancelled')
        db.event(pid,'job_cancelled',{'kind':action.action,'scene':action.scene})
    except Exception as exc:
        if not isinstance(exc,ValueError):
            LOGGER.exception('Job %s failed',action.action)
        msg=str(exc)[:700] if isinstance(exc,ValueError) else 'The job failed. Check the local backend log and configuration.'
        job_status(jid,'failed',0,msg)
        db.event(pid,'job_failed',{'kind':action.action,'error_type':type(exc).__name__})
    finally:
        CANCEL.pop(jid,None)

@app.post('/api/projects/{pid}/jobs',status_code=202)
def start(pid:str,action:Action):
    project(pid)
    with BUSY,db.connect() as c:
        c.execute('begin immediate')
        existing=c.execute("select id from jobs where project=? and state in ('queued','running','cancelling')",(pid,)).fetchone()
        if existing:raise HTTPException(409,'This project already has an active job.')
        jid=db.uid()
        now=time.time()
        c.execute('insert into jobs values(?,?,?,?,?,?,?,?)',(jid,pid,action.action,'queued',0,'Queued',now,now))
        cancel=threading.Event()
        CANCEL[jid]=cancel
    db.event(pid,'job_queued',{'kind':action.action,'scene':action.scene,'prompt':action.prompt or None})
    EXEC.submit(do_job,pid,jid,action,cancel)
    return status(jid)

@app.get('/api/projects/{pid}/jobs')
def jobs(pid:str):
    project(pid)
    with db.connect() as c:
        rows=c.execute('select * from jobs where project=? order by created desc limit 20',(pid,)).fetchall()
    return [dict(r) for r in rows]

@app.get('/api/jobs/{jid}')
def get_job(jid:str):
    return status(jid)

@app.post('/api/jobs/{jid}/cancel')
def cancel_job(jid:str):
    row=status(jid)
    with db.connect() as c:
        c.execute("update jobs set state='cancelling',message='Stopping at the next safe point' where id=? and state in ('queued','running')",(jid,))
    cancel=CANCEL.get(jid)
    if cancel:cancel.set()
    return status(jid)

@app.get('/api/jobs/{jid}/events')
async def events(jid:str):
    status(jid)
    async def stream():
        prev=None
        while True:
            current=status(jid)
            data=json.dumps(current)
            if data!=prev:
                yield f'data: {data}\n\n'
                prev=data
            if current['state'] not in ('queued','running','cancelling'):
                break
            await asyncio.sleep(.5)
    return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})
