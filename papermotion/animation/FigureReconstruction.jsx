import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {MathText} from './GuidedMath.jsx';

const schemes={
  'Academic Minimal':{bg:'#eef2f9',panel:'#fbfdff',ink:'#152441',muted:'#485c80',line:'#d7e2f4',
    accent:'#355db5',spot:'#ebf3ff',ghost:'#f1f5fb',skip:'#18797b',dependency:'#667b9c'},
  'Editorial':{bg:'#f8f2e8',panel:'#fffaf1',ink:'#362926',muted:'#6d5850',line:'#ebd8c7',
    accent:'#8f453a',spot:'#ffeadd',ghost:'#f7ecdf',skip:'#416e55',dependency:'#8d7264'},
  'Dark Technical':{bg:'#101829',panel:'#1a273e',ink:'#f3f7ff',muted:'#acbddc',line:'#364d72',
    accent:'#a5c1ff',spot:'#243d62',ghost:'#22344f',skip:'#71d5d0',dependency:'#9daecf'}
};
const clamp={extrapolateLeft:'clamp',extrapolateRight:'clamp'};
const limits=n=>({display:'-webkit-box',WebkitBoxOrient:'vertical',WebkitLineClamp:n,overflow:'hidden'});
const small=(text,n)=>text.length>n?text.slice(0,n-1)+'…':text;
const symbol=text=>text.replace(/x_?([0-9]+)/g,(_, digits)=>'x'+[...digits].map(d=>'₀₁₂₃₄₅₆₇₈₉'[Number(d)]).join(''))
  .replace(/p_θ/g,'pθ');
const ease=(p,at,width)=>interpolate(p,[at,at+width],[0,1],clamp);
const statePoints=Array.from({length:25},(_,i)=>[i%5,Math.floor(i/5),(i*13+7)%11]);

function StateGlyph({visual,x,y,t}) {
  if(visual==='noise'||visual==='latent'||visual==='skipped'){
    return <g transform={`translate(${x-24} ${y-24})`}>
      <rect width="48" height="48" rx="9" fill={t.spot}/>
      {statePoints.map(([i,j,seed])=>{
        const organised=i>0&&i<4&&j>0&&j<4;
        const opacity=visual==='noise'?.17+seed*.062:organised?.56:.16;
        return <rect key={i+5*j} x={5+i*8} y={5+j*8} width="6" height="6" rx="1"
          fill={seed%3===0?t.skip:t.accent} opacity={visual==='skipped'?opacity*.38:opacity}/>;
      })}
    </g>;
  }
  return <g transform={`translate(${x-25} ${y-24})`}>
    <rect width="50" height="48" rx="9" fill={t.spot} stroke={t.line} strokeWidth="1.5"/>
    {visual==='sample'?<>
      <circle cx="35" cy="13" r="5" fill={t.skip} opacity=".8"/>
      <path d="M5 37L17 22L26 31L35 24L45 36V39H5Z" fill={t.accent} opacity=".75"/>
    </>:<path d="M13 14H37M13 24H34M13 34H28" stroke={t.accent} fill="none" strokeWidth="3" strokeLinecap="round"/>}
  </g>;
}

function layout(diagram) {
  const positions=new Map();
  diagram.lanes.forEach((lane,row)=>{
    const y=diagram.lanes.length===1?225:[132,350][row];
    lane.nodes.forEach((node,i)=>{
      positions.set(node.id,{...node,x:120+i*820/(lane.nodes.length-1),y});
    });
  });
  return positions;
}

function GraphLabel({text,x,y,width=200,size,color,weight=650}) {
  return <foreignObject x={x-width/2} y={y-size-3} width={width} height={size+11} overflow="visible">
    <div style={{textAlign:'center',fontSize:size,lineHeight:1.07,color,fontWeight:weight,whiteSpace:'nowrap'}}><MathText text={text}/></div>
  </foreignObject>;
}

