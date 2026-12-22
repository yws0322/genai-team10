"""Take a figure in a PDF apart into drawable pieces so it can be rebuilt in motion.

Nothing here depends on the topic of the paper. Vector figures become strokes, shapes and
glyph outlines. Pictures inside a figure stay separate pieces. A figure that is one flat
bitmap is divided along its empty gutters.
"""
import base64
import collections
import hashlib
import json
import logging
import math
import os
import re
import threading
import xml.etree.ElementTree as ET
from pathlib import Path
from uuid import uuid4

import pymupdf as fitz

from .paper import CAPTION

VERSION=6
LOGGER=logging.getLogger('papermotion')
LOCK=threading.Lock()
XLINK='{http://www.w3.org/1999/xlink}href'
NUMBER=re.compile(r'[MLHVCSQTZmlhvcsqtz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?')
MAX_ELEMENTS=420
MAX_BYTES=3_000_000

def asset_name(figure_id,asset=''):
    # Repaired crops keep their figure ID but must not reuse stale geometry.
    stamp=re.search(r'-([0-9a-f]{8})[.]png$',asset)
    suffix='-'+stamp[1] if stamp else ''
    return f'art-{figure_id}-v{VERSION}{suffix}.json'

def load(folder,figure,others=()):
    """Return the prepared art, creating it on first use. None means it cannot be animated."""
    path=Path(folder)/asset_name(figure['id'],figure.get('asset',''))
    if not path.is_file():
        with LOCK:
            if not path.is_file():
                try:
                    art=decompose(Path(folder)/'paper.pdf',figure,others)
                except Exception:
                    LOGGER.exception('Could not decompose %s',figure['label'])
                    art=None
                temp=path.with_name(f'.{uuid4().hex}.tmp')
                temp.write_text(json.dumps(art,separators=(',',':'),ensure_ascii=False))
                os.replace(temp,path)
    return json.loads(path.read_text())

# --- geometry -------------------------------------------------------------

def matrix(value):
    value=value or ''
    m=re.match(r'matrix\(([^)]*)\)',value)
    if m:
        return tuple(float(v) for v in re.split(r'[\s,]+',m[1].strip()))
    m=re.match(r'translate\(([^)]*)\)',value)
    if m:
        v=[float(n) for n in re.split(r'[\s,]+',m[1].strip())]
        return (1,0,0,1,v[0],v[1] if len(v)>1 else 0)
    return (1,0,0,1,0,0)

def combine(outer,inner):
    a,b,c,d,e,f=outer
    g,h,i,j,k,l=inner
    return (a*g+c*h,b*g+d*h,a*i+c*j,b*i+d*j,a*k+c*l+e,b*k+d*l+f)

def apply(m,x,y):
    return m[0]*x+m[2]*y+m[4],m[1]*x+m[3]*y+m[5]

def path_points(d,m=(1,0,0,1,0,0)):
    """Absolute, transformed path commands."""
    out=[]
    command=''
    values=[]
    x=y=0
    start=(0,0)
    tokens=NUMBER.findall(d or '')
    need={'M':2,'L':2,'H':1,'V':1,'C':6,'S':4,'Q':4,'T':2}
    for token in tokens:
        if token.isalpha():
            command=token
            values=[]
            if token in 'Zz':
                out.append(('Z',[]))
                x,y=start
            continue
        values.append(float(token))
        upper=command.upper()
        if upper not in need or len(values)<need[upper]:
            continue
        if command.islower():
            values=[v+(x if upper=='H' or upper!='V' and i%2==0 else y) for i,v in enumerate(values)]
        if upper=='H':points=[(values[0],y)]
        elif upper=='V':points=[(x,values[0])]
        else:points=list(zip(values[::2],values[1::2]))
        x,y=points[-1]
        if upper=='M':
            start=(x,y)
        kind={'H':'L','V':'L','T':'L'}.get(upper,upper)
        out.append((kind,[apply(m,*p) for p in points]))
        values=[]
        if upper=='M':
            command='l' if command.islower() else 'L'
    return out

def number(v):
    return f'{v:.2f}'.rstrip('0').rstrip('.') if abs(v)>=.005 else '0'

def path_string(commands):
    return ''.join(c+' '.join(number(v) for p in pts for v in p) for c,pts in commands)

def bounds(points):
    xs=[p[0] for p in points]
    ys=[p[1] for p in points]
    return [min(xs),min(ys),max(xs),max(ys)]

def union(boxes):
    return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]

def area(b):
    return max(0,b[2]-b[0])*max(0,b[3]-b[1])

def contains(outer,inner,slack=1.5):
    return (outer[0]-slack<=inner[0] and outer[1]-slack<=inner[1] and
            outer[2]+slack>=inner[2] and outer[3]+slack>=inner[3])

def inside(zone,b):
    cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2
    if not(zone[0]<=cx<=zone[2] and zone[1]<=cy<=zone[3]):
        return False
    w=min(b[2],zone[2])-max(b[0],zone[0])
    h=min(b[3],zone[3])-max(b[1],zone[1])
    return w>=.6*(b[2]-b[0]) and h>=.6*(b[3]-b[1])

# --- reading the page -----------------------------------------------------

def body_font(doc):
    """Font and size of the running text. A single page can hold more letters in a figure than in prose."""
    count=collections.Counter()
    # Appendices can be printed in another font than the paper.
    for number in range(min(len(doc),9)):
        for block in doc[number].get_text('dict',flags=fitz.TEXTFLAGS_TEXT)['blocks']:
            for line in block.get('lines',[]):
                for span in line['spans']:
                    count[span['font'],round(span['size'])]+=len(span['text'])
    return count.most_common(1)[0][0] if count else ('',0)

