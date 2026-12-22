import asyncio
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
from pathlib import Path

import edge_tts
import imageio_ffmpeg

from . import contributions, db, figures, wording

FFMPEG=os.getenv('PM_FFMPEG') or imageio_ffmpeg.get_ffmpeg_exe()
ORIGIN=os.getenv('PM_BACKEND_ORIGIN','http://127.0.0.1:'+os.getenv('PM_BACKEND_PORT','8742'))
# Shared with animation/timeline.js.
INTRO_FRAMES=150
TRANSITION_FRAMES=18
STATEMENT_FRAMES=84

class Cancelled(Exception):
    pass

def project_dir(p):
    return db.STORAGE/p['id']

def figure_url(p,figure):
    item=next((f for f in p['paper']['figures'] if f['id']==figure),None)
    return f"{ORIGIN}/api/projects/{p['id']}/asset/{item['asset']}" if item else None

def figure_aspect(p,figure):
    item=next((f for f in p['paper']['figures'] if f['id']==figure),None)
    if item and len(item.get('box',[]))==4:
        x0,y0,x1,y1=item['box']
        if x1>x0 and y1>y0:
            return (x1-x0)/(y1-y0)
    return None

def figure_art(p,figure):
    item=next((f for f in p['paper']['figures'] if f['id']==figure),None)
    return figures.load(project_dir(p),item,p['paper']['figures']) if item else None

def guided(p):
    return p['prefs'].get('presentation')=='guided'

def identity(p):
    """How the paper is named on screen."""
    return dict(name=contributions.method_name(p['paper']),screenTitle=wording.title(p['paper']) or p['prefs']['title'],
                screenAuthors=wording.authors(p['paper']))

def statement_cards(count,seconds):
    """Black cards that fit when every figure still gets about seven seconds."""
    spare=seconds-INTRO_FRAMES/30-7*count+TRANSITION_FRAMES/30*count
    return max(0,min(2,int(spare/(STATEMENT_FRAMES/30))))

def backdrop(p):
    """Figures of the film that move behind its title."""
    shown=list(dict.fromkeys(s['figure'] for s in p['scenes'] if s['figure']))
    ready=[(f,figure_art(p,f)) for f in shown]
    return [(f,art) for f,art in ready if art and len(art['elements'])<1500][:3]

def ending(p,scene):
    return bool(p['scenes']) and scene['id']==p['scenes'][-1]['id']

def intro_scene(p):
    return dict(id='paper-intro',intro=True,backend='science',narration='',duration=INTRO_FRAMES/30,
                title=p['paper']['title'] or p['prefs']['title'],figure=None,frames=49,contribution_ids=[])

def slide_clock(scenes,overlap=0):
    start=0
    for i,scene in enumerate(scenes):
        if i:start-=overlap
        frames=round(scene['duration']*30)
        yield start,frames
        start+=frames

def presentation(p,scene):
    visible=[c for c in p['contributions'] if c['selected']]
    for i,c in enumerate(visible,1):
        if c['id'] in scene['contribution_ids']:
            f=next((fig for fig in p['paper']['figures'] if fig['id']==scene['figure']),None)
            return dict(index=i,total=len(visible),contributionTitle=c['title'],
                        evidencePage=c['evidence']['page'] if c['evidence']['verified'] else None,
                        figureLabel=f['label'] if f else None,figurePage=f['page'] if f else None)
    return None

def command(args,cancel,report,work,timeout=1200,env_overrides=None):
    import queue
    import threading
    import time
    env={k:v for k,v in os.environ.items() if k!='ANTHROPIC_API_KEY'}
    if env_overrides:env.update(env_overrides)
    process=subprocess.Popen(args,cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT,text=True,start_new_session=True)
    messages=queue.Queue()
    def read():
        for line in process.stdout:
            messages.put(line.rstrip())
        messages.put(None)
    thread=threading.Thread(target=read,daemon=True)
    thread.start()
    last=[]
    deadline=time.monotonic()+timeout
    try:
        while True:
            if cancel.is_set():
                raise Cancelled()
            if time.monotonic()>deadline:
                raise ValueError('Rendering timed out.')
            try:
                line=messages.get(timeout=.4)
            except queue.Empty:
                continue
            if line is None:break
            last=(last+[line])[-6:]
            if line.startswith('PROGRESS '):
                report(int(line.split()[1]))
        if process.wait(timeout=5):
            import logging
            logging.getLogger('papermotion').warning('Media process failed: %s','\n'.join(last))
            raise ValueError('Media rendering failed. Review the local backend log.')
    finally:
        if process.poll() is None:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL)
                process.wait()

