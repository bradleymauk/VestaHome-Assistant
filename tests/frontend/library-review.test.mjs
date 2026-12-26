import test from 'node:test';
import {browserUser} from './library-session.mjs';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as bridge from './library-review.js';
import {LibraryClient} from '../../custom_components/vestahome/frontend/library-client.js';

const origin='http://127.0.0.1:8765',token='a'.repeat(43);
const reply=value=>({ok:true,json:async()=>value});
test('Review bridge exports transport only, with no alternate Library model or interface',()=>{
  assert.deepEqual(Object.keys(bridge),['reviewLibraryTransport']);
  const html=readFileSync(new URL('./workspace-review.html',import.meta.url),'utf8'),workspace=readFileSync(new URL('../../custom_components/vestahome/frontend/index.js',import.meta.url),'utf8');
  assert.doesNotMatch(html,/mountReviewLibrary|ReviewSchedulePanel|libraryMode/);
  assert.doesNotMatch(workspace,/libraryMode/);assert.match(workspace,/this.libraryPanel=new LibraryPanel\(/);
  assert.match(html,/PRODUCT UI · SYNTHETIC DATA ONLY/);
});
test('Review bridge never contacts HA, remote origins, altered origins or an unadmitted static host',async()=>{
  for(const address of ['http://homeassistant.local:8123','http://127.0.0.1.evil:8765','https://127.0.0.1:8765','http://localhost:8765',origin+'/path','file:///review.html']){
    const request=bridge.reviewLibraryTransport({origin:address,token,send:()=>assert.fail('No request to an unadmitted origin')});
    await assert.rejects(request({type:'vestahome/library',action:'status'}),{code:'library_unavailable'});
  }
});
test('Review bridge requires the server capability and forwards Library commands only',async()=>{
  for(const capability of ['',null,'__REVIEW_LIBRARY_TOKEN__','a'.repeat(42)]){
    const request=bridge.reviewLibraryTransport({origin,token:capability,send:()=>assert.fail('No request without the server capability')});
    await assert.rejects(request({type:'vestahome/library',action:'status'}),{code:'library_unavailable'});
  }
  const request=bridge.reviewLibraryTransport({origin,token,send:()=>assert.fail('No board/HA commands')});
  await assert.rejects(request({type:'vestahome/send'}),{code:'library_unavailable'});
});
test('Only the fixed same-origin Library endpoint receives the capability, with no cookies or token in URLs',async()=>{
  const command={type:'vestahome/library',action:'status'},calls=[];
  const request=bridge.reviewLibraryTransport({origin,token,send:async(...args)=>{calls.push(args);return reply({state:'ready',error:null,catalog:true});}});
  assert.deepEqual(await request(command),{state:'ready',error:null,catalog:true});
  assert.equal(calls[0][0],origin+'/__review/library');assert.equal(calls[0][1].credentials,'omit');assert.equal(calls[0][1].cache,'no-store');
  assert.equal(calls[0][1].headers['X-VestaHome-Review'],token);assert.deepEqual(JSON.parse(calls[0][1].body),command);
});
test('Production LibraryClient keeps its real receipt/codec pipeline over the synthetic transport',async()=>{
  const collection='00000000-0000-4000-8000-000000000001',identity='00000000-0000-4000-8000-000000000002',nonce='00000000-0000-4000-8000-000000000003',commands=[];
  const request=bridge.reviewLibraryTransport({origin,token,send:async(_url,options)=>{
    const envelope=JSON.parse(options.body);if(envelope.action==='status')return reply({state:'ready',error:null,catalog:true,connected:true});
    const descriptor=JSON.parse(envelope.payload);commands.push(descriptor);
    assert.equal(descriptor.version,2);
    const result=descriptor.op==='policy'?{collection,generation:'2',policy_revision:'1',group:null,role:null,aliases:{}}
      :descriptor.op==='prepare'?{token:{collection_id:collection,sequence:'1',nonce},confirmation_required:false}
      :{generation:'3',references:[[identity,'2']],affected:null};
    return reply({payload:JSON.stringify({version:2,result})});
  }});
  const client=new LibraryClient(new Set(['Blank']));client.connect({user:browserUser(),connection:{connected:true},callWS:request});await client.status();
  const result=await client.mutate('edit',{identity,revision:'1',name:'Edited',category_id:collection});
  assert.equal(result.references[0].revision,'2');assert.equal(client.catalog,true);assert.equal(client.unresolved,false);
  assert.deepEqual(commands.map(command=>command.op),['policy','direct']);
  assert.deepEqual(commands[1].arguments,{identity,revision:'1',name:'Edited',category_id:collection});
  assert.equal(commands[1].policy_revision,'1');assert.match(commands[1].nonce,/^[0-9a-f-]{36}$/);
});
test('Typed backend errors retain the production client error boundary',async()=>{
  const request=bridge.reviewLibraryTransport({origin,token,send:async()=>({ok:false,json:async()=>({error:'duplicate_name'})})});
  const client=new LibraryClient(new Set(['Blank']));client.connect({connection:{connected:true},callWS:request});
  await assert.rejects(client.status(),{code:'duplicate_name'});
});
test('Preview transport preserves native overlap and captures input without replay',async()=>{
  let release,started=0;const calls=[],barrier=new Promise(resolve=>{release=resolve;});
  const request=bridge.reviewLibraryTransport({origin,token,send:async(_url,options)=>{calls.push(JSON.parse(options.body));if(++started===1)await barrier;return reply({name:'Synthetic'});}});
  const first=request({type:'vestahome/profile',action:'read'}),command={type:'vestahome/profile',action:'save',name:'Alex'},second=request(command);command.name='Changed';
  await Promise.resolve();assert.equal(started,2);release();await Promise.all([first,second]);assert.equal(started,2);assert.equal(calls[1].name,'Alex');
});
