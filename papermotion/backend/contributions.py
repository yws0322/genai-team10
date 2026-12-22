"""Find what the authors claim as their contributions.

1. An explicit statement ("our contributions are: ...") always wins.
2. Otherwise the abstract, then the introduction, are searched for claims.
Related work, background and experiments are never used as a source of claims.
"""
import re
import unicodedata

from .paper import normalize

NAMED=(r'introduction|related works?|background|preliminar(?:y|ies)|problem (?:setup|statement|formulation)|'
       r'(?:proposed )?(?:methods?|methodology|approach)|experiments?|experimental (?:setup|results)|evaluation|'
       r'results?|discussion|conclusions?|conclusions? and [a-z ]+|limitations?|references|acknowledge?ments?|appendix')
HEADING=re.compile(
    r'^[ \t]*(?:(?P<number>\d{1,2}|[IVX]{1,5})\.?[ \t]*\n?[ \t]*(?P<title>[A-Z][^\n.]{2,70}?)|(?P<plain>(?:'+NAMED+r')))[ \t]*$',
    re.M|re.I)
OWNER=r'(?:our|this (?:paper|work|study)[’\']s|the (?:main|key|primary|major|core|principal))'
EXPLICIT=re.compile(
    r'\b'+OWNER+r'\s+(?:[\w-]+\s+){0,3}contributions?\b(?:\s+(?:of|in)\s+(?:this|our)\s+(?:paper|work|study))?'
    r'\s*(?::|—|(?:are|is|include|can be|could be|consists? of|lies?)\b)'
    r'|\bwe\s+(?:\w+\s+)?make\s+(?:the\s+following|(?:two|three|four|five|several|\d))\s+(?:[\w-]+\s+){0,3}contributions?\b'
    r'|\b(?:summari[sz]e|list|highlight|outline)\s+(?:our|the)\s+(?:[\w-]+\s+){0,3}contributions?\b'
    r'|\bcontributions?\s+of\s+(?:this|our)\s+(?:paper|work|study)\s*(?::|(?:are|is|include|can be)\b)'
    r'|\bthis\s+(?:paper|work)\s+makes\s+(?:[\w-]+\s+){0,4}contributions?\b'
    r'|^[ \t]*(?:\d(?:\.\d)?\s+)?(?:(?:our|main|key|summary of)\s+)*contributions?[ \t]*[.:]?[ \t]*$',re.I|re.M)
MARKERS=[
    re.compile(r'^[ \t]*[•▪‣◦●■∙·–—*][ \t]*\n?',re.M),
    re.compile(r'(?<![\w.])\((?:\d|[ivx]{1,4}|[a-e])\)\s*'),
    re.compile(r'^[ \t]*\d[.)][ \t]+',re.M),
    re.compile(r'(?:(?<=[.:;]\s)|^)(?:First(?:ly)?|Second(?:ly)?|Third(?:ly)?|Fourth(?:ly)?|Finally|Lastly),?\s+',re.M),
]
CLAIM=re.compile(
    r'\b(?:we|this (?:paper|work)|in this (?:paper|work),? we)\s+(?:(?!do\b|not\b)[a-z]+ly\s+|also\s+|thus\s+|then\s+|therefore\s+|hence\s+|further\s+|first\s+|'
    r'(?:focus|build|study)\b[^.;]{0,80}?\band\s+)*'
    r'(?P<verb>proposes?|introduces?|develops?|presents?|constructs?|derives?|establish(?:es)?|proves?|generali[sz]es?|designs?|releases?|'
    r'demonstrates?|shows?|finds?|achieves?|match(?:es)?|outperforms?|obtains?)\b',re.I)
