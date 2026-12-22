"""Turn the paper's own sentences into the few words a teaser shows on screen.

Every function only selects, trims or marks text of the paper. Nothing is written that the paper
does not say, and a phrase that cannot be shortened to a complete one is not shown at all.
**Double asterisks** mark the words the renderer emphasizes.
"""
import re
import unicodedata

from . import contributions as source

NUMBER=source.NUMBER
STOP=r'\b(?:which|where|while|whereas|thus|thereby|hence|but|so|even|especially|particularly|including|such as|as well as|as|with|without|by|'\
     r'resulting|compared|sometimes|both|rather|dispensing|outperforming|based|and (?:(?:we|it|they|can|is|are|has|thus|then|also|even|therefore)\b|[a-z]+s\b|[a-z]+ing\b)|[a-z]+ing)\b'
# Cuts that leave a complete phrase, from the cleanest to the last resort.
CUTS=[
    re.compile(r'\s*[;—]\s|\s–\s|,\s(?='+STOP+r')|:\s'),
    re.compile(r',?\s(?=(?:e\.g|i\.e)\.)|,\s(?=(?:an?|the|or|we|it|that)\s)|\s(?=(?:which|while|whereas|because|since|thereby|via|using|by [a-z]+ing|compared (?:to|with)|in order to|'
               r'and (?:(?:can|is|are|we|it|the|an?|its|our)\b|[a-z]+s (?:the|an?|its|their|to|on|in|better|well|more)\b))\b)'),
    re.compile(r'\s(?=(?:with|for|across|on|in|from|under|through|over|without|during|when|where|that|based|and [a-z]+s [a-z-]+|'
               r'to (?:promote|improve|reduce|enhance|enable|achieve|obtain|ensure|preserve|avoid|handle|address|learn|make|increase|guide|produce))\s)'),
]
# The word before a cut still needs what follows it.
HUNGRY=re.compile(
    r'\b(?:an?|the|of|to|and|or|by|in|on|is|are|was|be|for|with|from|than|as|that|which|between|both|not|only|can|may|we|our|its|their|this|these|them|it|'
    r'need|needs|ability|able|capable|number|amount|kind|way|set|lack|use|used|uses|depends?|rely|relies|based|leads?|due|respect|corresponding|goes|go|'
    r'results?|consists?|composed|obtained|trained|applied|focus(?:es)?|aims?|differs?|allows?|enables?|makes?|shows?|achieves?|reduces?|improves?|'
    r'improving|predicting|using|via|such|more|most|less|highly|very|further|different|other|same|new|novel|simple|general|first|attempt|large|small|'
    r'long|deep|high|low|strong|multiple|single|many|several|fill|showing|including|containing|having|being|making|giving|allowing|enabling|based|of which|entirely|relying|to [a-z]{2,5}|[a-z]+ly|(?:and|or) [a-z-]+|e\.g|i\.e)\.?$',re.I)
DANGLING=re.compile(r'\b(?:an?|the|of|to|and|or|by|for|with|from|than|that|which|between|both|our|its|their|using|via|is|are|showing|including|e\.g|i\.e)\.?$',re.I)
VAGUE=re.compile(
    r'^(?:this|these|it|they|such|that|those|there|here|he|she|its|their|the (?:following|above|latter|former|same)|one|another|some|many|'
    r'section|table|figure|fig\.?|eq|equation|appendix|algorithm|see)\b(?! \w+ is not enough)',re.I)
META=re.compile(
    r'\b(?:section \d|table \d|figure \d|fig\. ?\d|appendix|supplement\w*|detailed (?:description|discussion)|the following|best results are obtained|'
    r'rest of (?:the|this) paper|organized as|project page|available at|https?:|www\.|future work|we hope|we believe|leave|unclear|limited to|'
    r'in bold|best viewed|color coded|published as|conference paper|algorithm \d|row \d|hypothesi[sz]e|conjecture|posit|refer (?:the )?readers?|set out|concretely|for example|for instance|'
    r'former|latter|aforementioned|we (?:may|also|then|next|now|start|begin|discuss|describe|note|refer|choose|use|follow)\b(?! that))\b',re.I)
