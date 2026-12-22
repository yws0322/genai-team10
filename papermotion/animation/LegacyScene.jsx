import React from 'react';
import {AbsoluteFill, Img, useCurrentFrame, useVideoConfig, Sequence, Loop, OffthreadVideo, interpolate} from 'remotion';
import katex from 'katex';
import ContributionScene from './ContributionScene.jsx';

const palettes = {
  'Academic Minimal':['#f7f3fc','#261942','#6743ac','#a99aca','#ebe2f9'],
  'Editorial':['#f8f3e9','#352b29','#994c45','#ac8777','#f0e3d7'],
  'Dark Technical':['#191528','#fff9ff','#ccb1ff','#8e85a9','#302646'],
};
const clamp={extrapolateLeft:'clamp',extrapolateRight:'clamp'};
const ease=x=>1-(1-x)**3;
const short=(s,c=32)=>s.length>c?s.slice(0,c-1)+'…':s;

function Chart({el, color, fraction}) {
  const values=el.values||[];
  const max=Math.max(...values.map(Math.abs),1), n=values.length;
  const points=values.map((v,i)=>[n===1?100:14+172*i/Math.max(n-1,1),89-73*v/max]);
  return <svg viewBox="0 0 200 110" width="100%" height="100%" role="img" aria-label={el.text}>
    <path d="M10 5 V95 H193" fill="none" stroke={color} opacity=".5" strokeWidth="2"/>
    {el.type==='line' && <polyline points={points.slice(0,Math.max(1,Math.ceil(n*fraction))).map(p=>p.join(',')).join(' ')} stroke={color} fill="none" strokeWidth="4"/>}
    {el.type==='bar' && values.map((v,i)=><rect key={i} x={14+i*178/n} y={v<0?61:61-49*Math.abs(v/max)*fraction} width={120/n} height={49*Math.abs(v/max)*fraction} fill={color} rx="3"/>)}
    {el.type==='scatter' && points.map(([x,y],i)=><circle key={i} cx={x} cy={y} r={i<n*fraction?4:0} fill={color}/>)}
    {el.type==='heatmap' && values.map((v,i)=><rect key={i} x={14+(i%6)*29} y={7+Math.floor(i/6)*14} width="26" height="12" fill={color} opacity={fraction*Math.max(.1,Math.abs(v/max))}/>)}
  </svg>;
}

