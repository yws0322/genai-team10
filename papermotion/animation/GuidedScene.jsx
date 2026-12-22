import KeyEquation from './KeyEquation.jsx';
import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {AnimatedGraph, Workflow} from './FigureReconstruction.jsx';
import FigureMotion, {StillFigure, useArt, useArts} from './FigureMotion.jsx';
import {statementFrames} from './timeline.js';
import {Math as Equation, MathText} from './GuidedMath.jsx';
import './guided.css';

const palettes={
  'Academic Minimal':{bg:'#fdfdfd',panel:'#ffffff',ink:'#17171c',muted:'#6b6b76',line:'#e6e4ee',
    accent:'#6d28d9',mark:'#6d28d9',onAccent:'#fff',glow:'#f0703a',spot:'#f1eafd',ghost:'#f7f5fb',skip:'#0f766e',dependency:'#77738a',
    brand:'linear-gradient(95deg,#4f7cff 0%,#8b5cf6 48%,#f0506e 100%)',soft:'#c4a5ff'},
  Editorial:{bg:'#fbf7f1',panel:'#fffdfa',ink:'#2b2220',muted:'#74655d',line:'#eadccf',
    accent:'#a13d2b',mark:'#a13d2b',onAccent:'#fff',glow:'#d97a2b',spot:'#ffebdf',ghost:'#f7ece4',skip:'#416e55',dependency:'#8d7264',
    brand:'linear-gradient(95deg,#f4a259 0%,#e4572e 55%,#b5386b 100%)',soft:'#ffbd94'},
  'Dark Technical':{bg:'#11192a',panel:'#1a273d',ink:'#f4f7ff',muted:'#a9b9d6',line:'#3a4e71',
    accent:'#9dbbff',mark:'#2f62d9',onAccent:'#11192a',glow:'#ff9d4d',spot:'#263e66',ghost:'#233551',skip:'#7ad5ce',dependency:'#a2b2d2',
    brand:'linear-gradient(95deg,#5eead4 0%,#60a5fa 50%,#a78bfa 100%)',soft:'#9dbbff'},
};
const black='#08080b';
const clamp={extrapolateLeft:'clamp',extrapolateRight:'clamp'};
const fade=(p,at,width=.045)=>interpolate(p,[at,at+width],[0,1],clamp);
const fontFamily='"PaperMotion Inter Tight", "Inter", sans-serif';

const rise=(now,at,length=.55,distance=18)=>{
  const e=interpolate(now,[at,at+length],[0,1],{...clamp,easing:Easing.out(Easing.cubic)});
  return {opacity:e,transform:`translateY(${(1-e)*distance}px)`};
};
const brandStyle=t=>({backgroundImage:t.brand,WebkitBackgroundClip:'text',backgroundClip:'text',color:'transparent',WebkitTextFillColor:'transparent',
  paddingBottom:'.12em',marginBottom:'-.12em'});

// "Inversion-Free" stays on one line.
const Words=({text})=>/[$\\_^]/.test(text)?<MathText text={text}/>:text.split(/(\S+-\S+)/).map((part,i)=>i%2&&!part.includes('$')&&part.length<26?<span key={i} style={{whiteSpace:'nowrap'}}><MathText text={part}/></span>:<MathText key={i} text={part}/>);

// "**84%** lower latency": the marked words are emphasized and their numbers count up.
function Marked({text,count=1,mark}) {
  return <>{text.split('**').map((part,i)=>{
    if(i%2===0)return <Words key={i} text={part}/>;
    const number=part.match(/\d[\d,]*(?:\.\d+)?/);
    if(!number||count>=1||/[$\\_^=≈≤≥α-ωΑ-Ω]/u.test(part))return <span key={i} style={mark(part)}><Words text={part}/></span>;
    const digits=(number[0].split('.')[1]||'').length;
    const value=(Number(number[0].replace(/,/g,''))*count).toFixed(digits);
    const shown=number[0].includes(',')?Number(value).toLocaleString('en-US',{minimumFractionDigits:digits}):value;
    // The final text keeps its place so that the line does not move while the number runs.
    return <span key={i} style={{...mark(part),position:'relative',display:'inline-block',whiteSpace:'nowrap'}}>
      <span style={{visibility:'hidden'}}>{part}</span>
      <span style={{position:'absolute',left:0,right:0,top:0,textAlign:'center'}}>{part.replace(number[0],shown)}</span></span>;
  })}</>;
}