STAND_FIRST=re.compile(r'^(?:existing|previous|prior|recent(?:ly)?|current(?:ly)?|typical(?:ly)?|most|traditional|conventional|while|although|despite|unfortunately|however)\b',re.I)

def clean(text):
    text=unicodedata.normalize('NFKC',text)
    text=re.sub(r'\s*\[[\d,;– -]+\]|\s*\((?:[^()]*\b(?:et al\.?|e\.g\.|i\.e\.|see|cf\.)[^()]*|[^()]*\b(?:19|20)\d\d[a-z]?)\)','',text)
    text=re.sub(r'\s+at\s+https?://\S+|https?://\S+','',text)
    return re.sub(r'\s+([,.;:)])',r'\1',' '.join(text.split())).replace('“','"').replace('”','"').strip()

def hyphens(paper):
    """Return a function that restores words the line breaks of the PDF tore apart or fused.

    "textto-image" becomes "text-to-image" and "represen- tation" becomes "representation", judged by
    how the paper spells the word elsewhere.
    """
    raw=unicodedata.normalize('NFKC','\n'.join(page['text'] for page in paper['pages'][:16]))
    broken=re.findall(r'(\w[\w-]*)-\s*\n\s*([a-z][\w-]*)',raw)
    words=set(re.findall(r'\w[\w-]*',re.sub(r'\w[\w-]*-\s*\n\s*[\w-]+',' ',raw).casefold()))
    def join(left,right):
        joined,split=left+right,f'{left}-{right}'
        if split.casefold() in words:
            return split
        if joined.casefold() in words:
            return joined
        head=right.split('-')[0].casefold()
        parts=left.split('-')[-1].casefold()
        return split if len(parts)>2 and len(head)>1 and {parts,head}<=words else joined
    fused={left+right:join(left,right) for left,right in broken}
    def repair(text):
        text=re.sub(r'(\w[\w-]*)- ([A-Za-z][\w-]*)',lambda m:m[0] if m[2] in ('and','or') else join(m[1],m[2]),unicodedata.normalize('NFKC',text))
        return re.sub(r'\w[\w-]*',lambda m:fused.get(m[0],m[0]),text)
    return repair

def complete(text,cut=True):
    text=text.strip()
    return (len(text.split())>=2 and not (HUNGRY if cut else DANGLING).search(text.rstrip('.')) and not re.search(r'\.\s+[a-z]',text) and text.count('(')==text.count(')')
            and text.count('"')%2==0 and not (re.search(r'\b(?:both|between)\b',text,re.I) and not re.search(r'\band\b',text[re.search(r'\b(?:both|between)\b',text,re.I).end():])))

def guard(text):
    """Hide the commas of enumerations so that a list is never cut in the middle."""
    def hide(m):
        return m[0].replace(', ','\ue000')
    text=re.sub(r'(?:[\w/.-]+(?: [\w/.-]+){0,3}, ){1,6}(?:[\w/.-]+(?: [\w/.-]+){0,2},? )?(?:and|or) (?:[\w/-]+)',
                lambda m:m[0] if re.search(r', (?:and|or) (?:we|it|can|is|are|[a-z]+s (?:the|an?|to))\b',m[0]) or
                re.search(r', (?:which|while|where|with|by|[a-z]+ing)\b',m[0]) else hide(m),text)
    return re.sub(r'(\w-\w+), (?=\w+-\w)','\\1\ue000',text)

def shorten(text,limit,least=18):
    """The longest complete beginning of the sentence that fits, or an empty string."""
    text=re.sub(r'\s*\((?![A-Z][\w-]*[A-Z]s?\))[^()]*\)','',text).strip()
    text=re.sub(r',\s+or\s+([A-Z][\w-]*[A-Z][\w-]*),?(?=\s|$)',r' (\1)',text).strip().rstrip('.').strip()
    show=lambda value:value.replace('\ue000',', ').strip(' ,;:')
    if len(text)<=limit:
        return text.strip(' ,;:') if complete(text,False) else ''
    setting=SETTING.match(text)
    least=max(least,setting.end()+12 if setting else 0)
    held=guard(text)
    best=''
    for pattern in CUTS:
        options=[show(held[:m.start()]) for m in pattern.finditer(held) if least<=m.start()<=limit]
        options=[o for o in options if complete(o)]
        # A clean cut that drops nearly everything says less than a later, rougher one.
        if options and len(options[-1])>1.5*len(best):
            best=options[-1]
        if len(best)>=.5*limit:
            break
    # "Training models on such data allows ..." must not end before its verb.
    if re.match(r'(?:[^,]*,\s)?[A-Za-z]+ing\b',best) and not FINITE.search(best):
        return ''
    return best

