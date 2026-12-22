import React, {memo, useEffect, useMemo, useState} from 'react';
import {Easing, continueRender, delayRender, interpolate} from 'remotion';

// Rebuilds a figure from its own strokes, shapes and letters. The choreography depends only on
// what each piece is (arrow, curve, bar, label, ...) and where it sits, never on the topic.
const clamp={extrapolateLeft:'clamp',extrapolateRight:'clamp'};
const smooth=Easing.bezier(.65,0,.35,1);
const pop=Easing.bezier(.2,1.35,.45,1);
const out=Easing.out(Easing.cubic);
const ramp=(v,a,b,easing)=>interpolate(v,[a,Math.max(b,a+1e-4)],[0,1],{...clamp,easing});

export function useArt(scene) {
  const [art,setArt]=useState(scene.figureArt||null);
  const [handle]=useState(()=>!scene.figureArt&&scene.figureArtUrl?delayRender('Loading figure pieces'):null);
  useEffect(()=>{
    if(scene.figureArt){setArt(scene.figureArt);return;}
    if(!scene.figureArtUrl){setArt(null);return;}
    let live=true;
    fetch(scene.figureArtUrl).then(r=>r.ok?r.json():null).catch(()=>null).then(value=>{
      if(live)setArt(value);
      if(handle!==null)continueRender(handle);
    });
    return ()=>{live=false;};
  },[scene.figureArt,scene.figureArtUrl,handle]);
  return art;
}

export function useArts(inline,urls=[]) {
  const key=(urls||[]).join('|');
  const [arts,setArts]=useState(inline||[]);
  const [handle]=useState(()=>!inline&&key?delayRender('Loading title figures'):null);
  useEffect(()=>{
    if(inline||!key)return;
    let live=true;
    Promise.all(key.split('|').map(url=>fetch(url).then(r=>r.ok?r.json():null).catch(()=>null))).then(list=>{
      if(live)setArts(list.filter(a=>a?.elements?.length&&a.elements.length<1500));
      if(handle!==null)continueRender(handle);
    });
    return ()=>{live=false;};
  },[inline,key,handle]);
  return arts;
}

// Flatten a path to a polyline so a light can travel along it.
function trace(d) {
  const tokens=d.match(/[MLCSQZ]|-?[\d.]+/g)||[];
  const points=[];
  let command='',values=[],last=null;
  for(const token of tokens){
    if(/[A-Z]/.test(token)){
      if(token==='M'&&points.length)break;
      command=token;values=[];continue;
    }
    values.push(Number(token));
    const size={M:2,L:2,C:6,S:4,Q:4}[command]||2;
    if(values.length<size)continue;
    const end=[values[size-2],values[size-1]];
    if(command==='C'&&last)for(let i=1;i<8;i++){
      const t=i/8,u=1-t;
      points.push([0,1].map(k=>u*u*u*last[k]+3*u*u*t*values[k]+3*u*t*t*values[2+k]+t*t*t*end[k]));
    }
    points.push(end);last=end;values=[];
  }
  const lengths=[0];
  for(let i=1;i<points.length;i++)lengths.push(lengths[i-1]+Math.hypot(points[i][0]-points[i-1][0],points[i][1]-points[i-1][1]));
  return {points,lengths,total:lengths.at(-1)||0};
}
function along(path,t) {
  const goal=path.total*t;
  let i=1;
  while(i<path.lengths.length-1&&path.lengths[i]<goal)i++;
  const a=path.points[i-1],b=path.points[i]||a;
  const span=(path.lengths[i]-path.lengths[i-1])||1;
  const f=Math.max(0,Math.min(1,(goal-path.lengths[i-1])/span));
  return [a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f];
}

const Glyphs=memo(function Glyphs({el,uid}) {
  return <g fill={el.fill}>{el.g.map((g,i)=><use key={i} href={`#${uid}-${g[0]}`} transform={`matrix(${g.slice(1).join(' ')})`}/>)}</g>;
});

