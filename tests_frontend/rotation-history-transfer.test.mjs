import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationHistory} from '../custom_components/vestahome/frontend/rotation-history.js';
import {RotationHistoryTransfer} from '../custom_components/vestahome/frontend/rotation-history-transfer.js';
import {RotationEditor} from '../custom_components/vestahome/frontend/rotation-editor.js';
import {ROTATION_LABELS} from '../custom_components/vestahome/frontend/board-labels.js';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
const message=()=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))});
const definition=count=>({version:1,frequency_minutes:5,duration_minutes:240,entries:Array.from({length:count},(_,index)=>({id:id(index+10),board:id(2),message:message(),transition:null}))});
function history(count=17){
  const scope={collection:id(1)},row={identity:id(3),revision:'4'},panel={scope,workspace:{values:new Set(['Blank'])}},reader=new RotationHistory(panel),requests=[],state={policy:'8',hook:null,retired:false};
  reader.request=async request=>{requests.push(request);if(request.op==='policy')return {collection:scope.collection,policy_revision:state.policy};const cursor=request.cursor,total=count,all=definition(count),entries=all.entries.slice(cursor,cursor+16),result={record:{id:row.identity,revision:row.revision,name:'Captured rotation'},cursor,total,next_cursor:cursor+entries.length<count?cursor+entries.length:null,definition:{...all,entries},slots:entries.map((_,index)=>({slot:cursor+index,at_utc:'2026-11-05T12:00:00Z'}))};await state.hook?.(result,request);return result;};
  const check=()=>{if(state.retired)throw Error('retired');};return {reader,scope,row,requests,state,check};
}
for(const count of [1,17,120])test(`History transfer reads all ${count} acknowledged occurrences and preserves order before returning`,async()=>{
  const f=history(count),value=await f.reader.readAll(f.scope,f.row,f.check);assert.equal(value.definition.entries.length,count);assert.deepEqual(value.definition.entries.map(entry=>entry.id),definition(count).entries.map(entry=>entry.id));assert.equal(value.name,'Captured rotation');assert.deepEqual(f.requests.filter(r=>r.op==='rotation_history_get').map(r=>r.cursor),Array.from({length:Math.ceil(count/16)},(_,i)=>i*16));assert(f.requests.every(r=>['policy','rotation_history_get'].includes(r.op)));
});
test('Out-of-range History policy revisions are refused before any occurrence read',async()=>{
  const f=history();f.state.policy='9223372036854775808';await assert.rejects(f.reader.readAll(f.scope,f.row,f.check));assert.equal(f.requests.length,1);assert.equal(f.requests[0].op,'policy');
});
for(const mode of ['early-terminal','duplicate','timing','total','revision','slot-order','slot-count','policy','retired'])test('Incomplete or changed History transfer rejects without returning a partial draft: '+mode,async()=>{
  const f=history();f.state.hook=(page,request)=>{if(mode==='early-terminal')page.next_cursor=null;else if(mode==='revision')page.record.revision='5';else if(mode==='slot-count')page.slots=[];else if(request.cursor){if(mode==='duplicate')page.definition.entries[0].id=id(10);if(mode==='timing')page.definition.frequency_minutes=10;if(mode==='total')page.total=18;if(mode==='slot-order')page.slots[0].slot=0;if(mode==='policy')f.state.policy='9';if(mode==='retired')f.state.retired=true;}};
  await assert.rejects(f.reader.readAll(f.scope,f.row,f.check));
});
function transfer({dirty=false,decision='overwrite'}={}){
  const fields=new Map(['name','frequency','duration','rotation-category'].map(key=>['[data-'+key+']',{value:key==='frequency'?'5':key==='duration'?'20':key==='name'?'Old draft':'folder'}])),calls=[],state={retired:false,sourceDenied:false,policy:'8',generation:'1',save:true};
  const owner={working:false,librarySession:1,library:{open:true,close(){this.open=false;}},client:{owned:true,unresolved:false,async ownedPolicy(){return {collection:id(1),policy_revision:state.policy,generation:state.generation};},async validateRotationSource(identity){calls.push(['source',identity]);if(state.sourceDenied)throw Error('denied');}},workspace:{values:new Set(['Blank'])},pageEntries:[]};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{owner,active:true,epoch:1,pending:null,host:{querySelector:s=>fields.get(s)},entries:definition(2).entries,saved:{id:'old',revision:'2'},savedSelect:{value:'old'},boardsNav:{open:true},rotationsNav:{open:false},render(){calls.push('render');},async run(action){owner.working=true;try{await action(()=>{if(state.retired)throw Error('retired');});}finally{owner.working=false;}},draftReview:{async draft(){calls.push('decision');return decision;},async save(){calls.push('save');if(state.save instanceof Error)throw state.save;return state.save;}}});
  editor.markDraftClean();if(dirty)fields.get('[data-name]').value='Dirty draft';
  const read=async check=>{calls.push('read');check();return {name:'Captured rotation',definition:definition(17)};},current=()=>{if(state.retired)throw Error('retired');};return {editor,state,calls,read,current};
}
test('Verified draft adoption retires only its obsolete saved-record warning',async()=>{
  for(const text of [ROTATION_LABELS.RotationDraftRecordChanged,'Uncertain publication remains unresolved']){
    const f=transfer(),notice={textContent:text};f.editor.notice={querySelector:()=>notice};
    assert.equal(await new RotationHistoryTransfer(f.editor).load(f.read,f.current),true);
    assert.equal(notice.textContent,text===ROTATION_LABELS.RotationDraftRecordChanged?'':text);
  }
  const f=transfer(),notice={textContent:ROTATION_LABELS.RotationDraftRecordChanged};f.editor.notice={querySelector:()=>notice};
  await assert.rejects(new RotationHistoryTransfer(f.editor).load(async()=>{throw Error('failed read');},f.current));
  assert.equal(notice.textContent,ROTATION_LABELS.RotationDraftRecordChanged);
});