FINITE=re.compile(r'\b(?:is|are|can|may|has|have|achieves?|outperforms?|improves?|reduces?|enables?|allows?|yields?|attains?|provides?|surpass(?:es)?|exceeds?|'
                  r'advances?|generali[sz]es|matches|establishes|sets|introduces|supports|preserves|shows|demonstrates|locks|works|performs|obtains?)\b',re.I)

LEAD=[
    re.compile(r'^(?:in this (?:paper|work|study)|to this end|first(?:ly)?|second(?:ly)?|third(?:ly)?|finally|lastly|then|moreover|furthermore|further|'
               r'additionally|in addition|notably|specifically|importantly|in particular|empirically|overall|as a result|in summary|crucially|theoretically)\b,?\s+',re.I),
    re.compile(r'^(?:(?:our|these|the|extensive|empirical|experimental|quantitative|human)\s+)*(?:\w+\s+){0,2}(?:results?|experiments?|evaluations?|analys[ie]s|stud(?:y|ies))\s+'
               r'(?:(?!shows?\b|demonstrat)[\w-]+\s+){0,5}(?:shows?|demonstrates?|indicates?|reveals?|suggests?|confirms?|verif(?:y|ies))\s+(?:that\s+)?',re.I),
    re.compile(r'^(?:we|this (?:paper|work|study))\s+(?:\w+ly\s+|also\s+|further\s+|then\s+|thus\s+|therefore\s+)*(?:empirically |experimentally )?'
               r'(?:shows?|demonstrates?|finds?|proves?|observes?|verif(?:y|ies)|argues?|establish(?:es)?|reports?)\s+that\s+',re.I),
]
def statement(sentence):
    """The claim without "our experiments show that" in front of it."""
    text=clean(sentence)
    for _ in range(3):
        before=text
        for pattern in LEAD:
            text=pattern.sub('',text,count=1)
        if text==before:
            break
    return text[:1].upper()+text[1:]

SETTING=re.compile(r'^(?:compared|on|in|for|when|with|by|using|due|while|after|solely|to|across|under|as|even|although|though|given|if)\b[^.;]*?,\s+(?=\S+\s+\S+\s+\S+\s+\S+)',re.I)

def noun_phrase(quote,limit,bare=False):
    """What is proposed: "We introduce X that ..." -> "X"."""
    text=clean(quote)
    for pattern in LEAD[:1]:
        text=pattern.sub('',text)
    m=source.CLAIM.match(text)
    verb=m['verb'].lower() if m else ''
    if m:
        if not source.METHOD_VERB.match(verb):
            return ''
        text=re.sub(r'^\s*and\s+[a-z]+\s+','',text[m.end():]).strip()
    elif not bare and not re.match(r'(?:an?|the)\s',text,re.I) and not re.match(r'[A-Z][\w-]+(?:\s[\w-]+){0,4}(?:\s\([^)]*\))?\s*[,:]\s+(?:an?|the)\s',text) or FINITE.search(re.split(r'\s(?:that|which|where|whose)\s',text)[0]):
        return ''
    text=re.sub(r'\s+at\s+https?://\S+','',text)
    if VAGUE.match(text) or re.match(r'(?:and|that|how|to|why|whether|several|some)\b',text,re.I):
        return ''
    named=re.search(r',\s+(?:the|or|called|named|termed|dubbed)\s+([A-Z][\w-]+)\s*,|\b(?:called|named|termed|dubbed)\s+([A-Z][\w-]+)',text)
    named=named and next(g for g in named.groups() if g)
    apposition=re.match(r'(?:the\s+)?([A-Z][\w-]+(?:\s[A-Z\d][\w-]*){0,4}(?:\s\([^)]*\))?)\s*[,:]\s+(?:an?|the)\s+(?:(?:novel|new|simple)[,\s]+)*(.{12,})',text)
    if apposition:
        rest=noun_phrase(apposition[2].strip(' .'),limit+8,True)
        return f'{apposition[1]}: {rest}' if rest else apposition[1] if len(apposition[1].split())>1 or len(apposition[1])<15 else ''
    if re.match(r'generali|deriv|construct|establish|prov',verb):
        text=re.sub('e?s?$','ing',verb)+' '+text
    else:
        text=re.sub(r'^(?:an?|the)\s+','',text,flags=re.I)
        for stop in (r'\s(?:that|which|whose|where|to [a-z]+)\s',r'\s(?:by|via|based on|using)\s'):
            short=re.split(stop,text)[0]
            if len(short.split())>=3 and complete(short):
                text=short.strip(' ,;:')
                break
    text=shorten(text,limit)
    if not text:
        return ''
    if named and named not in text:
        text=f'{named}: {text}'
    return text.strip(' ,;:')