function Arrow({edge,index,nodes,frameProgress,t,uid,guided}) {
  const a=nodes.get(edge.source),b=nodes.get(edge.target);
  if(!a||!b)return null;
  const grow=ease(frameProgress,Math.max(edge.at,a.at+.01,b.at-.06),guided ? .085 : .14);
  if(grow<=0)return null;
  const reverse=b.x<a.x;
  const direction=reverse?-1:1;
  const dependency=edge.kind==='dependency';
  const skip=edge.kind==='skip';
  const color=edge.color|| (dependency?t.dependency:skip?t.skip:t.accent);
  const mid=(a.x+b.x)/2;
  const spansNode=guided&&edge.kind==='forward'&&[...nodes.values()].some(node=>node.y===a.y&&node.x>a.x&&node.x<b.x);
  const curvesUp=skip||spansNode;
  const lift=skip?110:spansNode?66:dependency?Math.min(124,78+Math.abs(a.x-b.x)*.042):0;
  const edgeY=a.y+(curvesUp?-42:dependency?46:0);
  const start=a.x+(curvesUp?42:dependency?0:62*direction);
  const end=b.x+(curvesUp?-42:dependency?0:-62*direction);
  const firstControl=start+(end-start)*.23;
  const secondControl=start+(end-start)*.77;
  const controlY=edgeY+(curvesUp?-lift:lift);
  const d=curvesUp||dependency
    ? `M ${start} ${edgeY} C ${firstControl} ${controlY}, ${secondControl} ${controlY}, ${end} ${edgeY}`
    : `M ${start} ${edgeY} H ${end}`;
  const u=1-grow;
  const tracerX=curvesUp?u**3*start+3*u*u*grow*firstControl+3*u*grow*grow*secondControl+grow**3*end:start+(end-start)*grow;
  const tracerY=curvesUp?edgeY+3*u*grow*(controlY-edgeY):edgeY;
  const needsLabelSpace=guided&&edge.label.length*12>Math.abs(end-start);
  const labelY=curvesUp?(guided?Math.max(26,edgeY-lift*.74-13):edgeY-lift*.74-13)
    :dependency?(guided?edgeY+lift*.50:edgeY+lift*.75+14):edgeY-(needsLabelSpace?53:16);
  const name=`${uid}-arrow-${index}`;
  return <g data-edge-kind={edge.kind}>
    <defs>
      <marker id={name} markerWidth="8" markerHeight="8" refX="6.4" refY="4" orient="auto">
        <path d="M1 1 L7 4 L1 7" stroke={color} strokeWidth="1.25" fill="none"/>
      </marker>
      {dependency&&<mask id={name+'-reveal'}>
        <path d={d} pathLength="1" fill="none" stroke="white" strokeWidth="16" strokeDasharray="1 1" strokeDashoffset={1-grow}/>
      </mask>}
    </defs>
    <path d={d} pathLength={dependency?undefined:1} stroke={color} strokeWidth={dependency?2.7:skip?4.5:3.7} fill="none"
      strokeLinecap="round" strokeDasharray={dependency?'7 7':'1 1'} strokeDashoffset={dependency?undefined:1-grow}
      mask={dependency?`url(#${name}-reveal)`:undefined}
      markerEnd={grow>.98?`url(#${name})`:undefined}/>
    {!dependency&&grow<.94&&<g opacity={.88} aria-hidden="true">
      <circle cx={tracerX} cy={tracerY} r="11" fill={color} opacity=".2"/>
      <circle cx={tracerX} cy={tracerY} r="5.7" fill={color} stroke={t.panel} strokeWidth="1.5"/>
    </g>}
    {edge.label&&grow>.26&&(guided?<g opacity={ease(grow,.26,.35)}><GraphLabel text={edge.label} x={mid} y={labelY+2} size={dependency?18:22} color={color}/></g>
      :<text x={mid} y={labelY} textAnchor="middle" fill={color} fontWeight="650"
        fontSize={dependency?17:20} opacity={ease(grow,.26,.35)}>{small(symbol(edge.label),31)}</text>)}
  </g>;
}

