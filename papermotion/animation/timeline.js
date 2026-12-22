// Shared with backend/media.py.
const introFrames=150;
const transitionFrames=18;
export const statementFrames=84;

export function filmTimeline(scenes, presentationMode, fullFilm) {
  const guided=presentationMode==='guided'&&fullFilm&&scenes.length>0;
  const backdropUrls=[...new Set(scenes.map(s=>s.figureArtUrl).filter(Boolean))].slice(0,3);
  const list=guided?[{id:'paper-intro',intro:true,backend:'science',duration:introFrames/30,backdropUrls},...scenes]:scenes;
  let from=0;
  return list.map((scene,i)=>{
    const durationInFrames=Math.max(1,Math.round(scene.duration*30));
    const overlap=guided&&i>0?transitionFrames:0;
    const start=from-overlap;
    from=start+durationInFrames;
    // Every clip clears its words before the next one appears. The film ends on a full picture.
    return {scene:guided&&i===list.length-1?{...scene,ending:true}:scene,start,durationInFrames,overlap};
  });
}
