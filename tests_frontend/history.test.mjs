import test from 'node:test';
import assert from 'node:assert/strict';
import {HistoryClient,HistoryPanel} from '../custom_components/vestahome/frontend/history-panel.js';
import {Draft} from '../custom_components/vestahome/frontend/editor.js';

const values=new Set(['Blank','A']),store='00000000-0000-0000-0000-000000000001',identity='00000000-0000-0000-0000-000000000002';
const entry={id:identity,target_id:'synthetic',target_name:'Synthetic board',source:'playground',published_utc:'2026-10-18T12:00:00Z'};
const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('A'))};
function client(reply) {const result=new HistoryClient(values);result.connect({connection:{connected:true},callWS:async request=>({payload:JSON.stringify(typeof reply==='function'?reply(JSON.parse(request.payload)):reply)})});return result;}
test('History lists are bounded metadata only and point reads require exact displayed store/revision/source identity',async()=>{
  const c=client(request=>request.op==='get'?{store_id:store,revision:'1',record:{...entry,message}}:{store_id:store,revision:'1',entries:[entry]});
  const page=await c.list();assert.equal(page.entries.length,1);assert.equal(Object.hasOwn(page.entries[0],'message'),false);
  assert.deepEqual((await c.get(page,page.entries[0])).message,message);
  for(const change of [{store_id:identity},{revision:'2'},{record:{...entry,target_name:'Changed',message}},{record:{...entry,message:{...message,rows:5}}}]){
    const bad=client({store_id:store,revision:'1',record:{...entry,message},...change});await assert.rejects(bad.get(page,entry));
  }
});
test('History rejects duplicate/oversized lists, payloads in metadata, invalid revisions and labels',async()=>{
  for(const change of [{entries:[entry,entry]},{entries:Array(31).fill(entry)},{entries:[{...entry,message}]},{revision:'01'},{revision:'9223372036854775808'},{entries:[{...entry,target_name:'bad\nname'}]},{entries:[{...entry,source:'observed'}]}]){
    await assert.rejects(client({store_id:store,revision:'1',entries:[entry],...change}).list());
  }
});
test('History client suppresses disconnected replies and admits no second pending request',async()=>{
  let release;const c=new HistoryClient(values),hass={connection:{connected:true},callWS:()=>new Promise(resolve=>{release=resolve;})};c.connect(hass);
  const pending=c.list();await assert.rejects(c.list(),{code:'library_busy'});c.disconnect();release({payload:JSON.stringify({store_id:store,revision:'0',entries:[]})});await assert.rejects(pending,{code:'history_session_changed'});assert.equal(c.busy,false);
});
function panel() {
  const events=[],draft=new Draft({A:'A'}),nodes=new Map();
  const value=Object.assign(Object.create(HistoryPanel.prototype),{epoch:1,working:false,scope:{store_id:store,revision:'1',entries:[entry]},selected:entry,metadata:{display:{}},workspace:{isConnected:true,draft,values,session:{generation:1},stopPreview:()=>events.push('stop'),edit:fn=>{events.push('edit');fn();},input:{focus:()=>events.push('focus')}},client:{get:async()=>({...entry,message})},renderer:()=>events.push('preview')});
  value.dialog={open:true,close(){this.open=false;events.push('close');}};
  value.q=key=>{if(!nodes.has(key))nodes.set(key,{replaceChildren(){},hidden:false,disabled:false,textContent:'',children:[{setAttribute(){}}]});return nodes.get(key);};value.controls=()=>{};
  return {value,events,draft};
}
test('History selection only previews; explicit use is one undoable draft load, never a publish',async()=>{
  const {value,events,draft}=panel();await value.select(entry);assert.deepEqual(events,['preview']);assert.equal(draft.revision,0);assert.equal(draft.cells[0],'Blank');
  await value.load();assert.deepEqual(events,['preview','stop','edit','close','focus']);assert.equal(draft.cells[0],'A');draft.history();assert.equal(draft.cells[0],'Blank');
});
test('History transfer rejects a newer draft, target session, stale point or closed dialog',async()=>{
  for(const mode of ['draft','session','point','closed']){
    const {value,events,draft}=panel();await value.select(entry);events.length=0;
    if(mode==='draft')draft.revision++;if(mode==='session')value.workspace.session.generation++;if(mode==='closed')value.dialog.open=false;
    if(mode==='point')value.client.get=async()=>{throw Object.assign(new Error('synthetic'),{code:'stale_history'});};
    await value.load();assert.equal(events.includes('edit'),false,mode);assert.equal(draft.cells[0],'Blank');
  }
});
test('Detached History preview reply is discarded without rendering or changing the draft',async()=>{
  const {value,events,draft}=panel();let release;value.client.get=()=>new Promise(resolve=>{release=resolve;});const pending=value.select(entry);value.epoch++;value.dialog.open=false;release({...entry,message});await pending;assert.deepEqual(events,[]);assert.equal(draft.revision,0);
});
test('An old History operation cannot release the busy state of a newer dialog operation',async()=>{
  const {value}=panel();let finishFirst,finishSecond;
  const first=value.run(()=>new Promise(resolve=>{finishFirst=resolve;}));
  value.epoch++;value.operation=null;value.working=false;
  const second=value.run(()=>new Promise(resolve=>{finishSecond=resolve;}));
  finishFirst();await first;assert.equal(value.working,true);
  finishSecond();await second;assert.equal(value.working,false);
});