def ruled_table(page,caption):
    """A table without vertical lines, found by the horizontal rules below or above its caption."""
    rules=sorted((r for r in (fitz.Rect(d['rect']) for d in page.get_drawings()) if r.height<2 and r.width>60),key=lambda r:r.y0)
    for below in (True,False):
        chain=[]
        for rule in rules if below else rules[::-1]:
            edge=chain[-1].y1 if chain else caption.y1 if below else caption.y0
            gap=rule.y0-edge if below else edge-rule.y1
            if gap<-1 or chain and (abs(rule.x0-chain[0].x0)>3 or abs(rule.x1-chain[0].x1)>3):
                continue
            if gap>(230 if chain else 40) or not chain and min(rule.x1,caption.x1)-max(rule.x0,caption.x0)<.4*rule.width:
                break
            chain.append(rule)
        if len(chain)>1 and abs(chain[-1].y0-chain[0].y0)>16:
            return [min(r.x0 for r in chain)-2,min(r.y0 for r in chain)-2,max(r.x1 for r in chain)+2,max(r.y1 for r in chain)+2]
    return None

def figure_zone(page,figure,others=()):
    """The figure without its caption and without the running text around it."""
    box=fitz.Rect(figure['box'])
    caption=None
    lines=[]
    barriers=[]
    captions=[]
    for block in page.get_text('dict',flags=fitz.TEXTFLAGS_TEXT)['blocks']:
        for line in block.get('lines',[]):
            text=''.join(s['text'] for s in line['spans']).strip()
            if text:
                main=max(line['spans'],key=lambda s:len(s['text']))
                style=(main['font'],round(main['size'],1))
                lines.append((line['bbox'],text,style))
        first=''.join(s['text'] for s in block['lines'][0]['spans']).strip() if block.get('lines') else ''
        m=CAPTION.match(first)
        if m:
            captions.append(fitz.Rect(block['bbox']))
        if m and figure['label'].split()[-1]==m[2] and figure['label'].startswith('Table')==(m[1].lower()=='table'):
            rect=fitz.Rect(block['bbox'])
            if rect.intersects(box):
                caption=rect
                continue
        if m and fitz.Rect(block['bbox']).y1<box.y1-20:
            barriers.append(list(block['bbox']))
    zone=list(box)
    if caption:
        # Figures set side by side: each keeps to the column of its own caption.
        for other in captions:
            if abs(other.y0-caption.y0)<40:
                if other.x0>=caption.x1-2:
                    zone[2]=min(zone[2],(other.x0+caption.x1)/2)
                elif other.x1<=caption.x0+2:
                    zone[0]=max(zone[0],(other.x1+caption.x0)/2)
        if caption.y0-box.y0>=box.y1-caption.y1:
            zone[3]=caption.y0-1
        else:
            zone[1]=caption.y1+1
        if figure['label'].startswith('Table') and box.y1<caption.y1+12:
            rules=sum(r.height<2 and r.width>60 and box.y0<r.y0<caption.y0 and r.x1>box.x0 and r.x0<box.x1
                      for r in (fitz.Rect(d['rect']) for d in page.get_drawings()))
            if rules<2:
                # The stored crop missed the table, which is set below its caption.
                zone=ruled_table(page,caption) or zone
        # A neighbouring caption marks where the next figure or table begins.
        for other in captions:
            if other!=caption and min(other.x1,zone[2])-max(other.x0,zone[0])>.3*min(other.width,zone[2]-zone[0]):
                if zone[1]<other.y1<caption.y0-25 and zone[3]<=caption.y0:
                    zone[1]=other.y1+1
                elif caption.y1+25<other.y0<zone[3] and zone[1]>=caption.y1:
                    zone[3]=other.y0-1
    prose=[]
    font,size=body_font(page.parent)
    running=lambda style:style[0]==font and abs(style[1]-size)<.8
    if font and not figure['label'].startswith('Table'):
        prose=[list(b) for b,text,style in lines if running(style) and len(text)>34]
        # Labels that sit just above the artwork were outside the original crop.
        ceiling=max([b[3] for b in prose if b[3]<=zone[1]+6 and b[2]>zone[0] and b[0]<zone[2]],default=0)
        for _ in range(3):
            above=[b for b,text,style in lines if max(ceiling,zone[1]-16)<=b[1]<zone[1]-.5 and b[0]>=zone[0]-4
                   and b[2]<=zone[2]+4 and not running(style) and len(text)<90]
            if not above:
                break
            zone[1]=min(b[1] for b in above)-1
    # Captions, tables and paragraphs above the artwork belong to something else.
    barriers+=prose+[f['box'] for f in others if f['id']!=figure['id'] and f['page']==figure['page'] and f['box'][3]<box.y1-20]
    # A running header repeats at the same height on neighbouring pages.
    top=min((b for b,_,_ in lines),key=lambda b:b[1],default=None)
    if top:
        for other in (page.number-2,page.number+2,page.number-1,page.number+1):
            if 0<=other<len(page.parent):
                first=min((b[1] for b in page.parent[other].get_text('blocks') if b[6]==0 and b[4].strip()),default=-99)
                if abs(first-top[1])<2 and top[1]<.12*page.rect.height:
                    header=[b for b,_,_ in lines if abs(b[1]-top[1])<4]
                    prose+=[list(b) for b in header]
                    zone[1]=max(zone[1],max(b[3] for b in header)+1)
                    break
    for b in barriers:
        if min(b[2],zone[2])-max(b[0],zone[0])>.3*(zone[2]-zone[0]) and zone[1]<b[3]<zone[1]+.75*(zone[3]-zone[1]):
            zone[1]=b[3]+1
    # Take or leave a line of text as a whole, never half of its letters.
    kept=list(zone)
    for b,text,style in lines:
        cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2
        if list(b) not in prose and zone[0]<=cx<=zone[2] and zone[1]<=cy<=zone[3] and not (caption and caption.contains(fitz.Point(cx,cy))):
            kept=union([kept,[b[0]-1,b[1]-1,b[2]+1,b[3]+1]])
    prose+=[list(b) for b,_,_ in lines if not (kept[0]<=(b[0]+b[2])/2<=kept[2] and kept[1]<=(b[1]+b[3])/2<=kept[3])]
    return kept,prose

