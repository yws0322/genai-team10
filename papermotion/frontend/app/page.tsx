'use client';
import {useEffect,useRef,useState} from 'react';
import Link from 'next/link';
import dynamic from 'next/dynamic';
import {filmTimeline} from 'animation/timeline';
import {ArrowDownToLine,ArrowLeft,ArrowRight,AudioLines,BookOpen,Check,ChevronLeft,ChevronRight,Clapperboard,
  ClipboardCheck,Copy,Database,FileText,Film as FilmIcon,GripVertical,LayoutGrid,LoaderCircle,Minus,Plus,
  ScanLine,Sparkles,SquarePlay,Trash2,UploadCloud,Video,WandSparkles,X} from 'lucide-react';
import {DndContext,KeyboardSensor,PointerSensor,closestCenter,useSensor,useSensors} from '@dnd-kit/core';
import {SortableContext,sortableKeyboardCoordinates,useSortable,arrayMove,verticalListSortingStrategy,horizontalListSortingStrategy} from '@dnd-kit/sortable';
import {CSS} from '@dnd-kit/utilities';

const Preview=dynamic(()=>import('./preview'),{ssr:false});
const steps=['Upload','Contributions','Plan & Generate','Review','Export'];
const icons=[UploadCloud,ScanLine,Clapperboard,SquarePlay,ArrowDownToLine];
const subtitles=['Set the audience and style, then bring your source paper into the studio.',
 'Choose the claims your teaser should communicate and check them against the source.',
 'Build a storyboard and edit the animation, narration and timing of each scene.',
 'Watch the teaser and check how each selected contribution is represented.',
 'Download the final video, captions and editable research copy.'];
const stageTitles=['Start a research teaser','Ground your contributions','Plan your storyboard','Review your teaser','Export your teaser'];
type Figure={id:string,label:string,page:number,asset:string,caption:string,box?:number[],art?:string};
type Contribution={id:string,title:string,description:string,source:string,category:string,visualization:string,evidence:{page:number,quote:string,verified:boolean,boxes:number[][]},figures:string[],selected:boolean,approved:boolean};
type Scene={formula?:{number:string,page:number,evidence:string},id:string,title:string,text:string,narration:string,duration:number,backend:string,style:string|null,figure:string|null,prompt:string,seed:number,frames:number,steps:number,size:string,contribution_ids:string[],diagram?:{source_figure:string}|null,guide?:unknown,motion?:unknown,subtitle?:string,takeaway?:string,statement?:string,tag?:string,animation:{template:string,instructions:string,elements:unknown[]}};
type Prefs={title:string,duration:number,audience:string,style:string,narration:boolean,tone:string,provider:string,baseline:boolean,presentation?:'classic'|'guided'};
type Job={id:string,project:string,kind:string,state:string,progress:number,message:string,created:number,updated:number};
type Project={priorities?:Record<string,{rank:number,reason:string}>,id:string,revision:number,participant:string,prefs:Prefs,contributions:Contribution[],scenes:Scene[],
  paper:{title:string,authors:string,name?:string,screenTitle?:string,screenAuthors?:string,abstract:string,pages:{number:number,width:number,height:number,asset:string}[],figures:Figure[]},
  renders:Record<string,{video:string,wan:string|null,key:string}>,versions:Record<string,{scene:Scene,at:number,source:string}[]>,
  export:{video:string,captions:string,storyboard:string,note:string,narrated:boolean}|null,
  social:{post:string,summary:string,hashtags:string[]}|null,audio?:Record<string,string>,consistency:string[],usage:{estimated:number}[]};
type Config={claude:boolean,wan:boolean,qwen:boolean,provider:string,limit:number,auto_figures?:boolean};
const defaultPrefs:Prefs={title:'',duration:60,audience:'AI researchers',style:'Academic Minimal',narration:false,tone:'Clear and measured',provider:'claude',baseline:false,presentation:'guided'};
const styleOptions=[
  {name:'Academic Minimal',image:'/styles/academic.svg',description:'Clean diagrams and calm blue accents'},
  {name:'Editorial',image:'/styles/editorial.svg',description:'Warm paper tones and magazine typography'},
  {name:'Dark Technical',image:'/styles/dark.svg',description:'High contrast visuals for technical ideas'},
];
const activeJobs=['queued','running','cancelling'];
const uid=()=>crypto.randomUUID().replaceAll('-','');
const asset=(p:Project,name:string)=>'/api/projects/'+p.id+'/asset/'+name;
const endpoint=(p:Project,suffix='')=>'/api/projects/'+p.id+suffix;

async function api<T>(path:string,method='GET',body?:unknown):Promise<T>{
  const raw=body instanceof FormData;
  const response=await fetch(path,{method,headers:raw||!body?{}:{'Content-Type':'application/json'},body:body?(raw?body:JSON.stringify(body)):undefined,cache:'no-store'});
  if(!response.ok){
    let result;
    try{result=await response.json();}catch{}
    throw new Error(typeof result?.detail==='string'?result.detail:`Request failed (${response.status}).`);
  }
  return response.status===204?null as T:response.json();
}

function Sortable({id,children}:{id:string,children:(handle:React.ReactNode)=>React.ReactNode}){
  const s=useSortable({id});
  return <div ref={s.setNodeRef} style={{transform:CSS.Transform.toString(s.transform),transition:s.transition,opacity:s.isDragging?.55:1}}>
    {children(<button {...s.attributes} {...s.listeners} aria-label="Drag to reorder" className="iconbtn grip"><GripVertical size={17}/></button>)}
  </div>;
}
function Field({label,children}:{label:string,children:React.ReactNode}){
  return <label className="field"><span>{label}</span>{children}</label>;
}

