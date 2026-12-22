import React from 'react';
import {AbsoluteFill, Img, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import katex from 'katex';

const colors={
  'Academic Minimal':{background:'#eef2f9',ink:'#172540',accent:'#3858a6',muted:'#4f6080',panel:'#fcfdff',line:'#d7e1f3',chip:'#e6edfa'},
  'Editorial':{background:'#f6f0e6',ink:'#312522',accent:'#9b493d',muted:'#6c5350',panel:'#fffaf0',line:'#e7d6c6',chip:'#f3e3d8'},
  'Dark Technical':{background:'#101829',ink:'#f4f7ff',accent:'#a6beff',muted:'#b0c2e5',panel:'#1c2940',line:'#354964',chip:'#263c5c'},
};
const clamp={extrapolateLeft:'clamp',extrapolateRight:'clamp'};
const trim=(text,max)=>text?.length>max?text.slice(0,max-1).trimEnd()+'…':text;
const limitLines=(count)=>({display:'-webkit-box',WebkitBoxOrient:'vertical',WebkitLineClamp:count,overflow:'hidden'});

function formula(text){
  return katex.renderToString(text,{throwOnError:false,trust:false});
}

function Steps({animation,p,tokens,caption}) {
  const elements=animation?.elements||[];
  const mode=animation?.template;
  const named=elements.filter(item=>['text','node','rectangle','circle','math'].includes(item.type)&&item.text?.trim());
  const math=named.find(item=>item.type==='math');
  const blocks=named.filter(item=>item.type!=='math').slice(0,3);
  const sequence=mode==='process'||mode==='pipeline'||mode==='architecture';
  const equation=mode==='equation';
  const heading=equation?'Update rule':sequence?'How it works':mode==='comparison'?'Comparison':'Research takeaway';
  return <div style={{height:'100%',display:'flex',flexDirection:'column',justifyContent:'center',gap:29,padding:'53px 48px'}}>
    <div style={{fontSize:29,fontWeight:720,color:tokens.accent}}>{heading}</div>
    {math&&<div style={{fontSize:47,...limitLines(2)}} dangerouslySetInnerHTML={{__html:formula(trim(math.text,130))}}/>}
    {blocks.length>0&&<div style={{display:'flex',alignItems:'stretch',gap:12,marginTop:4}}>
      {blocks.map((item,index)=>{
        const visible=interpolate(p,[.04+index*.14,.18+index*.14],[.35,1],clamp);
        return <React.Fragment key={index}>
          {index>0&&(sequence||equation)&&<div aria-hidden="true" style={{alignSelf:'center',fontSize:34,color:tokens.accent}}>{equation?'+':'→'}</div>}
          <div style={{flex:'1 1 0',minWidth:0,borderRadius:23,border:`2px solid ${tokens.line}`,background:tokens.chip,
            padding:'26px 21px',minHeight:142,display:'flex',alignItems:'center',justifyContent:'center',textAlign:'center',
            opacity:visible,fontSize:blocks.length>2?28:34,fontWeight:730,overflow:'hidden'}}>
            <span style={limitLines(4)}>{trim(item.text,82)}</span>
          </div>
        </React.Fragment>;
      })}
    </div>}
    {blocks.length===0&&!math&&<div style={{fontSize:38,lineHeight:1.2,fontWeight:680,...limitLines(5)}}>{trim(caption,245)}</div>}
  </div>;
}

function EvidenceFigure({scene,p,tokens}) {
  const progress=interpolate(p,[0,.38],[0,1],clamp);
  const cues=[...new Set((scene.animation?.elements||[])
    .filter(item=>item.type==='text'&&item.text?.trim()&&item.text.trim().length<=96)
    .map(item=>item.text.trim()))].slice(0,3);
  return <>
    <div style={{height:64,display:'flex',alignItems:'center',padding:'0 33px',justifyContent:'space-between',fontSize:25,borderBottom:`1px solid ${tokens.line}`,flexShrink:0}}>
      <strong>{scene.presentation.figureLabel}</strong>
      <span style={{color:tokens.muted}}>Paper · p. {scene.presentation.figurePage}</span>
    </div>
    <div style={{flex:1,minHeight:0,display:'flex',background:'white',alignItems:'center',justifyContent:'center',overflow:'hidden',padding:17}}>
      <Img src={scene.figureUrl} alt={scene.presentation.figureLabel}
        style={{display:'block',width:'100%',height:'100%',objectFit:'contain',transform:`scale(${.965+progress*.035})`,opacity:.82+progress*.18}}/>
    </div>
    {cues.length>0&&<div style={{display:'flex',alignItems:'center',gap:13,borderTop:`1px solid ${tokens.line}`,
      minHeight:79,padding:'12px 24px',flexShrink:0}}>
      {cues.map((cue,i)=>{const opacity=interpolate(p,[.08+i*.13,.25+i*.13],[.24,1],clamp);
        return <div key={cue} style={{flex:'1 1 0',minWidth:0,color:tokens.ink,opacity,fontSize:23,fontWeight:680,
          lineHeight:1.13,background:tokens.chip,padding:'10px 15px',borderRadius:12,textAlign:'center',...limitLines(2)}}>{cue}</div>;
      })}
    </div>}
  </>;
}

function captionAt(text,phase){
  const words=text?.trim().split(/\s+/).filter(Boolean)||[];
  if(words.length===0)return '';
  const count=Math.ceil(words.length/17);
  const part=Math.min(count-1,Math.floor(phase*count));
  const start=Math.round(part*words.length/count);
  const end=Math.round((part+1)*words.length/count);
  return words.slice(start,end).join(' ');
}

export default function ContributionScene({scene,style,paperTitle,captions}) {
  const frame=useCurrentFrame();
  const {fps}=useVideoConfig();
  const phase=Math.max(0,Math.min(1,frame/(fps*scene.duration)));
  const tokens=colors[scene.style||style]||colors['Academic Minimal'];
  const {index,total,evidencePage,contributionTitle,figureLabel}=scene.presentation;
  const headline=trim(scene.title||contributionTitle,148);
  const take=trim(scene.text,210);
  const showTake=take&&take.toLowerCase()!==headline?.toLowerCase();
  const caption=captionAt(scene.narration,phase);
  const showCaption=captions&&caption;
  const reveal=interpolate(frame,[0,12],[.92,1],clamp);
  return <AbsoluteFill style={{background:tokens.background,color:tokens.ink,fontFamily:'Arial, Helvetica, sans-serif',
    padding:'78px 83px 52px',boxSizing:'border-box',display:'flex',flexDirection:'column'}}>
    <div style={{height:61,flexShrink:0,display:'flex',alignItems:'flex-start',justifyContent:'space-between',gap:20,color:tokens.muted,fontSize:27}}>
      <span style={{fontWeight:720,...limitLines(1)}}>{trim(paperTitle||'PaperMotion',100)}</span>
      <span style={{flexShrink:0,fontWeight:760,color:tokens.accent}}>Contribution {String(index).padStart(2,'0')} / {String(total).padStart(2,'0')}</span>
    </div>
    <div style={{display:'flex',flex:1,minHeight:0,gap:54,paddingTop:25,paddingBottom:28,opacity:reveal}}>
      <div style={{width:563,flexShrink:0,display:'flex',flexDirection:'column',justifyContent:'center',alignItems:'flex-start'}}>
        <div aria-hidden="true" style={{width:70,height:6,background:tokens.accent,borderRadius:5,marginBottom:32}}/>
        <div style={{letterSpacing:-2.1,lineHeight:1.05,fontWeight:780,fontSize:headline?.length>80?56:69,...limitLines(4)}}>{headline}</div>
        {showTake&&<div style={{fontSize:37,lineHeight:1.23,fontWeight:500,color:tokens.muted,marginTop:26,...limitLines(4)}}>{take}</div>}
        {evidencePage&&<div style={{fontSize:25,lineHeight:1.1,fontWeight:675,color:tokens.accent,marginTop:30,background:tokens.chip,
          borderRadius:100,padding:'12px 21px'}}>Source · p. {evidencePage}</div>}
      </div>
      <div style={{flex:1,minWidth:0,display:'flex',flexDirection:'column',background:tokens.panel,borderRadius:27,
        border:`2px solid ${tokens.line}`,overflow:'hidden',boxShadow:'0 22px 55px rgba(28,46,83,0.10)'}}>
        {scene.figureUrl&&figureLabel?<EvidenceFigure scene={scene} p={phase} tokens={tokens}/>:
          <Steps animation={scene.animation} p={phase} tokens={tokens} caption={scene.narration||take||headline}/>}
      </div>
    </div>
    <div style={{height:89,flexShrink:0,display:'flex',alignItems:'center',justifyContent:'center'}}>
      {showCaption&&<div style={{background:'#19243ae8',borderRadius:13,color:'white',fontSize:31,lineHeight:1.17,
        padding:'12px 23px',maxWidth:1490,textAlign:'center',...limitLines(2)}}>{caption}</div>}
    </div>
    <div aria-hidden="true" style={{height:4,background:tokens.line,borderRadius:4,overflow:'hidden'}}>
      <div style={{width:`${phase*100}%`,height:'100%',background:tokens.accent}}/>
    </div>
  </AbsoluteFill>;
}