def cache_key(p,scene,renderer_root=None):
    relevant={k:v for k,v in scene.items() if k!='id' and not (k in ('diagram','guide','motion') and v is None)}
    filenames=['LegacyScene.jsx','ContributionScene.jsx','entry.jsx','render.mjs']
    if scene.get('formula'):
        filenames+=['KeyEquation.jsx']
    if scene.get('diagram'):
        filenames+=['Scene.jsx','FigureReconstruction.jsx','GuidedMath.jsx']
    info=[]
    # The published DDIM demo was cached with the pre-FigureMotion renderer.
    if guided(p) and renderer_root and not (renderer_root/'animation/FigureMotion.jsx').exists():
        filenames+=['Scene.jsx','GuidedScene.jsx','FigureReconstruction.jsx','GuidedMath.jsx','guided.css','fonts/InterTight.woff2']
        info=['guided',p['paper']['title'],p['paper'].get('authors',''),figure_aspect(p,scene['figure'])]
    elif guided(p):
        filenames+=['Scene.jsx','GuidedScene.jsx','FigureMotion.jsx','timeline.js','FigureReconstruction.jsx','GuidedMath.jsx','guided.css','fonts/InterTight.woff2']
        info=['guided',*identity(p).values(),[f for f,_ in backdrop(p)] if scene.get('intro') else None,figure_aspect(p,scene['figure']),figures.VERSION,ending(p,scene)]
    if guided(p) and scene.get('figure'):
        asset=next((f.get('asset','') for f in p['paper']['figures'] if f['id']==scene['figure']),'')
        if re.search(r'-[0-9a-f]{8}[.]png$',asset):
            info.append(asset)
    animation_dir=(renderer_root or db.ROOT)/'animation'
    renderer=b''.join((animation_dir/f).read_bytes() for f in filenames)
    wan_environment=[os.getenv(k,'') for k in ('WAN_WEIGHTS','WAN_REVISION','WAN_T5_CPU')] if scene['backend']!='science' else []
    return hashlib.sha256(renderer+json.dumps([relevant,p['prefs']['style'],p['prefs']['title'],presentation(p,scene),figure_url(p,scene['figure']),wan_environment,*info],
                                              sort_keys=True).encode()).hexdigest()[:28]

def render_scene(p,scene,cancel,notify):
    work=project_dir(p)
    key=cache_key(p,scene)
    output=work/f'clip-{key}.mp4'
    wan=work/f'wan-{key}.mp4'
    if output.exists():
        return output.name,wan.name if wan.exists() else None
    if scene['frames']%4!=1:
        raise ValueError('Wan frame count must be of the form 4n+1.')
    source=figure_url(p,scene['figure'])
    payload=dict(scene=dict(scene,figureUrl=source,presentation=presentation(p,scene)),style=p['prefs']['style'],paperTitle=p['prefs']['title'],captions=True)
    if guided(p):
        shown=identity(p)
        payload.update(presentationMode='guided',paperName=shown['name'],paperTitle=shown['screenTitle'],paperAuthors=shown['screenAuthors'])
        if scene.get('intro'):
            payload['scene']['backdrop']=[art for _,art in backdrop(p)]
        payload['scene']['figureAspect']=figure_aspect(p,scene['figure'])
        payload['scene']['ending']=ending(p,scene)
        payload['scene']['figureArt']=figure_art(p,scene['figure'])
    if scene['backend']!='science':
        from .reason import environment
        from .wan import generate
        if not environment()['wan']:
            raise ValueError('Wan worker is unavailable. Choose Scientific animation or configure a reserved GPU.')
        if not wan.exists():
            generate(p,scene,wan,cancel,lambda v:notify(max(3,min(68,int(v*.68)))))
        payload['scene']['wanUrl']=f"{ORIGIN}/api/projects/{p['id']}/asset/{wan.name}"
    temp=work/f'.clip-{key}.tmp.mp4'
    spec=work/f'.render-{key}.json'
    spec.write_text(json.dumps(payload))
    notify(70 if scene['backend']!='science' else 1)
    try:
        render_env={'PM_RENDER_THREADS':os.getenv('PM_GUIDED_RENDER_THREADS','4')} if guided(p) else None
        command([str(db.ROOT/'.tools/bin/node'),str(db.ROOT/'animation/render.mjs'),str(spec),str(temp)],cancel,
                lambda v:notify(70+int(v*.3) if scene['backend']!='science' else v),work,env_overrides=render_env)
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)
        spec.unlink(missing_ok=True)
    return output.name,wan.name if wan.exists() else None

