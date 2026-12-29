import test from 'node:test';
import assert from 'node:assert/strict';
import {HistoryClient,HistoryPanel,historySelection,historyDeletion,historyCaptureWarning} from '../../custom_components/vestahome/frontend/history-panel.js';
import {Draft} from '../../custom_components/vestahome/frontend/editor.js';
import {ManagePanel} from '../../custom_components/vestahome/frontend/manage-panel.js';
import {historyCapturedTime,capturedTime} from '../../custom_components/vestahome/frontend/library-client.js';
import {recordNode} from './record-test-dom.mjs';
import {loseCommittedHistoryReply} from './history-reply-loss.mjs';

const values=new Set(['Blank','A']),store='00000000-0000-0000-0000-000000000001',identity='00000000-0000-0000-0000-000000000002';

test('Background History reads preserve unchanged selection and preview and defer while actions own the surface',async()=>{
  const panel=Object.assign(Object.create(HistoryPanel.prototype),{working:false,dialog:{open:true},confirm:{open:false},workspace:{isConnected:true},scope:{revision:'1',entries:[]},client:{pending:null},selection:new Set(['selected']),preview:{captured:true}});
  let reads=0,adoptions=0,controls=0;const preview=panel.preview,selection=panel.selection;panel.client.list=async()=>{reads++;return structuredClone(panel.scope);};panel.controls=()=>controls++;panel.adopt=()=>adoptions++;
  await panel.observe();assert.equal(adoptions,0);assert.equal(controls,0);assert.equal(panel.working,false);assert.equal(panel.preview,preview);assert.equal(panel.selection,selection);
  panel.client.list=async()=>{reads++;return {revision:'2',entries:[]};};await panel.observe();assert.equal(adoptions,1);
  for(const blocked of ['working','confirmation','pending','closed','disconnected']){panel.working=blocked==='working';panel.confirm.open=blocked==='confirmation';panel.client.pending=blocked==='pending'?{}:null;panel.dialog.open=blocked!=='closed';panel.workspace.isConnected=blocked!=='disconnected';await panel.observe();}
  assert.equal(reads,2);
});

test('Quiet History observation retains a single drain and never pulses action controls',async()=>{
  const {value}=panel();value.confirm={open:false};let finish,reads=0,locks=0;
  value.client.list=()=>{reads++;return new Promise(resolve=>finish=resolve);};value.controls=()=>locks++;
  const scope=value.scope,observing=value.observe();await Promise.resolve();
  assert.equal(value.workDrain,value.observation);assert.equal(value.working,false);assert.equal(locks,0);
  value.observe();assert.equal(reads,1);finish(structuredClone(scope));await observing;
  assert.equal(value.scope,scope);assert.equal(locks,0);assert.equal(value.observation,null);assert.equal(value.workDrain,null);
});

test('An explicit History action waits for observation and suppresses its obsolete adoption',async()=>{
  const {value}=panel();value.confirm={open:false};let finish,actions=0,adoptions=0;
  value.client.list=()=>new Promise(resolve=>finish=resolve);value.adopt=()=>adoptions++;
  const scope=value.scope,observing=value.observe();await Promise.resolve();
  const action=value.run(async valid=>{valid();actions++;assert.equal(value.scope,scope);});
  assert.equal(value.working,true);assert.equal(actions,0);
  finish({...scope,revision:'2'});await Promise.all([observing,action]);
  assert.equal(actions,1);assert.equal(adoptions,0);assert.equal(value.working,false);assert.equal(value.workDrain,null);
});

test('Late History observations cannot replace a retired view, confirmation or new selection',async()=>{
  for(const mode of ['closed','disconnected','connection','generation','scope','selection','preview','confirmation']){
    const {value}=panel();value.confirm={open:false};value.workspace._hass={connection:{}};value.client.generation=1;let finish,adoptions=0;
    value.client.list=()=>new Promise(resolve=>finish=resolve);value.adopt=()=>adoptions++;
    const observing=value.observe();await Promise.resolve();const page={...value.scope,revision:'2'};
    if(mode==='closed')value.dialog.open=false;if(mode==='disconnected')value.workspace.isConnected=false;
    if(mode==='connection')value.workspace._hass.connection={};if(mode==='generation')value.client.generation++;
    if(mode==='scope')value.scope={...value.scope};if(mode==='selection')value.selection=new Set();
    if(mode==='preview')value.preview={};if(mode==='confirmation')value.confirm.open=true;
    finish(page);await observing;assert.equal(adoptions,0,mode);assert.equal(value.observation,null,mode);
  }
});

test('A genuine observation failure invalidates History once without replaying any action',async()=>{
  const {value}=panel();value.confirm={open:false};let reads=0;
  value.client.list=async()=>{reads++;throw new Error('synthetic read failure');};
  await value.observe();assert.equal(value.scope,null);assert.equal(value.working,false);assert.equal(value.client.pending,undefined);
  assert.equal(value.q('[data-notice]').textContent,'History unavailable. Refresh before continuing.');
  await value.observe();assert.equal(reads,1);
});