function Opening({scene,name,title,authors,now,seconds,leave,t}) {
  const arts=useArts(scene.backdrop,scene.backdropUrls);
  const brand=name||title;
  const line=name?title.replace(new RegExp('^'+name.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'\\s*:\\s*','i'),''):'';
  const size=brand.length<=8?250:brand.length<=14?200:brand.length<=24?150:brand.length<=48?112:brand.length<=80?92:76;
  return <AbsoluteFill style={{background:black,color:'#fff',fontFamily,overflow:'hidden'}}>
    <div style={{position:'absolute',inset:-120,willChange:'transform',opacity:interpolate(now,[0,1.2],[0,.5],clamp),
      transform:`rotate(-5deg) scale(${1.06+now/seconds*.07}) translateX(${-now*9}px)`}}>
      {/* Twelve tiles of the film's own figures, as if seen in the dark. */}
      <div style={{display:'grid',gridTemplateColumns:'repeat(4,1fr)',gridTemplateRows:'repeat(3,1fr)',gap:34,width:'100%',height:'100%',
        filter:'invert(1) hue-rotate(180deg)'}}>
        {arts.length>0&&Array.from({length:12},(_,i)=><div key={i} style={{background:'#f0eff3',borderRadius:22,overflow:'hidden',display:'flex',alignItems:'center',justifyContent:'center',padding:16}}>
          <StillFigure art={arts[(i+Math.floor(i/4))%arts.length]} uid={`bg${i}`}/></div>)}
      </div>
    </div>
    <AbsoluteFill style={{background:'radial-gradient(ellipse 72% 62% at 50% 50%,rgba(8,8,11,.93) 0%,rgba(8,8,11,.74) 55%,rgba(8,8,11,.35) 100%)'}}/>
    <AbsoluteFill style={{alignItems:'center',justifyContent:'center',textAlign:'center',padding:'0 150px',opacity:leave}}>
      <h1 style={{margin:0,fontSize:size,lineHeight:1.06,fontWeight:780,letterSpacing:'-.025em',textWrap:'balance',...brandStyle(t),...rise(now,.35,.9,34)}}>{brand}</h1>
      {line&&<div style={{fontSize:line.length>64?46:54,lineHeight:1.25,fontWeight:500,marginTop:34,maxWidth:1420,textWrap:'balance',...rise(now,1,.8)}}><Words text={line}/></div>}
      {authors&&<div style={{fontSize:31,lineHeight:1.4,fontWeight:450,color:'#a6a5b3',marginTop:38,maxWidth:1400,textWrap:'balance',...rise(now,1.5,.8)}}>{authors}</div>}
    </AbsoluteFill>
  </AbsoluteFill>;
}

function Statement({text,name,now,seconds,t}) {
  const size=text.length>84?74:text.length>56?86:100;
  const mark=part=>name&&part.toLowerCase()===name.toLowerCase()?brandStyle(t):{color:t.soft};
  return <AbsoluteFill style={{background:black,color:'#fff',fontFamily,alignItems:'center',justifyContent:'center',textAlign:'center',padding:'0 190px',
    opacity:interpolate(now,[seconds-.4,seconds],[1,0],clamp)}}>
    <div style={{fontSize:size,lineHeight:1.24,fontWeight:640,letterSpacing:'-.015em',textWrap:'balance',...rise(now,.35,.6,26)}}><Marked text={text} mark={mark}/></div>
  </AbsoluteFill>;
}

function StageNote({beats,p,t}) {
  // One short line that follows the action. Long sentences stay in the narration.
  const beat=beats.findLast(item=>p>=item.at);
  if(!beat||beat.text.length>64)return null;
  return <div data-stage-note style={{fontSize:34,fontWeight:640,color:t.accent,opacity:fade(p,beat.at),height:44}}><MathText text={beat.text}/></div>;
}

function CompactTable({table,active,p,t}) {
  const focus=new Set(active?.rows);
  const highlight=active?fade(p,active.at,.055):0;
  const cell={padding:'23px 34px',textAlign:'left',borderBottom:`2px solid ${t.line}`,lineHeight:1.15};
  return <table aria-label="Simplified paper table" style={{borderCollapse:'collapse',width:'94%',fontSize:37,
    fontVariantNumeric:'tabular-nums',background:t.panel,opacity:fade(p,0,.065)}}>
    <thead><tr>{table.columns.map((name,i)=><th key={i} scope="col" style={{...cell,color:t.muted,fontSize:29,fontWeight:690}}><MathText text={name}/></th>)}</tr></thead>
    <tbody>{table.rows.map((row,i)=><tr key={i} style={{position:'relative'}}>
      {row.map((value,j)=><td key={j} style={{...cell,background:focus.has(i)?`color-mix(in srgb, ${t.spot} ${highlight*100}%, ${t.panel})`:undefined,
        fontWeight:focus.has(i)?720:520,opacity:focus.size&&!focus.has(i)?1-highlight*.31:1}}><MathText text={value}/></td>)}
    </tr>)}</tbody>
  </table>;
}

