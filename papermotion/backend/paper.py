import hashlib
import re
import unicodedata
from pathlib import Path
import pymupdf as fitz
from .schema import Evidence

CAPTION = re.compile(r'^(?:(?:supplementary|extended data)\s+)?(fig(?:ure)?\.?|table)\s*(\d+(?:\.\d+)*[a-z]?)(?![\da-z])(?!\.\d)(?!\s*(?-i:[a-z,;)(]))\s*[.:–—|]?',re.I)

def normalize(text):
    text=unicodedata.normalize('NFKC',text)
    return re.sub(r'\s+',' ',re.sub(r'(?<=\w)-\s*\n\s*(?=\w)','',text)).strip().casefold()

def table_region(page, caption, tables):
    """Find the ruled table immediately above or below a caption."""
    choices=[]
    for bounds in tables:
        rect=fitz.Rect(bounds)
        overlap=min(rect.x1,caption.x1)-max(rect.x0,caption.x0)
        if rect.y0>=caption.y1:
            gap=rect.y0-caption.y1
        elif rect.y1<=caption.y0:
            gap=caption.y0-rect.y1
        else:
            continue
        if overlap>=.5*min(rect.width,caption.width) and gap<60:
            choices.append((gap,rect))
    if not choices:
        return None
    # PyMuPDF can return each row as a separate table when a rule is
    # disconnected from the vertical strokes. Join only tightly aligned
    # fragments on the same side of the caption, proceeding outwards.
    body=min(choices,key=lambda pair:pair[0])[1]
    below=body.y0>=caption.y1
    for row in sorted(map(fitz.Rect,tables),key=lambda r:r.y0,reverse=not below):
        if abs(row.x0-body.x0)>2 or abs(row.x1-body.x1)>2:
            continue
        gap=row.y0-body.y1 if below else body.y0-row.y1
        if 0<=gap<=6:
            body=body | row
    box=caption | body
    return fitz.Rect(box.x0-7,box.y0-5,box.x1+7,box.y1+5)&page.rect

def refresh_table_assets(paper, pdf_path, dest):
    """Repair legacy table crops from the original PDF without changing their IDs."""
    targets=[f for f in paper['figures'] if f['label'].startswith('Table ')]
    if not targets:
        return
    pages={}
    with fitz.open(pdf_path) as doc:
        for figure in targets:
            i=figure['page']
            if i not in pages:
                page=doc[i-1]
                captions={}
                for b in page.get_text('blocks'):
                    lines=b[4].splitlines()
                    match=CAPTION.match(lines[0].strip()) if lines else None
                    if match and match[1].lower()=='table':
                        captions['Table '+match[2]]=fitz.Rect(b[:4])
                pages[i]=(page,captions,[t.bbox for t in page.find_tables().tables])
            page,captions,tables=pages[i]
            caption=captions.get(figure['label'])
            bounds=table_region(page,caption,tables) if caption else None
            if not bounds or list(bounds)==figure['box']:
                continue
            data=page.get_pixmap(matrix=fitz.Matrix(2.3,2.3),clip=bounds,alpha=False).tobytes('png')
            name=f"figure-{figure['id'][1:]}-{hashlib.sha256(data).hexdigest()[:8]}.png"
            (dest/name).write_bytes(data)
            figure.update(box=list(bounds),asset=name)