test('A failed quiet read cannot clear a foreground action that already owns History',async()=>{
  const {value}=panel();value.confirm={open:false};let reject,actions=0;
  value.client.list=()=>new Promise((_resolve,fail)=>reject=fail);
  const scope=value.scope,observing=value.observe();await Promise.resolve();
  const action=value.run(async valid=>{valid();actions++;});reject(new Error('synthetic old read'));
  await Promise.all([observing,action]);assert.equal(value.scope,scope);assert.equal(actions,1);assert.equal(value.workDrain,null);
});

test('A queued History action cannot dispatch after its connection or client generation changes',async()=>{
  for(const mode of ['connection','generation']){
    const {value}=panel();value.confirm={open:false};value.workspace._hass={connection:{}};value.client.generation=1;let finish,actions=0;
    value.client.list=()=>new Promise(resolve=>finish=resolve);
    const observing=value.observe();await Promise.resolve();const page=value.scope;
    const action=value.run(async()=>{actions++;});
    if(mode==='connection')value.workspace._hass.connection={};else value.client.generation++;
    finish(page);await Promise.all([observing,action]);assert.equal(actions,0,mode);assert.equal(value.workDrain,null,mode);
  }
});

test('Unconfirmed History capture never claims rollback or asks for another publication',()=>{
  const warning=historyCaptureWarning('failed');assert.match(warning,/save was not confirmed/);assert.match(warning,/do not republish solely to repair History/);assert.doesNotMatch(warning,/was not saved|rolled back/);
  for(const status of [undefined,'idle','pending','saved'])assert.equal(historyCaptureWarning(status),'');
});
const entry={id:identity,target_id:'synthetic',target_name:'Synthetic board',source:'playground',published_utc:'2026-10-18T12:00:00Z'};
const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('A'))};
function client(reply) {const result=new HistoryClient(values);result.connect({connection:{connected:true},callWS:async request=>({payload:JSON.stringify({schema_version:5,...(typeof reply==='function'?reply(JSON.parse(request.payload)):reply)})})});return result;}

