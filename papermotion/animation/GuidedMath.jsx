import React, {memo} from 'react';
import katex from 'katex';

// Parse complete delimited expressions first. Also accept common PDF/LLM
// spellings when a claim comes back with missing math delimiters.
const inline = /\$\$([^$\n]+)\$\$|\$([^$\n]+)\$|\\\((.+?)\\\)|\\\[(.+?)\\\]|(?<![\p{L}\p{N}_])(?:\\(?:frac|dfrac)\{[^{}]+\}\{[^{}]+\}|\\(?:sqrt|hat|bar|tilde|mathbf|mathcal|mathrm)\{[^{}]+\}(?:_(?:\{[^}]+\}|\w))?|(?:[A-Za-zα-ωΑ-Ω]|\\[a-zA-Z]+)(?:[_^](?:\{[^{}]+\}|\\[a-zA-Z]+|[a-zA-Zα-ωΑ-Ω]|\d+))+|x(?:\d+|[itTj])|[A-Za-zα-ωΑ-Ω][₀-₉ᵢⱼₜₙ]+|[A-Za-z][⁰¹²³⁴⁵⁶⁷⁸⁹]+|p(?:θ|\\theta)|(?:dim|log|exp|sin|cos)\([α-ωΑ-Ω]\)|(?:[α-ωΑ-Ω]|\\(?:alpha|beta|gamma|delta|epsilon|sigma|eta|tau|theta|lambda|mu|pi|rho|phi|omega))(?:\s*[=≈≤≥]\s*[-+]?\d+(?:\.\d+)?)?)(?![\p{L}\p{N}_])/gu;
export function normalizeMath(input) {
  return input.trim().replace(/^\$\$?([\s\S]*?)\$\$?$/,'$1')
    .replace(/^\\\((.*)\\\)$/,'$1').replace(/^\\\[(.*)\\\]$/,'$1')
    .replace(/[−–]/g,'-').replace(/([A-Za-zα-ω])([₀-₉ᵢⱼₜₙ]+)/gu,(_,a,b)=>a+'_{'+[...b].map(d=>'0123456789ijtn'['₀₁₂₃₄₅₆₇₈₉ᵢⱼₜₙ'.indexOf(d)]).join('')+'}')
    .replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹]+/gu,b=>'^{'+[...b].map(d=>'⁰¹²³⁴⁵⁶⁷⁸⁹'.indexOf(d)).join('')+'}')
    .replace(/^x(\d+|[itTj])$/,'x_{$1}').replace(/^p(?:θ|\\theta)$/,'p_{\\theta}')
    .replace(/(?<!\\)\b(dim|log|exp|sin|cos)(?=\()/g,'\\$1')
    .replace(/([_^])(\d{2,})/g,'$1{$2}');
}
export const Math = memo(function Math({value,display=false}) {
  const source=normalizeMath(value);
  try {
    const html=katex.renderToString(source,{displayMode:display,throwOnError:true,strict:'ignore',trust:false,maxExpand:300,maxSize:12,output:'htmlAndMathml'});
    return <span dangerouslySetInnerHTML={{__html:html}}/>;
  } catch {
    return <span data-math-fallback style={{fontFamily:'serif',overflowWrap:'anywhere'}}>{source}</span>;
  }
});

export const MathText = memo(function MathText({text=''}) {
  const parts=[];
  let last=0;
  for(const match of text.matchAll(inline)){
    parts.push(text.slice(last,match.index));
    parts.push(<Math key={match.index} value={match[0]}/>);
    last=match.index+match[0].length;
  }
  parts.push(text.slice(last));
  return <>{parts}</>;
});