def headline(quote,limit=88):
    """The message of a claim in a few words, for the title of its scene."""
    text=statement(quote)
    phrase=noun_phrase(quote,limit)
    if phrase:
        return phrase[:1].upper()+phrase[1:]
    m=source.CLAIM.match(text)
    main=SETTING.sub('',re.sub(r'\s*\((?![A-Z][\w-]*[A-Z]s?\))[^()]*\)','',text))
    main=re.sub(r'^([a-z])',lambda c:c[1].upper(),main)
    outside=re.sub(r'\([^()]*\)',lambda p:' '*len(p[0]),main)
    number=NUMBER.search(outside)
    if number and not number[0].endswith('times') and len(main)>limit:
        lead=re.search(r'(?:(?:up to|over|more than|only|\d+(?:\.\d+)?\s*[×x%]\s*(?:to|–|-))\s*)?$',main[:number.start()],re.I)
        phrase=shorten(main[lead.start():],min(limit,70),8)
        if len(phrase.split())>=3 and not re.match(r'\S+\s*(?:%|×|x|times)?\s*(?:and|on|in|compared|with|for|,)',phrase):
            return phrase[:1].upper()+phrase[1:]
    if not VAGUE.match(main):
        short=shorten(main,limit)
        if len(short.split())>=4 and not re.fullmatch(r'We \w+( \w+){0,2}',short):
            return short
    verb=(m and not phrase) and text[m.end():].strip()
    short=shorten(verb or main,limit+14) or shorten(main,limit+30)
    if len(short.split())>=4:
        return short[:1].upper()+short[1:]
    if len(main)<=limit+40:
        return main.rstrip('.')
    words=main[:limit].rsplit(' ',1)[0]
    while words and not complete(words):
        words=words.rpartition(' ')[0]
    return words+'…' if words else 'Key contribution'

STRONG=re.compile(
    r'(?:\b(?:up to|over|more than|only|just|nearly|about)\s+)?(?<![\w.,-])\d[\d,]*(?:\.\d+)?(?:\s*(?:%|×|x\b|times\b(?! \d))|-fold\b|\s+(?:BLEU|mAP|AP|FID|points?)\b)'
    r'|\b(?:(?:FID|BLEU|F1|AUC|mAP|Inception|\w+ accuracy) )?(?:score|accuracy|error rate|success rate|FID|F1|mAP)\s+of\s+\d[\d.]*\d%?'
    r'|\b(?:only|just)\s+(?:\d+|one|two|three|a single|a few)\s+\w+',re.I)
KEYWORD=re.compile(
    r'\b(?:new |single-model )?state[- ]of[- ]the[- ]art\b|\bwithout (?:any |the need for )?[\w-]+(?: (?!of|on|in|the|and)[\w-]+)?|\b(?:consistently |significantly |substantially |greatly )?outperform\w*\b'
    r'|\b(?:\w+ly )?(?:faster|fewer|better|higher|lower|smaller|cheaper|smoother|deeper)(?: (?!than|and|on|in|to|for|the|of)[\w-]+)?'
    r'|\b(?:zero|few|one)-shot\b|\bend-to-end\b|\ba single [\w-]+(?: [\w-]+)?|\bany \w+',re.I)