export function AnimatedGraph({diagram,p,t,uid,guided=false}) {
  const nodes=layout(diagram);
  const beat=[...diagram.beats].reverse().find(item=>item.at<=p);
  const focus=new Set(beat?.focus||[]);
  return <>
    <div style={{flex:1,minHeight:0,padding:guided?0:'5px 28px 0',height:guided?'100%':undefined,display:'flex',alignItems:'center'}}>
      <svg viewBox="0 0 1060 510" style={{width:'100%',height:'100%'}} role="img" aria-label="Reconstructed figure with animated nodes and links">
        {diagram.lanes.map((lane,row)=>{
          const y=diagram.lanes.length===1?225:[132,350][row];
          return <g key={row}>
            {guided?<foreignObject x="55" y={y-(diagram.lanes.length===1?193:104)} width="940" height="40" overflow="visible">
              <div style={{color:t.muted,fontSize:24,fontWeight:700}}><MathText text={lane.label}/></div>
            </foreignObject>:<text x="58" y={y-(diagram.lanes.length===1?162:87)} fill={t.muted} fontSize="24" fontWeight="720">{small(lane.label,58)}</text>}
            {row>0&&!guided&&<line x1="55" x2="1005" y1="252" y2="252" stroke={t.line} strokeWidth="1.5"/>}
          </g>;
        })}
        {diagram.edges.map((edge,index)=><Arrow key={index} edge={edge} index={index} nodes={nodes} frameProgress={p} t={t} uid={uid} guided={guided}/>)}
        {[...nodes.values()].map(node=>{
          const open=ease(p,node.at,guided ? .055 : .095);
          if(open<=0)return null;
          const ghost=node.visual==='skipped';
          const active=focus.has(node.id);
          const nodeColor=node.color||t.accent;
          const radius=node.shape==='pill'?48:node.shape==='square'?7:20;
          return <g key={node.id} opacity={open} transform={`translate(0 ${(1-open)*10})`} data-figure-node={node.id}>
            <rect x={node.x-62} y={node.y-48} width="124" height="96" rx={radius}
              fill={ghost?t.ghost:active?t.spot:t.panel} stroke={active?nodeColor:node.color||t.line}
              strokeWidth={active?3:2} strokeDasharray={ghost?'7 5':undefined}/>
            <StateGlyph visual={node.visual} x={node.x} y={node.y-13} t={t}/>
            {guided?<GraphLabel text={node.label} x={node.x} y={node.y+37} size={node.label.length>12?18:24} color={ghost?t.muted:t.ink} weight={active?770:680}/>
              :<text x={node.x} y={node.y+35} textAnchor="middle" fill={ghost?t.muted:t.ink}
                fontSize={node.label.length>10?18:23} fontWeight={active?770:680}>{small(symbol(node.label),16)}</text>}
          </g>;
        })}
      </svg>
    </div>
    {!guided&&<div style={{margin:'0 24px 21px',border:`1.5px solid ${t.line}`,background:t.spot,color:t.ink,borderRadius:13,
      minHeight:63,padding:'12px 19px',display:'flex',alignItems:'center',gap:13,fontSize:24,fontWeight:650,lineHeight:1.18}}>
      {beat&&<><span style={{color:t.accent,fontSize:19,fontWeight:790,flexShrink:0}}>{diagram.beats.indexOf(beat)+1}/{diagram.beats.length}</span>
      <span style={limits(2)}>{beat.text}</span></>}
    </div>}
  </>;
}

function timedCaption(text,phase) {
  const words=text?.trim().split(/\s+/).filter(Boolean)||[];
  if(!words.length)return '';
  const groups=Math.ceil(words.length/18), i=Math.min(groups-1,Math.floor(phase*groups));
  return words.slice(Math.round(i*words.length/groups),Math.round((i+1)*words.length/groups)).join(' ');
}