function EquationCards({animation,p,t,scene}) {
  const items=(animation?.elements||[]).filter(item=>['math','text','node','rectangle','circle'].includes(item.type)&&item.text?.trim());
  const math=items.filter(item=>item.type==='math');
  const cards=(math.length?math:items).slice(0,4);
  if(!cards.length)cards.push({type:'text',text:scene.text||scene.title,start:0});
  const sequence=['process','pipeline','architecture'].includes(animation?.template);
  const comparison=animation?.template==='comparison'&&cards.length===2;
  return <div style={{width:'100%',display:'flex',alignItems:'stretch',justifyContent:'center',gap:22}}>
    {cards.map((item,i)=>{
      const show=fade(p,item.start||0,.075);
      const label=item.type==='math'&&items.find(e=>e.type==='text'&&e.start===item.start)?.text;
      return <React.Fragment key={i}>{i>0&&sequence&&<div aria-hidden="true" style={{alignSelf:'center',fontSize:46,color:t.accent}}>→</div>}
        {i>0&&comparison&&<div aria-hidden="true" style={{alignSelf:'center',fontSize:30,fontWeight:750,color:t.accent}}>VS</div>}
        <div style={{flex:'1 1 0',minWidth:0,boxSizing:'border-box',minHeight:245,padding:'31px 24px',
        background:t.panel,border:`2px solid ${t.line}`,borderRadius:22,display:'flex',flexDirection:'column',
        alignItems:'center',justifyContent:'center',textAlign:'center',color:t.ink,opacity:show,transform:`translateY(${(1-show)*12}px)`}}>
        <div style={{fontSize:cards.length>1?45:54,fontWeight:650}}>
          {item.type==='math'?<Equation value={item.text} display/>:<MathText text={item.text}/>}
        </div>
        {label&&<div style={{fontSize:29,color:t.muted,fontWeight:565,marginTop:12}}><MathText text={label}/></div>}
      </div></React.Fragment>;
    })}
  </div>;
}

// Without a figure the key number, or the claim itself, is the picture.
function KeyMessage({scene,now,t}) {
  const marked=(scene.takeaway||'').split('**').filter((_,i)=>i%2);
  const number=marked.find(part=>/\d/.test(part)&&part.length<=22);
  const text=number||marked[0]||scene.title;
  return <div style={{fontSize:number?260:130,lineHeight:1.1,fontWeight:780,letterSpacing:'-.03em',textAlign:'center',textWrap:'balance',maxWidth:1500,
    ...brandStyle(t),...rise(now,.5,.8,30)}}><Marked text={`**${text}**`} mark={()=>({})} count={interpolate(now,[.6,1.9],[0,1],{...clamp,easing:Easing.out(Easing.cubic)})}/></div>;
}

