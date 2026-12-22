import React from 'react';
import {Composition,registerRoot} from 'remotion';
import {Scene} from './Scene.jsx';
import 'katex/dist/katex.min.css';
const fallback={scene:{id:'preview',duration:5,title:'Preview',text:'',animation:{template:'title',elements:[]}}};
registerRoot(()=> <Composition id="PaperMotion" component={Scene} width={1920} height={1080} fps={30}
  durationInFrames={150} defaultProps={fallback}
  calculateMetadata={({props})=>({durationInFrames:Math.round(props.scene.duration*30)})}/>);
