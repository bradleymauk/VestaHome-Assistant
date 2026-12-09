import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
import {RotationBrowser} from '../custom_components/vestahome/frontend/rotation-browser.js';
import {recordNode,withRecordDom} from '../tests/frontend/record-test-dom.mjs';

if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use the pinned Node runtime.');
const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
const samples=[];
for(let sample=0;sample<11;sample++)await withRecordDom(async document=>{
  let writes=0,reads=0,created=0;
  const create=document.createElement;
  document.createElement=tag=>{
    const node=create(tag);created++;
    for(const key of ['disabled','hidden','draggable','tabIndex']){
      let value=node[key];Object.defineProperty(node,key,{get:()=>value,set:next=>{writes++;value=next;},configurable:true});
    }
    return node;
  };
  const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
  const definition={version:1,frequency_minutes:5,duration_minutes:20,entries:[1,2].map(n=>({id:id(n),board:id(99),message,transition:null}))};
  const items=Array.from({length:128},(_,n)=>({id:id(n+100),name:'Rotation '+n,category_id:'source',revision:'1',trashed:false,can_edit:true,available:true,definition}));
  const host=recordNode(),editor={active:true,epoch:1,rotationsNav:{open:true},savedSelect:{value:''},
    navigation:{loaded:true,collection:id(999),generation:'1',policyRevision:'1',selected:'source',items,byCategory:new Map([['source',items]])},
    owner:{working:false,client:{unresolved:false},workspace:{values:new Set(['Blank']),isConnected:true},board(node){node.dataset.rendered='';}},
    async request(op,args){reads++;return structuredClone(op==='rotation_get_batch'?{generation:args.generation,entries:args.identities.map(identity=>items.find(row=>row.id===identity))}:items.find(row=>row.id===args.identity));}};
  editor.owner.client.ownedPolicy=async()=>({collection:editor.navigation.collection,generation:editor.navigation.generation,policy_revision:'1'});
  const browser=new RotationBrowser(editor,host);await browser.read(()=>{});
  writes=0;for(let i=0;i<6;i++)browser.sync();const unchangedWrites=writes;
  reads=created=0;const started=performance.now();
  editor.owner.carouselMutations={active:{type:'rotation',action:'move'},pending:[]};
  for(let index=0;index<3;index++){
    const prior=items[index],next={...prior,category_id:'destination',revision:'2'};
    browser.retainMoveDefinition(prior,next,false,{definition_unchanged:true,collection:id(999),policy_revision:'1',base_generation:String(index+1),generation:String(index+2)});
    items[index]=next;editor.navigation.generation=String(index+2);editor.navigation.byCategory.set('source',items.filter(row=>row.category_id==='source'));
    await browser.read(()=>{},{reset:false,retainVerified:true,deferBackfill:index<2&&typeof browser.finishDeferredBackfill==='function'});
  }
  editor.owner.carouselMutations.active=null;
  await browser.finishDeferredBackfill?.();
  assert.equal(browser.records.size,20);assert.ok([...browser.records.values()].every(row=>row.category_id==='source'));
  if(sample)samples.push({ms:performance.now()-started,reads,created,unchangedWrites});
  browser.clear();
});
const median=key=>samples.map(row=>row[key]).toSorted((a,b)=>a-b)[5];
process.stdout.write(JSON.stringify({boundary:'Production RotationBrowser and carousels; synthetic DOM and already verified metadata deltas. Excludes HA, browser layout and network.',samples:10,preview_reads:median('reads'),created_nodes:median('created'),unchanged_control_writes_six_syncs:median('unchangedWrites'),median_ms:+median('ms').toFixed(3)},null,2)+'\n');