const Piece=memo(function Piece({el,index,e,uid}) {
  if(e<=0)return null;
  const [x,y,w,h]=el.b;
  const cx=x+w/2,cy=y+h/2;
  let opacity=el.o||1,transform,wipe=null,body;
  const paint={fill:el.fill||'none',stroke:el.stroke,strokeWidth:el.sw,strokeLinecap:el.cap,strokeDasharray:el.dash?.join(' '),strokeLinejoin:'round'};
  const grow=from=>{const s=from+(1-from)*pop(e);transform=`translate(${cx} ${cy}) scale(${s}) translate(${-cx} ${-cy})`;opacity*=ramp(e,0,.45);};
  const wiped=dir=>{
    const s=el.sweep?e:out(e),m=Math.max(1,(el.sw||0)*2);
    wipe={right:[x-m,y-m,(w+2*m)*s,h+2*m],left:[x-m+(w+2*m)*(1-s),y-m,(w+2*m)*s,h+2*m],
      down:[x-m,y-m,w+2*m,(h+2*m)*s],up:[x-m,y-m+(h+2*m)*(1-s),w+2*m,(h+2*m)*s]}[dir];
  };
  if(el.k==='text'){
    if(e<1){opacity*=out(e);transform=`translate(0 ${(1-out(e))*Math.max(3,h*.7)})`;}
    body=<Glyphs el={el} uid={uid}/>;
  }else if(el.k==='image'){
    if(e<1){if(el.sweep||el.dir)wiped(el.sweep||el.dir);else grow(.82);}
    body=<image href={el.href} width={el.w} height={el.h} preserveAspectRatio="none" transform={`matrix(${el.m.join(' ')})`}/>;
  }else{
    const stroked=el.stroke&&!el.dash&&['line','curve','outline'].includes(el.k);
    if(e<1&&!el.head&&stroked&&!el.fill){
      // pathLength normalizes the stroke so every route is drawn at the same relative pace.
      body=<path d={el.d} {...paint} strokeLinecap="butt" pathLength="1" strokeDasharray="1 1" strokeDashoffset={(el.reverse?-1:1)*(1-smooth(e))}/>;
    }else body=<path d={el.d} {...paint}/>;
    if(e<1){
      if(el.head)opacity*=ramp(e,.82,1);
      else if(el.k==='bar'||el.k==='block')wiped(el.dir||'right');
      else if(el.k==='rule'||el.dash||el.k==='curve'&&!stroked)wiped(w>=h?'right':'down');
      else if(el.k==='dots')opacity*=out(e);
      else if(!stroked||el.fill)grow(el.frame?.96:.7);
    }
  }
  if(el.mask)body=<g mask={`url(#${uid}-${el.mask})`}>{body}</g>;
  for(const name of el.clip||[])body=<g clipPath={`url(#${uid}-${name})`}>{body}</g>;
  if(wipe)body=<><clipPath id={`${uid}-w${index}`}><rect x={wipe[0]} y={wipe[1]} width={Math.max(0,wipe[2])} height={Math.max(0,wipe[3])}/></clipPath>
    <g clipPath={`url(#${uid}-w${index})`}>{body}</g></>;
  return <g opacity={opacity<1?opacity:undefined} transform={transform}>{body}</g>;
});

function plan(art,motion,seconds) {
  const listed=(motion?.acts||[]).map(a=>({parts:a.parts.filter(p=>p<art.parts.length),caption:a.caption})).filter(a=>a.parts.length);
  const seen=new Set();
  for(const act of listed){act.parts=act.parts.filter(p=>!seen.has(p)&&seen.add(p));}
  const acts=listed.filter(a=>a.parts.length);
  const rest=art.parts.map((_,i)=>i).filter(i=>!seen.has(i)&&art.parts[i].count);
  if(acts.length){if(rest.length)acts.push({parts:rest});}
  else{
    // A lone title or axis label is not worth a camera move: it joins its neighbour.
    const few=art.elements.length<24?1:Math.max(3,art.elements.length*.05);
    const size=act=>act.parts.reduce((n,p)=>n+art.parts[p].count,0);
    for(const i of rest){
      if(acts.length&&(art.parts[i].count<few||size(acts.at(-1))<few))acts.at(-1).parts.push(i);
      else acts.push({parts:[i]});
    }
  }
  const total=Math.min(seconds*.52,Math.max(2.2,acts.length*1.7));
  const weights=acts.map(a=>1+Math.min(1,a.parts.reduce((n,p)=>n+art.parts[p].count,0)/60));
  const sum=weights.reduce((a,b)=>a+b,0);
  let at=Math.min(.25,seconds*.03);
  return acts.map((act,i)=>{
    const len=total*weights[i]/sum;
    const boxes=act.parts.map(p=>art.parts[p].b);
    const x=Math.min(...boxes.map(b=>b[0])),y=Math.min(...boxes.map(b=>b[1]));
    const result={...act,start:at,len,box:[x,y,Math.max(...boxes.map(b=>b[0]+b[2]))-x,Math.max(...boxes.map(b=>b[1]+b[3]))-y]};
    at+=len;
    return result;
  });
}