function Slide({scene,name,now,seconds,t,art}) {
  const p=now/seconds;
  const heading=scene.title||scene.presentation?.contributionTitle||'';
  const beats=scene.diagram?.beats||scene.guide?.beats||[];
  const active=beats.findLast(beat=>p>=beat.at);
  const rebuilt=!scene.diagram&&!scene.guide?.table&&art?.elements?.length>0;
  const loading=!rebuilt&&!scene.diagram&&!scene.guide?.table&&scene.figureArtUrl&&!art;
  const drawn=scene.animation?.elements?.some(e=>e.text?.trim());
  const takeaway=scene.takeaway||'';
  const length=takeaway.replaceAll('**','').length;
  const titleSize=heading.length>76?50:heading.length>50?58:70;
  const titleLines=heading.length*titleSize*.5>1700?2:1;
  const noteSize=length>150?38:length>90?42:46;
  const noteLines=Math.max(1,Math.ceil((length+(scene.tag?.length||0))*noteSize*.49/1560));
  const head=58+titleLines*titleSize*1.12+(scene.subtitle?62:0)+26;
  const foot=takeaway?noteLines*noteSize*1.34+78:50;
  const stageHeight=Math.round(1080-head-foot);
  const noteAt=scene.formula?seconds*.76:Math.min(seconds*.3,3);
  const workflow=scene.diagram?.source_figure==="paper-overview";
  const visual=scene.formula?<KeyEquation scene={scene} p={p} t={t}/>:workflow?<Workflow diagram={scene.diagram} p={p} t={t}/>:scene.diagram?<AnimatedGraph diagram={scene.diagram} p={p} t={t} uid={scene.id} guided/>
    :scene.guide?.table?<CompactTable table={scene.guide.table} active={active} p={p} t={t}/>
    :rebuilt?<FigureMotion art={art} motion={scene.motion} marks={`${takeaway} ${heading}`} now={now-.35} seconds={seconds-.35} uid={scene.id} width={1800} height={stageHeight} t={t}/>
    :loading?null
    :drawn?<EquationCards animation={scene.animation} p={p} t={t} scene={scene}/>
    :<KeyMessage scene={scene} now={now} t={t}/>;
  const brand=name&&heading.toLowerCase().includes(name.toLowerCase())&&heading.length<=Math.max(name.length+4,40);
  return <AbsoluteFill style={{background:t.bg,color:t.ink,fontFamily}}>
    <div style={{position:'absolute',left:60,right:60,top:58,textAlign:'center'}}>
      <h1 style={{fontSize:titleSize,lineHeight:1.12,fontWeight:740,letterSpacing:'-.018em',margin:0,textWrap:'balance',color:brand?t.accent:t.ink,...rise(now,0)}}>
        <Words text={heading}/></h1>
      {scene.subtitle&&<div style={{fontSize:scene.subtitle.length>96?31:36,lineHeight:'46px',marginTop:16,color:t.muted,fontWeight:480,whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis',...rise(now,.2)}}>
        <Marked text={scene.subtitle} mark={()=>({color:t.ink,fontWeight:720})}/></div>}
    </div>
    <div style={{position:'absolute',left:60,width:1800,top:head,height:stageHeight,display:'flex',flexDirection:'column',alignItems:'center',justifyContent:'center'}}>
      {!workflow&&!rebuilt&&!takeaway&&<StageNote beats={beats} p={p} t={t}/>}{visual}</div>
    {takeaway&&<div data-takeaway style={{position:'absolute',left:170,right:170,bottom:46,textAlign:'center',fontSize:noteSize,lineHeight:1.34,fontWeight:520,textWrap:'balance',...rise(now,noteAt,.6)}}>
      {scene.tag&&<span style={{display:'inline-block',verticalAlign:'middle',border:`2px solid ${t.line}`,borderRadius:10,padding:'3px 14px',marginRight:20,
        fontSize:24,lineHeight:1.4,fontWeight:700,letterSpacing:'.06em',color:t.muted,textTransform:'uppercase'}}>{scene.tag}</span>}
      <Marked text={takeaway} count={interpolate(now,[noteAt+.1,noteAt+1.2],[0,1],{...clamp,easing:Easing.out(Easing.cubic)})} mark={()=>({color:t.accent,fontWeight:760})}/></div>}
  </AbsoluteFill>;
}

export default function GuidedScene({scene,paperName='',paperTitle,paperAuthors,style}) {
  const frame=useCurrentFrame();
  const {fps}=useVideoConfig();
  const art=useArt(scene);
  const now=frame/fps;
  const t=palettes[scene.style||style]||palettes['Academic Minimal'];
  const leave=scene.ending?1:interpolate(now,[scene.duration-.62,scene.duration-.3],[1,0],clamp);
  if(scene.intro)return <Opening scene={scene} name={paperName} title={paperTitle||scene.title||''} authors={paperAuthors} now={now} seconds={scene.duration} leave={leave} t={t}/>;
  // The black card is part of the clip it introduces, so the clip can be moved or rendered alone.
  const lead=scene.statement?Math.min(statementFrames/fps,scene.duration*.4):0;
  return <AbsoluteFill style={{background:t.bg}}>
    {now>=lead-.4&&<AbsoluteFill style={{opacity:leave}}><Slide scene={scene} name={paperName} now={now-lead+(lead?.3:-.25)} seconds={scene.duration-lead+(lead?.3:-.25)} t={t} art={art}/></AbsoluteFill>}
    {now<lead&&<Statement text={scene.statement} name={paperName} now={now} seconds={lead} t={t}/>}
  </AbsoluteFill>;
}
