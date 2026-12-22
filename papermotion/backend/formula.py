"""Locate a paper's central update or objective using original PDF pages."""
import base64
import json
import re
import subprocess
import pymupdf as fitz
from . import db,paper,reason
from .schema import Strict,KeyFormula,Scene

class Choice(Strict):
    title: str
    takeaway: str
    formula: KeyFormula | None

def pages_for(p):
    doc=p['paper']
    methods={c['evidence']['page'] for c in p['contributions'] if c['category']=='method' and c['evidence']['verified']}
    candidates=[]
    for page in doc['pages']:
        n,text=page['number'],page['text']
        if re.search(r'(?im)^\s*(?:\d+\.?\s+)?(?:references|bibliography)\s*$',text):
            break
        numbered=re.findall(r'(?m)^\s*\((\d+\w?)\)\s*$',text)
        if not numbered and not re.search('[=∑∫∝←≈≔]',text):
            continue
        score=6*(n in methods)+3*bool(numbered)+min(3,len(numbered)) + 2*bool(
            re.search(r'(?i)\b(?:our method|we propose|objective|update rule|our model|loss function)\b',text))
        candidates.append((-score,n))
    return sorted(n for _,n in sorted(candidates)[:5])

def valid_tex(f):
    parts=[f.lhs]+[t.latex for t in f.terms]
    js="""const k=require('katex');const parts=JSON.parse(require('fs').readFileSync(0,'utf8'));
    for(const s of [...parts,parts.join(' ')]) k.renderToString(s,{trust:false,throwOnError:true,maxExpand:300,maxSize:12});"""
    return subprocess.run([db.ROOT/'.tools/bin/node','-e',js],cwd=db.ROOT,timeout=8,
        input=json.dumps(parts),text=True,capture_output=True,env={}).returncode==0

def plan(p,source):
    pages=pages_for(p)
    if not pages:
        return None
    with fitz.open(source) as doc,fitz.open() as subset:
        for n in pages:
            subset.insert_pdf(doc,from_page=n-1,to_page=n-1)
        data=subset.tobytes(garbage=4,deflate=True,no_new_id=True)
    block=dict(type='document',source=dict(type='base64',media_type='application/pdf',data=base64.b64encode(data).decode()))
    context=dict(task="""Choose the SINGLE displayed equation that best teaches the paper's own main mechanism:
        prefer the actual proposed update rule, training objective or recurrence, never a baseline or a peripheral derivation.
        Inspect the rendered PDF visually. If there is no central explicit equation, return null. Do not invent a formula from code.
        Use original 1-indexed page from page_map in attachment order. Give equation number without parentheses
        or empty for unnumbered, and an EXACT contiguous prose quote next to this equation on the SAME page.
        Transcribe precisely as KaTeX. lhs includes the equality sign. Divide RHS into 1-4 independently valid
        adjacent terms, keeping operators (+, minus, etc.) at the START of each successive term. Preserve all
        coefficients, subscripts, noise and arguments. Do not simplify, omit factors or add ellipses.
        No $ delimiters in lhs/latex, no underbraces, no equation tags. Give each term a short functional label
        (under 22 characters) and one plain English sentence explaining its role (under 80 characters).
        Title should name the method and update. Takeaway should explain what changes in the key special
        case and why it matters, e.g. which setting removes randomness, only when stated in this paper.
        Use $...$ for inline TeX in explanations. Keep the takeaway under 100 characters.""",
        page_map=pages,title=p['paper']['title'],abstract=p['paper'].get('abstract','')[:1800],
        claims=[c['title'] for c in p['contributions'] if c['selected']])
    if len(data)>5_000_000:
        answer=reason.claude(p,'formula',Choice,context,images=reason.page_images(p,pages))
    else:
        answer=reason.claude(p,'formula',Choice,context,block)
    f=answer.formula
    if not f or not locate(f,p,pages):
        return None
    if not valid_tex(f):
        return None
    return Scene(id=db.uid(),title=answer.title[:160],formula=f,duration=12,
        takeaway=answer.takeaway[:240],animation={'template':'equation'},
        narration=' '.join(t.explanation for t in f.terms)[:1100]).model_dump()

def locate(f,p,pages):
    """Resolve attachment-relative numbering by requiring a unique prose/number match."""
    f.number=f.number.strip(' ()')
    def plain(s):
        return re.sub(r'[\s_{}]','',paper.normalize(s))
    wanted=plain(f.evidence)
    if len(wanted)<12:
        return False
    matches=[]
    for n in pages:
        text=p['paper']['pages'][n-1]['text']
        if f.number and not re.search(r'(?m)^\s*\(\s*'+re.escape(f.number)+r'\s*\)\s*$',text):
            continue
        if wanted in plain(text):
            matches.append(n)
    if len(matches)!=1:
        return False
    f.page=matches[0]
    return True
