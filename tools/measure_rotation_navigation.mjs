import fs from 'node:fs/promises';
import {performance} from 'node:perf_hooks';
import {RotationNavigation} from '../custom_components/vestahome/frontend/rotation-navigation.js';
const node=()=>({children:[],style:{},classList:{add(){}},setAttribute(){},replaceChildren(...values){this.children=values;},querySelectorAll(){return this.children;}});
globalThis.document={createElement:node};globalThis.Option=class{constructor(text,value){this.text=text;this.value=value;}};
const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111',samples=[];
for(const count of [100,1000,2500]){
  let reads=0;const categories=Array.from({length:80},(_,i)=>({id:id(i+1),name:'Folder '+i,parent:i?id(1):null}));
  const items=Array.from({length:count},(_,i)=>({id:id(i+100),name:'Rotation '+i,get category_id(){reads++;return id(i%80+1);}}));
  const navigation=new RotationNavigation(node(),Object.assign(node(),{value:''}),()=>{}),start=performance.now();navigation.update(categories,items);
  for(const row of categories)navigation.select(row.id);
  samples.push({count,categories:80,categoryReads:reads,milliseconds:performance.now()-start});
}
await fs.mkdir('artifacts',{recursive:true});await fs.writeFile('artifacts/six-pass-navigation-metrics.json',JSON.stringify({runtime:process.version,samples},null,2)+'\n');
console.log(JSON.stringify(samples));
