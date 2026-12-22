"""Choose a small, varied set of claims without dropping evidence from the editor."""
import re
from . import reason,paper

def rank(p):
    abstract=paper.normalize(p['paper'].get('abstract',''))
    terms=reason.claim_terms(abstract)
    remaining=[]
    for c in p['contributions']:
        ev=c['evidence']
        quote=paper.normalize(ev['quote'])
        topic=reason.claim_terms(c['title']+' '+c['description'])
        words=reason.claim_terms(c['title'])
        overlap=len(words&terms)/max(1,len(words))
        central=bool(quote and quote in abstract)
        score=round(25*overlap)+min(10,2*len(topic&terms))
        why=[]
        if c.get('approved') or c['source']=='user-added':
            score+=100
            why.append('Editor choice')
        if c['source']=='author-stated':
            score+=32
            why.append('Author claim')
        if central or overlap>=.5:
            score+=20 if central else 6
            why.append('Abstract')
        if c['category']=='finding':
            score+=8
            if re.search(r'\d+(?:\.\d+)?\s*(?:%|×|x\b)|\b\d+\.\d+',quote):
                score+=12
                why.append('Quantitative result')
            elif ev['page']>2:
                score+=5
            elif not central:
                score-=15
        if c['figures']:score+=3
        if re.search(r'\b(motivat\w*|background|prior work|baseline cost)\b',c['title'],re.I):
            score-=24
        if not ev['verified']:score-=50
        remaining.append((c,topic,score,why))
    ranked={}
    seen=[]
    kinds=set()
    while remaining:
        def value(item):
            c,topic,base,_=item
            kind=c['category']
            coverage=16 if kind in ('method','finding') and kind not in kinds else 0
            overlap=max((len(topic&t)/max(1,min(len(t),len(topic))) for t in seen),default=0)
            return base+coverage-round(32*overlap)
        best=max(remaining,key=value)
        c,topic,_,why=best
        ranked[c['id']]=dict(rank=len(ranked)+1,score=value(best),reason=' · '.join(why) or c['category'].title())
        remaining.remove(best)
        kinds.add(c['category'])
        seen.append(topic)
    return ranked

def select(p):
    ranks=p['priorities']=rank(p)
    seconds=p['prefs']['duration']
    # Reserve the opening and overlap, then allow roughly nine seconds per claim.
    count={30:2,60:5,90:8}[seconds]
    if p.get("key_formula") and seconds==30:
        count=1
    if not p.get("key_formula") and seconds==60 and len(ranks)>count and list(ranks.values())[count]['score']>=32:
        count+=1
    for c in p['contributions']:
        c['selected']=ranks[c['id']]['rank']<=count
    p['selection_seconds']=seconds