OBJECT=re.compile(r'\b(?:enabl|support|allow|improv|reduc|preserv|introduc|achiev|provid|generat|turn|lock|reus|connect|produc|learn|accelerat|generaliz|propos|present|develop|design)(?:e|es|s|ing)?\s+'
                  r'(?:(?:the|an?|its|well to|to)\s+)?((?!the\b|an?\b|for\b|to\b|that\b|of\b|our\b|their\b|it\b|cases\b|both\b|all\b|and\b|on\b|in\b|with\b)[\w-]+(?:\s(?!and\b|for\b|to\b|of\b|on\b|in\b|with\b|by\b|that\b|which\b|from\b|into\b|as\b|via\b|or\b|is\b|are\b|through\b)[\w-]+){1,2})',re.I)

def emphasize(text,name='',limit=2):
    """Mark the numbers, or else the words that carry the claim."""
    if not text or '**' in text:
        return text
    spans=[]
    def take(matches):
        for start,end in matches:
            # A capital inside a sentence belongs to a name such as Faster R-CNN.
            if start and text[start].isupper() and not text[start:end].isupper() or not start and text[:7]=='Without':
                continue
            if len(spans)<limit and all(end<=a or start>=b for a,b in spans):
                spans.append((start,end))
    take(m.span() for m in STRONG.finditer(text))
    if not spans:
        take(m.span() for m in list(KEYWORD.finditer(text))[:1])
    if not spans:
        take(m.span(1) for m in list(OBJECT.finditer(text))[:1])
    if name:
        spans=[s for s in spans if name not in text[slice(*s)]]
        first=re.search(r'(?<![\w-])'+re.escape(name)+r'(?![\w-])',text)
        if first:
            spans.append(first.span())
    for start,end in sorted(spans,reverse=True):
        text=f'{text[:start]}**{text[start:end]}**{text[end:]}'
    return text

def plain(text):
    return text.replace('**','')

def benchmark(text):
    """The data set a result was measured on, when the sentence names it as one."""
    m=re.search(r'\b(?:on|in)\s+(?:the\s+)?((?:[A-Z][\w.-]*|\d{4})(?:\s(?:[A-Z][\w.-]*|\d[\w.]*)){0,2})\s+(?:[\w-]+\s+){0,4}?(?:data ?sets?|benchmarks?|test set|leaderboard|validation|tasks?|classification)\b',plain(text))
    return m[1] if m and len(m[1])<=22 and re.search(r'[A-Z].*[A-Z\d]',m[1]) else ''

def figure_line(caption,limit=96):
    """What the figure shows, from the first sentence of its caption."""
    text=re.sub(r'^(?:(?:supplementary|extended data)\s+)?(?:fig(?:ure)?\.?|table)\s*[\w.]+?\s*[.:–—|]?\s+','',clean(caption),flags=re.I)
    text=re.sub(r'^\(?[a-z]\)\s*|^(?:left|right|top|bottom)[^:]{0,12}:\s*','',text,flags=re.I)
    text=source.first_sentence(text).strip()
    if not text or VAGUE.match(text) or len(re.findall(r'[=∼∑∈≤θσ]',text))>1 or re.search(r'\((?:left|right|a|b|top)\)',text,re.I):
        return ''
    text=shorten(text,limit)
    return text if len(text.split())>=(6 if text.startswith('We ') else 3) and not META.search(text) else ''

def sentences(paper,name,lost):
    """Sentences in which the authors state something about their own work, in order of prominence."""
    abstract,introduction=source.front_matter(paper)
    abstract=abstract or [(1,paper.get('abstract',''))]
    found=[]
    for rank,spans in enumerate((abstract,introduction,source.conclusion(paper))):
        for _,text in spans:
            for sentence in re.split(r'(?<=[.!?])\s+(?=(?:\d+\s+)?[“"(]?[A-Z])',source.flat(text)):
                if not 40<len(sentence)<520 or sentence.count('=')>1 or META.search(sentence) or STAND_FIRST.match(sentence):
                    continue
                said=statement(lost(sentence))
                own=(name and re.search(r'(?<!than )(?<![\w-])'+re.escape(name)+r'\b',said[:90])) or source.OURS.search(said[:110]) or re.match(r'We\b',said) or said[:30]!=clean(sentence)[:30] and source.CLAIM.search(sentence)
                if own and not VAGUE.match(said) and not source.WEAK.search(said) and VERB.search(said) and not re.search(r'\bwould\b|previously mentioned|^[\w-]+:|^Based on (?:this|these)',said) and not re.search(r'[.]\s+[a-z]|[^\x00-\x7f–—’π×%τσθλαβγε]',said) and not re.match(r'(?:and|or|but|if|for example|unlike|i\.e|e\.g)\b',said,re.I):
                    found.append((rank,said))
    return found