test('History adoption creates a detached dirty draft only after complete reads and current source admission',async()=>{
  const f=transfer(),loaded=await new RotationHistoryTransfer(f.editor).load(f.read,f.current);assert.equal(loaded,true);assert.equal(f.editor.entries.length,17);assert.equal(f.editor.saved,null);assert.equal(f.editor.cleanDraft,null);assert.equal(f.editor.host.querySelector('[data-name]').value,'Captured rotation');assert.deepEqual(f.calls,['read',['source',id(2)],'render']);
});
for(const mode of ['cancel','save-cancel','save-fail','source-denied','retired','draft-changed','policy-changed'])test('Failed/cancelled guarded History adoption preserves its original draft: '+mode,async()=>{
  const f=transfer({dirty:true,decision:mode==='cancel'?'cancel':mode.startsWith('save')?'save':'overwrite'}),before=f.editor.draftSnapshot(),saved=f.editor.saved,entries=f.editor.entries;
  if(mode==='save-cancel')f.state.save=false;if(mode==='save-fail')f.state.save=Error('unknown original');if(mode==='source-denied')f.state.sourceDenied=true;
  const read=async check=>{const result=await f.read(check);if(mode==='retired')f.state.retired=true;if(mode==='draft-changed')f.editor.host.querySelector('[data-name]').value='External edit';if(mode==='policy-changed')f.state.policy='9';return result;};
  if(['cancel','save-cancel'].includes(mode))assert.equal(await new RotationHistoryTransfer(f.editor).load(read,f.current),false);else await assert.rejects(new RotationHistoryTransfer(f.editor).load(read,f.current));
  assert.equal(f.editor.entries,entries);assert.equal(f.editor.saved,saved);if(mode!=='draft-changed')assert.equal(f.editor.draftSnapshot(),before);assert.equal(f.calls.includes('render'),false);
});
test('An unresolved original, busy Library or pending publication admits no History transfer',async()=>{
  for(const mode of ['unresolved','busy','pending']){const f=transfer();if(mode==='unresolved')f.editor.owner.client.unresolved=true;if(mode==='busy')f.editor.owner.working=true;if(mode==='pending')f.editor.pending={};assert.equal(await new RotationHistoryTransfer(f.editor).load(f.read,f.current),false);assert.deepEqual(f.calls,[]);}
});
test('Rehosted footer timing controls are resolved before any History draft replacement',async()=>{
  for(const missing of [false,true]){
    const f=transfer(),original=f.editor.host.querySelector,frequency=original('[data-frequency]'),duration=original('[data-duration]'),before=f.editor.entries;
    f.editor.host.querySelector=selector=>['[data-frequency]','[data-duration]'].includes(selector)?null:original(selector);f.editor.layout={footer:{querySelector:selector=>missing?null:selector==='[data-frequency]'?frequency:selector==='[data-duration]'?duration:null}};
    if(missing){await assert.rejects(new RotationHistoryTransfer(f.editor).load(f.read,f.current));assert.equal(f.editor.entries,before);assert.equal(f.editor.saved.id,'old');}
    else{assert.equal(await new RotationHistoryTransfer(f.editor).load(f.read,f.current),true);assert.equal(frequency.value,5);assert.equal(duration.value,240);assert.equal(f.editor.entries.length,17);}
  }
});