function Definitions({art,id}) {
  return <defs>
    {Object.entries(art.glyphs).map(([name,d])=><path key={name} id={`${id}-${name}`} d={d}/>)}
    {Object.entries(art.clips).map(([name,d])=><clipPath key={name} id={`${id}-${name}`}><path d={d}/></clipPath>)}
    {Object.entries(art.masks).map(([name,m])=><mask key={name} id={`${id}-${name}`} maskUnits="userSpaceOnUse" x="-10" y="-10" width={art.w+20} height={art.h+20}>
      {m.paths?m.paths.map((p,i)=><path key={i} d={p.d} fill={p.fill} stroke={p.stroke} strokeWidth={p.sw}/>):<image href={m.href} width={m.w} height={m.h} preserveAspectRatio="none" transform={`matrix(${m.m.join(' ')})`}/>}</mask>)}
  </defs>;
}

export const StillFigure=memo(function StillFigure({art,uid}) {
  return <svg viewBox={`0 0 ${art.w} ${art.h}`} width="100%" height="100%" aria-hidden="true" className="pm-still">
    <Definitions art={art} id={uid}/>{art.elements.map((el,i)=><Piece key={i} el={el} index={i} e={1} uid={uid}/>)}</svg>;
});

export default function FigureMotion({art,motion,marks='',now,seconds,uid,width,height,t}) {
  const id='f'+uid.replace(/\W/g,'');
  const acts=useMemo(()=>plan(art,motion,seconds),[art,motion,seconds]);
  const timing=useMemo(()=>{
    const result=new Array(art.elements.length);
    acts.forEach(act=>{
      const members=art.elements.map((el,i)=>[el,i]).filter(([el])=>act.parts.includes(el.p))
        .sort(([a],[b])=>act.parts.indexOf(a.p)-act.parts.indexOf(b.p)||a.n-b.n);
      const keys=[...new Set(members.map(([el])=>el.p+':'+el.n))];
      const slot=new Map(keys.map((k,i)=>[k,i/Math.max(1,keys.length)]));
      members.forEach(([el,i])=>{
        const long=['curve','bar','block'].includes(el.k)||el.arrow||el.head?.9:.5;
        // A connected bitmap is unrolled while its boxes pop up at the moving front.
        if(el.sweep){result[i]=[act.start,act.len*.9];return;}
        result[i]=[act.start+.03*act.len+slot.get(el.p+':'+el.n)*act.len*.76,Math.min(long,act.len*.5)];
      });
    });
    return result;
  },[art,acts]);
  const routes=useMemo(()=>art.elements.map((el,i)=>({el,i})).filter(({el})=>!el.dash&&(el.k==='curve'&&(el.d.match(/M/g)||[]).length===1||el.arrow)&&el.stroke)
    .map(({el,i})=>({i,reverse:el.reverse,color:el.stroke,path:trace(el.d)}))
    .filter(r=>r.path.total>.05*Math.hypot(art.w,art.h)).sort((a,b)=>b.path.total-a.path.total).slice(0,10),[art]);
  const blocks=useMemo(()=>art.elements.map((el,i)=>({el,i})).filter(({el})=>el.k==='block').slice(0,8),[art]);

  // The whole figure stays in view. Only when its letters are too small to read does the camera
  // move in on what is being drawn.
  const fit=Math.min(width/art.w,height/art.h)*.98;
  const letters=useMemo(()=>{
    const sizes=art.elements.filter(el=>el.k==='text').map(el=>el.b[3]).sort((a,b)=>a-b);
    return sizes.length?sizes[Math.floor(sizes.length*.4)]:Infinity;
  },[art]);
  const reach=Math.max(1,Math.min(1.5,12/(letters*fit)));
  const whole=[art.w/2,art.h/2,fit];
  const view=box=>{
    const zoom=Math.max(fit,Math.min(fit*reach,width/(box[2]*1.1),height/(box[3]*1.1)));
    const clampAxis=(c,size,span)=>size*zoom<=span?size/2:Math.max(span/2/zoom,Math.min(size-span/2/zoom,c));
    return [clampAxis(box[0]+box[2]/2,art.w,width),clampAxis(box[1]+box[3]/2,art.h,height),zoom];
  };
  const end=acts.at(-1).start+acts.at(-1).len;
  let camera=acts.length>1?view(acts[0].box):whole;
  const move=(target,a,b)=>{const k=ramp(now,a,b,smooth);camera=camera.map((v,i)=>v+(target[i]-v)*k);};
  acts.slice(1).forEach(act=>move(view(act.box),act.start-.45,act.start+Math.min(.55,act.len*.3)));
  move(whole,end-.05,end+.9);
  // Once complete, the parts are pointed out again one after the other while the rest steps back.
  const free=seconds-end-2.6;
  const large=acts.filter(act=>act.box[2]*act.box[3]>.03*art.w*art.h);
  const stops=acts.length>1&&large.length>1?large.slice(0,Math.floor(free/1.7)):[];
  const dim=new Array(art.parts.length).fill(1);
  stops.forEach((act,i)=>{
    const length=Math.min(2.6,free/stops.length),at=end+1.1+i*length;
    move(view(act.box),at-.2,at+.5);
    const k=ramp(now,at-.15,at+.25)*(1-ramp(now,at+length-.25,at+length+.15));
    dim.forEach((_,part)=>{if(!act.parts.includes(part))dim[part]-=.72*k;});
  });
  if(stops.length){const at=end+1.1+stops.length*Math.min(2.6,free/stops.length);move(whole,at-.2,at+.6);}
  else if(now>end+.9)camera=[camera[0],camera[1],fit*(1+.012*(1-Math.cos((now-end-.9)*.9)))];
  // The number of the takeaway is pointed out where the figure or table shows it.
  const found=useMemo(()=>{
    const numbers=marks.match(/\d+\.\d+|\d{2,}(?=\s*[%×])/g)||[];
    const hits=art.elements.filter(el=>el.k==='text'&&el.t&&numbers.some(n=>el.t.trim().length<=n.length+6&&new RegExp(`(^|[^\\d.])${n.replace('.','\\.')}($|[^\\d])`).test(el.t)));
    return hits.length<=3?hits:[];
  },[art,marks]);
  const caption=acts.findLast(a=>now>=a.start)?.caption;
  const captionOn=caption&&now<end+.6;

  return <div style={{width,height,position:'relative',overflow:'hidden',...(t.bg==='#fdfdfd'?{}:{background:'#ffffff',borderRadius:22})}}>
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Animated reconstruction of the paper figure" style={{display:'block'}}>
      <Definitions art={art} id={id}/>
      <g transform={`translate(${width/2} ${height/2}) scale(${camera[2]}) translate(${-camera[0]} ${-camera[1]})`}>
        {art.elements.map((el,i)=>{
          const slot=timing[i];
          const e=slot?Math.round(ramp(now,slot[0],slot[0]+slot[1])*200)/200:0;
          if(e<=0)return null;
          const piece=<Piece key={i} el={el} index={i} e={e} uid={id}/>;
          const strength=el.frame||found.includes(el)?1:Math.round((dim[el.p]??1)*50)/50;
          return strength<1?<g key={i} opacity={strength}>{piece}</g>:piece;
        })}
        {found.map((el,i)=>{
          const k=ramp(now,end+.3+i*.2,end+.8+i*.2,pop);
          if(k<=0)return null;
          const [x,y,w,h]=el.b,px=h*.55,py=h*.32;
          return <rect key={'m'+i} x={x-px} y={y-py} width={w+2*px} height={h+2*py} rx={h*.4} fill={t.mark} fillOpacity={.16} stroke={t.mark} strokeWidth={2.6/fit} opacity={Math.min(1,k)}
            transform={`translate(${x+w/2} ${y+h/2}) scale(${.7+.3*k+.03*Math.sin(now*3.2)}) translate(${-x-w/2} ${-y-h/2})`}/>;
        })}
        {routes.map(({i,reverse,color,path},n)=>{
          const [start,len]=timing[i]||[0,0];
          const drawing=now>start&&now<start+len;
          const cycle=(now-start-len-.35-n*.12)/1.9;
          if(!drawing&&cycle<0)return null;
          const raw=drawing?smooth((now-start)/len):smooth(ramp(cycle%1,0,.72));
          const strength=drawing?1:Math.sin(Math.PI*Math.min(1,(cycle%1)/.72));
          const [x,y]=along(path,reverse?1-raw:raw);
          const r=5.2/fit;
          return <g key={i} opacity={Math.max(0,strength*(dim[art.elements[i].p]??1))}><circle cx={x} cy={y} r={r*2.3} fill={t.glow} opacity=".28"/>
            <circle cx={x} cy={y} r={r} fill={t.glow} stroke="#fff" strokeWidth={r*.3}/></g>;
        })}
        {blocks.map(({el,i},n)=>{
          const slot=timing[i];
          const cycle=(now-(slot?.[0]||0)-(slot?.[1]||0)-.3-n*.15)/1.7;
          if(cycle<0)return null;
          const k=cycle%1,[x,y,w,h]=el.b;
          const dx=el.dir==='right'?1:el.dir==='left'?-1:0,dy=el.dir==='down'?1:el.dir==='up'?-1:0;
          const s=(smooth(k)-.5)*1.1;
          return <circle key={i} cx={x+w/2+dx*w*s} cy={y+h/2+dy*h*s} r={Math.max(4/fit,Math.min(w,h)*.2)} fill={t.glow} opacity={.8*Math.sin(Math.PI*k)}/>;
        })}
      </g>
    </svg>
    {captionOn&&<div style={{position:'absolute',left:30,bottom:26,padding:'12px 24px',borderRadius:14,background:t.accent,color:t.onAccent,fontSize:32,fontWeight:700}}>{caption}</div>}
  </div>;
}