export default function FigureReconstruction({scene,style,paperTitle,captions}) {
  const frame=useCurrentFrame();
  const {fps}=useVideoConfig();
  const p=Math.min(1,frame/(fps*scene.duration));
  const t=schemes[scene.style||style]||schemes['Academic Minimal'];
  const {index,total,figureLabel,figurePage,contributionTitle}=scene.presentation;
  const caption=timedCaption(scene.narration,p);
  return <AbsoluteFill style={{background:t.bg,color:t.ink,fontFamily:'Arial, Helvetica, sans-serif',padding:'78px 83px 52px',
    boxSizing:'border-box',display:'flex',flexDirection:'column'}}>
    <div style={{display:'flex',justifyContent:'space-between',height:61,flexShrink:0,fontSize:27,fontWeight:720,color:t.muted,gap:20}}>
      <span style={limits(1)}>{small(paperTitle||'PaperMotion',100)}</span>
      <span style={{flexShrink:0,color:t.accent}}>Contribution {String(index).padStart(2,'0')} / {String(total).padStart(2,'0')}</span>
    </div>
    <div style={{display:'flex',flex:1,minHeight:0,gap:54,paddingTop:25,paddingBottom:28}}>
      <div style={{width:500,flexShrink:0,display:'flex',flexDirection:'column',alignItems:'flex-start',justifyContent:'center'}}>
        <div aria-hidden="true" style={{width:70,height:6,background:t.accent,borderRadius:5,marginBottom:32}}/>
        <div style={{fontSize:64,lineHeight:1.06,fontWeight:780,letterSpacing:-1.9,...limits(4)}}>{small(scene.title||contributionTitle,148)}</div>
        {scene.text&&scene.text!==scene.title&&<div style={{marginTop:26,color:t.muted,fontSize:36,lineHeight:1.24,...limits(4)}}>{small(scene.text,210)}</div>}
        <div style={{marginTop:31,color:t.accent,background:t.spot,borderRadius:100,padding:'12px 20px',fontSize:24,fontWeight:720}}>
          {figureLabel||'Paper figure'} · p. {figurePage}
        </div>
      </div>
      <div style={{flex:1,minWidth:0,display:'flex',flexDirection:'column',background:t.panel,borderRadius:27,border:`2px solid ${t.line}`,overflow:'hidden'}}>
        <div style={{height:61,borderBottom:`1px solid ${t.line}`,display:'flex',alignItems:'center',gap:15,padding:'0 29px',fontSize:25,color:t.muted,flexShrink:0}}>
          <strong style={{color:t.ink}}>{figureLabel||'Figure'}</strong> Reconstructed diagram
        </div>
        <AnimatedGraph diagram={scene.diagram} p={p} t={t} uid={scene.id}/>
      </div>
    </div>
    <div style={{height:89,flexShrink:0,display:'flex',alignItems:'center',justifyContent:'center'}}>
      {captions&&caption&&<div style={{background:'#19243a',color:'white',fontSize:30,padding:'12px 23px',borderRadius:13,
        maxWidth:1490,textAlign:'center',...limits(2)}}>{caption}</div>}
    </div>
    <div aria-hidden="true" style={{height:4,background:t.line,overflow:'hidden'}}>
      <div style={{width:`${p*100}%`,height:'100%',background:t.accent}}/>
    </div>
  </AbsoluteFill>;
}

// An original conceptual sequence, separate from reconstructions of PDF figures.
export function Workflow({diagram,p,t}) {
  const nodes=diagram.lanes[0].nodes;
  const x=i=>210+i*1380/(nodes.length-1);
  const active=nodes.findLastIndex(n=>p>=n.at);
  return <svg viewBox="0 0 1800 640" width="100%" height="100%" aria-label="Method overview">
    {nodes.map((n,i)=>{
      const a=ease(p,n.at,.06);
      const current=active===i;
      const edge=diagram.edges[i-1];
      const growth=edge?ease(p,edge.at,.075):0;
      const start=x(i-1)+147;
      const tip=start+(x(i)-147-start)*growth;
      return <g key={n.id}>
        {edge&&<g opacity={Math.min(1,growth*5)}>
          <path d={'M'+start+' 276 H'+tip+' m-17 -14 l17 14 -17 14'} stroke={t.accent} fill="none" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round"/>
          <GraphLabel text={edge.label} x={(x(i-1)+x(i))/2} y={218} size={Math.min(29,Math.floor(275/Math.max(1,edge.label.length)))} color={t.muted}/>
        </g>}
        <g opacity={a} transform={'translate('+x(i)+' '+(276+24*(1-a))+')'}>
          <rect x="-134" y="-110" width="268" height="220" rx={n.shape==='pill'?100:n.shape==='square'?14:40}
            stroke={current?t.accent:t.soft} strokeWidth={current?5:3} fill={current?t.spot:t.panel}/>
          <g transform="translate(0 -28) scale(2.25)"><StateGlyph visual={n.visual} x={0} y={0} t={t}/></g>
          <GraphLabel text={n.label} x={0} y={72} width={252} size={Math.min(35,Math.floor(389/n.label.length))} color={t.ink} weight={720}/>
        </g>
      </g>;
    })}
    {active>=0&&<g opacity={ease(p,nodes[active].at,.045)}>
      <foreignObject x="60" y="478" width="1680" height="150">
        <div style={{fontSize:46,lineHeight:1.25,color:t.accent,textAlign:'center',textWrap:'balance',fontWeight:650}}><MathText text={diagram.beats[active].text}/></div>
      </foreignObject>
    </g>}
  </svg>;
}