VERB=re.compile(r'\b(?:is|are|can|has|have|[a-z]{2,}(?:[^s\W]s|ed))\b')
def overlap(a,b,terms):
    a,b=terms(plain(a)),terms(plain(b))
    return len(a & b)/max(1,min(len(a),len(b)))

LABELS={'finding':'Key result','method':'Approach','resource':'Released resource','problem':'The problem'}

def label(scene,item,title=''):
    """Name the scene after what it shows, because its sentence already states the claim."""
    if not title and 12<=len(scene['subtitle'])<=78:
        title,scene['subtitle']=scene['subtitle'],''
    if not title and item['category']=='method':
        short=shorten(scene['title'],max(26,round(.62*len(scene['title']))),10)
        if 2<=len(short.split()) and not short.endswith(('…','...')):
            title=short
    scene['title']=title or LABELS.get(item['category'],'Approach')

def compose(paper,items,figures,terms,cards=2):
    """Titles, subtitles, takeaways and statement cards for one scene per contribution."""
    name=source.method_name(paper)
    # Sentences are not alike just because both mention the method.
    every=terms
    terms=lambda text:every(text)-every(name)
    lost=hyphens(paper)
    pool=sentences(paper,name,lost)
    library={f['id']:f for f in paper['figures']}
    result=[]
    for item,figure in zip(items,figures):
        title=lost(clean(item['title']))
        subtitle=''
        named=re.match(r'([A-Z][\w-]*(?:\s[A-Z\d][\w-]*){0,4}(?:\s\([^)]*\))?):\s+(.{8,})',title)
        if named and len(named[1])<=44:
            title,subtitle=named[1],named[2][:1].upper()+named[2][1:]
        caption=figure_line(lost(library[figure]['caption'])) if figure in library else ''
        if not subtitle or len(subtitle)>110:
            subtitle=caption
        if overlap(subtitle or 'x',title,terms)>.8:
            subtitle=''
        result.append(dict(title=title[:160],subtitle=lost(subtitle)[:140],takeaway='',statement='',tag=''))
    used=[]
    def fresh(text,others,most):
        return all(overlap(text,other,terms)<most for other in others)
    # Black cards carry the claims that no scene title already states.
    openings=[0]+[i for i,item in enumerate(items) if i and item['category']=='finding'][:1]
    if len(openings)<2 and len(items)>2:
        openings.append(len(items)-1)
    for index in openings[:cards]:
        options=[]
        for rank,said in pool:
            if name:
                said=re.sub(r'^(?:The proposed|Our(?: proposed)?) (?:method|approach|framework|model|algorithm)(?= (?:can|is|has|[a-z]+s)\b)',name,said)
            text=shorten(said,104,30)
            if not text or len(text.split())<6 or re.search(r'\b(?:this|these|such)\b',text,re.I):
                continue
            about=bool(name and re.match(r'(?:Our )?'+re.escape(name)+r'(?:\s\([^)]*\))?\s(?:\w+ly\s)?(?:can|may|is|has|\w+s|\w+ed)\b',text))
            strong=bool(STRONG.search(text) or KEYWORD.search(text))
            # Outside the abstract only a sentence about the work as a whole is prominent enough.
            if rank and not about and not (strong and source.OURS.match(text)):
                continue
            if not about and not re.match(r'(?:We|Our|The)\b',text):
                continue
            if not about and not strong and re.match(r'We (?:propose|introduce|present|develop)',text):
                continue
            if fresh(text,[r['title'] for r in result]+used,.7):
                near=overlap(text,items[index]['description'],terms)
                options.append((2*about+strong-.5*rank+near,text))
        if options:
            text=max(options,key=lambda o:o[0])[1]
            used.append(text)
            result[index]['statement']=emphasize(text,name)
    claimed=[item['description'] for item in items]
    for index,(item,scene) in enumerate(zip(items,result)):
        quote=statement(lost(item['evidence']['quote'] or item['description']))
        own=[]
        for text in (quote,SETTING.sub('',quote)):
            text=shorten(text[:1].upper()+text[1:],150,30)
            if text:own.append((1,text))
        options=[]
        for mine,text in own+[(0,shorten(said,150,30)) for _,said in pool]:
            if not text or len(text.split())<6 or VAGUE.match(text):
                continue
            near=1 if mine else overlap(text,item['description'],terms)
            if not mine and not fresh(text,claimed[:index]+claimed[index+1:],.7):
                continue
            if not mine and near<.34 or not fresh(text,used,.75):
                continue
            extra=len(terms(text)-terms(scene['title']+' '+scene['subtitle']))
            if extra<3:
                continue
            options.append((1.3*near+.9*bool(STRONG.search(text))+min(extra,8)*.06-.4*(len(text)<50),text))
        if options:
            text=max(options,key=lambda o:o[0])[1]
        else:
            # The name alone is too little: let another sentence about the method explain it.
            about=[text for _,said in pool for text in [shorten(said,150,40)] if name and text[:len(name)+1]==name+' ' and fresh(text,used+claimed[:index]+claimed[index+1:],.7)]
            named=bool(name) and item['category']=='method' and re.search(r'(?<![\w-])'+re.escape(name)+r'(?![\w-])',scene['title'])
            # The title already says it all: let the sentence carry the claim under a plain label.
            text=about[0] if named and about else own[0][1] if own else ''
            if text and not named and overlap(text,scene['title'],terms)>.6:
                tag=benchmark(text)
                label(scene,item,f'Results on {tag}' if tag else '')
        if re.search(r'(?:…|\.\.\.)$',scene['title']) and text:
            label(scene,item)
        if text:
            used.append(text)
            scene['takeaway']=emphasize(text)[:220]
            scene['tag']=benchmark(text) or benchmark(quote)
    return result

