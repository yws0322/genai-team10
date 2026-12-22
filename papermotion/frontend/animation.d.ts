declare module 'animation' {
  import type {ComponentType} from 'react';
  export const Scene:ComponentType<any>;
  export const Film:ComponentType<any>;
}
declare module 'animation/timeline' {
  export function filmTimeline<T>(scenes:T[],presentationMode?:string,fullFilm?:boolean):
    {scene:T|{id:string,intro:true,duration:number},start:number,durationInFrames:number,overlap:number}[];
}