def parse(path: Path, dest: Path):
    with fitz.open(path) as doc:
        if not doc.is_pdf or doc.needs_pass or not 1 <= len(doc) <= 100:
            raise ValueError('Choose a readable, unencrypted PDF with 1–100 pages.')
        meta = doc.metadata
        paper = dict(title=meta.get('title') or '', authors=meta.get('author') or '', abstract='', sections=[], equations=[], references=[], pages=[], figures=[])
        for i,page in enumerate(doc,1):
            text_blocks=page.get_text('dict',flags=fitz.TEXTFLAGS_TEXT)['blocks']
            paragraphs=[]
            for block in text_blocks:
                lines=[''.join(span['text'] for span in line['spans']) for line in block.get('lines',[]) if line['dir'][0]>.9]
                if lines:
                    paragraphs.append('\n'.join(lines))
            text='\n\n'.join(paragraphs)
            boxes = sorted((b for b in page.get_text('blocks') if b[6]==0), key=lambda b:(b[1],b[0]))
            if i==1:
                lines=[line for b in text_blocks if 'lines' in b
                       for line in b['lines'] if line['dir'][0]>.9 and line['bbox'][1]<page.rect.height*.40]
                def line_text(line):
                    return ''.join(s['text'] for s in line['spans']).strip()
                headings=[line for line in lines if len(line_text(line))>5 and not
                          re.match(r'^(arXiv:|published as|abstract\b)',line_text(line),re.I)]
                if headings and (len(paper['title'].strip())<5 or paper['title'].lower().startswith('arxiv:')):
                    main=max(headings,key=lambda line:max(s['size'] for s in line['spans']))
                    size=max(s['size'] for s in main['spans'])
                    block=next(b for b in text_blocks if main in b.get('lines',[]))
                    aligned=[line_text(line) for line in headings if abs(line['bbox'][1]-main['bbox'][1])<size*3.4
                             and (abs(max(s['size'] for s in line['spans'])-size)<1 or
                                  # A line in small capitals alone has no letter of the full size.
                                  line in block['lines'] and line_text(line).isupper() and max(s['size'] for s in line['spans'])>size*.75)]
                    title=' '.join(aligned)
                    title=re.sub(r'(?<=[A-Z]{2})- (?=[A-Z]{2})|(?<=[a-z])- (?=[a-z])','',title)
                    title=re.sub(r'(?<=\w)- (?=\w)','-',title)
                    paper['title']=title.title() if title.isupper() else title
                    authors=[line_text(line) for line in lines if 5<line['bbox'][1]-main['bbox'][3]<65 and
                             re.match(r'^[^@\d]{4,160}$',line_text(line)) and
                             re.search(r'[,;&]|\band\b',line_text(line)) and
                             not re.search(r'university|institute',line_text(line),re.I)]
                    if authors and not paper['authors']:
                        paper['authors']=authors[0]
            page.get_pixmap(matrix=fitz.Matrix(1.25,1.25),alpha=False).save(dest/f'page-{i}.png')
            paper['pages'].append(dict(number=i,text=text, width=page.rect.width,height=page.rect.height,
                                       asset=f'page-{i}.png'))
            art=[fitz.Rect(im['bbox']) for im in page.get_image_info()]
            art.extend(item['rect'] for item in page.get_drawings()
                       if item['rect'].width>4 and item['rect'].height>2)
            tables=None
            for j,b in enumerate(boxes):
                line=b[4].splitlines()[0].strip()
                if len(line)<95 and re.match(r'^(?:\d+(?:\.\d+)*\s+[A-Z]|Abstract$|References$|Introduction$|Conclusion$)',line):
                    paper['sections'].append({'title':line,'page':i})
                if line.casefold()=='abstract' and j+1<len(boxes):
                    paper['abstract']=re.sub(r'(?<=\w)-\n(?=\w)','',boxes[j+1][4]).strip()[:3500]
                if re.search(r'\(\d+\)\s*$', line) and re.search(r'[=∑∫]',b[4]):
                    paper['equations'].append(dict(page=i,text=b[4].strip()[:500]))
                match=CAPTION.match(line)
                if not match or len(paper['figures'])>=60:
                    continue
                x0,y0,x1,y1=b[:4]
                previous=[q[3] for q in boxes[:j] if q[3]<y0-8 and len(q[4])>35]
                left=max(0,x0-20)
                right=min(page.rect.width,x1+20)
                top=max(0,y0-215)
                candidates=[r for r in art if r.y1<y0+5 and r.y1>top and r.x1>left and r.x0<right]
                if candidates:
                    top=max(0,min(r.y0 for r in candidates)-8)
                    left=max(0,min(left,min(r.x0 for r in candidates)-8))
                    right=min(page.rect.width,max(right,max(r.x1 for r in candidates)+8))
                elif previous:
                    top=min(y0-45,max(top,previous[-1]+3))
                rect=fitz.Rect(left,top,right,min(page.rect.height,y1+5))&page.rect
                kind='Table' if match[1].lower()=='table' else 'Figure'
                if kind=='Table':
                    if tables is None:
                        tables=[t.bbox for t in page.find_tables().tables]
                    rect=table_region(page,fitz.Rect(b[:4]),tables) or rect
                if rect.width<40 or rect.height<30:
                    continue
                name=f'figure-{i}-{j}.png'
                page.get_pixmap(matrix=fitz.Matrix(2.3,2.3),clip=rect,alpha=False).save(dest/name)
                paper['figures'].append(dict(id=f'f{i}-{j}',label=f'{kind} {match[2]}',page=i,asset=name,
                                             caption=' '.join(b[4].split())[:1200],box=list(rect)))
        if not paper['abstract'] and paper['pages']:
            first=paper['pages'][0]['text']
            m=re.search(r'\babstract\b[\s:\n]+(.+?)(?=\n\s*(?:1[ .]+Introduction|Introduction)\b|\Z)',first,re.I|re.S)
            paper['abstract']=' '.join(m[1].split())[:3500] if m else ''
        for sec in paper['sections']:
            if sec['title'].lower()=='references':
                paper['references']=[{'page':p['number'],'text':p['text'][:6000]} for p in paper['pages'][sec['page']-1:]][:12]
                break
        return paper

def normalize_quote(text):
    value=normalize(text)
    # PDF fonts can store a math accent before its glyph, while model output
    # may use a trailing modifier. Keep the mark in either representation.
    value=re.sub(r'([a-zα-ω])ˆ(?=[^a-zα-ω]|$)', r'ˆ\1', value)
    return re.sub(r'\s+([),.;!?])', r'\1', value)

def ground(paper, evidence, path):
    ev=Evidence(page=evidence.page,quote=evidence.quote)
    if ev.page>len(paper['pages']) or len(ev.quote.strip())<12:
        return ev
    page_text=paper['pages'][ev.page-1]['text']
    wanted=normalize_quote(ev.quote)
    ev.verified=wanted in normalize_quote(page_text)
    if not ev.verified:
        start=max(0,ev.page-2)
        end=min(len(paper['pages']),ev.page+1)
        matches=[p['number'] for p in paper['pages'][start:end] if wanted in normalize_quote(p['text'])]
        if len(matches)==1:
            ev.page=matches[0]
            ev.verified=True
    if ev.verified:
        with fitz.open(path) as pdf:
            page=pdf[ev.page-1]
            rects=page.search_for(' '.join(ev.quote.split()))
            if not rects:
                rects=page.search_for(' '.join(ev.quote.split()[:9]))
            ev.boxes=[[r.x0/page.rect.width,r.y0/page.rect.height,r.width/page.rect.width,
                       r.height/page.rect.height] for r in rects[:25]]
    return ev