def title(paper):
    """The title with the capitalization that the body of the paper uses."""
    text=clean(paper.get('title',''))
    body=' '.join(page['text'] for page in paper['pages'][:6])
    seen={}
    for word in re.findall(r'[A-Za-z\d][\w]*(?:-[A-Za-z\d]\w*)*',unicodedata.normalize('NFKC',body)):
        forms=seen.setdefault(word.casefold(),{})
        forms[word]=forms.get(word,0)+1
    def fix(m):
        word=m[0]
        if m.start() and text[m.start()-2:m.start()-1] not in ':?!' and re.fullmatch(r'(?:a|an|the|of|in|on|at|for|to|and|or|with|by|via|from|as)',word,re.I):
            return word.lower()
        forms=seen.get(word.casefold(),{})
        best=max(forms,key=forms.get,default=word)
        special=re.search(r'[a-z\d].*[A-Z]|[A-Z].*[A-Z]|\d',best) and not best.isupper() or best.isupper() and len(best)>1 and forms.get(best,0)>2 and not any(f.islower() for f in forms)
        return best if special and forms.get(word,0)<forms[best] else word
    return re.sub(r'[A-Za-z\d][\w]*(?:-[A-Za-z\d]\w*)*',fix,text)

def authors(paper):
    names=re.sub(r'[∗*†‡§¶\d]+|\b(?:equal contribution)\b','',unicodedata.normalize('NFKC',paper.get('authors','')))
    names=[n.strip() for n in re.split(r'[;,]|\band\b',names) if len(n.strip())>2]
    return ', '.join(names[:7])+(' et al.' if len(names)>7 else '')

def grounded(paper,text):
    """Every number on screen has to appear in the paper."""
    body=unicodedata.normalize('NFKC',' '.join(page['text'] for page in paper['pages'])).replace(',','')
    return all(re.search(r'(?<![\d.])'+re.escape(n)+r'(?!\d|\.\d)',body) for n in re.findall(r'\d+(?:\.\d+)?',plain(text).replace(',','')))