def srt(scenes,overlap=0):
    def timestamp(frames):
        ms=round(frames*1000/30)
        return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
    result=[]
    for i,(scene,(start,frames)) in enumerate(zip(scenes,slide_clock(scenes,overlap))):
        end=start+frames-(overlap if i<len(scenes)-1 else 0)
        if scene['narration'].strip():
            text=scene['narration'].replace('-->','→')
            result.append(f'{len(result)+1}\n{timestamp(start)} --> {timestamp(end)}\n{text}\n')
    return '\n'.join(result)

def narration(p,scenes,cancel):
    wd=project_dir(p)
    tracks=[]
    rate={'Conversational':'+6%','Energetic':'+15%','Clear and measured':'+0%'}[p['prefs']['tone']]
    voice=os.getenv('PM_TTS_VOICE','en-US-JennyNeural')
    for scene in scenes:
        if cancel.is_set():raise Cancelled()
        if not scene['narration'].strip():
            tracks.append(None)
            continue
        key=hashlib.sha256((voice+rate+scene['narration']).encode()).hexdigest()[:28]
        track=wd/f'audio-{key}.mp3'
        if not track.exists():
            temp=track.with_suffix('.part')
            try:
                asyncio.run(asyncio.wait_for(edge_tts.Communicate(scene['narration'],voice,rate=rate).save(str(temp)),timeout=20))
                temp.replace(track)
            finally:
                temp.unlink(missing_ok=True)
        tracks.append(track)
    return tracks

def dissolve(temp,content,scenes,audio,name,cancel):
    args=[FFMPEG,'-hide_banner','-loglevel','error','-y']
    filters=[]
    prev='v0'
    overlap=TRANSITION_FRAMES/30
    for i,((file,_),(start,_)) in enumerate(zip(content,slide_clock(scenes,TRANSITION_FRAMES))):
        args+=['-threads','2','-i',str(temp/file)]
        filters.append(f'[{i}:v]fps=30,settb=1/30,format=yuv444p[v{i}]')
        if i:
            filters.append(f'[{prev}][v{i}]xfade=transition=fade:duration={overlap}:offset={start/30:.7f}[x{i}]')
            prev=f'x{i}'
    filters.append(f'[{prev}]format=yuv420p[video]')
    if audio:
        prev='0:a'
        for i in range(1,len(content)):
            filters.append(f'[{prev}][{i}:a]acrossfade=d={overlap}[a{i}]')
            prev=f'a{i}'
    args+=['-filter_complex_threads','2','-filter_complex',';'.join(filters),'-map','[video]']
    if audio:
        args+=['-map',f'[{prev}]','-c:a','aac']
    start,frames=list(slide_clock(scenes,TRANSITION_FRAMES))[-1]
    args+=['-t',f'{(start+frames)/30:.7f}','-c:v','libx264','-threads','3','-preset','veryfast','-crf','20',
           '-movflags','+faststart',str(temp/name)]
    command(args,cancel,lambda _:None,temp,600)