def color(value,patterns):
    if value is None:
        return '#000000'
    if value.startswith('url('):
        return patterns.get(value[5:-1],'#9aa7bd')
    return value

def shrink(href,limit):
    raw=base64.b64decode(href.split(',',1)[1])
    pix=fitz.Pixmap(raw)
    scale=min(1,limit/max(pix.width,pix.height))
    if scale<1:
        pix=fitz.Pixmap(pix,max(1,round(pix.width*scale)),max(1,round(pix.height*scale)),None)
    if pix.alpha:
        return 'data:image/png;base64,'+base64.b64encode(pix.tobytes('png')).decode(),pix
    if pix.colorspace and pix.colorspace.n>3:
        pix=fitz.Pixmap(fitz.csRGB,pix)
    data=pix.tobytes('jpeg',jpg_quality=86)
    return 'data:image/jpeg;base64,'+base64.b64encode(data).decode(),pix

def faithful(page,item,votes):
    """CMYK photographs may be stored inverted. The rendered page shows which reading is right."""
    try:
        if not item['href'].startswith('data:image/jp'):
            return item['href']
        pix=fitz.Pixmap(base64.b64decode(item['href'].split(',',1)[1]))
        if not pix.colorspace or pix.colorspace.n!=4:
            return item['href']
        def mean(p):
            small=fitz.Pixmap(fitz.csRGB,p) if p.colorspace.n!=3 else p
            data=small.samples
            step=max(1,len(data)//(3*4000))*3
            return [sum(data[c::step])/max(1,len(data[c::step])) for c in range(3)]
        seen=mean(page.get_pixmap(clip=fitz.Rect(item['box'])&page.rect,alpha=False))
        pix=fitz.Pixmap(pix,0) if pix.alpha else pix
        flipped=fitz.Pixmap(pix.colorspace,pix.width,pix.height,pix.samples.translate(bytes(range(255,-1,-1))),False)
        votes.append((item,[(math.dist(mean(p),seen),p) for p in (pix,flipped)]))
        return item['href']
    except Exception:
        LOGGER.exception('Could not normalize an image inside a figure')
        return item['href']

def read_page(page,zone,prose):
    root=ET.fromstring(page.get_svg_image(text_as_path=True))
    ids={}
    patterns={}
    for node in root.iter():
        tag=node.tag.split('}')[1]
        if node.get('id'):
            ids[node.get('id')]=node
        if tag in ('pattern','linearGradient','radialGradient'):
            fills=[c.get('fill') or c.get('stop-color') for c in node.iter() if c.get('fill') or c.get('stop-color')]
            fills=[f for f in fills if f.startswith('#')]
            if fills:
                patterns[node.get('id')]=fills[0]
    raw=[]
    votes=[]
    glyphs={}
    outlines={}
    clips={}
    masks={}
    def clip_of(name):
        if name not in clips:
            node=ids.get(name)
            commands=[c for child in (node if node is not None else []) if child.tag.endswith('path')
                      for c in path_points(child.get('d'),matrix(child.get('transform')))]
            pts=[p for _,points in commands for p in points]
            clips[name]=(path_string(commands),bounds(pts)) if pts else None
        return clips[name]
    def mask_of(name,base):
        # A mask is placed in the coordinates of whatever uses it.
        key=name+'_'+hashlib.sha1(repr(base).encode()).hexdigest()[:6]
        if key not in masks:
            node=ids.get(name)
            masks[key]=None
            def find(n,m):
                m=combine(m,matrix(n.get('transform')))
                if n.tag.endswith('use'):
                    source=ids.get((n.get(XLINK) or '')[1:])
                    if source is not None and source.tag.endswith('image'):
                        m=combine(m,(1,0,0,1,float(n.get('x') or 0),float(n.get('y') or 0)))
                        n=source
                if n.tag.endswith('image') and n.get(XLINK,'').startswith('data:'):
                    m=combine(m,(1,0,0,1,float(n.get('x') or 0),float(n.get('y') or 0)))
                    masks[key]=dict(m=m,w=float(n.get('width')),h=float(n.get('height')),href=n.get(XLINK))
                elif n.tag.endswith('path') and not (masks[key] and 'href' in masks[key]):
                    # Gradient strokes are stored as a picture seen through the shape of the line.
                    commands=path_points(n.get('d'),m)
                    if commands:
                        scale=math.sqrt(abs(m[0]*m[3]-m[1]*m[2])) or 1
                        masks[key]=masks[key] or dict(paths=[])
                        masks[key]['paths'].append(dict(commands=commands,fill=n.get('fill') or '#fff',stroke=n.get('stroke') or 'none',
                                                        sw=round(float(n.get('stroke-width') or 1)*scale,2)))
                for child in n:
                    if not child.tag.endswith('clipPath'):find(child,m)
            if node is not None:find(node,base)
        return key
    def walk(node,m,chain,mask,opacity):
        tag=node.tag.split('}')[1] if '}' in node.tag else node.tag
        if tag in ('defs','clipPath','mask','pattern','symbol'):
            return
        m=combine(m,matrix(node.get('transform')))
        opacity*=float(node.get('opacity') or 1)
        clip=re.match(r'url\(#(.+)\)',node.get('clip-path') or '')
        if clip:
            chain=chain+[clip[1]]
        masked=re.match(r'url\(#(.+)\)',node.get('mask') or '')
        if masked:
            mask=mask_of(masked[1],m)
        item=None
        if tag=='use':
            source=ids.get((node.get(XLINK) or '')[1:])
            if source is not None and source.tag.endswith('image'):
                # A picture that is shown more than once is stored once and referenced.
                m=combine(m,(1,0,0,1,float(node.get('x') or 0),float(node.get('y') or 0)))
                node=source
                tag='image'
        if tag=='use':
            target=(node.get(XLINK) or '')[1:]
            if target not in outlines:
                source=ids.get(target)
                commands=path_points(source.get('d')) if source is not None and source.tag.endswith('path') else []
                pts=[p for _,points in commands for p in points]
                outlines[target]=(path_string_fine(commands),bounds(pts)) if pts else None
            if outlines[target]:
                b=outlines[target][1]
                box=bounds([apply(m,x,y) for x in (b[0],b[2]) for y in (b[1],b[3])])
                item=dict(k='glyph',id=target,m=m,box=box,fill=color(node.get('fill'),patterns),t=node.get('data-text') or '')
        elif tag in ('path','rect'):
            if tag=='rect':
                x,y,w,h=(float(node.get(k) or 0) for k in ('x','y','width','height'))
                commands=[(c,[apply(m,*p) for p in pts]) for c,pts in
                          (('M',[(x,y)]),('L',[(x+w,y)]),('L',[(x+w,y+h)]),('L',[(x,y+h)]),('Z',[]))]
            else:
                commands=path_points(node.get('d'),m)
            pts=[p for _,points in commands for p in points]
            if len(pts)>1:
                fill=node.get('fill')
                stroke=node.get('stroke')
                scale=math.sqrt(abs(m[0]*m[3]-m[1]*m[2])) or 1
                item=dict(k='path',commands=commands,box=bounds(pts),
                          fill=None if fill=='none' else color(fill,patterns),
                          stroke=None if stroke in (None,'none') else color(stroke,patterns))
                opacity*=float(node.get('fill-opacity') or node.get('stroke-opacity') or 1)
                # One pixel masks are how older files draw table rules; they hide nothing.
                if masks.get(mask) and masks[mask].get('w',9)*masks[mask].get('h',9)>4:
                    item['mask']=mask
                if item['stroke']:
                    item['sw']=round(max(.15,float(node.get('stroke-width') or 1)*scale),2)
                    if node.get('stroke-linecap') in ('round','square'):
                        item['cap']=node.get('stroke-linecap')
                    dash=node.get('stroke-dasharray')
                    if dash and dash!='none':
                        item['dash']=[round(float(v)*scale,2) for v in re.split(r'[\s,]+',dash.strip()) if v]
        elif tag=='image' and (node.get(XLINK) or '').startswith('data:'):
            w,h=float(node.get('width')),float(node.get('height'))
            place=combine(m,(1,0,0,1,float(node.get('x') or 0),float(node.get('y') or 0)))
            item=dict(k='image',m=place,w=w,h=h,href=node.get(XLINK),box=bounds([apply(place,x,y) for x in (0,w) for y in (0,h)]))
            if masks.get(mask):
                item['mask']=mask
                if 'paths' in masks[mask]:item['dir']='right'
            item['href']=faithful(page,item,votes)
        if item:
            visible=list(item['box'])
            needed=[]
            for name in chain:
                clip=clip_of(name)
                if clip is None:
                    visible=None
                    break
                if not contains(clip[1],item['box'],.6):
                    needed.append(name)
                    visible=[max(visible[0],clip[1][0]),max(visible[1],clip[1][1]),
                             min(visible[2],clip[1][2]),min(visible[3],clip[1][3])]
                elif not re.fullmatch(r'M[^CMZ]*Z?',clip[0]) and item['k']=='image':
                    needed.append(name)
            if visible and visible[2]>=visible[0] and visible[3]>=visible[1] and opacity>.02 and inside(zone,visible):
                item['box']=visible
                if needed:item['clip']=needed[-3:]
                if opacity<.995:item['o']=round(opacity,3)
                raw.append(item)
        for child in node:
            walk(child,m,chain,mask,opacity)
    walk(root,(1,0,0,1,0,0),[],None,1)
    # One file is written one way, so dark or blurry pictures follow the clear cases.
    if votes:
        choice=min((0,1),key=lambda n:sum(options[n][0] for _,options in votes))
        for item,options in votes:
            item['href']='data:image/png;base64,'+base64.b64encode(fitz.Pixmap(fitz.csRGB,options[choice][1]).tobytes('png')).decode()
    kept=[]
    for item in raw:
        if item['k']=='glyph':
            cx=(item['box'][0]+item['box'][2])/2
            cy=(item['box'][1]+item['box'][3])/2
            if any(b[0]-1<=cx<=b[2]+1 and b[1]<=cy<=b[3] for b in prose):
                continue
            glyphs[item['id']]=outlines[item['id']][0]
        kept.append(item)
    return kept,glyphs,clips,{k:v for k,v in masks.items() if v}

def path_string_fine(commands):
    def fine(v):
        return f'{v:.4f}'.rstrip('0').rstrip('.') if abs(v)>=.00005 else '0'
    return ''.join(c+' '.join(fine(v) for p in pts for v in p) for c,pts in commands)

# --- turning marks into pieces ---------------------------------------------

def text_runs(items):
    """Join glyphs into lines, keeping rotated labels together."""
    result=[]
    run=None
    for item in items:
        if item['k']!='glyph':
            result.append(item)
            run=None
            continue
        m=item['m']
        size=math.hypot(m[2],m[3]) or 1
        along=math.hypot(m[0],m[1]) or 1
        ux,uy=m[0]/along,m[1]/along
        if run:
            dx,dy=m[4]-run['end'][0],m[5]-run['end'][1]
            forward=dx*ux+dy*uy
            side=abs(-dx*uy+dy*ux)
            same=abs(run['dir'][0]-ux)+abs(run['dir'][1]-uy)<.1 and item['fill']==run['fill'] and item.get('clip')==run.get('clip')
            ratio=size/run['size']
            if same and -1.2*run['size']<forward<.95*run['size'] and side<.55*run['size'] and .45<ratio<2.2:
                if forward>.16*size and not run['t'].endswith(' '):run['t']+=' '
            else:
                run=None
        if run is None:
            run=dict(k='text',g=[],box=item['box'],t='',size=size,dir=(ux,uy),fill=item['fill'])
            if item.get('clip'):run['clip']=item['clip']
            if item.get('o'):run['o']=item['o']
            result.append(run)
        run['g'].append([item['id'],*(round(v,3) for v in m)])
        run['box']=union([run['box'],item['box']])
        run['t']+=item['t']
        b=item['box']
        corner=max(((x-m[4])*ux+(y-m[5])*uy for x in (b[0],b[2]) for y in (b[1],b[3])),default=0)
        run['end']=(m[4]+ux*corner,m[5]+uy*corner)
        run['size']=max(run['size'],size)
    return [r for r in result if r['k']!='text' or r['t'].strip()]

def is_rect(commands):
    pts=[p for _,points in commands for p in points]
    if any(c in 'CSQ' for c,_ in commands) or not 4<=len(pts)<=5 or sum(c=='M' for c,_ in commands)!=1:
        return False
    b=bounds(pts)
    return all(min(abs(x-b[0]),abs(x-b[2]))<.3 and min(abs(y-b[1]),abs(y-b[3]))<.3 for x,y in pts)

def length(commands):
    total=0
    last=None
    for c,pts in commands:
        if c=='Z':continue
        if c!='M' and last:
            for p in pts:
                total+=math.dist(last,p)
                last=p
        last=pts[-1]
    return total

def classify(items,whole):
    diagonal=math.hypot(whole[2]-whole[0],whole[3]-whole[1])
    for item in items:
        if item['k']!='path':continue
        b=item['box']
        w,h=b[2]-b[0],b[3]-b[1]
        closed=item['commands'][-1][0]=='Z' or item['fill'] and not item['stroke']
        if item['fill']:
            if is_rect(item['commands']):
                item['k']='rect' if min(w,h)>1.2 else 'rule'
            else:
                item['k']='shape'
        elif closed or is_rect(item['commands']):
            item['k']='outline'
        else:
            size=length(item['commands'])
            points=sum(len(p) for _,p in item['commands'])
            item['k']='curve' if points>6 and size>.06*diagonal else 'line'
    # Arrowheads belong to the stroke they end, so that they arrive with it.
    heads=[i for i in items if i['k'] in ('shape','line','outline') and
           max(i['box'][2]-i['box'][0],i['box'][3]-i['box'][1])<.035*diagonal and
           3<=sum(len(p) for _,p in i['commands'])<=9]
    for line in items:
        if line['k'] not in ('line','curve') or length(line['commands'])<.025*diagonal:continue
        ends=[line['commands'][0][1][0],line['commands'][-1][1][-1] if line['commands'][-1][1] else line['commands'][0][1][0]]
        for side,end in ((1,ends[1]),(0,ends[0])):
            reach=max(2.5,line.get('sw',1)*2.5)
            head=next((h for h in heads if h is not line and 'owner' not in h and
                       h['box'][0]-reach<=end[0]<=h['box'][2]+reach and h['box'][1]-reach<=end[1]<=h['box'][3]+reach),None)
            if head:
                head['owner']=line
                line['arrow']=True
                if side==0 and not line.get('head'):
                    line['reverse']=True
                line['head']=True
    # Solid block arrows: long in one direction, seven corners.
    for item in items:
        if item['k']=='shape' and not item.get('owner'):
            corners=sum(len(p) for c,p in item['commands'] if c!='Z')
            b=item['box']
            if 7<=corners<=8 and not any(c in 'CSQ' for c,_ in item['commands']):
                item['k']='block'
                xs=[p[0] for _,pts in item['commands'] for p in pts]
                ys=[p[1] for _,pts in item['commands'] for p in pts]
                horizontal=b[2]-b[0]>=b[3]-b[1]
                # The tip side has a single extreme corner.
                if horizontal:item['dir']='right' if sum(abs(x-b[2])<.4 for x in xs)<=sum(abs(x-b[0])<.4 for x in xs) else 'left'
                else:item['dir']='down' if sum(abs(y-b[3])<.4 for y in ys)<=sum(abs(y-b[1])<.4 for y in ys) else 'up'
    bars(items)

def bars(items):
    """Filled rectangles that share a baseline but differ in extent are bars."""
    rects=[i for i in items if i['k']=='rect']
    for axis,base,far,across in (('up',3,1,0),('right',0,2,1)):
        families=collections.defaultdict(list)
        for r in rects:
            if r['k']=='rect':
                families[round(r['box'][base]/1.2)].append(r)
        for group in families.values():
            sizes={round(abs(r['box'][far]-r['box'][base])) for r in group}
            lanes={round(r['box'][across]) for r in group}
            if len(group)>=4 and len(sizes)>=3 and len(lanes)>=4:
                widths=sorted(r['box'][across+2]-r['box'][across] for r in group)
                typical=widths[len(widths)//2]
                for r in group:
                    if r['box'][across+2]-r['box'][across]<=typical*1.6:
                        r['k']='bar'
                        r['dir']=axis

def merge_small(items,whole):
    """Bound the number of moving pieces in dense plots."""
    diagonal=math.hypot(whole[2]-whole[0],whole[3]-whole[1])
    limit=.02
    while True:
        families=collections.defaultdict(list)
        for i,item in enumerate(items):
            if 'commands' in item and not item.get('owner') and not item.get('arrow') and \
                    max(item['box'][2]-item['box'][0],item['box'][3]-item['box'][1])<limit*diagonal:
                key=(item['k'],item['fill'],item['stroke'],item.get('sw'),item.get('o'),tuple(item.get('clip',[])),item.get('mask'),item.get('dir'))
                families[key].append(i)
        drop=set()
        for members in families.values():
            if len(members)<(40 if limit<.03 else 12):continue
            ordered=sorted(members,key=lambda i:(items[i]['box'][0],items[i]['box'][1]))
            batch=max(2,math.ceil(len(ordered)/24))
            for n in range(0,len(ordered),batch):
                part=ordered[n:n+batch]
                # Keep the painting order of the last mark, or a later box would hide the batch.
                top=max(part)
                first=dict(items[top],commands=[c for i in part for c in items[i]['commands']],
                           box=union([items[i]['box'] for i in part]))
                items[top]=first
                drop.update(i for i in part if i!=top)
                if first['k'] in ('rect','shape','outline','rule'):first['k']='dots'
        items=[item for i,item in enumerate(items) if i not in drop]
        if len(items)<=MAX_ELEMENTS or limit>.6:
            return items
        limit*=2

def gutters(values,low,high,minimum):
    """Empty intervals between [start, end] spans."""
    result=[]
    reach=None
    for start,end in sorted(values):
        if reach is not None and start-reach>=minimum:
            result.append((start-reach,(start+reach)/2))
        reach=end if reach is None else max(reach,end)
    return [g for g in result if low<g[1]<high]

def flat_bitmap(item,masks):
    """Split a picture that holds an entire figure along its blank gutters."""
    try:
        pix=fitz.Pixmap(base64.b64decode(item['href'].split(',',1)[1]))
        if abs(item['m'][1])>1e-6 or abs(item['m'][2])>1e-6:
            return [item]
        if item['m'][0]<=0 or item['m'][3]<=0:
            return [item]
        if 'href' not in masks.get(item.get('mask'),dict(href=1)):
            return [item]
        if pix.alpha or masks.get(item.get('mask')):
            # Flatten transparency onto the white page before looking for shapes.
            with fitz.open() as flat:
                sheet=flat.new_page(width=pix.width,height=pix.height)
                cover=masks.get(item.get('mask'))
                sheet.insert_image(sheet.rect,stream=pix.tobytes('png'),keep_proportion=False,
                                   **(dict(mask=base64.b64decode(cover['href'].split(',',1)[1])) if cover and not pix.alpha else {}))
                flattened=sheet.get_pixmap(alpha=False)
        else:
            flattened=fitz.Pixmap(fitz.csRGB,pix) if pix.colorspace is None or pix.colorspace.n!=3 else pix
        scale=min(1,260/max(pix.width,pix.height))
        source,pix=item,flattened
        small=fitz.Pixmap(fitz.csGRAY,fitz.Pixmap(pix,max(2,round(pix.width*scale)),max(2,round(pix.height*scale)),None))
    except Exception:
        return [item]
    W,H,stride,data=small.width,small.height,small.stride,small.samples
    edge=[data[x] for x in range(W)]+[data[(H-1)*stride+x] for x in range(W)]
    paper=collections.Counter(v//6 for v in edge).most_common(1)[0]
    if paper[0]*6<225 or paper[1]<.45*len(edge):
        return [item]
    item={k:v for k,v in source.items() if k!='mask'}
    item['href']='data:image/png;base64,'+base64.b64encode(pix.tobytes('png')).decode()
    ink=[[abs(data[y*stride+x]-paper[0]*6-3)>14 for x in range(W)] for y in range(H)]
    parts=[(0,0,W,H)]
    def trim(x0,y0,x1,y1):
        rows=[y for y in range(y0,y1) if any(ink[y][x0:x1])]
        cols=[x for x in range(x0,x1) if any(ink[y][x] for y in range(y0,y1))]
        return (cols[0],rows[0],cols[-1]+1,rows[-1]+1) if rows and cols else None
    cells={t:(0,0,W,H) for t in [trim(*parts[0])] if t}
    parts=list(cells)
    while len(parts)<14:
        best=None
        for index,(x0,y0,x1,y1) in enumerate(parts):
            cols=[(x,x+1) for x in range(x0,x1) if any(ink[y][x] for y in range(y0,y1))]
            rows=[(y,y+1) for y in range(y0,y1) if any(ink[y][x0:x1])]
            for axis,spans,lo,hi in (('x',cols,x0,x1),('y',rows,y0,y1)):
                for gap,cut in gutters(spans,lo,hi,max(3,.012*max(W,H))):
                    if min(cut-lo,hi-cut)>.05*max(W,H) and (best is None or gap>best[0]):
                        best=(gap,index,axis,int(cut))
        if not best:break
        _,index,axis,cut=best
        x0,y0,x1,y1=parts[index]
        halves=[(x0,y0,cut,y1),(cut,y0,x1,y1)] if axis=='x' else [(x0,y0,x1,cut),(x0,cut,x1,y1)]
        X0,Y0,X1,Y1=cells.pop(parts[index])
        outer=[(X0,Y0,cut,Y1),(cut,Y0,X1,Y1)] if axis=='x' else [(X0,Y0,X1,cut),(X0,cut,X1,Y1)]
        fresh=[(trim(*h),o) for h,o in zip(halves,outer)]
        cells.update({t:o for t,o in fresh if t})
        parts[index:index+1]=[t for t,_ in fresh if t]
    if len(parts)<2:
        return boxed_bitmap(item,pix,small,paper[0]*6+3)
    result=[]
    for x0,y0,x1,y1 in parts:
        X0,Y0,X1,Y1=cells[(x0,y0,x1,y1)]
        clip=fitz.IRect(round(X0/scale),round(Y0/scale),pix.width if X1==W else round(X1/scale),pix.height if Y1==H else round(Y1/scale))
        kx,ky=item['w']/W,item['h']/H
        trimmed=bounds([apply(item['m'],x*kx,y*ky) for x in (x0,x1) for y in (y0,y1)])
        piece=fitz.Pixmap(pix.colorspace,clip,False)
        piece.clear_with(255)
        piece.copy(pix,clip)
        piece.set_origin(0,0)
        kx,ky=item['w']/pix.width,item['h']/pix.height
        m=combine(item['m'],(1,0,0,1,clip.x0*kx,clip.y0*ky))
        w,h=clip.width*kx,clip.height*ky
        part=dict(item,m=m,w=w,h=h,box=trimmed,
                  href='data:image/png;base64,'+base64.b64encode(piece.tobytes('png')).decode())
        if (x1-x0)*(y1-y0)>.12*W*H:
            # Still a whole panel: let its own boxes move as well.
            ratio=min(1,200/max(piece.width,piece.height))
            part_small=fitz.Pixmap(fitz.csGRAY,fitz.Pixmap(piece,max(2,round(piece.width*ratio)),max(2,round(piece.height*ratio)),None))
            result+=boxed_bitmap(part,piece,part_small,paper[0]*6+3)
        else:
            result.append(part)
    return result

def boxed_bitmap(item,pix,small,blank):
    """A connected diagram has no gutters. Lift its filled boxes off so they can arrive one by one."""
    W,H,data,stride=small.width,small.height,small.samples,small.stride
    seen=bytearray(W*H)
    boxes=[]
    for start in range(W*H):
        sx,sy=start%W,start//W
        tone=data[sy*stride+sx]
        if seen[start] or abs(tone-blank)<7:continue
        seen[start]=1
        queue=[(sx,sy)]
        x0=x1=sx
        y0=y1=sy
        for x,y in queue:
            x0,x1,y0,y1=min(x0,x),max(x1,x),min(y0,y),max(y1,y)
            for u,v in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if 0<=u<W and 0<=v<H and not seen[v*W+u] and abs(data[v*stride+u]-tone)<=5:
                    seen[v*W+u]=1
                    queue.append((u,v))
        w,h=x1-x0+1,y1-y0+1
        if w>=8 and h>=5 and .0015*W*H<w*h<.3*W*H and len(queue)>.45*w*h:
            boxes.append((x0,y0,x1+1,y1+1))
    # A plate that holds other boxes stays in the background.
    boxes=[b for b in boxes if not any(o!=b and contains(b,o,0) for o in boxes)]
    boxes=sorted(boxes,key=lambda b:-(b[2]-b[0])*(b[3]-b[1]))[:24]
    flow='right' if W>=1.15*H else 'down'
    if len(boxes)<3:
        return [dict(item,sweep=flow)]
    base=fitz.Pixmap(pix.colorspace,fitz.IRect(0,0,pix.width,pix.height),False)
    base.copy(pix,base.irect)
    kx,ky=pix.width/W,pix.height/H
    ux,uy=item['w']/pix.width,item['h']/pix.height
    pieces=[]
    for x0,y0,x1,y1 in boxes:
        clip=fitz.IRect(max(0,int(x0*kx)-3),max(0,int(y0*ky)-3),min(pix.width,math.ceil(x1*kx)+3),min(pix.height,math.ceil(y1*ky)+3))
        piece=fitz.Pixmap(pix.colorspace,clip,False)
        piece.clear_with(255)
        piece.copy(pix,clip)
        piece.set_origin(0,0)
        base.set_rect(clip,pix.pixel(clip.x0,clip.y0))
        m=combine(item['m'],(1,0,0,1,clip.x0*ux,clip.y0*uy))
        w,h=clip.width*ux,clip.height*uy
        pieces.append(dict(item,m=m,w=w,h=h,box=bounds([apply(m,x,y) for x in (0,w) for y in (0,h)]),lifted=True,
                           href='data:image/png;base64,'+base64.b64encode(piece.tobytes('png')).decode()))
    return [dict(item,sweep=flow,href='data:image/png;base64,'+base64.b64encode(base.tobytes('png')).decode()),*pieces]

def arrange(items,whole):
    """Assign every piece to a part of the figure, in reading order."""
    W,H=whole[2]-whole[0],whole[3]-whole[1]
    diagonal=math.hypot(W,H)
    order=list(range(len(items)))
    boxes=[i['box'] for i in items]
    # Frames keep their contents together.
    frames=[i for i in order if items[i]['k'] in ('rect','outline','shape') and .012*W*H<area(boxes[i])<.8*W*H
            and sum(contains(boxes[i],boxes[j]) for j in order if j!=i)>=2]
    links={i for i in order if (items[i]['k'] in ('line','curve') and items[i].get('arrow') or items[i]['k']=='block')
           and not any(contains(boxes[f],boxes[i]) for f in frames)}
    links|={i for i in order if items[i].get('owner') is not None and any(items[j] is items[i]['owner'] for j in links)}
    wide={i for i in order if area(boxes[i])>=.8*W*H and items[i]['k'] in ('rect','outline','shape')}
    free=[i for i in order if i not in links and i not in wide] or order
    leaves=[free]
    def split(members):
        best=None
        for axis,size in ((0,W),(1,H)):
            spans=[(boxes[i][axis],boxes[i][axis+2]) for i in members]
            lo,hi=min(s[0] for s in spans),max(s[1] for s in spans)
            for gap,cut in gutters(spans,lo,hi,max(2.2,.008*diagonal)):
                first=[i for i in members if (boxes[i][axis]+boxes[i][axis+2])/2<cut]
                second=[i for i in members if i not in first]
                weight=min(len(first),len(second),6)/6
                balance=min(cut-lo,hi-cut)/size
                if balance<.07:continue
                score=gap/diagonal*(.4+weight)*(.35+balance)*(1.35 if axis==0 else 1)
                if best is None or score>best[0]:
                    best=(score,first,second)
        return best
    while len(leaves)<6:
        choices=[(s,n) for n,members in enumerate(leaves) if len(members)>1 for s in [split(members)] if s]
        if not choices:break
        (score,first,second),n=max(choices,key=lambda c:c[0][0])
        leaves[n:n+1]=[first,second]
    home={}
    for n,members in enumerate(leaves):
        for i in members:home[i]=n
    areas=[union([boxes[i] for i in members]) for members in leaves]
    for i in wide:home[i]=0
    for i in sorted(links):
        b=boxes[i]
        def distance(a):
            return math.hypot(max(a[0]-b[2],b[0]-a[2],0),max(a[1]-b[3],b[1]-a[3],0))
        near=sorted(range(len(areas)),key=lambda n:(distance(areas[n]),n))[:2]
        bridge=len(near)>1 and distance(areas[near[1]])<.12*diagonal
        home[i]=max(near) if bridge else near[0]
        items[i]['bridge']=bridge
    rank={'rect':0,'outline':0,'rule':1,'line':1,'image':2,'shape':2,'bar':3,'curve':3,'dots':3,'block':2,'text':2}
    for i,item in enumerate(items):
        item['p']=home[i]
        item['link']=bool(item.get('bridge'))
        item['frame']=i in frames or i in wide
        a=areas[home[i]]
        item['sort']=(not item['link'],not item['frame'],
                      round((item['box'][1]-a[1])/max(6,.16*H)) if a[3]-a[1]>a[2]-a[0] else round((item['box'][0]-a[0])/max(6,.1*W)),
                      rank.get(item['k'],2),item['box'][1],item['box'][0])
    return areas

def decompose(pdf,figure,others=()):
    with fitz.open(pdf) as doc:
        page=doc[figure['page']-1]
        zone,prose=figure_zone(page,figure,others)
        items,glyphs,clips,masks=read_page(page,zone,prose)
    items=text_runs(items)
    if not items:
        return None
    whole=union([i['box'] for i in items])
    # White backing plates only hide the stage.
    items=[i for i in items if not (i['k']=='path' and not i['stroke'] and area(i['box'])>.85*area(whole)
                                    and re.fullmatch(r'#f[a-f0-9]f[a-f0-9]f[a-f0-9]|#fff|white',i['fill'] or '',re.I))]
    if not items:
        return None
    if figure['label'].startswith('Figure') and sum(i['k']=='text' for i in items)>.97*len(items):
        return None
    whole=union([i['box'] for i in items])
    expanded=[]
    for item in items:
        expanded+=flat_bitmap(item,masks) if item['k']=='image' and area(item['box'])>.3*area(whole) else [item]
    items=expanded
    classify(items,whole)
    items=merge_small(items,whole)
    areas=arrange(items,whole)
    pad=3
    left,top=whole[0]-pad,whole[1]-pad
    shift=(1,0,0,1,-left,-top)
    sequence={id(item):n for n,item in enumerate(sorted(items,key=lambda i:(i['p'],i['sort'])))}
    counts=collections.Counter(i['p'] for i in items)
    offset={}
    running=0
    for p in sorted(counts):
        offset[p]=running
        running+=counts[p]
    used_clips={name for i in items for name in i.get('clip',[])}
    used_masks={i['mask'] for i in items if i.get('mask')}
    elements=[]
    def moved(b):
        return [round(v,2) for v in (b[0]-left,b[1]-top,b[2]-b[0],b[3]-b[1])]
    for item in items:
        owner=item.get('owner')
        lead=owner if owner is not None and id(owner) in sequence else item
        out=dict(k=item['k'],b=moved(item['box']),p=lead['p'],n=sequence[id(lead)]-offset[lead['p']])
        if owner is not None:out['head']=1
        for key in ('o','clip','mask','arrow','reverse','dir','sweep','dash','cap','link','frame'):
            if item.get(key):out[key]=item[key]
        if item['k']=='text':
            out.update(g=[[g[0],*g[1:5],round(g[5]-left,2),round(g[6]-top,2)] for g in item['g']],fill=item['fill'],t=item['t'].strip()[:120])
        elif item['k']=='image':
            href,_=shrink(item['href'],1500 if item.get('sweep') else 720)
            out.update(m=[round(v,5) for v in combine(shift,item['m'])],w=item['w'],h=item['h'],href=href)
        else:
            out['d']=path_string([(c,[(x-left,y-top) for x,y in pts]) for c,pts in item['commands']])
            if item['fill']:out['fill']=item['fill']
            if item['stroke']:out.update(stroke=item['stroke'],sw=item['sw'])
        elements.append(out)
    parts=[]
    for n,a in enumerate(areas):
        words=' '.join(i['t'].strip() for i in sorted((i for i in items if i['p']==n and i['k']=='text'),key=lambda i:i['sort']))
        parts.append(dict(b=moved(a),count=counts[n],text=' '.join(words.split())[:400]))
    def shifted(name):
        return path_string([(c,[(x-left,y-top) for x,y in pts]) for c,pts in path_points(clips[name][0])])
    def mask_art(value):
        if 'paths' in value:
            return dict(paths=[dict(d=path_string([(c,[(x-left,y-top) for x,y in pts]) for c,pts in p['commands']]),
                                    fill=p['fill'],stroke=p['stroke'],sw=p['sw']) for p in value['paths']])
        return dict(m=[round(v,5) for v in combine(shift,value['m'])],w=value['w'],h=value['h'],href=shrink(value['href'],720)[0])
    art=dict(v=VERSION,w=round(whole[2]-whole[0]+2*pad,2),h=round(whole[3]-whole[1]+2*pad,2),
             glyphs={g:glyphs[g] for g in {g[0] for e in elements if e['k']=='text' for g in e['g']}},
             clips={name:shifted(name) for name in used_clips if clips.get(name)},
             masks={name:mask_art(masks[name]) for name in used_masks if masks.get(name)},
             elements=elements,parts=parts)
    # A page of photographs is still one figure: smaller copies keep it light enough to play.
    for limit in (520,360,240):
        if len(json.dumps(art))<=MAX_BYTES:
            break
        for out in elements:
            if out['k']=='image':out['href']=shrink(out['href'],limit)[0]
    return art if len(json.dumps(art))<=MAX_BYTES else None