test('History preserves canonical .NET seven-digit timestamps alongside native microseconds',async()=>{
  for(const published_utc of ['2026-11-05T12:00:00Z','2026-11-05T12:00:00.123456Z','2026-11-05T12:00:00.1234567Z','2026-11-05T12:00:00.0000000Z']){
    const page=await client({store_id:store,revision:'1',entries:[{...entry,published_utc}]}).list();assert.equal(page.entries[0].published_utc,published_utc);assert.equal(historyCapturedTime(published_utc),true);
  }
  for(const time of ['2026-11-05T12:00:00.000000Z','2026-11-05T12:00:00.123Z','2026-11-05T12:00:00.12345678Z','2026-02-30T12:00:00.1234567Z','2026-11-05T12:00:00.1234567+00:00'])assert.equal(historyCapturedTime(time),false);
  assert.equal(capturedTime('2026-11-05T12:00:00.1234567Z'),false);
});
test('History lists are bounded metadata only and point reads require exact displayed store/revision/source identity',async()=>{
  const c=client(request=>request.op==='get'?{store_id:store,revision:'1',record:{...entry,message}}:{store_id:store,revision:'1',entries:[entry]});
  const page=await c.list();assert.equal(page.entries.length,1);assert.equal(Object.hasOwn(page.entries[0],'message'),false);
  assert.deepEqual((await c.get(page,page.entries[0])).message,message);
  for(const change of [{store_id:identity},{revision:'2'},{record:{...entry,target_name:'Changed',message}},{record:{...entry,product:'Note',message:{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('A'))}}},{record:{...entry,message:{...message,rows:5}}}]){
    const bad=client({store_id:store,revision:'1',record:{...entry,message},...change});await assert.rejects(bad.get(page,entry));
  }
});
test('History rejects duplicate/oversized lists, payloads in metadata, invalid revisions and labels',async()=>{
  for(const change of [{entries:[entry,entry]},{entries:Array(31).fill(entry)},{entries:[{...entry,message}]},{revision:'01'},{revision:'9223372036854775808'},{entries:[{...entry,target_name:'bad\nname'}]},{entries:[{...entry,source:'preview'}]}]){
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
  value.manager={refreshFocus:()=>value.q('active-tab')};
  ManagePanel.prototype.beginEditor.call({history:value,scheduled:{},workspace:value.workspace},null);
  value.q=key=>{if(!nodes.has(key))nodes.set(key,Object.assign(historyNode(),{hidden:false}));return nodes.get(key);};value.controls=()=>{};
  return {value,events,draft};
}

test('History click waits for a cancelled hover read without clearing rows or reporting unavailability',async()=>historyDocument(async()=>{
  const {value,events}=panel();let release,reads=0,cancels=0;
  const reply={payload:JSON.stringify({schema_version:5,store_id:store,revision:'1',record:{...entry,message}})};
  const hass={connection:{connected:true},callWS:()=>{reads++;return reads===1?new Promise(resolve=>release=resolve):Promise.resolve(reply);}};
  value.client=new HistoryClient(values);value.client.connect(hass);value.workspace._hass=hass;value.hover={cancel(){cancels++;}};
  const scope=value.scope,hover=value.client.get(scope,entry),click=value.select(entry);
  await Promise.resolve();assert.equal(reads,1);assert.equal(value.scope,scope);assert.equal(value.q('[data-notice]').textContent,'');assert.equal(value.working,false);assert.ok(value.previewRead);
  release(reply);await Promise.all([hover,click]);
  assert.equal(reads,2);assert.equal(value.scope,scope);assert.equal(value.selected,entry);assert.deepEqual(events,['preview']);assert.equal(value.q('[data-notice]').textContent,'');assert.equal(value.client.readDrain,null);assert.ok(cancels>0);
}));

test('History click waiting for hover cannot dispatch across connection retirement',async()=>{
  const {value}=panel();let release,reads=0,actions=0;
  const hass={connection:{connected:true},callWS:()=>{reads++;return new Promise(resolve=>release=resolve);}};
  value.client=new HistoryClient(values);value.client.connect(hass);value.workspace._hass=hass;
  const hover=value.client.list(),rejected=assert.rejects(hover,{code:'history_session_changed'}),action=value.run(async()=>actions++);
  value.client.retire();release({payload:JSON.stringify({schema_version:5,store_id:store,revision:'1',entries:[entry]})});await Promise.all([rejected,action]);
  assert.equal(actions,0);assert.equal(reads,1);assert.equal(value.scope,null);assert.match(value.q('[data-notice]').textContent,/History unavailable/);
});

test('History refresh clears obsolete failure text while retaining an unresolved original warning',async()=>{
  for(const pending of [null,{}]){
    const {value}=panel();let release,started;const reading=new Promise(resolve=>started=resolve);value.client.pending=pending;value.client.list=()=>{started();return new Promise(resolve=>release=resolve);};value.adopt=()=>{};
    value.scope=null;value.q('[data-notice]').textContent='History unavailable. Refresh before continuing.';
    const loading=value.refresh();assert.equal(value.q('[data-entries]').dataset.listState,'loading');assert.equal(value.q('[data-notice]').textContent,pending?'Deletion outcome is not confirmed. Check the original deletion; do not start another.':'');
    await reading;release({store_id:store,revision:'1',entries:[]});await loading;
  }
});

test('Failed History refresh hides initialization instead of implying a missing store',async()=>{
  const {value}=panel();value.q('[data-initialize]').hidden=false;
  await value.run(async()=>{throw new Error('synthetic read failure');});
  assert.equal(value.q('[data-initialize]').hidden,true);
  assert.equal(value.q('[data-notice]').textContent,'History unavailable. Refresh before continuing.');assert.equal(value.scope,null);
});

test('An admitted empty History displays its message in the list, retaining pending-outcome feedback separately',()=>{
  const {value}=panel();value.client.pending=null;
  value.adopt({...scope,entries:[]});
  assert.equal(value.q('[data-entries]').dataset.listState,'empty');
  assert.equal(value.q('[data-entries]').textContent,'no board publishes yet');
  assert.equal(value.q('[data-notice]').textContent,'');
  value.client.pending={};value.adopt({...scope,entries:[]});
  assert.equal(value.q('[data-entries]').dataset.listState,'empty');
  assert.match(value.q('[data-notice]').textContent,/original deletion needs its outcome checked/);
});
for(const product of ['Flagship','Note']){
  for(const outcome of ['load','draft replaced','target changed']){
    test(product+' History transfers only to the reviewed draft · '+outcome,()=>historyDocument(async()=>{
      const {value,events}=panel(),workspace=value.workspace;
      const draft=workspace.draft=new Draft({A:'A'},product);
      const note=workspace.notePlayground=product==='Note'?{active:true,canBrowse:true,values,generation:1}:null;
      ManagePanel.prototype.beginEditor.call({history:value,scheduled:{},workspace},note);
      const selected={...entry,product,source:'physical'};
      value.scope.entries=[selected];
      const frame=note?{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('A'))}:message;
      value.client.get=async()=>({...selected,message:frame});
      await value.select(selected);
      assert.equal(value.preview.record.message,frame);assert.equal(draft.revision,0);
      events.length=0;
      const held=Promise.withResolvers(),started=Promise.withResolvers();
      value.client.get=()=>{started.resolve();return held.promise;};
      const action=value.load();
      await started.promise;
      if(outcome==='draft replaced')workspace.draft=new Draft({A:'A'},product);
      if(outcome==='target changed'){if(note)note.generation++;else workspace.session.generation++;}
      if(outcome==='load'&&note)workspace.session.generation++;
      held.resolve({...selected,message:frame});
      await action;
      if(outcome==='load'){
        assert.deepEqual(events,['edit','close']);
        assert.equal(value.closeFocus(),workspace.input);
        assert.equal(draft.cells[0],'A');draft.history();
      }else assert.equal(events.includes('edit'),false);
      assert.equal(draft.cells[0],'Blank');assert.equal(workspace.draft.cells[0],'Blank');
    }));
  }
}

test('History extends only the single selected row; multi-selection clears preview without reading another payload',()=>historyDocument(async()=>{
  const {value}=panel(),first={...entry,id:identity},other={...entry,id:second},rows=[first,other].map(item=>({dataset:{identity:item.id},children:[],append(child){this.children.push(child);}})),reads=[];
  value.scope={...scope,entries:[first,other]};value.q('[data-entries]').children=rows;value.client.get=async(_scope,item)=>{reads.push(item.id);return {...item,message};};
  await value.select(first);assert.equal(rows[0].children[0],value.q('[data-detail]'));assert.equal(value.q('[data-detail]').hidden,false);
  await value.select(other,{ctrlKey:true});assert.equal(value.selection.size,2);assert.equal(value.preview,null);assert.equal(value.q('[data-detail]').hidden,true);assert.deepEqual(reads,[identity]);
  await value.select(first,{ctrlKey:true});assert.equal(value.selection.size,1);assert.equal(value.selected.id,second);assert.equal(rows[1].children[0],value.q('[data-detail]'));assert.deepEqual(reads,[identity,second]);
}));
test('History transfer rejects a newer draft, target session, stale point or closed dialog',()=>historyDocument(async()=>{
  for(const mode of ['draft','session','point','closed']){
    const {value,events,draft}=panel();await value.select(entry);events.length=0;
    assert.equal(value.preview.record.id,entry.id);
    if(mode==='draft')draft.revision++;if(mode==='closed')value.dialog.open=false;
    if(mode==='session'){
      value.workspace.session.generation++;
      assert.equal(value.canLoad(entry),false);
      let reads=0;value.client.get=()=>{reads++;};
      await value.load();assert.equal(reads,0);assert.equal(value.preview.record.id,entry.id);
      assert.equal(draft.cells[0],'Blank');continue;
    }
    if(mode==='point')value.client.get=async()=>{throw Object.assign(new Error('synthetic'),{code:'stale_history'});};
    await value.load();assert.equal(events.includes('edit'),false,mode);assert.equal(draft.cells[0],'Blank');if(mode!=='closed'){assert.equal(value.scope,null);assert.equal(value.selection.size,0);}
  }
}));
test('An expired History point retries once against the same capture on the new page',()=>historyDocument(async()=>{
  const {value,events}=panel(),original=value.scope,reads=[];
  const fresh={...original,revision:'2'};
  value.client.list=async()=>fresh;
  value.adopt=(page,options)=>{assert.equal(options.retain,true);value.scope=page;value.selection=new Set(value.selection);};
  value.client.get=async page=>{
    reads.push(page.revision);
    if(page===original)throw Object.assign(new Error(),{code:'stale_history'});
    return {...entry,message};
  };
  await value.select(entry);
  assert.deepEqual(reads,['1','2']);
  assert.deepEqual(events,['preview']);
  assert.equal(value.scope,fresh);
  assert.equal(value.preview.record.id,entry.id);
}));
test('An expired History use never loads a replacement capture',()=>historyDocument(async()=>{
  const {value,events,draft}=panel();
  await value.select(entry);
  const fresh={...value.scope,revision:'2',entries:[{...entry,target_name:'Changed metadata'}]};
  value.client.list=async()=>fresh;
  let reads=0;
  value.client.get=async()=>{reads++;throw Object.assign(new Error(),{code:'stale_history'});};
  value.adopt=page=>{value.scope=page;value.clear();};
  await value.load();
  assert.equal(reads,1);
  assert.equal(value.scope,fresh);
  assert.equal(events.includes('edit'),false);
  assert.equal(draft.cells[0],'Blank');
}));
test('Detached History preview reply is discarded without rendering or changing the draft',async()=>{
  const {value,events,draft}=panel();let release;value.client.get=()=>new Promise(resolve=>{release=resolve;});const pending=value.select(entry);await Promise.resolve();value.epoch++;value.dialog.open=false;release({...entry,message});await pending;assert.deepEqual(events,[]);assert.equal(draft.revision,0);
});
test('An old History operation cannot release the busy state of a newer dialog operation',async()=>{
  const {value}=panel();let finishFirst,finishSecond;
  const first=value.run(()=>new Promise(resolve=>{finishFirst=resolve;}));
  value.epoch++;value.operation=null;value.working=false;
  const second=value.run(()=>new Promise(resolve=>{finishSecond=resolve;}));
  finishFirst();await first;assert.equal(value.working,true);
  finishSecond();await second;assert.equal(value.working,false);
});

const second='00000000-0000-0000-0000-000000000003',third='00000000-0000-0000-0000-000000000004',operation='00000000-0000-0000-0000-000000000005';
const entries=[entry,{...entry,id:second},{...entry,id:third}],scope={schema_version:5,store_id:store,revision:'3',entries};
test('History plain, Ctrl toggle and Shift ranges preserve WPF extended selection semantics',()=>{
  let state=historySelection(entries,[],identity);assert.deepEqual(state,{identities:[identity],anchor:identity});
  state=historySelection(entries,state.identities,third,{ctrlKey:true,anchor:state.anchor});assert.deepEqual(state.identities,[identity,third]);
  state=historySelection(entries,state.identities,second,{shiftKey:true,anchor:state.anchor});assert.deepEqual(state.identities,[second,third]);assert.equal(state.anchor,third);
  state=historySelection(entries,state.identities,identity,{ctrlKey:true,shiftKey:true,anchor:state.anchor});assert.deepEqual(state.identities,[identity,second,third]);
  state=historySelection(entries,state.identities,second,{ctrlKey:true,anchor:state.anchor});assert.deepEqual(state.identities,[identity,third]);
  assert.throws(()=>historySelection(entries,[],operation));
});
test('History deletion freezes only the reviewed exact IDs and displayed generation',()=>{
  const ids=[identity,third],payload=historyDeletion(scope,ids,operation);ids.push(second);
  assert.deepEqual(payload.identities,[identity,third]);assert.equal(payload.revision,'3');assert.equal(payload.confirm,true);assert(Object.isFrozen(payload));assert(Object.isFrozen(payload.identities));
  for(const bad of [[],[identity,identity],[operation]])assert.throws(()=>historyDeletion(scope,bad,operation));
  assert.throws(()=>historyDeletion({...scope,schema_version:1},[identity],operation));
});
test('History deletion receipts bind original operation, count and revision, even after later publishes',async()=>{
  const payload=historyDeletion(scope,[identity],operation),base={store_id:store,revision:'5',entries:[entries[1]],deletion:{operation_id:operation,revision:'4',deleted_count:1}};
  const c=client(base);assert.equal((await c.delete(payload)).revision,'5');assert.equal(c.pending,null);
  for(const change of [{store_id:second},{schema_version:1},{entries:[entry]},{deletion:{...base.deletion,operation_id:second}},{deletion:{...base.deletion,revision:'5'}},{deletion:{...base.deletion,deleted_count:2}},{revision:'2'}]){
    const bad=client({...base,...change});await assert.rejects(bad.delete(payload));assert.equal(bad.pending,payload);
  }
});
test('An uncertain History deletion survives reconnect and only checks the exact original request',async()=>{
  const payload=historyDeletion(scope,[identity],operation),requests=[],c=client({});
  const connection={connected:true,async sendMessagePromise(request){
    requests.push(JSON.parse(request.payload));
    return {payload:JSON.stringify({schema_version:5,store_id:store,revision:'4',entries:[],deletion:{operation_id:operation,revision:'4',deleted_count:1}})};
  }};
  const hass={connection,callWS:request=>connection.sendMessagePromise(request)},workspace={_hass:hass};
  loseCommittedHistoryReply(workspace);
  c.connect(hass);await assert.rejects(c.delete(payload),{code:'invalid_history_response'});assert.equal(c.pending,payload);
  assert.equal(workspace.reviewCommittedDelete,operation);
  await assert.rejects(c.delete(historyDeletion(scope,[second],second)),{code:'history_action_pending'});
  c.disconnect();c.connect(hass);await c.delete(c.pending);assert.deepEqual(requests,[payload,{...payload,original_only:true}]);assert.equal(c.pending,null);
});

test('A late deletion response after observation retirement retains its original instead of consuming the receipt',async()=>{
  for(const mode of ['retire','disconnect']){
    const payload=historyDeletion(scope,[identity],operation),c=client({});let release;
    const connection={connected:true};c.connect({connection,callWS:()=>new Promise(resolve=>release=resolve)});
    const pending=c.delete(payload);if(mode==='retire')c.retire();else connection.connected=false;
    release({payload:JSON.stringify({schema_version:5,store_id:store,revision:'4',entries:[],deletion:{operation_id:operation,revision:'4',deleted_count:1}})});
    await assert.rejects(pending,{code:'history_session_changed'});assert.equal(c.pending,payload);assert.equal(c.busy,false);
  }
});
test('An expired original History request is refused, not retried at a new generation',async()=>{
  const payload=historyDeletion(scope,[identity],operation),c=client({});let count=0;
  c.connect({connection:{connected:true},callWS:async()=>{count++;throw Object.assign(new Error('safe'),{code:'stale_history'});}});
  await assert.rejects(c.delete(payload),{code:'stale_history'});assert.equal(count,1);assert.equal(c.pending,null);
});

test('Post-commit authorization loss retains the original deletion for later authorized checking',async()=>{
  const payload=historyDeletion(scope,[identity],operation),requests=[],c=client({});let revoked=true;
  c.connect({connection:{connected:true},callWS:async request=>{
    requests.push(JSON.parse(request.payload));
    if(revoked)throw Object.assign(new Error('revoked after commit'),{code:'unauthorized'});
    return {payload:JSON.stringify({schema_version:5,store_id:store,revision:'4',entries:[],deletion:{operation_id:operation,revision:'4',deleted_count:1}})};
  }});
  await assert.rejects(c.delete(payload),{code:'unauthorized'});assert.equal(c.pending,payload);
  await assert.rejects(c.delete(historyDeletion(scope,[second],second)),{code:'history_action_pending'});
  revoked=false;await c.delete(c.pending);assert.deepEqual(requests,[payload,{...payload,original_only:true}]);assert.equal(c.pending,null);
});

test('A confirmed deletion reply after modal closure never updates detached UI or draft',async()=>historyDocument(async()=>{
  const {value,events}=panel(),c=client({}),payload=historyDeletion(scope,[identity],operation);let release;
  c.connect({connection:{connected:true},callWS:()=>new Promise(resolve=>{release=resolve;})});value.client=c;value.scope=scope;
  const pending=value.remove(payload);value.epoch++;value.dialog.open=false;
  release({payload:JSON.stringify({schema_version:5,store_id:store,revision:'4',entries:[],deletion:{operation_id:operation,revision:'4',deleted_count:1}})});
  await pending;assert.equal(value.scope,scope);assert.equal(events.includes('edit'),false);assert.equal(c.pending,null);
}));

test('Disconnected deletion replies retain the original request for explicit recovery',async()=>{
  const payload=historyDeletion(scope,[identity],operation),c=client({});let release;
  c.connect({connection:{connected:true},callWS:()=>new Promise(resolve=>{release=resolve;})});const pending=c.delete(payload);c.disconnect();
  release({payload:JSON.stringify({schema_version:5,store_id:store,revision:'4',entries:[],deletion:{operation_id:operation,revision:'4',deleted_count:1}})});
  await assert.rejects(pending,{code:'history_session_changed'});assert.equal(c.pending,payload);assert.equal(c.busy,false);
});
test('A different browser user cannot inherit a held History original on the same socket',async()=>{
  const payload=historyDeletion(scope,[identity],operation),c=client({}),connection={connected:true};
  let release;
  const first={connection,user:{id:'first',is_admin:true},callWS:()=>new Promise(resolve=>{release=resolve;})};
  c.connect(first);
  const pending=c.delete(payload);
  c.connect({...first,user:{id:'second',is_admin:true}});
  assert.equal(c.pending,null);
  release({payload:JSON.stringify({schema_version:5,store_id:store,revision:'4',entries:[],deletion:{operation_id:operation,revision:'4',deleted_count:1}})});
  await assert.rejects(pending,{code:'history_session_changed'});
  assert.equal(c.pending,null);
  c.connect(first);
  assert.equal(c.pending,payload);
});
test('History keyboard range navigation and Delete request confirmation rather than deletion',()=>{
  const {value}=panel(),calls=[],choices=entries.map(()=>({tabIndex:-1,focus(){calls.push('focus');}})),rows=choices.map(choice=>({querySelector:()=>choice}));value.scope=scope;value.selection=new Set([identity]);value.q('[data-entries]').children=rows;
  value.select=(item,event)=>calls.push([item.id,event]);value.ask=(...args)=>calls.push(args);
  const target={},event={target,currentTarget:target,key:'ArrowDown',shiftKey:true,ctrlKey:false,preventDefault:()=>calls.push('prevent')};
  value.key(event,entry,0);assert.deepEqual(calls.at(-1),[second,{ctrlKey:false,shiftKey:true}]);assert.equal(choices[1].tabIndex,0);
  calls.length=0;value.key({...event,ctrlKey:true},entry,0);assert.deepEqual(calls.at(-1),[second,{ctrlKey:true,shiftKey:true}]);
  calls.length=0;value.key({...event,key:'Delete',shiftKey:false},entry,0);assert.equal(calls.at(-1)[0],'delete');assert.equal(calls.includes('edit'),false);
  calls.length=0;value.key({...event,key:'Delete',target:{}},entry,0);assert.deepEqual(calls,[]);
});
test('Multi-selected History may preview a lead but cannot transfer a subset accidentally',()=>historyDocument(async()=>{
  const {value,events}=panel();value.scope=scope;await value.select(entry);await value.select(entries[2],{shiftKey:true});assert.equal(value.selection.size,3);events.length=0;await value.load();assert.deepEqual(events,[]);
}));

// DOM routing doubles only: these do not establish rendered layout/native focus.
function historyNode(tag='div') {
  return Object.assign(recordNode(tag),{open:false});
}
async function historyDocument(action) {
  const previous=globalThis.document;globalThis.document={createElement:tag=>historyNode(tag)};
  try{await action();}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
}
test('History footer delete appears only for supported multiple selection and remains disabled during pending work',()=>{
  for(const state of [
    {count:0,schema:5,visible:false,disabled:true},
    {count:1,schema:5,visible:false,disabled:true},
    {count:2,schema:5,visible:true,disabled:false},
    {count:2,schema:5,working:true,visible:true,disabled:true},
    {count:2,schema:5,pending:true,visible:true,disabled:true},
    {count:2,schema:1,visible:false,disabled:true},
    {count:2,visible:false,disabled:true},
  ]){
    const {value}=panel();value.dialog.querySelectorAll=()=>[];value.q('[data-entries]').children=[];
    value.scope={schema_version:state.schema};value.selection=new Set([identity,second].slice(0,state.count));
    value.working=Boolean(state.working);value.client.pending=state.pending?{}:null;
    HistoryPanel.prototype.controls.call(value);
    assert.equal(value.q('[data-delete-selected]').hidden,!state.visible,JSON.stringify(state));
    assert.equal(value.q('[data-delete-selected]').disabled,state.disabled,JSON.stringify(state));
  }
});

test('History rows use metadata-only bit initials and sibling actions, hidden for multiple selection',()=>historyDocument(async()=>{
  const {value,events}=panel();value.client.pending=null;
  value.adopt({...scope,entries:[{...entry,target_name:'<Synthetic>'},entries[1]]});
  const rows=value.q('[data-entries]').children,choice=rows[0].querySelector('[data-history-select]'),actions=rows[0].children[1];
  assert.equal(choice.tag,'button');assert.equal(choice.attributes.role,'option');
  const [bit,author,label]=choice.children;
  assert.equal(bit.className,'history-initial');assert.equal(bit.attributes['aria-hidden'],'true');
  assert.match(author.className,/\bauthor-badge\b/);assert.deepEqual(rows[0].children[0].children,[choice]);
  assert.equal(label.children[0].textContent,'<Synthetic>');assert.equal(label.children[1].dateTime,entry.published_utc);
  assert.equal(choice.children.some(child=>child.tag==='button'),false);assert.equal(actions.attributes.role,'group');assert.deepEqual(actions.children.map(button=>button.dataset.rowAction),['delete','load']);assert.equal(events.length,2); // One logical bit badge per metadata row, never a board payload read.
  value.dialog.querySelectorAll=()=>[];value.controls=HistoryPanel.prototype.controls;value.selection=new Set([identity,second]);value.controls();assert(actions.children.every(button=>button.hidden));assert.equal(value.q('[data-load]').disabled,true);assert.equal(value.q('[data-count]').textContent,'');
  value.selection=new Set([identity]);value.controls();assert(actions.children.every(button=>!button.hidden));assert.equal(choice.attributes['aria-selected'],'true');
  value.client.pending={};value.controls();assert(actions.children.every(button=>button.disabled));assert.equal(value.q('[data-check-history-original]').hidden,false);
}));
test('History confirmation defaults to Cancel and freezes the exact selection without sending',()=>historyDocument(async()=>{
  const {value}=panel(),nodes=new Map();value.scope=scope;value.selection=new Set([identity,third]);value.client.pending=null;
  value.confirm=historyNode('dialog');value.confirm.querySelector=key=>{if(!nodes.has(key))nodes.set(key,historyNode());return nodes.get(key);};
  value.ask('delete');assert.equal(value.confirmAction.payload.op,'delete');assert.equal(value.confirm.open,true);assert.equal(nodes.get('[data-cancel]').focused,true);assert.deepEqual(value.confirmAction.payload.identities,[identity,third]);assert.equal(nodes.get('h2').textContent,'Delete history?');assert.equal(nodes.get('[data-confirm-description]').textContent,'This permanently removes the selected publishes from history');
  value.selection.add(second);assert.deepEqual(value.confirmAction.payload.identities,[identity,third]);assert.equal(value.working,false);
  value.confirm.close();assert.equal(value.confirm.open,false);assert.equal(value.client.pending,null);
}));

test('History keyboard and row actions preserve the reviewed selection until dismissal',()=>{
  const {value}=panel(),target=historyNode();
  value.selection=new Set([identity,third]);value.scope=scope;
  value.confirm=historyNode('dialog');value.confirm.querySelector=()=>historyNode();
  const pressDelete=row=>value.key({key:'Delete',target,currentTarget:target,preventDefault(){}},row,entries.indexOf(row));
  value.client.pending={};
  pressDelete(entries[1]);
  assert.deepEqual([...value.selection],[identity,third]);assert.equal(value.confirm.open,false);
  value.client.pending=null;
  pressDelete(entry);
  const reviewed=value.confirmAction;
  assert.deepEqual(reviewed.payload.identities,[identity,third]);
  pressDelete(entries[1]);value.ask('delete',entries[1]);
  assert.equal(value.confirmAction,reviewed);assert.deepEqual([...value.selection],[identity,third]);
  value.confirm.close();
  pressDelete(entries[1]);
  assert.deepEqual(value.confirmAction.payload.identities,[second]);
  assert.equal(value.anchor,second);
});

test('History single and bulk confirmation invoke deletion once with no second confirmation stage',()=>{
  for(const ids of [[identity],[identity,third]])for(const mode of ['confirm','cancel','scope','epoch','connection','client','closed']){
    const {value}=panel(),calls=[];value.client.generation=1;value.selection=new Set(ids);value.scope=scope;
    value.confirm=historyNode('dialog');value.confirm.querySelector=()=>historyNode();
    value.ask('delete');const {payload}=value.confirmAction;
    assert.deepEqual(payload.identities,ids);
    if(mode==='client')value.client={...value.client};
    if(mode==='cancel')value.confirmAction=null;
    if(mode==='scope')value.scope={...value.scope};
    if(mode==='epoch')value.epoch++;
    if(mode==='connection')value.client.generation++;
    if(mode==='closed')value.dialog.open=false;
    value.remove=actual=>calls.push(actual);value.confirmChoice();value.confirmChoice();
    assert.deepEqual(calls,mode==='confirm'?[payload]:[],mode);assert.equal(value.confirmAction,null);assert.equal(value.confirm.open,false);
  }
});

test('Confirmed deletion clears the old preview and focuses the adjacent survivor or active Manage tab',()=>historyDocument(async()=>{
  for(const survivors of [[entries[1]],[]]){
    const {value}=panel();value.scope=scope;value.selection=new Set([identity]);
    value.client.delete=async payload=>({schema_version:5,store_id:store,revision:'4',entries:survivors,deletion:{operation_id:payload.operation_id,revision:'4',deleted_count:1}});
    const tab=value.manager.refreshFocus();value.controls=()=>{tab.disabled=value.working;};
    tab.focus=function(){assert.equal(this.disabled,false,'Tab must be enabled before focus returns');this.focused=true;};
    await value.remove(historyDeletion(scope,[identity],operation));assert.equal(value.preview,null);assert.equal(value.selection.size,0);assert.equal(value.workspace.draft.revision,0);
    if(survivors.length)assert.equal(value.q('[data-entries]').children[0].querySelector('[data-history-select]').focused,true);else assert.equal(tab.focused,true);
    assert.equal(value.q('[data-refresh]').focused,undefined);
  }
}));

test('An original check waiting for a read cannot become a fresh deletion after owner replacement',async()=>{
  for(const op of ['delete','rotation_history_hide'])for(const change of ['client','adapter','pending','actor']){
    const {value}=panel(),held=Promise.withResolvers(),calls=[];
    const payload={...historyDeletion(scope,[identity],operation),op};
    value.workspace._hass={user:{id:'first',is_admin:true},connection:{}};
    value.client={generation:1,readDrain:held.promise,pending:payload,delete:async()=>calls.push('delete')};
    value.mixedHistory={remove:async()=>calls.push('mixed')};
    const original=value.client,checking=value.remove(payload);
    if(change==='client')value.client={...original,pending:null};
    if(change==='adapter')value.mixedHistory={...value.mixedHistory};
    if(change==='pending')original.pending=null;
    if(change==='actor')value.workspace._hass.user.id='other';
    held.resolve();await checking;
    assert.deepEqual(calls,[],op+' '+change);
    if(change!=='pending')assert.equal(original.pending,payload);
  }
});

test('Checking an original from a different History scope adopts only the active list',()=>historyDocument(async()=>{
  const {value}=panel(),c=client({}),hass={connection:{connected:true}};
  const payload={...historyDeletion(scope,[identity],operation),op:'rotation_history_hide',product:'Note'};
  const active={...scope,revision:'5',entries:[entries[1]]};
  c.connect(hass);c.pending=payload;value.client=c;value.workspace._hass=hass;value.scope=scope;
  value.mixedHistory={
    remove:async(request,recovering)=>{assert.equal(request,payload);assert.equal(recovering,true);return {...scope,revision:'4',entries:[]};},
    page:async()=>active,
  };
  await value.remove(payload);
  assert.equal(c.pending,null);assert.equal(value.scope,active);
}));

test('A held Flagship History preview becomes read-only after switching to Note',()=>historyDocument(async()=>{
  const {value}=panel(),started=Promise.withResolvers(),held=Promise.withResolvers();
  value.scope=scope;
  const get=value.client.get.bind(value.client);
  value.client.get=async(...args)=>{started.resolve();await held.promise;return get(...args);};
  value.dialog.querySelectorAll=()=>[];value.controls=HistoryPanel.prototype.controls;
  const read=value.select(entry);
  await started.promise;
  const note=value.workspace.notePlayground={active:true,canBrowse:true};
  const manager={history:value,scheduled:{},workspace:value.workspace};
  ManagePanel.prototype.beginEditor.call(manager,note);
  held.resolve();
  await read;
  assert.ok(value.preview);
  assert.equal(value.q('[data-load]').disabled,true);
  await value.load();
  assert.equal(value.workspace.draft.revision,0);
  note.active=false;
  ManagePanel.prototype.beginEditor.call(manager,null);
  value.controls();
  assert.equal(value.q('[data-load]').disabled,false);
}));