METHOD_VERB=re.compile(r'propos|introduc|develop|present|construct|deriv|generali|design|releas',re.I)
EFFECT=re.compile(r'\b(?:can|enables?|allows?|improv\w+|achiev\w+|outperform\w*|reduc\w+|accelerat\w+|speeds?|yields?|boosts?|attains?|introduces?|supports?|provides?|preserves?)\b',re.I)
NUMBER=re.compile(r'(?<![\d.])\d[\d,]*(?:\.\d+)?\s*(?:%|×|x\b|times\b(?!\s*\d))')
OURS=re.compile(r'\b(?:our|(?:the|this) (?:proposed|resulting|new))\s+(?:[\w-]+\s+){0,3}?(?:models?|methods?|approach|algorithms?|systems?|'
                r'frameworks?|networks?|nets|architectures?|experiments|results|evaluations?|techniques?)\b',re.I)
REACHES=re.compile(r'\b(?:establish\w*|surpass\w*|exceed\w*|match(?:es|ed)?|wins?|won|sets?|generali[sz]es?|state.of.the.art|shows? that|demonstrates? that)\b',re.I)
SIGNAL=re.compile(
    r'\b(?:same|shared|faster|slower|improv\w*|reduc\w*|outperform\w*|superior|better|lower|higher|novel|new|without|'
    r'enabl\w*|allow\w*|compared|trade.?off|consistent|efficien\w*|state.of.the.art|speeds?|accelerat\w*)\b|[×%]',re.I)
DISPLAY=re.compile(r'^(?:that\s+)?(?:in\s+)?(?:fig(?:ure)?|table|samples|examples|images)\b|\bsamples with the same\b',re.I)

# Roadmaps and remarks about the paper itself.
WEAK=re.compile(r'\b(?:section \d|appendix|in table \d|(?:detailed|thorough) (?:description|discussion|overview)|best results are obtained|'
                r'some \w+ results|the following interpretation|rest of (?:the|this) paper|is organized)\b',re.I)

def flat(text):
    return ' '.join(re.sub(r'(?<=\w)-\s*\n\s*(?=[a-z])','',text).split())

def headings(text):
    for m in HEADING.finditer(text):
        title=m['plain'] or m['title']
        # Page numbers next to running headers look like numbered sections.
        if re.search(r'transactions|journal|proceedings|conference|published as|preprint|arxiv',title,re.I):
            continue
        if not title[0].isupper():
            continue
        yield m.start(),m.end(),title.strip()

def front_matter(paper):
    """Return (abstract spans, introduction spans), each a list of (page number, text)."""
    abstract,introduction=[],[]
    state='start'
    for page in paper['pages'][:6]:
        text=page['text']
        cursor=0
        if state=='start':
            m=re.search(r'\babstract\b[\s:.—–-]*',text,re.I)
            if m:
                state='abstract'
                cursor=m.end()
        for start,end,title in headings(text):
            if start<cursor:
                continue
            if re.match(r'introduction\b',title,re.I):
                if state=='abstract':
                    abstract.append((page['number'],text[cursor:start]))
                state='introduction'
                cursor=end
            elif state=='introduction':
                introduction.append((page['number'],text[cursor:start]))
                return trim_abstract(abstract),introduction
        if state=='abstract':
            abstract.append((page['number'],text[cursor:]))
        elif state=='introduction':
            introduction.append((page['number'],text[cursor:]))
    return trim_abstract(abstract),introduction[:4]

def trim_abstract(spans):
    # Teaser figures on the first page are text too; keep only the prose.
    result=[]
    for number,text in spans[:2]:
        if result:
            # Only the end of a sentence or paragraph cut by the page break belongs here.
            if re.search(r'[.!?]\s*$',result[0][1]) or len(text)>1500:
                break
        text=re.split(r'\n\s*(?:Fig(?:ure|\.)?\s*\d|Keywords|Index Terms|CCS Concepts)',text,maxsplit=1,flags=re.I)[0]
        prose=[]
        for block in re.split(r'\n\s*\n',text):
            if sum(map(len,prose))>350 and len(block)<200:
                break
            if not re.fullmatch(r'\s*(?:Preprint|Under review|Submitted to|Published|\d+(?:st|nd|rd|th) )[^\n]*\s*',block):
                prose.append(block)
        result.append((number,re.sub(r'\n\s*(?:Preprint|Under review)[^\n]*\s*$','','\n\n'.join(prose))))
    return result

