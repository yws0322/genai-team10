import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {readFile,mkdir} from 'node:fs/promises';
import {bundle} from '@remotion/bundler';
import {selectComposition,renderMedia} from '@remotion/renderer';
const here=path.dirname(fileURLToPath(import.meta.url));
const outDir=path.join(here,'../.tools/remotion-site');
const [input,output]=process.argv.slice(2);
if(input==='--bundle'){
  await mkdir(outDir,{recursive:true});
  await bundle({entryPoint:path.join(here,'entry.jsx'),outDir,onProgress:()=>{}});
}else{
  const props=JSON.parse(await readFile(input,'utf-8'));
  const browserExecutable=process.env.PM_CHROME||undefined;
  // Remotion insists on owning its binaries, so shared installs point this at a private copy.
  const binariesDirectory=process.env.PM_REMOTION_BINARIES||null;
  const options={serveUrl:outDir,id:'PaperMotion',inputProps:props,timeoutInMilliseconds:120000,browserExecutable,binariesDirectory,
    chromeMode:browserExecutable?'chrome-for-testing':'headless-shell',chromiumOptions:{enableMultiProcessOnLinux:true}};
  const composition=await selectComposition(options);
  let last=-1;
  await renderMedia({...options,composition,codec:'h264',outputLocation:output,concurrency:Number(process.env.PM_RENDER_THREADS||2),
    x264Preset:'veryfast',muted:true,crf:20,imageFormat:'jpeg',jpegQuality:85,logLevel:'warn',
    onProgress:({progress})=>{const value=Math.floor(progress*100/5)*5;if(value!==last){last=value;console.log('PROGRESS '+value);}}});
}