def export(p,clips,cancel,update):
    wd=project_dir(p)
    scenes=p['scenes']
    overlap=0
    if guided(p):
        opening=intro_scene(p)
        intro_clip,_=render_scene(p,opening,cancel,lambda n:update(78+int(n*.06),'Rendering paper title'))
        scenes=[opening,*scenes]
        clips=[intro_clip,*clips]
        overlap=TRANSITION_FRAMES
    export_id=db.uid()
    note=''
    tracks=[]
    if p['prefs']['narration']:
        update(85,'Generating narration')
        try:
            tracks=narration(p,scenes,cancel)
        except Cancelled:raise
        except Exception:
            note='Narration was unavailable. The export is silent and includes captions.'
    temp=wd/f'.export-{export_id}'
    temp.mkdir()
    name=f'export-{export_id}.mp4'
    try:
        content=[]
        for i,(scene,clip) in enumerate(zip(scenes,clips)):
            dur=round(scene['duration']*30)/30
            if not tracks:
                content.append((clip,dur))
                # The concat demuxer permits only paths relative to its own manifest.
                if not (temp/clip).exists():
                    (temp/clip).symlink_to(wd/clip)
                continue
            audio=tracks[i]
            inputs=['-i',str(audio)] if audio else ['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
            speed=1.
            if audio:
                result=subprocess.run([FFMPEG,'-hide_banner','-i',str(audio)],capture_output=True,text=True,timeout=12,
                                      env={k:v for k,v in os.environ.items() if k!='ANTHROPIC_API_KEY'})
                match=re.search(r'Duration: (\d+):(\d+):([\d.]+)',result.stderr)
                if match:
                    seconds=int(match[1])*3600+int(match[2])*60+float(match[3])
                    speed=max(1,seconds/max(dur-.12,.2))
            tempo=[]
            while speed>2:
                tempo.append('atempo=2')
                speed/=2
            tempo.append(f'atempo={speed:.5f}')
            sound=', '.join(tempo+['volume=0.9','apad'])
            segment=temp/f'part-{i}.mp4'
            command([FFMPEG,'-hide_banner','-loglevel','error','-y','-i',str(wd/clip),*inputs,'-map','0:v:0',
                     '-map','1:a:0','-c:v','copy','-af',sound,'-ac','2','-ar','48000','-c:a','aac',
                     '-t',str(dur),str(segment)],cancel,lambda _:None,temp,90)
            content.append((segment.name,dur))
        if overlap:
            update(93,'Crossfading slides')
            dissolve(temp,content,scenes,bool(tracks),name,cancel)
        else:
            list_path=temp/'sequence.txt'
            list_path.write_text(''.join(f"file '{item}'\nduration {duration:.7f}\n" for item,duration in content))
            streams=['-map','0:v:0']
            if tracks:
                streams+=['-map','0:a:0']
            command([FFMPEG,'-hide_banner','-loglevel','error','-y','-f','concat','-safe','1','-i',
                     str(list_path),*streams,'-c','copy','-movflags','+faststart',str(temp/name)],cancel,lambda _:None,temp,180)
        (temp/name).replace(wd/name)
        srt_name=f'export-{export_id}.srt'
        (wd/srt_name).write_text(srt(scenes,overlap))
        json_name=f'export-{export_id}.json'
        storyboard=dict(preferences=p['prefs'],scenes=p['scenes'],contributions=p['contributions'])
        if overlap:
            storyboard['timeline']=[dict(id=s['id'],startFrame=start,durationInFrames=frames)
                                    for s,(start,frames) in zip(scenes,slide_clock(scenes,overlap))]
            storyboard['intro']=dict(title=scenes[0]['title'],authors=p['paper'].get('authors',''))
        (wd/json_name).write_text(json.dumps(storyboard,indent=2))
        return dict(video=name,captions=srt_name,storyboard=json_name,note=note,narrated=bool(tracks))
    finally:
        shutil.rmtree(temp)