def body_end(paper):
    for page in paper['pages']:
        for start,_,title in headings(page['text']):
            if page['number']>2 and re.match(r'references\b',title,re.I):
                return page['number'],start
    return len(paper['pages'])+1,0

def first_sentence(text):
    m=re.search(r'(?<!\be\.g)(?<!\bi\.e)(?<!\bet al)(?<!\bvs)(?<!\bFig)(?<!\bSec)(?<!\bEq)[.!?](?=\s+["“(]?[A-Z]|\s*$)',text)
    return text[:m.end()] if m else text

def clean_item(text):
    text=first_sentence(flat(text))
    return re.sub(r'(?:[,;]\s*(?:and|or)?|\s+and)\s*$','',text).strip()[:900]

def enumerated(tail):
    options=[]
    for rank,pattern in enumerate(MARKERS):
        marks=list(pattern.finditer(tail))
        if len(marks)>=2 and marks[0].start()<500:
            options.append((marks[0].start(),rank,marks))
    if not options:
        return []
    marks=min(options)[2]
    items=[]
    for i,mark in enumerate(marks):
        chunk=tail[mark.end():marks[i+1].start() if i+1<len(marks) else len(tail)].lstrip()
        item=clean_item(re.split(r'\n\s*\n',chunk,maxsplit=1)[0])
        if len(item)>=20:
            items.append(item)
        # A long gap means the list ended and the next marker is unrelated.
        if i+1<len(marks) and marks[i+1].start()-mark.end()>1400:
            break
    return items

def explicit(paper):
    """Items of the authors' own contribution statement as dicts of page and quote.

    It replaces every other source, so it has to be the real statement: one made in the abstract
    or introduction, or an actual list. A remark in a later section ("one of the contributions
    of this work is ...") covers a single aspect and must not hide the main claims.
    """
    front=front_matter(paper)
    opening={number:flat(text) for spans in front for number,text in spans}
    for number in opening:
        opening[number]=' '.join(flat(text) for spans in front for n,text in spans if n==number)
    last_page,last_offset=body_end(paper)
    pages=[p for p in paper['pages'] if p['number']<=last_page]
    # Later matches are acknowledgements of who did what, or discuss single results.
    for index,page in enumerate(pages[:8]):
        text=page['text'][:last_offset] if page['number']==last_page else page['text']
        for trigger in EXPLICIT.finditer(text):
            before=text[max(0,trigger.start()-40):trigger.start()]
            if re.search(r'\b(?:author|one of|another of|some of|part of)\s*$',before,re.I):
                continue
            stated_up_front=(flat(text[trigger.start():trigger.end()+50])[:60] in opening.get(page['number'],'')
                             if opening else page['number']<=3)
            following=pages[index+1]['text'] if index+1<len(pages) else ''
            # Drop the page number that otherwise separates a list spanning two pages.
            here=re.sub(r'\n\s*\d{1,3}\s*$','\n',text[trigger.end():])
            def until_heading(value):
                stop=next((start for start,_,_ in headings(value) if start>0),None)
                return value[:stop] if stop is not None else value
            first=until_heading(here)
            tail=first[:4500]
            if len(first)==len(here) and len(tail)<3000:
                tail+='\n'+until_heading(following)[:3000]
            items=enumerated(tail)
            if len(items)<2:
                if not stated_up_front:
                    continue
                items=prose_statement(text,trigger,tail)
            found=[]
            for item in items[:8]:
                placed=place(item,pages[index:index+2])
                if placed and placed['quote'] not in [f['quote'] for f in found]:
                    found.append(placed)
            if found:
                return found
    return []

def prose_statement(text,trigger,tail):
    paragraph=flat(re.split(r'\n\s*\n',tail.lstrip(),maxsplit=1)[0])
    sentences=re.split(r'(?<=[.!?])\s+(?=[A-Z])',paragraph)
    rest=sentences[0].strip(' :—')
    if len(rest)>=45 and not re.search(r'\b(?:as follows|threefold|twofold|summari[sz]ed|following)\b',rest,re.I):
        return [re.sub(r'^(?:that|to)\s+','',rest)]
    return [s.strip() for s in sentences[1:6] if len(s)>=45 and (CLAIM.search(s) or EFFECT.search(s))]

