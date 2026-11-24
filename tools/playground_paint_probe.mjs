import {readFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
import {recordNode,withRecordDom} from '../tests_frontend/record-test-dom.mjs';
if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use pinned Node.');
const registry=new Map(),saved=new Map();for(const name of ['HTMLElement','customElements','window'])saved.set(name,Object.getOwnPropertyDescriptor(globalThis,name));
globalThis.HTMLElement=class{};globalThis.customElements={get:name=>registry.get(name),define:(name,value)=>registry.set(name,value)};globalThis.window={};
let Workspace,renderBoard,Draft;
try{({renderBoard}=await import('../custom_components/vestahome/frontend/index.js'));({Draft}=await import('../custom_components/vestahome/frontend/editor.js'));Workspace=registry.get('vestahome-workspace');}
finally{for(const [name,descriptor]of saved){if(descriptor)Object.defineProperty(globalThis,name,descriptor);else delete globalThis[name];}}
const results=[];
for(const count of [64,128,200]){
  const samples=[];
  for(let sample=0;sample<11;sample++)await withRecordDom(()=>{
    const w=Object.assign(Object.create(Workspace.prototype),{preview:recordNode(),position:recordNode(),draft:new Draft({A:'A'}),capabilities:{boards:[],display:{A:'A'}},getAttribute:()=> 'Black'});let paints=0;
    w.paintBoard=(...args)=>{paints++;renderBoard(...args);};w.renderPreview();paints=0;const start=performance.now();for(let index=0;index<count;index++)w.renderPreview();
    if(sample)samples.push({paints,ms:performance.now()-start});
  });
  results.push({updates:count,paints:samples[0].paints,median_ms:+samples.map(row=>row.ms).toSorted((a,b)=>a-b)[5].toFixed(3)});
}
process.stdout.write(JSON.stringify({boundary:'Production Workspace.renderPreview/renderBoard, synthetic DOM; unchanged draft; excludes browser layout/HA/network',results},null,2)+'\n');
