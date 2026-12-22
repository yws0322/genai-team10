import React,{useLayoutEffect,useRef,useState} from 'react';
import {interpolate,Easing} from 'remotion';
import {Math as Formula,MathText} from './GuidedMath.jsx';

const ramp=(p,a,b)=>interpolate(p,[a,b],[0,1],{extrapolateLeft:'clamp',extrapolateRight:'clamp',easing:Easing.out(Easing.cubic)});

// Keep coefficients and radicals intact even for long equations.
function Fit({children,width,height}) {
  const ref=useRef(null);
  const [scale,set]=useState(1);
  useLayoutEffect(()=>{
    const el=ref.current;
    const fit=()=>set(Math.min(1,width/Math.max(1,el.scrollWidth),height/Math.max(1,el.scrollHeight)));
    fit();
    const obs=new ResizeObserver(fit);
    obs.observe(el);
    return ()=>obs.disconnect();
  },[width,height]);
  return <div style={{width,height,display:'flex',alignItems:'center',justifyContent:'center'}}>
    <div ref={ref} style={{flex:'none',width:'max-content',transform:'scale('+scale+')',transformOrigin:'center'}}>{children}</div>
  </div>;
}

export default function KeyEquation({scene,t,p}){
  const {lhs,terms}=scene.formula;
  const step=.72/terms.length;
  const active=Math.max(0,Math.min(terms.length-1,Math.floor((p-.07)/step)));
  const finish=ramp(p,.77,.85);
  const colors=[t.accent,t.skip,t.glow,t.ink];
  const width=Math.min(750,(1700-28*(terms.length-1))/terms.length);
  return <div style={{width:1800,display:'flex',flexDirection:'column',alignItems:'center',gap:34}}>
    <Fit width={1720} height={295}>
      <div style={{fontSize:58,display:'flex',alignItems:'center',gap:12,color:t.ink,opacity:ramp(p,0,.06)}}>
        <Formula value={lhs} display/>
        {terms.map((term,i)=>{
          const selected=active===i;
          return <div key={i} style={{padding:'14px 12px',borderRadius:20,borderBottom:'6px solid '+colors[i],
            opacity:i>active?.19:1,background:selected&&finish<.8?t.spot:t.bg,color:selected||finish>.8?colors[i]:t.ink}}>
            <Formula value={term.latex} display/>
          </div>;
        })}
      </div>
    </Fit>
    <div style={{display:'flex',gap:28,alignItems:'stretch'}}>
      {terms.map((term,i)=>{
        const reveal=ramp(p,.07+i*step,.07+i*step+Math.min(.055,step/2));
        return <div key={i} style={{boxSizing:'border-box',width,minHeight:214,padding:'26px 22px',borderRadius:24,
          border:'3px solid '+(i===active||finish>.8?colors[i]:t.line),background:t.panel,textAlign:'center',
          opacity:reveal,transform:'translateY('+(1-reveal)*18+'px)'}}>
          <div style={{fontWeight:740,fontSize:36,color:colors[i],lineHeight:1.18}}><MathText text={term.label}/></div>
          <div style={{fontSize:term.explanation.length>95?26:31,lineHeight:1.3,color:t.ink,marginTop:16,textWrap:'balance'}}><MathText text={term.explanation}/></div>
        </div>;
      })}
    </div>
  </div>;
}