def place(item,pages):
    wanted=normalize(item)
    for page in pages:
        if wanted in normalize(page['text']):
            return dict(page=page['number'],quote=item)
    # The item crosses a page break: keep the longest part that is verbatim on its first page.
    words=item.split()
    haystack=normalize(pages[0]['text'])
    for size in range(len(words)-1,7,-1):
        part=' '.join(words[:size])
        if normalize(part) in haystack:
            return dict(page=pages[0]['number'],quote=part)
    return None

def method_name(paper):
    """The name the authors give their work, or an empty string."""
    abstract,introduction=front_matter(paper)
    body=' '.join(flat(page['text']) for page in paper['pages'][:10])
    title=' '.join(paper.get('title','').split())
    def spelled(name):
        forms=re.findall(r'(?<![\w-])'+re.escape(name)+r'(?![\w-])',body,re.I)
        return max(set(forms),key=forms.count) if len(forms)>=3 else ''
    lead=re.match(r'((?:[A-Z][\w-]*)(?:\s[A-Z\d][\w-]*){0,2})\s*:',title)
    short=title if len(title.split())<=3 and len(title)<=24 else ''
    acronym=lead and re.search(re.escape(lead[1])+r'\s*\(([A-Z][\w-]*[A-Z])s?\)',body,re.I)
    if acronym and len(lead[1].split())>1:
        return acronym[1]
    for name in filter(None,(lead and lead[1],short)):
        form=spelled(name)
        if form and not form.islower():
            return form
    options=[]
    generic=re.compile(r'(?:LLMs?|VLMs?|VLAs?|RL|CNNs?|RNNs?|LSTMs?|GANs?|AI|ML|NLP|GPUs?|CPUs?|SOTA|GPT-?\w*|ODEs?|SDEs?|MLPs?|API|URL|PDEs?|We|The|Our|In|This)$')
    for rank,(_,text) in enumerate([*abstract,*introduction]):
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z])',flat(text)):
            m=CLAIM.search(sentence)
            tail=sentence[m.end():m.end()+190] if m and METHOD_VERB.match(m['verb']) else ''
            for pattern in (r'\(([A-Z][\w-]*[A-Z][\w-]*)\)',r'^\s+([A-Z][\w-]*[A-Z][\w-]*)\s*[,:(]',
                            r'(?:\bor|called|named|termed|dubbed|, the)\s+([A-Z][\w-]+)\s*[,.(]'):
                options+=[(rank,n[1]) for n in [re.search(pattern,tail)] if n]
            n=re.search(r'\b(?:we|which we|that we)\s+(?:call|name|term|dub|refer to as)\s+(?:[^.(,]{0,60}\(([A-Z][\w-]+)\)|(?:it\s+|this\s+\w+\s+)?([A-Z][\w-]+))',sentence)
            if n:
                options.append((rank,n[1] or n[2]))
        if rank<len(abstract):
            options+=[(rank+.5,n) for n in re.findall(r'\b[A-Z][a-z-]+(?:\s+[A-Z][a-z-]+)+\s+\(([A-Z][\w-]*[A-Z][\w-]*)\)',flat(text))]
    for _,name in options:
        name=re.sub(r'(?<=[A-Z])s$','',name)
        # A component or a term mentioned in passing is not what the paper is about.
        if not generic.match(name) and len(re.findall(r'(?<![\w-])'+re.escape(name)+r's?(?![\w])',body))>=5:
            return name
    return ''

