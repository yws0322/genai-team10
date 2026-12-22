const {buildSync}=require('esbuild');
const React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
const assert=require('node:assert/strict');
const {outputFiles}=buildSync({entryPoints:['animation/GuidedMath.jsx'],bundle:true,platform:'node',packages:'external',write:false});
const lib={exports:{}};
new Function('module','require',outputFiles[0].text)(lib,require);
const {MathText,Math:Formula}=lib.exports;
const render=text=>renderToStaticMarkup(React.createElement(MathText,{text}));
for(const text of ['η = 0','dim(τ)','x_T','x_{t-1}','x₀','pθ','σ_t','\\sigma_t','αᵢ','\\(p_\\theta(x_t)\\)','$$\\frac{x_{t-1}}{\\sqrt{\\alpha_t}}$$','x^2','\\[\\epsilon_\\theta(x_t,t)\\]','\\hat{x}_0']){
  const html=render(text);
  assert.ok(html.includes('class="katex"')&&!html.includes('fallback'),text+' '+html.slice(0,100));
  assert.equal(html.match(/class="katex"/g).length,1);
}
assert.match(render('xt'),/msub/);
assert.match(render('xT'),/msub/);
assert.match(render('x_T'),/msub/);
assert.match(render('x₀'),/msub/);
assert.match(render('pθ'),/msub/);
assert.equal(render('DDIM 10× to 50× faster on CIFAR-10'),'DDIM 10× to 50× faster on CIFAR-10');
assert.match(renderToStaticMarkup(React.createElement(Formula,{value:'$x_0$'})),/msub/);
console.log('KaTeX checks passed');
