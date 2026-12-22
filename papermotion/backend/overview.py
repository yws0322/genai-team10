"""Plan an original opening and audit coverage independently of teaser length."""
from typing import Literal
from pydantic import Field
from . import paper,reason,db
from .schema import Strict,Contribution,Scene,Evidence

class Step(Strict):
    label: str = Field(min_length=1,max_length=30)
    visual: Literal['state','noise','latent','sample','operation']
    shape: Literal['rounded','pill','square']
    explanation: str = Field(min_length=3,max_length=126)
    incoming_action: str = Field(max_length=40)

class Addition(Strict):
    title: str = Field(max_length=100)
    description: str = Field(max_length=400)
    category: Literal['method','finding','resource']
    page: int = Field(ge=1,le=200)
    quote: str = Field(min_length=12,max_length=550)
    figures: list[str]

class Review(Strict):
    headline: str = Field(max_length=160)
    insight: str = Field(max_length=160)
    steps: list[Step] = Field(min_length=3,max_length=4)
    additions: list[Addition] = Field(max_length=10)

def pages(doc):
    # Allocate across the entire paper, including appendices. Keep both ends of long pages.
    rows=[(p['number'],' '.join(p['text'].split())) for p in doc['pages']]
    remaining=40500
    result={}
    for i,(n,s) in enumerate(sorted(rows,key=lambda r:len(r[1]))):
        size=remaining//(len(rows)-i)
        if len(s)>size:
            size-=3
            s=s[:size*2//3]+' … '+s[-(size//3):]
        result[n]=s
        remaining-=len(s)
    return dict(sorted(result.items()))

def opening(review):
    nodes=[]
    edges=[]
    beats=[]
    for i,s in enumerate(review.steps):
        at=round(.04+.67*i/(len(review.steps)-1),3)
        key=f's{i}'
        nodes.append(dict(id=key,label=s.label,visual=s.visual,shape=s.shape,at=at))
        beats.append(dict(at=at,text=s.explanation,focus=[key]))
        if i:
            edges.append(dict(source=f's{i-1}',target=key,label=s.incoming_action,kind='forward',at=at-.06))
    return Scene(id=db.uid(),title=review.headline,subtitle=review.insight,duration=14,
                 narration=' '.join(s.explanation for s in review.steps),
                 diagram=dict(source_figure='paper-overview',lanes=[dict(label='Method overview',nodes=nodes)],
                              edges=edges,beats=beats)).model_dump()

def audit(p,found,source):
    doc=p['paper']
    figures={f['id']:f.get('caption','')[:140] for f in doc['figures'][:35]}
    review=reason.claude(p,'coverage',Review,dict(
        task="""Read across the whole paper. Design an ORIGINAL conceptual workflow for the opening,
        synthesizing the main idea across sections, not copying a figure. Headline names the key change,
        insight explains why it works. Trace input through the distinctive mechanism to output in 3-4
        connected stages. Give each a short concrete label, shape and glyph. incoming_action labels
        the arrow from the previous stage (empty for first). As each stage appears explain it in
        one short English sentence (under 55 characters). Keep labels under 15 characters, arrows under 11, insight under 85. Avoid math markup, numeric claims and repeated headings.
        Independently audit the supplied claims against methods, theory, results, tables, discussion,
        conclusion and appendix. Ignore video length. Add every DISTINCT important omitted contribution
        or empirical result, including key tradeoffs and negative findings. No quota, no paraphrase
        duplicates, background or minor details. A result need not be advertised in the abstract.
        For each addition give a contiguous exact prose quote on the indicated PDF page supporting
        the entire claim, preserving qualifiers, dataset and numbers. Link only relevant figure IDs.""",
        title=doc['title'],audience=p['prefs']['audience'],pages=pages(doc),figures=figures,
        covered=[(c['title'],c['description']) for c in found]))
    p['overview']=opening(review)
    seen={paper.normalize(c['evidence']['quote']) for c in found}
    titles={paper.normalize(c['title']) for c in found}
    for a in review.additions:
        ev=paper.ground(doc,Evidence(page=a.page,quote=a.quote),source)
        quote=paper.normalize(ev.quote)
        title=paper.normalize(a.title)
        if not ev.verified or quote in seen or title in titles:
            continue
        found.append(Contribution(id=db.uid(),title=a.title,description=a.description,
                     category=a.category,source='ai-inferred',evidence=ev,
                     figures=[f for f in a.figures if f in figures][:4]).model_dump())
        seen.add(quote)
        titles.add(title)