def claims(spans,name,abstract=False,relaxed=False):
    later=[]
    # An abstract describes the field before it turns to the authors' own work.
    started=not relaxed
    for number,text in spans:
        for sentence in re.split(r'(?<=[.!?])\s+(?=(?:\d+\s+)?[“"(]?[A-Z])',flat(text)):
            if not 45<len(sentence)<520 or sentence.count('=')>3 or re.match(r'(?:fig(?:ure)?|table)\b',sentence,re.I):
                continue
            m=CLAIM.search(sentence)
            started=started or bool(m or re.search(r'\b(?:we|our)\b',sentence,re.I))
            if not started:
                continue
            if m:
                claim=sentence[m.end():].strip()
                method=bool(METHOD_VERB.match(m['verb']))
                if len(claim)<30 or DISPLAY.search(claim) or WEAK.search(sentence):
                    continue
                if method and re.match(r'(?:this|these|it|the following|some|several)\b',claim,re.I):
                    continue
                if not method and not SIGNAL.search(claim) and not (abstract and re.match(r'that\b',claim,re.I)):
                    continue
                item=dict(page=number,quote=sentence[m.start():],category='method' if method else 'finding')
                # Released code accompanies the contributions; it rarely is the first one.
                if re.match('releas',m['verb'],re.I) or 'http' in claim:later.append(dict(item,category='resource'))
                else:yield item
            elif not WEAK.search(sentence) and (EFFECT.search(sentence) or REACHES.search(sentence)) and (
                    name and re.search(r'\b'+re.escape(name)+r's?\b',sentence[:90]) or OURS.search(sentence[:110])
                    or (NUMBER.search(sentence) or relaxed and SIGNAL.search(sentence)) and not re.match(r'(?:existing|previous|prior|recent|current|typical|while|although|however|despite|unfortunately'+('|this|their|these' if relaxed else '')+')',sentence,re.I)
                    and not re.search(r'\b(?:would|likely|remains?|still)\b',sentence)):
                quote=re.sub(r'^(?:First|Second|Third|Finally|Lastly|Moreover|Furthermore|Additionally|In addition|Notably|Specifically|Importantly|Speciﬁcally|Further|In particular),\s+','',sentence)
                yield dict(page=number,quote=quote,category='finding')
    yield from later

def conclusion(paper):
    last_page,_=body_end(paper)
    for page in paper['pages'][2:last_page]:
        marks=list(headings(page['text']))
        for i,(_,end,title) in enumerate(marks):
            if re.match(r'conclu|discussion',title,re.I):
                return [(page['number'],page['text'][end:marks[i+1][0] if i+1<len(marks) else None])]
    return []

def category(quote):
    if re.search(r'\b(?:dataset|benchmark|corpus|open.?source|release|codebase)\b',quote[:160],re.I):
        return 'resource'
    m=CLAIM.search(quote)
    if m:
        return 'method' if METHOD_VERB.match(m['verb']) else 'finding'
    return 'finding' if SIGNAL.search(quote) and re.match(r'(?:extensive|experiment|empirical|state|results?)',quote,re.I) else 'method'

def related_figures(paper,quote,page,terms,kind='method',count=3):
    """Figures that explain a claim, best first. The claim and the captions decide, then position."""
    wanted=terms(quote)
    scored=[]
    for figure in paper['figures']:
        caption=figure['caption']
        table=figure['label'].startswith('Table')
        score=len(wanted & terms(caption))
        overview=re.search(r'\b(?:overview|architecture|framework|pipeline|procedure|illustrat\w*|schematic|approach|our (?:method|model))\b',caption[:200],re.I)
        if kind=='finding':
            score+=bool(re.search(r'\b(?:results?|comparison|accuracy|performance|error|rate|score|improv\w*|vs\.?)\b',caption[:240],re.I))-table
        else:
            score+=2*bool(overview)+(figure['page']<=6)-2*table+2*bool(re.match(r'Fig\w*\.? 1\b',figure['label']))+bool(re.search(r'[:.]\s*(?:our|the proposed)\b',caption[:40],re.I))
            score-=2*bool(re.search(r'\b(?:accuracy|error rate|versus|vs\.?|comparison|ablation|results?)\b',caption[:160],re.I))
        scored.append((-score,table,figure['page'],figure['id']))
    return [fid for *_,fid in sorted(scored)[:count]]

def explains(paper,fid,quote,terms):
    """Whether the caption of a figure speaks about the claim at all."""
    caption=next((f['caption'] for f in paper['figures'] if f['id']==fid),'')
    return len(terms(quote) & terms(caption))>=2