export default function Studio(){
  const [p,setP]=useState<Project|null>(null);
  const [initialPrefs,setInitialPrefs]=useState(defaultPrefs);
  const current=useRef<Project|null>(null);
  const dirty=useRef(false);
  const saving=useRef<Promise<Project|null>>(Promise.resolve(null));
  const [config,setConfig]=useState<Config>();
  const [stage,setStage]=useState(0);
  const stageStart=useRef(Date.now());
  const [page,setPage]=useState(1);
  const [zoom,setZoom]=useState(1);
  const [selected,setSelected]=useState('');
  const [sceneId,setSceneId]=useState('');
  const [patch,setPatch]=useState('');
  const [job,setJob]=useState<Job|null>(null);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');
  const [error,setError]=useState('');
  const [drag,setDrag]=useState(false);
  const [seconds,setSeconds]=useState(0);
  const file=useRef<HTMLInputElement>(null);
  const player=useRef<{seekTo:(frame:number)=>void}|null>(null);
  const sensors=useSensors(useSensor(PointerSensor,{activationConstraint:{distance:5}}),useSensor(KeyboardSensor,{coordinateGetter:sortableKeyboardCoordinates}));
  const prefs=p?.prefs||initialPrefs;
  const pending=busy||(job!==null&&activeJobs.includes(job.state));
  const contribution=p?.contributions.find(c=>c.id===selected);
  const scene=p?.scenes.find(s=>s.id===sceneId)||p?.scenes[0];
  const timeline=filmTimeline(p?.scenes||[],prefs.presentation,true);
  const finalSlide=timeline.at(-1);
  const duration=finalSlide?(finalSlide.start+finalSlide.durationInFrames)/30:0;
  const providerLabel=prefs.provider==='local'?'Local extractive · no API cost':prefs.provider==='qwen'?'Qwen · local GPU':'Claude Sonnet';
  function replace(value:Project|null){
    current.current=value;dirty.current=false;setP(value);
  }
  function local(fn:(project:Project)=>Project){
    if(!current.current)return;
    const next=fn(current.current);
    current.current=next;dirty.current=true;setP(next);
  }
  function prefsPatch(part:Partial<Prefs>){
    if(current.current)local(old=>({...old,prefs:{...old.prefs,...part}}));
    else setInitialPrefs(old=>({...old,...part}));
  }
  function remember(project:Project, step:number){
    localStorage.setItem('papermotion.project',project.id);
    localStorage.setItem('papermotion.stage',String(step));
    window.history.replaceState(null,'',`/?project=${project.id}&step=${step}`);
  }
  useEffect(()=>{
    api<Config>('/api/config').then(c=>{setConfig(c);setInitialPrefs(v=>({...v,provider:c.provider}));}).catch(()=>{});
    const url=new URLSearchParams(location.search);
    const id=url.get('project')||(url.get('new')==='1'?null:localStorage.getItem('papermotion.project'));
    if(id){
      api<Project>('/api/projects/'+id).then(project=>{
        const n=Math.min(4,Math.max(0,Number(url.get('step')||localStorage.getItem('papermotion.stage')||0)));
        replace(project);setStage(n);remember(project,n);
        void api<Job[]>(endpoint(project,'/jobs')).then(j=>{if(j[0]&&activeJobs.includes(j[0].state))setJob(j[0]);});
      }).catch(()=>{});
    }
  },[]);
  useEffect(()=>{
    if(!job||!activeJobs.includes(job.state))return;
    const start=job.created;
    const elapsed=setInterval(()=>setSeconds(Math.max(0,Math.floor(Date.now()/1000-start))),1000);
    const events=new EventSource('/api/jobs/'+job.id+'/events');
    let terminal=false;
    const handle=async (value:Job)=>{
      if(terminal)return;
      setJob(value);
      if(activeJobs.includes(value.state))return;
      terminal=true;
      if(value.state==='failed')setError(value.message);
      if(value.state==='completed'){
        try{
          const project=await api<Project>('/api/projects/'+value.project);
          const previousCount=current.current?.contributions.length||0;
          replace(project);
          if(value.kind==='auto_video'){setStage(4);remember(project,4);}
          setMessage(['export','auto_video'].includes(value.kind)?'Your MP4 is ready.':
            value.kind==='extract'&&!project.contributions.length?'No clear contribution found. Add one with a source quotation.':
            value.kind==='more'&&project.contributions.length===previousCount?'No additional central contribution found.':'Changes saved.');
        }catch(e){setError(String(e));}
      }
      events.close();
    };
    events.onmessage=e=>void handle(JSON.parse(e.data));
    const poll=setInterval(()=>void api<Job>('/api/jobs/'+job.id).then(handle).catch(()=>{}),1800);
    return ()=>{events.close();clearInterval(poll);clearInterval(elapsed);terminal=true;};
  },[job?.id]);
  function save():Promise<Project|null>{
    const prev=saving.current;
    const next=prev.catch(()=>null).then(async ()=>{
      const now=current.current;
      if(!now||!dirty.current)return now;
      const snapshot=now;
      const version=await api<Project>(endpoint(now),'PUT',{
        revision:now.revision,prefs:now.prefs,contributions:now.contributions,scenes:now.scenes,social:now.social,
      });
      if(current.current===snapshot)replace(version);
      else if(current.current?.id===version.id){
        current.current={...current.current,revision:version.revision};setP(current.current);
      }
      return current.current;
    });
    saving.current=next;
    return next;
  }
  useEffect(()=>{
    if(!p||pending||!dirty.current)return;
    const timer=setTimeout(()=>void save().catch(e=>setError(e.message)),800);
    return ()=>clearTimeout(timer);
  },[p,pending]);
  async function go(n:number){
    const project=await save();
    if(!project){setError('Upload a PDF or try the sample paper first.');return;}
    const elapsed_ms=Date.now()-stageStart.current;
    void api(endpoint(project,'/events'),'POST',{event:'stage',stage,elapsed_ms,detail:`next=${n}`}).catch(()=>{});
    stageStart.current=Date.now();setStage(n);remember(project,n);setError('');setMessage('');
  }
  async function importPDF(incoming?:File,sample=false){
    if(pending)return;
    setBusy(true);setError('');setMessage('');
    try{
      let result:Project;
      if(sample)result=await api<Project>('/api/projects/sample','POST');
      else{
        if(!incoming)return;
        if(!incoming.name.toLowerCase().endsWith('.pdf'))throw new Error('Choose a PDF file.');
        if(incoming.size>28*1024*1024)throw new Error('PDF exceeds 28 MiB.');
        const data=new FormData();data.append('file',incoming);
        result=await api<Project>('/api/projects/upload','POST',data);
      }
      replace(result);remember(result,0);setStage(0);setPage(1);setSelected('');setSceneId('');
      const {title,...remaining}=initialPrefs;
      prefsPatch({...remaining,provider:sample?'local':remaining.provider,title:title||result.prefs.title});
      await save();
      setMessage(sample?'DDIM sample loaded in free, local extractive mode.':'Paper imported.');
    }catch(e){setError((e as Error).message);}
    finally{setBusy(false);if(file.current)file.current.value='';}
  }
  async function act(action:string,sid?:string,prompt?:string){
    setBusy(true);setMessage('');setError('');
    try{
      const source=await save();
      if(!source)throw new Error('Import a paper first.');
      const result=await api<Job>(endpoint(source,'/jobs'),'POST',{action,scene:sid||null,prompt:prompt||''});
      setJob(result);setSeconds(0);
    }catch(e){setError((e as Error).message);}
    finally{setBusy(false);}
  }
  async function restore(id:string,index:number){
    try{
      const q=await save();
      if(q)replace(await api<Project>(endpoint(q,`/scenes/${id}/restore`),'POST',{index,revision:q.revision}));
    }catch(e){setError((e as Error).message);}
  }
  function addContribution(){
    const id=uid();
    const value:Contribution={id,title:'New contribution',description:'',source:'user-added',category:'method',
      evidence:{page,quote:'',verified:false,boxes:[]},figures:[],selected:true,approved:false,visualization:''};
    local(x=>({...x,contributions:[...x.contributions,value]}));setSelected(id);
  }
  function editContribution(id:string,attrs:Partial<Contribution>){
    local(x=>({...x,contributions:x.contributions.map(c=>c.id===id?{...c,...attrs}:c)}));
  }
  function addScene(copy?:Scene){
    const id=uid();
    const value=copy?{...copy,id,title:copy.title+' (copy)'}:{id,title:'New scene',text:'',narration:'',duration:5,backend:'science',style:null,
      figure:null,prompt:'',seed:42,frames:49,steps:24,size:'1280*704',contribution_ids:[],animation:{template:'pipeline',instructions:'',elements:[]}};
    local(x=>({...x,scenes:[...x.scenes,value]}));setSceneId(id);
  }
  function editScene(id:string,attrs:Partial<Scene>){
    local(x=>({...x,scenes:x.scenes.map(s=>s.id===id?{...s,...attrs}:s)}));
  }
  function reorder(kind:'scenes'|'contributions',active:string,over?:string){
    if(!over||active===over)return;
    local(x=>{const order=x[kind] as (Scene|Contribution)[];return {...x,[kind]:arrayMove(order,order.findIndex(a=>a.id===active),order.findIndex(a=>a.id===over))};});
  }
  function openContribution(c:Contribution){setPage(Math.min(p?.paper.pages.length||1,c.evidence.page));setSelected(c.id);}
  const status=typeof config?.limit==='number'?`$${p?.usage.reduce((n,u)=>n+u.estimated,0).toFixed(3)||'0.000'} / $${config.limit.toFixed(2)}`:'';
  const selectedContributions=p?.contributions.filter(c=>c.selected)||[];
  const coveredClips=selectedContributions.filter(c=>p?.scenes.some(s=>s.contribution_ids.length===1&&s.contribution_ids[0]===c.id)).length;
  const preview=(list:Scene[],review=false)=>p?<Preview key={review?'film':list[0]?.id} scenes={list.map(s=>{
    const f=p.paper.figures.find(f=>f.id===s.figure);
    const i=selectedContributions.findIndex(c=>s.contribution_ids.includes(c.id));
    const c=selectedContributions[i];
    const presentation=c?{index:i+1,total:selectedContributions.length,contributionTitle:c.title,
      evidencePage:c.evidence.verified?c.evidence.page:null,figureLabel:f?.label,figurePage:f?.page}:null;
    const box=f?.box;
    const figureAspect=box&&box[2]>box[0]&&box[3]>box[1]?(box[2]-box[0])/(box[3]-box[1]):undefined;
    return {...s,presentation,figureAspect,figureUrl:f?asset(p,f.asset):undefined,figureArtUrl:f?.art?asset(p,f.art):undefined,
      wanUrl:p.renders[s.id]?.wan?asset(p,p.renders[s.id].wan!):undefined};
  })} paperName={p.paper.name} paperTitle={p.prefs.presentation==='guided'?(p.paper.screenTitle||p.paper.title||p.prefs.title):p.prefs.title}
    paperAuthors={p.paper.screenAuthors??p.paper.authors} style={p.prefs.style} presentationMode={p.prefs.presentation}
    fullFilm={review} attach={review?player:undefined}/>:null;
  function next(n:number){void go(n).catch(e=>setError(e.message));}

  return <div className="shell">
    <header className="topbar">
      <Link href="/" className="brand" onClick={e=>{e.preventDefault();if(p)next(0);}}>
        <span className="brandmark"><FilmIcon size={21}/></span><span>PaperMotion · EDIT</span><span className="brand-sep"/><span className="brand-label">Research teaser studio</span>
      </Link>
      <div className="topmeta"><span className="usage"><span className="statusDot"/>{prefs.provider==='claude'&&config?.claude?'Claude connected':prefs.provider==='local'?'Local mode':'Local workspace'}</span>
        <span className="budget" title="Estimated project spend and configured app-wide spending cap">{status}</span></div>
    </header>
    <div className="stepwrap">
      <nav className="steps" aria-label="Authoring steps">{steps.map((label,n)=>{
        const Icon=icons[n];return <button key={label} className={stage===n?'active':stage>n?'done':''}
          aria-current={stage===n?'step':undefined} disabled={pending||(!p&&n>0)} onClick={()=>next(n)}>
          <span className="step-icon">{stage>n?<Check size={16}/>:<Icon size={16}/>}</span><span>{label}</span></button>;
      })}</nav>
    </div>
    <main>
      <div className="page-head"><div><h1>{p?.prefs.baseline&&stage===2?'One-shot baseline':stageTitles[stage]}</h1>
        <p>{p?.prefs.baseline&&stage===2?'Generate a single teaser draft and revise it as a whole.':subtitles[stage]}</p></div>
        {p&&stage>0&&<span className="doc-label"><FileText size={15}/>{p.prefs.title}</span>}
      </div>
      {error&&<div className="banner bad" role="alert">{error}<button className="iconbtn" onClick={()=>setError('')} aria-label="Dismiss error"><X size={16}/></button></div>}
      {message&&<div className="banner" role="status">{message}<button className="iconbtn" onClick={()=>setMessage('')} aria-label="Dismiss status"><X size={16}/></button></div>}
      {job&&activeJobs.includes(job.state)&&<div className="job" role="status"><LoaderCircle className="spin" size={18}/>
        <div><strong>{job.message}</strong><progress max={100} value={job.progress||undefined}/></div><span>{seconds}s</span>
        <button className="btn ghost" onClick={()=>void api('/api/jobs/'+job.id+'/cancel','POST')}>Cancel</button></div>}

      {stage===0&&<div className="upload-layout">
        <section className="card upload-card">
          <div className="section-title"><div className="section-icon"><BookOpen size={21}/></div><div><h2>Source paper</h2><p>Upload a PDF to anchor the teaser in its original evidence.</p></div></div>
          <input ref={file} type="file" accept="application/pdf,.pdf" className="screen-reader"
            aria-label="Upload PDF" onChange={e=>void importPDF(e.target.files?.[0])}/>
          <div className={'drop '+(drag?'drag':'')} onDragOver={e=>{e.preventDefault();setDrag(true);}} onDragLeave={()=>setDrag(false)}
            onDrop={e=>{e.preventDefault();setDrag(false);void importPDF(e.dataTransfer.files[0]);}}>
            {p?<div className="uploaded"><div className="paper-thumb"><img alt="First page of source PDF" src={asset(p,p.paper.pages[0].asset)}/></div>
              <div><span className="pill green"><Check size={13}/> PDF ready</span><h3>{p.paper.title||p.prefs.title}</h3>
              <p>{p.paper.pages.length} pages · {p.paper.figures.length} figures and tables</p>
              <button className="btn ghost" onClick={()=>file.current?.click()} disabled={pending}>Replace PDF</button></div></div>:
              <><div className="upload-art" aria-hidden="true"><div className="art-sheet back"/><div className="art-sheet front"><FileText size={34}/></div><span><UploadCloud size={20}/></span></div>
              <h3>Drop your research paper here</h3><p>PDF only · up to 28 MB</p>
              <button className="btn purple" onClick={()=>file.current?.click()} disabled={pending}><UploadCloud size={17}/> Choose PDF</button></>}
          </div>
          {p&&config?.claude&&prefs.provider==='claude'&&!prefs.baseline&&
            <button className="btn purple" disabled={pending} onClick={()=>void act('auto_video')}>
              <WandSparkles size={17}/> Generate animated video
            </button>}
          <div className="sample"><span><FileText size={18}/><span><strong>Try a sample paper</strong><small>Denoising Diffusion Implicit Models</small></span></span>
            <button className="btn secondary" disabled={pending} onClick={()=>void importPDF(undefined,true)}>Use sample <ArrowRight size={15}/></button></div>
        </section>
        <section className="card settings"><div className="section-title"><div className="section-icon"><Clapperboard size={21}/></div><div><h2>Teaser settings</h2><p>Set the direction before storyboarding.</p></div></div>
          <div className="field"><span id="style-label">Visual style</span><div className="style-options" role="group" aria-labelledby="style-label">
            {styleOptions.map(option=><button type="button" key={option.name} className={'style-option '+(prefs.style===option.name?'selected':'')}
              aria-pressed={prefs.style===option.name} onClick={()=>prefsPatch({style:option.name})}>
              <img src={option.image} alt={`${option.name} sample video frame`}/>
              <strong>{option.name}</strong><small>{option.description}</small>
            </button>)}
          </div></div>
          <Field label="Project title"><input value={prefs.title} maxLength={180} placeholder="Use the title from the paper" onChange={e=>prefsPatch({title:e.target.value})}/></Field>
          <div className="field"><span id="duration-label">Target duration</span><div className="segments" role="group" aria-labelledby="duration-label">{[30,60,90].map(n=><button key={n} onClick={()=>prefsPatch({duration:n})} aria-pressed={prefs.duration===n}>{n} sec</button>)}</div></div>
          <p className="helper">Guided videos prioritize key claims. The 60s setting allows up to 80s for important results.</p>
          <Field label="Target audience"><select value={prefs.audience} onChange={e=>prefsPatch({audience:e.target.value})}>
            {['AI researchers','Interdisciplinary researchers','General audience'].map(x=><option key={x}>{x}</option>)}</select></Field>
          <Field label="Video layout"><select value={prefs.presentation||'classic'} onChange={e=>prefsPatch({presentation:e.target.value as Prefs['presentation']})}>
            <option value="guided">Adaptive visual story</option><option value="classic">Standard teaser</option></select></Field>
          <div className="toggleRow"><span><AudioLines size={16}/> Voice-over</span><button className="switch" role="switch" aria-label="Voice-over" aria-checked={prefs.narration}
            onClick={()=>prefsPatch({narration:!prefs.narration})}><span/></button></div>
          {prefs.narration&&<Field label="Narration tone"><select value={prefs.tone} onChange={e=>prefsPatch({tone:e.target.value})}>{['Clear and measured','Conversational','Energetic'].map(t=><option key={t}>{t}</option>)}</select></Field>}
          <Field label="Reasoning engine"><select value={prefs.provider} onChange={e=>prefsPatch({provider:e.target.value})}>
            <option value="claude">Claude Sonnet</option><option value="local">Local extractive · free</option><option value="qwen" disabled={!config?.qwen}>Qwen · local GPU</option></select></Field>
          {prefs.provider==='claude'&&config&&!config.claude&&<p className="helper">Set a server-side Claude key or select Local extractive. Upload and editing remain available.</p>}
          {prefs.provider==='claude'&&config?.claude&&<p className="helper">Generated requests send selected evidence to Claude. Upload, edits and video export are local.</p>}
          <label className="checkline"><input type="checkbox" checked={prefs.baseline} onChange={e=>prefsPatch({baseline:e.target.checked})}/> One-shot study baseline</label>
        </section>
      </div>}

      {stage===1&&p&&<div className="workspace two">
        <section className="card">
          <div className="panel-head"><h2><BookOpen size={17}/> Source paper</h2><div className="inline">
            <button className="iconbtn" aria-label="Previous page" disabled={page<=1} onClick={()=>setPage(page-1)}><ChevronLeft size={17}/></button>
            <span className="count">Page {page} / {p.paper.pages.length}</span>
            <button className="iconbtn" aria-label="Next page" disabled={page>=p.paper.pages.length} onClick={()=>setPage(page+1)}><ChevronRight size={17}/></button>
            <button className="iconbtn" aria-label="Zoom out" disabled={zoom<=.65} onClick={()=>setZoom(v=>v-.2)}><Minus size={16}/></button>
            <button className="iconbtn" aria-label="Zoom in" disabled={zoom>=2.2} onClick={()=>setZoom(v=>v+.2)}><Plus size={16}/></button>
          </div></div>
          <div className="pdfwell"><div className="pdfpage" style={{width:Math.round(zoom*100)+'%'}}>
            <img alt={`Source paper page ${page}`} src={asset(p,p.paper.pages[page-1]?.asset||p.paper.pages[0].asset)}/>
            {contribution?.evidence.page===page&&contribution.evidence.boxes.map(([x,y,w,h],i)=><mark key={i} style={{left:x*100+'%',top:y*100+'%',width:w*100+'%',height:h*100+'%'}}/>)}</div></div>
        </section>
        <section className="card contribution-panel"><div className="panel-head"><div><h2><ScanLine size={17}/> Contributions</h2><span className="muted">{providerLabel}</span></div>
          <button className="iconbtn" title="Add contribution" aria-label="Add contribution" disabled={pending} onClick={addContribution}><Plus size={20}/></button></div>
          <div className="panel-body">
            {p.contributions.length>0&&prefs.presentation==='guided'&&<div className="inline wrap">
              <button className="btn secondary" disabled={pending} onClick={()=>void act('fit_duration')}>Prioritize for {prefs.duration}s</button>
              <span className="helper">{selectedContributions.length} of {p.contributions.length} selected · Adjust with the checkboxes</span>
            </div>}
            {!p.contributions.length&&<div className="empty"><ScanLine size={29}/><h3>Find contributions in the paper</h3><p>Claude checks methods and results across the paper before planning the opening workflow. You can also add one with a source quotation.</p>
              <button className="btn purple" disabled={pending} onClick={()=>void act('extract')}><Sparkles size={16}/> Extract contributions</button></div>}
            <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={({active,over})=>reorder('contributions',String(active.id),over?String(over.id):undefined)}>
              <SortableContext items={p.contributions.map(c=>c.id)} strategy={verticalListSortingStrategy}>
                {p.contributions.map(c=><Sortable key={c.id} id={c.id}>{handle=>
                  <div className={'contribution '+(selected===c.id?'chosen':'')}>
                    <div className="rowtop">{handle}<input type="checkbox" aria-label={'Include '+c.title} checked={c.selected}
                        onChange={e=>editContribution(c.id,{selected:e.target.checked})}/><button className="plain contribution-title" onClick={()=>openContribution(c)}>{c.title}</button>
                      <button className="iconbtn danger" aria-label="Delete contribution" onClick={()=>local(x=>({...x,contributions:x.contributions.filter(a=>a.id!==c.id)}))}><Trash2 size={15}/></button></div>
                    <div className="tags">{p.priorities?.[c.id]&&<span className="pill" title={p.priorities[c.id].reason}>Priority {p.priorities[c.id].rank}</span>}<span className="pill">{c.source}</span><span className="pill neutral">{c.category}</span>
                    <button className={'pill '+(c.evidence.verified?'green':'warm')} onClick={()=>openContribution(c)}>Page {c.evidence.page} · {c.evidence.verified?'quote verified':'check quote'}</button></div>
                    {selected===c.id?<div className="editFields">
                      <Field label="Contribution title"><input maxLength={180} value={c.title} onChange={e=>editContribution(c.id,{title:e.target.value})}/></Field>
                      <Field label="Description"><textarea rows={3} maxLength={900} value={c.description} onChange={e=>editContribution(c.id,{description:e.target.value})}/></Field>
                      <div className="inline compact"><Field label="Evidence page"><input type="number" min={1} max={p.paper.pages.length} value={c.evidence.page}
                        onChange={e=>editContribution(c.id,{evidence:{...c.evidence,page:Math.max(1,Math.min(Number(e.target.value),p.paper.pages.length))}})}/></Field>
                      <Field label="Category"><select value={c.category} onChange={e=>editContribution(c.id,{category:e.target.value})}>{['method','finding','resource','problem'].map(o=><option key={o}>{o}</option>)}</select></Field></div>
                      <Field label="Evidence quotation"><textarea rows={3} maxLength={1100} value={c.evidence.quote}
                        onChange={e=>editContribution(c.id,{evidence:{...c.evidence,quote:e.target.value}})}/></Field>
                      <Field label="Suggested visualization"><input maxLength={300} value={c.visualization} onChange={e=>editContribution(c.id,{visualization:e.target.value})}/></Field>
                      <Field label="Associated figure"><select value={c.figures[0]||''} onChange={e=>editContribution(c.id,{figures:e.target.value?[e.target.value]:[]})}>
                        <option value="">None</option>{p.paper.figures.map(f=><option key={f.id} value={f.id}>{f.label} · p. {f.page}</option>)}</select></Field>
                      <label className="checkline"><input type="checkbox" checked={c.approved} disabled={!c.evidence.verified}
                        onChange={e=>editContribution(c.id,{approved:e.target.checked})}/> I verified this contribution</label>
                    </div>:<p>{c.description}</p>}
                  </div>}</Sortable>)}
              </SortableContext></DndContext>
            {p.contributions.length>0&&<div className="inline wrap">
              <button className="btn secondary" disabled={pending} onClick={()=>void act('more')}><Sparkles size={15}/> Find more contributions</button>
              <button className="btn ghost" disabled={pending} onClick={()=>void act('extract')}><ScanLine size={15}/> Re-extract suggestions</button>
            </div>}
            {p.contributions.length>0&&p.scenes.length>0&&<p className="helper">Re-extraction keeps approved and manually added contributions. Clips linked only to removed suggestions are removed.</p>}
          </div>
        </section>
      </div>}

      {stage===2&&p&&<div className="story-layout">
        <section className="card"><div className="panel-head clip-header"><h2><LayoutGrid size={17}/>{prefs.baseline?'Storyboard':'Contribution clips'} <span className="pill">{Math.round(duration)}s · target {prefs.duration}s</span></h2>
          <div className="inline wrap">
            {!prefs.baseline&&prefs.presentation==='guided'&&p.contributions.length>0&&p.scenes.length>0&&<button className="btn secondary" disabled={pending} onClick={()=>void act('fit_duration')}>Prioritize for {prefs.duration}s</button>}
            {p.scenes.length>0&&<button className="btn secondary" disabled={pending} onClick={()=>void act('generate_all')}><Video size={16}/>{prefs.baseline?'Generate all scenes':'Generate clips'}</button>}
            {!prefs.baseline&&p.scenes.length>0&&selectedContributions.length>0&&
              <button className="btn ghost" disabled={pending} onClick={()=>void act('contribution_layout')}>Sync contributions</button>}
            {!prefs.baseline&&<button className="btn secondary" onClick={()=>addScene()} disabled={pending}><Plus size={16}/> Add scene</button>}
          </div></div>
          {p.scenes.length===0?<div className="empty"><Clapperboard size={30}/><h3>{prefs.baseline?'Make a one-shot teaser':'Create a clip for each contribution'}</h3>
            <p>{prefs.baseline?'Use the paper and teaser settings in a single planning pass.':'In guided Claude mode, a paper overview comes first. Each selected contribution gets its own editable clip.'}</p>
            <button className="btn purple" disabled={pending} onClick={()=>void act(prefs.baseline?'baseline':'storyboard')}><WandSparkles size={17}/> Generate storyboard</button></div>:
          <>
          {!prefs.baseline&&selectedContributions.length>0&&coveredClips!==selectedContributions.length&&
            <div className="clip-coverage">{coveredClips} of {selectedContributions.length} selected contributions have a dedicated clip. Use Sync contributions to match them.</div>}
          <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={({active,over})=>reorder('scenes',String(active.id),over?String(over.id):undefined)}>
          <SortableContext items={p.scenes.map(s=>s.id)} strategy={horizontalListSortingStrategy}>
            <div className="scenes">{p.scenes.map((s,i)=>{
              const related=selectedContributions.find(c=>s.contribution_ids.includes(c.id));
              const figure=p.paper.figures.find(f=>f.id===s.figure);
              const rendered=p.renders[s.id];
              return <Sortable id={s.id} key={s.id}>{handle=><div className={'scene-card '+(scene?.id===s.id?'chosen':'')}>
                <button type="button" className="scene-thumb plain" aria-label={'Select clip '+s.title}
                  aria-pressed={scene?.id===s.id} onClick={()=>setSceneId(s.id)}>
                  <span>{i+1}</span>{figure?<img alt="" src={asset(p,figure.asset)}/>:<FilmIcon size={22}/>}
                  {rendered&&<SquarePlay className="clip-play" size={28}/>}
                </button>
                <div className="scene-card-foot">{!prefs.baseline&&handle}<button className="plain" onClick={()=>setSceneId(s.id)}>
                  <strong title={related?.title||s.title}>{related?.title||s.title}</strong>
                  <small>{s.formula?'Key equation · ':s.diagram?.source_figure==='paper-overview'?'Overview · ':''}{Number(s.duration.toFixed(2))}s · {rendered?'MP4 ready':pending?'Check generation status':'Preview only'}</small>
                </button></div>
                {rendered&&!prefs.baseline&&<a className="clip-download" href={asset(p,rendered.video)} download={`contribution-${i+1}.mp4`}
                  aria-label={'Download clip '+s.title}><ArrowDownToLine size={15}/> Download MP4</a>}
              </div>}</Sortable>;
            })}</div></SortableContext></DndContext></>}
        </section>
        {scene&&<div className="workspace two"><section className="card"><div className="panel-head"><h2><SquarePlay size={17}/>{prefs.baseline?'Teaser preview':'Selected clip'}</h2>
          {!prefs.baseline&&<span className={`pill ${p.renders[scene.id]?'green':'neutral'}`}>{p.renders[scene.id]?'Rendered MP4':scene.diagram||scene.guide||p.paper.figures.some(f=>f.id===scene.figure&&f.art)?'Animated figure preview':'Storyboard preview'}</span>}</div>
          <div className="panel-body">
            {scene.formula&&<div className="helper" title={scene.formula.evidence}>Key equation {scene.formula.number} · <a href={asset(p,p.paper.pages[scene.formula.page-1].asset)} target="_blank" rel="noreferrer">Check PDF page {scene.formula.page}</a></div>}
            {!prefs.baseline&&p.renders[scene.id]
              ? <video key={p.renders[scene.id].video} aria-label={'Rendered clip '+scene.title} controls playsInline preload="metadata" className="clip-player"
                  src={asset(p,p.renders[scene.id].video)}/>
              : preview(prefs.baseline?p.scenes:[scene])}
          </div></section>
          <section className="card"><div className="panel-head"><h2>{prefs.baseline?'Conversational revision':'Edit scene'}</h2>{!prefs.baseline&&<div className="inline">
            <button className="iconbtn" aria-label="Duplicate scene" onClick={()=>addScene(scene)}><Copy size={16}/></button>
            <button className="iconbtn danger" aria-label="Delete scene" onClick={()=>local(x=>({...x,scenes:x.scenes.filter(s=>s.id!==scene.id)}))}><Trash2 size={16}/></button></div>}</div>
            <div className="panel-body formstack">
              {!prefs.baseline&&<><Field label="Scene title"><input maxLength={160} value={scene.title} onChange={e=>editScene(scene.id,{title:e.target.value})}/></Field>
              {prefs.presentation==='guided'?<>
                <Field label="Subtitle"><input maxLength={160} value={scene.subtitle||''} onChange={e=>editScene(scene.id,{subtitle:e.target.value})}/></Field>
                <Field label="Takeaway below the figure (**bold** is highlighted)"><textarea rows={2} maxLength={240} value={scene.takeaway||''} onChange={e=>editScene(scene.id,{takeaway:e.target.value})}/></Field>
                <Field label="Black statement card before the clip (optional)"><input maxLength={180} value={scene.statement||''} onChange={e=>editScene(scene.id,{statement:e.target.value})}/></Field>
              </>:<Field label="On-screen text"><input maxLength={260} value={scene.text} onChange={e=>editScene(scene.id,{text:e.target.value})}/></Field>}
              <Field label="Narration"><textarea rows={3} maxLength={1100} value={scene.narration} onChange={e=>editScene(scene.id,{narration:e.target.value})}/></Field>
              <div className="inline compact"><Field label="Duration (seconds)"><input aria-label="Duration seconds" type="number" min={2} max={30} step={.1} value={scene.duration}
                onChange={e=>editScene(scene.id,{duration:Math.max(2,Math.min(30,Number(e.target.value)))})}/></Field>
                <Field label="Rendering backend"><select value={scene.backend} onChange={e=>editScene(scene.id,{backend:e.target.value})}>
                  <option value="science">Scientific animation</option><option value="wan">Generative video</option><option value="hybrid">Hybrid animation</option></select></Field></div>
              <div className="inline compact"><Field label="Figure"><select value={scene.figure||''} onChange={e=>editScene(scene.id,{figure:e.target.value||null,diagram:null,guide:null,motion:null})}>
                <option value="">None</option>{p.paper.figures.map(f=><option value={f.id} key={f.id}>{f.label} · p. {f.page}</option>)}</select></Field>
                <Field label="Scene style"><select value={scene.style||''} onChange={e=>editScene(scene.id,{style:e.target.value||null})}>
                  <option value="">Use project style</option>{['Academic Minimal','Editorial','Dark Technical'].map(f=><option key={f}>{f}</option>)}</select></Field></div>
              {scene.backend==='science'&&p.paper.figures.some(f=>f.id===scene.figure&&f.label.toLowerCase().startsWith('figure'))&&
                <div className="inline wrap">
                  <button className="btn secondary" disabled={pending||!config?.claude} onClick={()=>void act('animate_figure',scene.id)}>
                    <WandSparkles size={16}/>{scene.diagram?'Redesign diagram':'Redraw as diagram with Claude'}</button>
                  {scene.diagram&&<button className="btn ghost" disabled={pending} onClick={()=>editScene(scene.id,{diagram:null})}>Animate original figure</button>}
                </div>}
              <Field label="Scientific template"><select value={scene.animation.template}
                onChange={e=>editScene(scene.id,{animation:{...scene.animation,template:e.target.value,elements:[]}})}>
                {['title','problem','pipeline','architecture','comparison','results','process','figure','equation'].map(f=><option key={f}>{f}</option>)}</select></Field>
              <Field label="Animation instructions"><textarea rows={2} maxLength={700} value={scene.animation.instructions} onChange={e=>editScene(scene.id,{animation:{...scene.animation,instructions:e.target.value}})}/></Field>
              <div className="linked"><strong>Linked contributions</strong>{p.contributions.filter(c=>c.selected).map(c=><label className="checkline" key={c.id}><input type="checkbox"
                checked={scene.contribution_ids.includes(c.id)} onChange={e=>editScene(scene.id,{contribution_ids:e.target.checked?[...scene.contribution_ids,c.id]:scene.contribution_ids.filter(id=>id!==c.id)})}/>{c.title}</label>)}</div>
              {scene.backend!=='science'&&<><div className="pill warm">Illustrative imagery {config?.wan?'':'· GPU worker unavailable'}</div>
                <Field label="Wan generation prompt"><textarea value={scene.prompt} maxLength={900} onChange={e=>editScene(scene.id,{prompt:e.target.value})}/></Field>
                <div className="inline compact"><Field label="Seed"><input type="number" min={0} value={scene.seed} onChange={e=>editScene(scene.id,{seed:Math.max(0,Number(e.target.value))})}/></Field>
                  <Field label="Inference steps"><input type="number" min={4} max={60} value={scene.steps} onChange={e=>editScene(scene.id,{steps:Math.max(4,Math.min(60,Number(e.target.value)))})}/></Field></div>
                <div className="inline compact"><Field label="Frame count"><select value={scene.frames} onChange={e=>editScene(scene.id,{frames:Number(e.target.value)})}>
                  {[9,17,33,49,81,121].map(n=><option key={n}>{n}</option>)}</select></Field><Field label="Resolution"><select value={scene.size}
                    onChange={e=>editScene(scene.id,{size:e.target.value})}><option>1280*704</option><option>704*1280</option></select></Field></div></>}
              <button className="btn secondary" disabled={pending||scene.backend!=='science'&&!config?.wan} onClick={()=>void act('render',scene.id)}><Video size={16}/> Generate selected scene</button></>}
              <Field label={prefs.baseline?'Revise the entire teaser':'Request a scene revision'}><textarea rows={2} value={patch} maxLength={1500}
                placeholder={prefs.baseline?'Make the overall teaser more concise.':'Shorten this scene to six seconds.'} onChange={e=>setPatch(e.target.value)}/></Field>
              <div className="inline"><button className="btn purple" disabled={pending||!patch.trim()}
                onClick={()=>void act(prefs.baseline?'baseline_revision':'revise',prefs.baseline?undefined:scene.id,patch)}><WandSparkles size={16}/> Revise {prefs.baseline?'teaser':'scene'}</button>
                {!prefs.baseline&&p.versions[scene.id]?.length>0&&<button className="btn ghost" disabled={pending}
                  onClick={()=>void restore(scene.id,p.versions[scene.id].length-1)}>Restore previous version</button>}</div>
            </div>
          </section>
        </div>}
      </div>}

      {stage===3&&p&&<div className="workspace review"><section className="card"><div className="panel-head"><h2><SquarePlay size={17}/> Video preview</h2>
        <span className="pill">{Math.round(duration)} seconds</span></div><div className="panel-body">
        {p.scenes.length?preview(p.scenes,true):<div className="empty"><Clapperboard size={28}/><p>Generate a storyboard to preview it here.</p></div>}
        {p.scenes.length>0&&<div className="timeline" aria-label="Scene timeline">{timeline.map(({scene:s,start,overlap},i)=><button key={s.id} style={{flex:s.duration}}
          title={'title' in s?s.title:'Paper title'} onClick={()=>{if('title' in s)setSceneId(s.id);player.current?.seekTo(start+overlap);}}>
          <strong>{'title' in s?String(i+(prefs.presentation==='guided'?0:1)).padStart(2,'0'):'Intro'}</strong><small>{Number(s.duration.toFixed(2))}s</small></button>)}</div>}
        {scene&&<div className="review-narration"><h3>{scene.title}</h3><p>{scene.narration}</p><div className="inline">
        <button className="btn secondary" disabled={pending} onClick={()=>next(2)}>Edit scene <ArrowRight size={15}/></button>
        {!prefs.baseline&&<button className="btn ghost" disabled={pending||!prefs.narration} onClick={()=>void act('narrate')}>Generate voice preview</button>}</div>
        {p.audio?.[scene.id]&&<audio controls src={asset(p,p.audio[scene.id])}/>}
        {!prefs.baseline&&<Field label="Request a scene revision"><textarea value={patch} rows={2} maxLength={1500} placeholder="Clarify this part of the method." onChange={e=>setPatch(e.target.value)}/></Field>}
        {!prefs.baseline&&<button className="btn secondary" disabled={pending||!patch.trim()} onClick={()=>void act('revise',scene.id,patch)}><WandSparkles size={16}/> Revise selected scene</button>}
        </div>}
      </div></section>
      <section className="card"><div className="panel-head"><h2><ClipboardCheck size={17}/> Contribution coverage</h2></div>
        <div className="panel-body"><div className="coverage">
          {p.contributions.filter(c=>c.selected).map(c=>{const matches=p.scenes.filter(s=>s.contribution_ids.includes(c.id));return <div key={c.id}>
            <strong>{c.title}</strong><p>{matches.length?matches.map(s=>s.title).join(' · '):'No scene assigned'}</p>
            <blockquote>{c.evidence.quote} <small>Page {c.evidence.page}</small></blockquote>
            <label className="checkline"><input type="checkbox" checked={c.approved} disabled={!c.evidence.verified}
              onChange={e=>editContribution(c.id,{approved:e.target.checked})}/> I verified this contribution</label>
          </div>;})}
        </div><button className="btn secondary" disabled={pending} onClick={()=>void act('consistency')}><ScanLine size={16}/> Check consistency</button>
        <ul className="findings">{p.consistency.map((s,i)=><li key={i}>{s}</li>)}</ul></div>
      </section></div>}

      {stage===4&&p&&<div className="workspace two">
        <section className="card"><div className="panel-head"><h2><ArrowDownToLine size={17}/> Video & captions</h2></div>
          <div className="panel-body formstack">
            {p.export?<><video controls width="100%" src={asset(p,p.export.video)}/>{p.export.note&&<p className="helper">{p.export.note}</p>}
              <div className="inline wrap"><a className="btn purple" download href={asset(p,p.export.video)}><ArrowDownToLine size={16}/> Download MP4</a>
              <a className="btn secondary" download href={asset(p,p.export.captions)}>Captions (SRT)</a>
              <a className="btn secondary" download href={asset(p,p.export.storyboard)}>Storyboard JSON</a></div>
              <button className="btn ghost" onClick={()=>{void api(endpoint(p,'/events'),'POST',{event:'export_accept',stage:4,detail:'accepted'});setMessage('Output acceptance recorded.');}}>Accept final output</button></>:
              <div className="empty"><FilmIcon size={31}/><h3>Render the final MP4</h3><p>1920 × 1080 · 30 fps · H.264 {prefs.narration?'· optional AAC narration':''}</p>
              <button className="btn purple" disabled={pending||!p.scenes.length} onClick={()=>void act('export')}><Video size={17}/> Render MP4</button></div>}
            <a className="btn ghost" download href={endpoint(p,'/study.csv')}><Database size={15}/> Export study logs</a>
          </div></section>
        <section className="card"><div className="panel-head"><h2><FileText size={17}/> LinkedIn post</h2></div>
          <div className="panel-body formstack">{p.social?<><Field label="Editable post"><textarea rows={10} maxLength={3600} value={p.social.post}
              onChange={e=>local(x=>({...x,social:{...x.social!,post:e.target.value}}))}/></Field>
              <Field label="Short summary"><textarea rows={3} maxLength={900} value={p.social.summary} onChange={e=>local(x=>({...x,social:{...x.social!,summary:e.target.value}}))}/></Field>
              <div className="tags">{p.social.hashtags.map(t=><span key={t} className="pill">{t}</span>)}</div>
              <div className="inline"><button className="btn purple" onClick={()=>void navigator.clipboard.writeText(p.social!.post).then(()=>setMessage('LinkedIn post copied.')).catch(()=>setError('Clipboard is unavailable. Select and copy the text.'))}><Copy size={16}/> Copy post</button>
              <button className="btn secondary" disabled={pending} onClick={()=>void act('social')}>Regenerate copy</button></div></>:
              <div className="empty"><FileText size={27}/><h3>Draft a research post</h3><p>Copy is based on verified contributions that appear in the video.</p>
                <button className="btn secondary" disabled={pending||!p.scenes.length} onClick={()=>void act('social')}><Sparkles size={16}/> Generate LinkedIn post</button></div>}</div></section>
      </div>}

      <footer className="footer">{stage>0?<button className="btn ghost" disabled={pending} onClick={()=>next(stage-1)}><ArrowLeft size={17}/> Back</button>:<span/>}
        {stage<4&&<button className="btn purple" disabled={!p||pending}
          onClick={()=>next(stage===0&&p?.prefs.baseline?2:stage+1)}>{stage===0?'Continue to '+(p?.prefs.baseline?'Storyboard':'Contributions'):stage===1?'Continue to Storyboard':stage===2?'Continue to Review':'Continue to Export'} <ArrowRight size={17}/></button>}
      </footer>
    </main>
  </div>;
}
