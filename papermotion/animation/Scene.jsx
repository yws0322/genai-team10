import React from 'react';
import {AbsoluteFill, Sequence, interpolate, useCurrentFrame} from 'remotion';
import {Scene as LegacyScene} from './LegacyScene.jsx';
import FigureReconstruction from './FigureReconstruction.jsx';
import GuidedScene from './GuidedScene.jsx';
import {filmTimeline} from './timeline.js';

export function Scene(props) {
  const {scene}=props;
  if(props.presentationMode==='guided'&&scene.backend==='science')return <GuidedScene {...props}/>;
  if(scene.backend==='science'&&scene.diagram&&scene.presentation?.index)
    return <FigureReconstruction {...props}/>;
  return <LegacyScene {...props}/>;
}

function Layer({overlap,children}) {
  const frame=useCurrentFrame();
  const opacity=overlap?interpolate(frame,[0,overlap],[0,1],{extrapolateLeft:'clamp',extrapolateRight:'clamp'}):1;
  return <AbsoluteFill style={{opacity}}>{children}</AbsoluteFill>;
}

export function Film({scenes,style,paperName,paperTitle,paperAuthors,presentationMode,fullFilm=false,captions=true}) {
  const timeline=filmTimeline(scenes,presentationMode,fullFilm);
  return <AbsoluteFill>{timeline.map(({scene,start,durationInFrames,overlap})=>
    <Sequence key={scene.id} durationInFrames={durationInFrames} from={start}>
      <Layer overlap={overlap}><Scene scene={scene} style={style} paperName={paperName} paperTitle={paperTitle} paperAuthors={paperAuthors}
        presentationMode={presentationMode} captions={captions}/></Layer>
    </Sequence>)}</AbsoluteFill>;
}