function Primitive({el, p, tone, figure, accent, faint}) {
  const f=ease(Math.max(0,Math.min(1,p)));
  const box={position:'absolute',left:el.x*100+'%',top:el.y*100+'%',width:el.w*100+'%',height:el.h*100+'%',
    display:'flex',alignItems:'center',justifyContent:'center',textAlign:'center',boxSizing:'border-box',color:tone,
    opacity:el.motion==='fade'?f:Math.min(1,f*3),
    transform:({slide:`translateY(${(1-f)*40}px)`,scale:`scale(${.72+f*.28})`,rotate:`rotate(${(1-f)*-20}deg)`,camera:`scale(${1+f*.09})`})[el.motion],
    clipPath:['mask','reveal','propagate'].includes(el.motion)?`inset(0 ${100-f*100}% 0 0)`:undefined};
  switch(el.type) {
    case 'text': return <div style={{...box,fontSize:29,fontWeight:700,lineHeight:1.15}}>{el.text}</div>;
    case 'math': return <div style={{...box,fontSize:35}} dangerouslySetInnerHTML={{__html:katex.renderToString(el.text,{throwOnError:false,trust:false})}}/>;
    case 'image': return figure?<div style={box}><Img src={figure} style={{maxWidth:'100%',maxHeight:'100%',objectFit:'contain'}}/></div>:null;
    case 'rectangle': case 'node': case 'circle': case 'highlight': return <div style={{...box,background:el.motion==='activate'&&f>.65?accent:faint,
      border:`2px ${el.type==='highlight'?'dashed':'solid'} ${accent}`,borderRadius:el.type==='circle'?'50%':18,
      color:el.motion==='activate'&&f>.65?'white':tone,fontSize:23,fontWeight:700,boxShadow:el.motion==='highlight'?`0 0 ${26*f}px ${accent}`:undefined}}>{el.text}</div>;
    case 'arrow':case 'edge':return <div style={box}><svg viewBox="0 0 200 55" width="100%" height="100%"><path d={el.type==='edge'?'M8 28H181':'M8 28H181M161 11L181 28L161 45'} stroke={tone} strokeWidth="5" fill="none" strokeLinecap="round"/></svg></div>;
    case 'matrix':return <div style={{...box,fontSize:23,display:'grid',gridTemplateColumns:'repeat(3,1fr)',gap:3}}>{(el.values.length?el.values:['x₁','x₂','x₃','y₁','y₂','y₃','z₁','z₂','z₃']).map((v,i)=><div key={i} style={{background:faint,borderRadius:6,opacity:i<9*f?1:.13}}>{v}</div>)}</div>;
    case 'particles':return <div style={box}><svg viewBox="0 0 220 110" width="100%" height="100%">{Array.from({length:16},(_,i)=>{
      const x=i*13%217,y=i*37%104;
      return <circle key={i} cx={x+(105-x)*f*.58} cy={y+(52-y)*f*.58} r={3+(i%3)} fill={i%2?accent:tone}/>;
    })}</svg></div>;
    case 'line':case 'bar':case 'scatter':case 'heatmap':return <div style={box}><Chart el={el} color={tone} fraction={f}/></div>;
    default:return null;
  }
}
const item=(type,text,x,y,w,h,start,motion='fade')=>({type,text,x,y,w,h,start,motion,tone:'primary',values:[]});
function template(scene) {
  const data=scene.animation?.template;
  if(data==='title') return [
    item('circle','',.69,.05,.23,.66,.01,'scale'),item('circle','',.67,.20,.23,.64,.19,'scale'),
    item('particles','',.68,.15,.24,.53,.05,'flow')
  ];
  if(data==='figure'&&scene.figureUrl) return [
    item('image','',.06,.04,.76,.86,.04,'reveal'),item('highlight','Evidence in source paper',.77,.62,.2,.17,.28,'highlight')
  ];
  if(data==='equation') return [item('matrix','',.07,.08,.31,.62,.04,'reveal'),item('arrow','',.42,.31,.15,.14,.22,'propagate'),item('node','Output',.64,.15,.27,.52,.34,'activate')];
  if(data==='problem'||data==='comparison') return [
    item('node','Input or prior approach',.06,.20,.35,.48,.03,'reveal'),
    item('arrow','',.44,.37,.13,.16,.22,'propagate'),
    item('node','Proposed change',.60,.20,.34,.48,.36,'activate'),
  ];
  if(data==='process') return [
    item('particles','',.06,.10,.36,.67,.02,'flow'),item('arrow','',.43,.38,.16,.15,.2,'propagate'),
    item(scene.figureUrl?'image':'node',scene.figureUrl?'':'Refined output',.60,.13,.34,.62,.36,'reveal')
  ];
  return [
    item('node','Input',.04,.27,.24,.34,.03,'activate'),
    item('arrow','',.28,.35,.11,.17,.16,'propagate'),
    item('node','Research method',.39,.22,.26,.44,.24,'activate'),
    item('arrow','',.65,.35,.09,.17,.39,'propagate'),
    item(scene.figureUrl?'image':'node',scene.figureUrl?'':'Output',.74,.18,.24,.53,.47,'reveal')
  ];
}
export function Scene({scene,style='Academic Minimal',paperTitle='',captions=true,exporting=false}) {
  const frame=useCurrentFrame(), video=useVideoConfig();
  const [bg,ink,accent,gray,faint]=palettes[scene.style||style]||palettes['Academic Minimal'];
  const length=Math.max(1,scene.duration*video.fps), p=frame/length;
  const fade=interpolate(frame,[0,Math.min(10,length/7),Math.max(11,length-10),length],[0,1,1,.1],clamp);
  const motion=scene.animation?.elements?.length?scene.animation.elements:template(scene);
  const isTitle=scene.animation?.template==='title';
  if(scene.backend==='science'&&scene.presentation?.index)
    return <ContributionScene scene={scene} style={style} paperTitle={paperTitle} captions={captions}/>;
  const generated=scene.backend!=='science' && scene.wanUrl;
  return <AbsoluteFill style={{background:bg,color:ink,fontFamily:'Arial, sans-serif',padding:'60px 86px',
    transformOrigin:'top left',boxSizing:'border-box'}}>
    {generated && <AbsoluteFill style={{opacity:scene.backend==='hybrid'?.42:1}}>
      <Loop durationInFrames={Math.max(1,Math.floor((scene.frames||49)*30/24))}><OffthreadVideo src={scene.wanUrl} muted style={{width:'100%',height:'100%',objectFit:'cover'}}/></Loop>
    </AbsoluteFill>}
    <AbsoluteFill style={{padding:'68px 88px',opacity:fade,background:generated&&scene.backend==='wan'?'linear-gradient(#191528ab,transparent 45%,#191528a0)':undefined}}>
      <header style={{fontSize:25,letterSpacing:1.5,fontWeight:700,color:generated&&scene.backend==='wan'?'white':accent}}>{short(paperTitle||'PaperMotion',74)}{generated?'  •  AI illustration':''}</header>
      <div style={{fontSize:isTitle?65:54,fontWeight:800,letterSpacing:-1.6,lineHeight:1.06,maxWidth:isTitle?'70%':'88%',marginTop:20,color:generated&&scene.backend==='wan'?'white':ink}}>{scene.text||scene.title}</div>
      {(!generated||scene.backend!=='wan') && <div style={{position:'absolute',left:90,right:90,top:isTitle?320:274,bottom:118}}>
        {motion.map((el,i)=><Primitive key={i} el={el} p={(p-(el.start||0))/.24}
          accent={accent} faint={faint} tone={el.tone==='muted'?gray:el.tone==='accent'?accent:ink} figure={scene.figureUrl}/>)}
      </div>}
      {captions&&scene.narration && <div style={{position:'absolute',bottom:38,left:100,right:100,display:'flex',justifyContent:'center'}}>
        <span style={{background:'#241935e8',color:'#fffafc',fontSize:25,padding:'9px 18px',borderRadius:12,maxWidth:900,textAlign:'center',lineHeight:1.2}}>{short(scene.narration,210)}</span>
      </div>}
    </AbsoluteFill>
  </AbsoluteFill>;
}
export function Film({scenes,style,paperTitle,captions=true}) {
  let from=0;
  return <AbsoluteFill>{scenes.map(scene=>{
    const durationInFrames=Math.max(1,Math.round(scene.duration*30));
    const start=from;
    from+=durationInFrames;
    return <Sequence key={scene.id} durationInFrames={durationInFrames} from={start}>
      <Scene scene={scene} style={style} paperTitle={paperTitle} captions={captions}/>
    </Sequence>;
  })}</AbsoluteFill>;
}
