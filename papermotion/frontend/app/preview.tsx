'use client';
import {useEffect,useRef} from 'react';
import {Player, type PlayerRef} from '@remotion/player';
import {Film} from 'animation';
import {filmTimeline} from 'animation/timeline';

export default function Preview({scenes,paperName,paperTitle,paperAuthors,style,presentationMode,fullFilm,attach}:
    {scenes:Record<string,any>[],paperName?:string,paperTitle:string,paperAuthors:string,style:string,presentationMode?:string,fullFilm:boolean,attach?:React.RefObject<{seekTo:(frame:number)=>void}|null>}){
  const ref=useRef<PlayerRef>(null);
  useEffect(()=>{if(attach)attach.current=ref.current;return ()=>{if(attach)attach.current=null;};},[attach]);
  const last=filmTimeline(scenes,presentationMode,fullFilm).at(-1);
  const frames=last?last.start+last.durationInFrames:0;
  if(!frames)return null;
  return <Player ref={ref} component={Film} durationInFrames={frames} fps={30} initialFrame={Math.min(15,frames-1)} compositionWidth={1920} compositionHeight={1080}
    controls acknowledgeRemotionLicense inputProps={{scenes,paperName,paperTitle,paperAuthors,presentationMode,fullFilm,style,captions:true}}
    style={{width:'100%',aspectRatio:'16/9',borderRadius:14,overflow:'hidden'}}/>;
}
