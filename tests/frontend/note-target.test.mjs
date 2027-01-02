import assert from 'node:assert/strict';
import test from 'node:test';
import './library-session.mjs';

import {createHash} from 'node:crypto';
import {NotePlayground} from '../../custom_components/vestahome/frontend/note-playground.js';
import {Draft} from '../../custom_components/vestahome/frontend/editor.js';
import {captureEditorSession,canPublishEditor,publishEditorDraft,SelectedBoardSession,BoardSession} from '../../custom_components/vestahome/frontend/session.js';
import {EditorDrafts,reconcileEditorDrafts} from '../../custom_components/vestahome/frontend/reconnect-draft.js';

function bindNote(note,target={entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,virtual:true}){
  note.selection.bind({...target,product:'Note'});
}

test('Only the editor owns draft submission, including for a snapshot Playground',()=>{
  assert.equal('send' in BoardSession.prototype,false);
  assert.equal('sendSnapshot' in NotePlayground.prototype,false);
});

function noteSession(capabilities,getHass,changed,getClient=()=>null,connected=()=>false){
  const note=new NotePlayground(capabilities,getHass,changed);
  const workspace={get _hass(){return getHass();},capabilities:{...capabilities,get shared_execution(){return connected();}},
    libraryPanel:{get client(){return getClient();}},notePlayground:note,values:new Set(capabilities.logical_values),update:changed,
    session:new BoardSession(()=>workspace.selectedBoard.observe()),editorDrafts:new EditorDrafts(getHass)};
  note.editorDrafts=workspace.editorDrafts;
  note.selection=workspace.selectedBoard=new SelectedBoardSession(workspace);
  bindNote(note);
  return note;
}

function publish(note,options={},showPublicationAttempt=()=>false){
  return publishEditorDraft({
    get _hass(){return note.getHass();},get draft(){return note.selection.workspace.draft;},notePlayground:note,
    selectedBoard:note.selection,session:note.selection.workspace.session,entryId:note.selection.workspace.entryId,
    readTransition:typeof options==='function'?options:()=>options,stopPreview(){},showPublicationAttempt,
  });
}
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationTargetPreview} from '../../custom_components/vestahome/frontend/rotation-target-preview.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,readCurrentNote,readNoteSnapshot} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import {applyWorkspaceTargets} from '../../custom_components/vestahome/frontend/board-identity.js';

const fingerprint=frame=>createHash('sha256').update(JSON.stringify(frame)).digest('hex');
const directFingerprint=({bits,columns,rows,version},options={})=>
  fingerprint([VIRTUAL_NOTE_PLAYBACK_TARGET_ID,{bits,columns,rows,version},options,null,1]);

function physicalConnection(frame){
  let callback,sequence;
  const connection={connected:true,addEventListener(){},removeEventListener(){},
    async subscribeMessage(update,request){
      assert.equal(request.type,'vestahome/subscribe');
      assert.equal(request.product,'Note');
      callback=update;sequence=0;
      if(frame)connection.emit(frame);
      return ()=>{if(callback===update)callback=null;};
    },
    closeStream(){callback({closed:true,code:'unauthorized'});},
    emit(current,changes={}){
      callback({sequence:++sequence,state:{current,read_success:true,stale:false,publish_status:'idle',readback_status:'idle',...changes}});
    }};
  return connection;
}

test('A connected Note rejects peer sends and pending verification without polling on open',async()=>{
  for(const [publish_status,readback_status] of [['sending','idle'],['acknowledged','pending']]){
    const current=new Draft({},'Note').message(),requests=[],commands=[];
    const state={current,read_success:true,stale:false,publish_status,readback_status};
    const connection={...physicalConnection(current),async subscribeMessage(update,request){
      requests.push(request);
      update({sequence:1,state});
      return ()=>{};
    }};
    const hass={connection,user:{id:'connected',is_admin:true},callWS(request){requests.push(request);return state;}};
    const note=noteSession({glyphs:{},logical_values:['Blank']},()=>hass,()=>{},
      ()=>({owned:true,ownedPolicy:async()=>({collection:'test'}),transport:(_type,data)=>commands.push(data)}));
    bindNote(note,{entry_id:'desk',publication_mode:'connected',shared_board:'test'});
    try{
      await note.selection.connect();
      assert.equal(canPublishEditor(note.selection.workspace),false,publish_status);
      await publish(note);
      assert.deepEqual(commands,[]);
      assert.deepEqual(requests,[{type:'vestahome/subscribe',entry_id:'desk',product:'Note'}]);
    }finally{note.selection.release();}
  }
});

test('Note snapshot validation admits the exact target, preferences and logical geometry', () => {
  const target_id = 'urn:vestahome:assistant-playground:note:v1';
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const snapshot={target_id,visible:true,revision:1,frame};
  const values=new Set(['Blank','Degree']);
  assert.equal(readNoteSnapshot(snapshot,values).bits.length,45);
  assert.equal(readNoteSnapshot({...snapshot,visible:false},values).visible,false);
  assert.equal(readNoteSnapshot({...snapshot,visible:1},values),null);
  assert.equal(readNoteSnapshot({...snapshot,target_id:'flagship'},values),null);
  assert.equal(readNoteSnapshot({...snapshot,frame:{...frame,timestamp:1}},values),null);
  frame.bits[0][0]='Degree';
  assert.equal(readNoteSnapshot(snapshot,values),null);
});

test('Note multiline paste is atomic', () => {
  const glyphs={a:'A',A:'A',B:'B','°':'Degree'};
  const values=new Set(['Blank','A','B','Heart']);
  const draft=new Draft(glyphs,'Note');
  draft.select(13);
  assert.deepEqual(draft.paste('a♥\r\nB \n',values),{text:true});
  const changed=[...draft.cells];
  assert.deepEqual([changed[13],changed[14],changed[28],changed[29]],['A','Heart','B','Blank']);
  for(const [index,text] of [[14,'AB'],[30,'A\nB'],[0,'A°']]){
    draft.select(index);
    const before=draft.snapshot();
    assert.throws(()=>draft.paste(text,values),/does not fit or contains a character/);
    assert.deepEqual(draft.snapshot(),before);
  }
  assert.throws(()=>draft.paste('Degree',values));
  draft.history(false);
  assert.equal(draft.cells[13],'Blank');
});

test('The last virtual Publish repaint cannot submit a replacement draft or leave a phantom original',async()=>{
  const calls=[],hass={connection:{connected:true},user:{id:'synthetic',is_admin:true},
    async callWS(command){
      calls.push(command.type);
      return {target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true,revision:1,frame:new Draft({},'Note').message()};
    }};
  const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{
    if(note.publishing)note.draft.type('A');
  });
  await note.selection.connect();
  assert.equal(canPublishEditor(note.selection.workspace),true);
  assert.equal(await publish(note),false);
  assert.equal(note.draft.cells[0],'A');
  assert.equal(note.snapshotOriginal(),null);
  assert.equal(canPublishEditor(note.selection.workspace),true);
  assert.deepEqual(calls,['vestahome/current']);
});

test('Inline Note sends only the admitted target and checks the original receipt after a lost reply without resending',async()=>{
  const target_id='urn:vestahome:assistant-playground:note:v1';
  const frame=value=>({version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill(value))});
  const commands=[];
  const profile={appearance:'White',area_id:'office'};
  let stored=frame('Blank'),revision=1,original,missing=true;
  const hass={connection:{connected:true},user:{id:'owner',is_admin:true},async callWS(command){
    commands.push(command);
    assert.equal(command.product,'Note');
    assert.equal(command.entry_id,target_id);
    if(command.type==='vestahome/send'){
      assert.equal(command.revision,revision);
      original=command.operation;
      stored=JSON.parse(command.message);
      revision++;
      note.selection.watch.invalidate();
      throw new Error('reply lost');
    }
    if(command.operation)assert.equal(command.operation,original);
    return {target_id,visible:true,frame:stored,revision,profile,operation:command.operation,
      receipt:command.operation&&!missing?{expected:1,revision:2,committed:true,fingerprint:directFingerprint(stored)}:null};
  }};
  const note=noteSession({glyphs:{A:'A','°':'Degree'},logical_values:['Blank','A','Degree','Heart']},()=>hass,()=>{});
  await note.selection.connect();
  note.draft.type('°');
  assert.equal(note.draft.cells[0],'Blank');
  note.draft.type('A');
  await publish(note);
  assert.equal(canPublishEditor(note.selection.workspace),false);
  assert.equal(await note.refreshObserved(),false);
  assert.equal(note.draft.cells[0],'A');
  await publish(note);
  assert.equal(note.selection.busy,false,'Refresh must allow original lookup after invalidation');
  await note.selection.refresh();
  assert.equal(canPublishEditor(note.selection.workspace),false);
  missing=false;
  note.selection.release();bindNote(note);
  await note.selection.connect();
  assert.equal(note.snapshot.bits[0],'A');
  assert.deepEqual(note.snapshot.profile,profile);
  assert.equal(canPublishEditor(note.selection.workspace),true);
  assert.deepEqual(commands.map(command=>command.type),['vestahome/current','vestahome/send','vestahome/current','vestahome/current']);
  const capture=captureEditorSession(note.selection.workspace);
  note.selection.release();
  assert.equal(capture.current(),false);
});

test('Connected browser Note prompts before execute and checks a lost reply on the same collection',async t=>{
  const checkpoint=new Map();
  const sessionStorage=Object.getOwnPropertyDescriptor(globalThis,'sessionStorage');
  Object.defineProperty(globalThis,'sessionStorage',{configurable:true,value:{
    getItem:key=>checkpoint.get(key)??null,
    setItem:(key,value)=>checkpoint.set(key,value),
    removeItem:key=>checkpoint.delete(key),
  }});
  t.after(()=>{
    if(sessionStorage)Object.defineProperty(globalThis,'sessionStorage',sessionStorage);
    else delete globalThis.sessionStorage;
  });
  const collection='11111111-1111-4111-8111-111111111111',permit='22222222-2222-4222-8222-222222222222';
  const source='33333333-3333-4333-8333-333333333333';
  const empty={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  let snapshot={target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true,frame:empty,revision:1};
  const calls=[];
  const hass={connection:{connected:true},user:{id:'connected-note-browser',is_admin:true},
    callWS:async(command)=>{assert.equal(command.type,'vestahome/current');return snapshot;}};
  const options={strategy:'reverse-column',step_interval_ms:45,step_size:4};
  let reviewed=false,original,draft,changedCollection=false;
  const client={owned:true,ownedPolicy:async()=>({collection}),async transport(kind,command){
    assert.equal(kind,'request');assert.equal(command.collection,collection);calls.push(command.op);
    if(command.op==='publish_prepare'){
      assert.deepEqual(command.options,options);
      assert.equal(command.source_id,source);
      assert.equal(command.note_revision,'1');
      draft=command.message.frame;
      return original={collection,permit,operation:command.operation,target:VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        name:'Playground Assistant Note',zone:'UTC',quiet_blocked:true,fingerprint:fingerprint(command.message.frame),state:'prepared'};
    }
    if(command.op==='publish_execute'){
      assert.deepEqual(command,{version:2,op:'publish_execute',collection,operation:original.operation,permit,confirmed:true});
      throw new Error('Lost reply');
    }
    assert.deepEqual(command,{version:2,op:'publish_original',collection,operation:original.operation,permit});
    snapshot={...snapshot,frame:draft,revision:2};
    return {...original,state:'published'};
  }};
  client.ownedPolicy=async()=>({collection:changedCollection?source:collection});
  const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{},()=>client,()=>true);
  await note.selection.connect();
  const saved=structuredClone(empty);saved.bits[0][0]='A';
  note.draft.load(saved,note.values,source);
  assert.equal(note.draft.savedBoardSource,source);
  await publish(note,options,async()=>reviewed);assert.deepEqual(calls,['publish_prepare']);
  reviewed=true;
  await publish(note,options,async()=>reviewed);
  note.originals.clear();
  assert.equal(note.snapshotOriginal().permit,permit);
  changedCollection=true;
  await note.selection.refresh();
  assert.equal(canPublishEditor(note.selection.workspace),false);
  assert.deepEqual(calls,['publish_prepare','publish_prepare','publish_execute']);
  changedCollection=false;
  await note.selection.refresh();
  assert.deepEqual(calls,['publish_prepare','publish_prepare','publish_execute','publish_original']);
  assert.equal(note.snapshot.bits[0],'A');assert.equal(canPublishEditor(note.selection.workspace),true);
  note.draft.replaceCells(empty.bits.flat());
  assert.equal(note.draft.savedBoardSource,null);
});

test('Note Publish Now attaches animation only to the exact confirmed frame',async()=>{
  const target_id='urn:vestahome:assistant-playground:note:v1';
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  let returnedRevision=2;
  const hass={connection:{connected:true},user:{id:'note-visual',is_admin:true},async callWS(command){
    const snapshot={target_id,visible:true,frame,revision:1};
    if(command.type==='vestahome/current')return snapshot;
    assert.equal(command.strategy,'column');
    assert.equal(command.step_size,1);
    return {...snapshot,frame:JSON.parse(command.message),revision:returnedRevision,operation:command.operation,
      receipt:{expected:1,revision:2,committed:true,fingerprint:directFingerprint(JSON.parse(command.message),{step_size:1,strategy:'column'})}};
  }};
  const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
  const options={strategy:'column',step_size:1};
  await note.selection.connect();
  note.draft.type('A');
  await publish(note,options);
  assert.equal(note.visualTransition.snapshot,note.snapshot);
  assert.deepEqual(note.visualTransition.options,options);
  note.selection.release();
  returnedRevision=3;bindNote(note);
  await note.selection.connect();
  await publish(note,options);
  assert.equal(note.snapshot.revision,3);
  assert.equal(note.visualTransition,null);
  note.selection.release();
});

test('A direct Note restart requires both the reviewed command and the matching Current frame',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  let sends=0,receipt,stored=frame;
  const hass={connection:{},user:{id:'transition-review',is_admin:true},async callWS(command){
    if(command.type==='vestahome/send'){
      sends++;
      stored=JSON.parse(command.message);
      throw Error('lost reply');
    }
    return {target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true,frame:stored,revision:sends,
      operation:command.operation,receipt};
  }};
  const open=()=>noteSession({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{});
  const note=open();
  await note.selection.connect();
  note.draft.replaceCells([...Array(44).fill('Blank'),'Heart']);
  await publish(note,{strategy:'column',step_size:2,step_interval_ms:0});
  note.selection.release();
  receipt={expected:0,revision:1,committed:true,fingerprint:fingerprint(stored)};
  const recovered=open();
  await recovered.selection.connect();
  assert.equal(canPublishEditor(recovered.selection.workspace),false);
  // Same direct Note vector as the SQLite restart case.
  receipt.fingerprint='59532929c9361a9c7a7557b67d3a3841e60fe0f30e6b7089f8ea51aa4de9f7b7';
  const published=stored;
  stored=frame;
  await recovered.selection.refresh();
  assert.equal(canPublishEditor(recovered.selection.workspace),false);
  stored=published;
  await recovered.selection.refresh();
  assert.equal(canPublishEditor(recovered.selection.workspace),true);
  assert.equal(recovered.snapshotOriginal(),null);
  assert.equal(sends,1);
});

test('A transient observation keeps the verified frame, retains the dirty read and pauses writes',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  let unavailable=false,wrongReceipt=false;
  const hass={connection:{connected:true},user:{id:'note-recovery',is_admin:true},async callWS(request){
    if(unavailable)throw Error('temporary failure');
    const snapshot={target_id:'urn:vestahome:assistant-playground:note:v1',visible:true,frame,revision:1};
    if(wrongReceipt)return {...snapshot,revision:2,operation:request.operation,
      receipt:{expected:1,revision:2,committed:true,fingerprint:'0'.repeat(64)}};
    return snapshot;
  }};
  const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
  await note.selection.connect();
  const verified=note.snapshot;
  unavailable=true;
  assert.equal(await note.refreshObserved(),false);
  assert.equal(note.snapshot,verified);
  assert.equal(canPublishEditor(note.selection.workspace),false);
  unavailable=false;
  assert.equal(await note.refreshObserved(),true);
  note.draft.type('A');
  wrongReceipt=true;
  assert.equal(await publish(note),false);
  assert.ok(note.snapshotOriginal());
});

test('Note playback observation animates a new frame and ignores an older revision',async()=>{
  const target_id='urn:vestahome:assistant-playground:note:v1';
  const frame=value=>({version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill(value))});
  let snapshot={target_id,visible:true,frame:frame('Blank'),revision:1};
  const hass={connection:{connected:true},user:{id:'note-observer',is_admin:true},async callWS(command){
    assert.equal(command.type,'vestahome/current');
    assert.equal(command.operation,undefined);
    return snapshot;
  }};
  const note=noteSession({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{});
  await note.selection.connect();
  snapshot={...snapshot,frame:frame('Heart'),revision:3};
  const options={strategy:'edges-to-center',step_size:1};
  await note.refreshObserved(options);
  assert.equal(note.visualTransition.snapshot,note.snapshot);
  assert.deepEqual(note.visualTransition.options,options);
  snapshot={...snapshot,frame:frame('Blank'),revision:2};
  await note.refreshObserved(options);
  assert.equal(note.snapshot.revision,3);
  assert.equal(note.snapshot.bits[0],'Heart');
});

test('Virtual Note Rotation slots prefer their verified Wave, Drift and Classic over the viewer setting',async()=>{
  const target_id='urn:vestahome:assistant-playground:note:v1';
  const frame=value=>({version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill(value))});
  let snapshot={target_id,visible:true,frame:frame('Blank'),revision:1};
  const hass={connection:{connected:true},user:{id:'note-observer',is_admin:true},async callWS(){return snapshot;}};
  const note=noteSession({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{});
  await note.selection.connect();
  const viewer={strategy:'column',step_size:1};
  const choices=[{strategy:'column',step_size:5},{strategy:'reverse-column',step_interval_ms:42},{}];
  for(const [index,rotation_transition] of choices.entries()){
    snapshot={...snapshot,rotation_transition,revision:index+2,frame:frame(index%2?'Blank':'Heart')};
    assert.equal(await note.refreshObserved(viewer),true);
    assert.equal(note.visualTransition.snapshot,note.snapshot);
    assert.deepEqual(note.visualTransition.options,rotation_transition);
  }
  snapshot={...snapshot,revision:5,frame:frame('Blank')};
  delete snapshot.rotation_transition;
  assert.equal(await note.refreshObserved(viewer),true);
  assert.deepEqual(note.visualTransition.options,viewer);
});

test('Repeated snapshot activation owns one watcher, reconnect retires a held read, and release removes it',async()=>{
  const pending=Promise.withResolvers(),visibility=new Set(),listeners=new Map(),subscriptions=[];
  const emit=name=>{for(const [cb,key] of [...listeners])if(key===name)cb();};
  const connection={connected:true,addEventListener:(name,cb)=>listeners.set(cb,name),
    removeEventListener:(_,cb)=>listeners.delete(cb),async subscribeMessage(cb,command){
      assert.equal(command.type,'vestahome/observe');subscriptions.push(cb);return ()=>{};
    }};
  const reply={target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true,revision:2,frame:new Draft({},'Note').message()};
  let reads=0;
  const hass={connection,user:{id:'test',is_admin:true},callWS(command){
    assert.equal(command.type,'vestahome/current');return ++reads===1?pending.promise:reply;
  }};
  const note=noteSession({observation_version:1,glyphs:{},logical_values:['Blank']},()=>hass,()=>{});
  note.selection.workspace.ownerDocument={addEventListener:(_,cb)=>visibility.add(cb),removeEventListener:(_,cb)=>visibility.delete(cb)};
  const first=note.selection.connect();
  await note.selection.connect();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(visibility.size,1);assert.equal(subscriptions.length,1);assert.equal(reads,1);
  connection.connected=false;emit('disconnected');
  connection.connected=true;emit('ready');
  await note.selection.connect();
  assert.equal(visibility.size,1);assert.equal(note.snapshot.revision,2);
  pending.resolve({...reply,revision:1});await first;
  assert.equal(note.snapshot.revision,2);assert.equal(reads,2);
  note.selection.release();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(visibility.size,0);assert.equal(listeners.size,0);
});

test('A reconnected Note uses a fresh read on the same HA connection and rejects late frames',async()=>{
  const pending=Promise.withResolvers(),listeners=new Set(),requests=[];
  const connection={connected:true,addEventListener:(_,fn)=>listeners.add(fn),removeEventListener:(_,fn)=>listeners.delete(fn)};
  const reply={target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true,revision:2,frame:new Draft({},'Note').message()};
  const hass={connection,user:{id:'reconnected',is_admin:true},callWS(command){
    requests.push(command.type);
    return requests.length===1?pending.promise:reply;
  }};
  const note=noteSession({glyphs:{},logical_values:['Blank']},()=>hass,()=>{});
  const previous=note.selection.connect();
  const reviewed=readCurrentNote(hass,undefined,{fresh:true});
  assert.equal(requests.length,2);
  connection.connected=false;
  for(const lost of listeners)lost();
  note.retireCurrent();
  connection.connected=true;
  await assert.rejects(reviewed,{code:'unauthorized'});
  await note.refreshObserved();
  assert.equal(note.snapshot.revision,2);
  pending.resolve({...reply,revision:1});
  await previous;
  assert.equal(note.snapshot.revision,2);
  assert.equal(listeners.size,0);
  assert.deepEqual(requests,['vestahome/current','vestahome/current','vestahome/current']);
  hass.callWS=async()=>{throw Object.assign(new Error(),{code:'board_visibility_changed'});};
  assert.equal(await note.refreshObserved(),false);
  assert.equal(Boolean(note.selection.currentFrame),false);
  assert.equal(canPublishEditor(note.selection.workspace),false);
});

test('An inline Note reply cannot paint after connection replacement or removal of admin rights',async()=>{
  const pending=Promise.withResolvers();
  const original={connection:{},user:{id:'owner',is_admin:true},callWS:()=>pending.promise};
  let hass=original,changes=0;
  const note=noteSession({glyphs:{},logical_values:['Blank']},()=>hass,()=>changes++);
  const read=note.selection.connect();
  hass={...original,connection:{}};
  pending.resolve({target_id:'urn:vestahome:assistant-playground:note:v1',revision:1,visible:true,
    frame:{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))}});
  await read;
  assert.equal(note.snapshot,undefined);
  assert.equal(canPublishEditor(note.selection.workspace),false);
  assert.equal(changes,2);
  {note.selection.release();note.editorDrafts.clear();}
  hass={...original,user:{id:'owner',is_admin:false}};
  assert.equal(await note.selection.connect(),false);
  assert.equal(note.active,false);
});


for(const lateReceipt of [false,true])test(`A reviewed missing Note receipt ${lateReceipt?'settles a late commit':'requires acknowledgment'}`,async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const target_id='urn:vestahome:assistant-playground:note:v1';
  const commands=[];let committed=false;
  const hass={connection:{},user:{id:'reviewer',is_admin:true},async callWS(command){
    commands.push(command);
    if(command.type==='vestahome/send')throw new Error('reply lost');
    return {target_id,visible:true,frame,revision:committed?2:1,operation:command.operation,
      receipt:committed?{expected:1,revision:2,committed:true,fingerprint:directFingerprint(frame)}:null};
  }};
  const note=noteSession({glyphs:{},logical_values:['Blank']},()=>hass,()=>{});
  await note.selection.connect();
  await publish(note);
  await note.selection.refresh(()=>false);
  assert.equal(canPublishEditor(note.selection.workspace),false);
  await note.selection.refresh(review=>{assert.deepEqual(review.current,frame);committed=lateReceipt;return true;});
  assert.equal(canPublishEditor(note.selection.workspace),true);
  assert.match(note.notice,lateReceipt?/Published/:/acknowledged/);
  assert.equal(commands.filter(command=>command.type==='vestahome/send').length,1);
  assert.equal(commands.at(-1).operation,commands[1].operation);
});

test('Settings Hide retires a held Current reply and leaves draft and original recovery with the observer',async()=>{
  const held=Promise.withResolvers(),calls=[];
  const hass={connection:{},user:{id:'held-hide',is_admin:true},callWS:command=>{calls.push(command);return held.promise;}};
  const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
  const pending=note.selection.connect();
  note.draft.type('A');
  const original={operation:'retained'};
  note.originals.set(hass.user.id,original);
  let invalidations=0;
  note.observeSettings({target_revision:2,visible:false},{invalidate(){invalidations++;note.invalidateObserved();}});
  held.resolve({target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:true,frame:note.draft.message()});
  await pending;
  assert.equal(invalidations,1);
  assert.equal(note.snapshot,undefined);
  assert.equal(canPublishEditor(note.selection.workspace),false);
  assert.equal(note.snapshotOriginal(),original);
  assert.equal(note.draft.cells[0],'A');
  assert.deepEqual(calls,[{type:'vestahome/current',product:'Note',entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID}]);
  assert.equal(await note.selection.refresh(),false);
  assert.equal(note.snapshotOriginal(),original);
  assert.equal(Boolean(note.selection.currentFrame),false);
  assert.equal(calls.at(-1).type,'vestahome/current');
  assert.equal(calls.at(-1).operation,original.operation);
});

test('Passive Note Current adopts a peer preference without touching the draft or settling an original',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const calls=[];
  let visible=true;
  const hass={connection:{},user:{id:'peer-current',is_admin:true},async callWS(request){
    calls.push(request);
    return {target_id:'urn:vestahome:assistant-playground:note:v1',visible,frame,revision:visible?1:2};
  }};
  const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
  await note.selection.connect();
  note.draft.type('A');
  visible=false;
  assert.equal(await note.refreshObserved(),true);
  assert.equal(note.snapshot.visible,false);
  assert.equal(canPublishEditor(note.selection.workspace),false);
  assert.equal(note.snapshot.revision,2);
  assert.equal(note.draft.cells[0],'A');
  assert.equal(calls.length,2);
  visible=true;
  assert.equal(await note.selection.refresh(),false);
  assert.equal(note.snapshot.visible,false);
  assert.equal(Boolean(note.selection.currentFrame),false);
  assert.ok(calls.every(request=>request.type==='vestahome/current'&&!request.operation));
});


test('The physical Note editor fences Current and never writes its draft to either target',async()=>{
  const current={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Heart'))};
  const commands=[],callbacks=[];
  const connection={...physicalConnection(),async subscribeMessage(callback,request){
    commands.push(request);callbacks.push(callback);
    return ()=>{};
  }};
  const hass={connection,user:{id:'owner',is_admin:true},callWS:command=>commands.push(command)};
  const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','Heart','A']},()=>hass,()=>{});
  note.draft.type('A');
  const target={entry_id:'physical',name:'Desk Note',appearance:'White',publication_mode:'connected'};
  bindNote(note,target);
  await note.selection.connect();
  assert.deepEqual(commands,[{type:'vestahome/subscribe',product:'Note',entry_id:'physical'}]);
  assert.equal(note.selection.workspace.draft.cells[0],'Blank');
  const state={current,read_success:true,stale:false,publish_status:'idle',readback_status:'idle'};
  callbacks[0]({sequence:2,state});
  callbacks[0]({sequence:1,state:{...state,current:new Draft({},'Note').message()}});
  assert.equal(note.selection.currentFrame.bits[0][0],'Heart');
  assert.equal(note.selection.readiness.schedule,false);
  await publish(note);
  assert.equal(commands.length,1);
  note.selection.release();bindNote(note);
  assert.equal(note.draft.cells[0],'A');
  bindNote(note,target);
  await note.selection.connect();
  callbacks[0]({sequence:3,state});
  assert.equal(note.selection.currentFrame,null);
  callbacks[1]({sequence:1,state});
  assert.equal(note.selection.currentFrame.bits[0][0],'Heart');
  note.selection.release();
});

test('Switching physical Notes preserves only the same target draft and edited source attribution',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const hass={connection:physicalConnection(frame),user:{id:'owner',is_admin:true},async callWS(command){
    assert.equal(command.type,'vestahome/refresh');
    return {current:frame,read_success:true,stale:false};
  }};
  const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
  const desk={entry_id:'desk',shared_board:'bound-desk'},hall={entry_id:'hall',publication_mode:'direct'};
  bindNote(note,desk);
  await note.selection.connect();
  const capture=captureEditorSession(note.selection.workspace),saved=structuredClone(frame);
  saved.bits[0][0]='A';
  assert.equal(capture.current(),true);
  const draft=capture.draft;
  draft.load(saved,note.selection.workspace.values,'saved-desk');
  note.selection.release();bindNote(note);
  assert.equal(note.draft.cells[0],'Blank');
  bindNote(note,hall);
  await note.selection.connect();
  assert.equal(note.selection.workspace.draft.cells[0],'Blank');
  assert.equal(note.selection.workspace.draft.savedBoardSource,null);
  note.selection.workspace.draft.type('A');
  note.selection.release();
  reconcileEditorDrafts({editorDrafts:note.editorDrafts,hass},[{...desk,product:'Note',name:'Renamed'}]);
  bindNote(note,{...desk,name:'Renamed'});
  assert.equal(note.selection.currentFrame,null);
  await note.selection.connect();
  assert.equal(note.selection.workspace.draft,draft);
  assert.equal(note.selection.workspace.draft.savedBoardSource,'saved-desk');
  assert.equal(capture.current(),false);
  assert.equal(note.selection.workspace.draft.cells[0],'A');
  note.selection.workspace.draft.replaceCells(frame.bits.flat());
  assert.equal(note.selection.workspace.draft.savedBoardSource,null);
  note.selection.release();
  bindNote(note,hall);
  assert.equal(note.selection.workspace.draft.cells[0],'Blank');
});

test('A retired authority, reset or rebound physical Note cannot inherit an earlier draft',()=>{
  for(const change of ['connection','user','reset','binding']){
    const hass={connection:{connected:true},user:{id:'owner',is_admin:true}};
    const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
    const target={entry_id:'desk',shared_board:'old'};
    bindNote(note,target);
    note.selection.workspace.draft.type('A');
    note.selection.release();
    if(change==='connection')hass.connection={connected:true};
    if(change==='user')hass.user.id='other';
    if(change==='reset'){note.selection.release();note.editorDrafts.clear();}
    if(change==='binding')target.shared_board='new';
    bindNote(note,target);
    assert.equal(note.selection.workspace.draft.cells[0],'Blank',change);
  }
});

test('A direct Note reconnect retires held approval and resumes only its Current subscription',async()=>{
  const frame=new Draft({},'Note').message(),streams=[],handlers=new Map(),held=Promise.withResolvers();
  const connection={connected:true,addEventListener:(name,fn)=>handlers.set(name,fn),removeEventListener:name=>handlers.delete(name),
    async subscribeMessage(callback,request){
      assert.deepEqual(request,{type:'vestahome/subscribe',entry_id:'desk',product:'Note'});
      streams.push(callback);
      return ()=>{};
    }};
  const calls=[],hass={connection,user:{id:'owner',is_admin:true},callWS:command=>calls.push(command)};
  const note=noteSession({glyphs:{},logical_values:['Blank']},()=>hass,()=>{});
  bindNote(note,{entry_id:'desk',publication_mode:'direct'});
  const event=(sequence,publish_status='idle')=>({sequence,state:{current:frame,read_success:true,stale:false,publish_status,readback_status:'idle'}});
  try{
    await note.selection.connect();
    assert.equal(canPublishEditor(note.selection.workspace),false);
    streams[0](event(1,'delivery_uncertain'));
    const attempt=publish(note,{},()=>held.promise);
    connection.connected=false;handlers.get('disconnected')();
    connection.connected=true;handlers.get('ready')();
    streams[1](event(1));
    held.resolve(true);await attempt;
    assert.equal(canPublishEditor(note.selection.workspace),true);
    streams[1]({closed:true,code:'board_visibility_changed'});
    assert.equal(note.selection.currentFrame,null);
    assert.equal(canPublishEditor(note.selection.workspace),false);
    await note.selection.connect();
    streams[1](event(2));
    assert.equal(note.selection.currentFrame,null);
    streams[2](event(1));
    assert.equal(canPublishEditor(note.selection.workspace),true);
    assert.deepEqual(calls,[]);
  }finally{note.selection.release();}
  assert.equal(handlers.size,0);
});

test('A re-opened physical Note retains an uncertain direct original on cancelled review and checks again on approval',async()=>{
  const calls=[],frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const hass={connection:physicalConnection(frame),user:{id:'direct-review',is_admin:true},async callWS(command){
    calls.push(command);
    if(command.type==='vestahome/send')throw new Error('lost');
    return command.operation?{state:'uncertain',operation:command.operation,entry_id:command.entry_id}
      :{current:frame,read_success:true,stale:false,publish_status:'idle',readback_status:'idle'};
  }};
  const open=()=>{
    const note=noteSession({glyphs:{},logical_values:['Blank']},()=>hass,()=>{});
    bindNote(note,{entry_id:'desk-note',publication_mode:'direct'});
    return note;
  };
  const first=open();await first.selection.connect();await publish(first);first.selection.release();
  const reopened=open();
  assert.equal(await reopened.selection.connect(),false);
  assert.equal(await reopened.selection.refresh(async()=>false),false);
  assert.equal(canPublishEditor(reopened.selection.workspace),false);
  const reviews=[];
  assert.equal(await reopened.selection.refresh(async review=>{reviews.push(review);return true;}),true);
  assert.deepEqual(reviews[0].current,frame);assert.equal(canPublishEditor(reopened.selection.workspace),true);
  const sends=calls.filter(c=>c.type==='vestahome/send');
  assert.equal(sends.length,1);
  assert.deepEqual(calls.filter(c=>c.type==='vestahome/current'&&c.operation).map(c=>c.operation),Array(4).fill(sends[0].operation));
});

test('An unbound direct physical Note publishes once, reviews Quiet Hours, and never repeats a lost reply',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const calls=[],reviews=[];
  let refusal='quiet_hours';
  const hass={connection:physicalConnection(frame),user:{id:'direct-owner',is_admin:true},async callWS(command){
    calls.push(command);
    if(command.type==='vestahome/current'&&command.operation)
      return {state:'published',operation:command.operation,entry_id:command.entry_id};
    if(command.type!=='vestahome/send')return {current:frame,read_success:true,stale:false,publish_status:'idle',readback_status:'idle'};
    if(refusal)throw Object.assign(new Error(refusal),{code:refusal});
    return {publish_status:'acknowledged',operation:command.operation};
  }};
  const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{},
    ()=>assert.fail('Opened paired publication for a direct Note'));
  const approve=async review=>{reviews.push(review);return true;};
  bindNote(note,{entry_id:'desk-note',publication_mode:'direct'});
  assert.equal(await note.selection.connect(),true);
  assert.equal(note.selection.readiness.schedule,true);
  note.selection.workspace.draft.type('A');
  const sends=()=>calls.filter(command=>command.type==='vestahome/send');
  assert.equal(await publish(note,{strategy:'column'},approve),false);
  assert.equal(sends().length,1);
  assert.equal(sends()[0].entry_id,'desk-note');
  assert.equal(sends()[0].quiet_override,undefined);
  refusal=null;
  assert.equal(await publish(note,{strategy:'column'},approve),true);
  assert.equal(sends().length,2);
  assert.equal(sends()[1].quiet_override,true);
  assert.equal(JSON.parse(sends()[1].message).bits[0][0],'A');
  assert.equal(reviews.length,1);
  refusal='disconnected';
  assert.equal(await publish(note),false);
  assert.ok(note.selection.stream.pendingPublication);
  assert.equal(await note.refreshObserved(),false);
  assert.equal(canPublishEditor(note.selection.workspace),false);
  await publish(note);
  assert.equal(sends().length,3);
  assert.equal(await note.selection.refresh(),true);
  assert.equal(canPublishEditor(note.selection.workspace),true);
  assert.equal(sends().length,3);
  assert.deepEqual(calls.filter(c=>c.type==='vestahome/current'&&c.operation).map(c=>c.operation),[sends()[2].operation]);
  assert.equal(note.selection.updateTarget({entry_id:'desk-note',publication_mode:'connected'}),false);
  note.selection.release();
  bindNote(note,{entry_id:'desk-note',publication_mode:'connected'});
  await note.selection.connect();
  assert.equal(note.selection.publication.needsBinding,true);
  assert.equal(canPublishEditor(note.selection.workspace),false);
  assert.equal(note.selection.readiness.schedule,false);
});


for(const physical of [true,false])for(const change of ['authority','replacement','cancel']){
  test(`Retired connected Note Quiet Hours review keeps the checkpoint empty, physical=${physical}, change=${change}`,async()=>{
    const collection='a0000000-0000-0000-0000-000000000002',permit='a0000000-0000-0000-0000-000000000003';
    const calls=[],held=Promise.withResolvers(),shown=Promise.withResolvers(),frame=new Draft({},'Note').message();
    const connection=physicalConnection(frame);
    const hass={connection,user:{id:`held-${physical}-${change}`,is_admin:true},
      callWS:async()=>({target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true,frame,revision:1})};
    let client={generation:1,owned:true,ownedPolicy:async()=>({collection}),async transport(_action,request){
      calls.push(request.op);
      return {collection,permit,target:request.target,operation:request.operation,fingerprint:'a'.repeat(64),
        quiet_blocked:true,state:'prepared',name:'Desk',zone:'UTC'};
    }};
    const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{},()=>client,()=>true);
    const confirm=review=>{shown.resolve(review);return held.promise;};
    if(physical)bindNote(note,{entry_id:'desk',publication_mode:'connected',shared_board:'a0000000-0000-0000-0000-000000000001'});
    try{
      await note.selection.connect();
      if(physical)connection.emit(frame);
      const attempt=publish(note,{},confirm);
      assert.equal((await shown.promise).quiet,true);
      if(change==='authority')client.generation++;
      if(change==='replacement')client={...client};
      held.resolve(change!=='cancel');
      assert.equal(await attempt,false);
      assert.deepEqual(calls,['publish_prepare']);
      assert.equal(Boolean(physical?note.selection.stream.pendingPublication:note.snapshotOriginal()),false);
      assert.equal(canPublishEditor(note.selection.workspace),true);
    }finally{note.selection.release();}
  });
}

test('Connected Note binds Quiet Hours and uncertainty review to the physical stream, authority and draft',async()=>{
  const target={entry_id:'desk',publication_mode:'connected',shared_board:'a0000000-0000-0000-0000-000000000001'};
  const collection='a0000000-0000-0000-0000-000000000002',permit='a0000000-0000-0000-0000-000000000003';
  for(const change of ['pending','sending','uncertain','idle','invalidate','draft','source','transition','actor','target','authority','cancel','approve','override']){
    const approved=change==='approve'||change==='override';
    const calls=[],held=Promise.withResolvers(),shown=Promise.withResolvers();
    const frame=new Draft({},'Note').message();
    const connection=physicalConnection(frame);
    const hass={connection,user:{id:'review-'+change,is_admin:true},callWS:request=>calls.push(request)};
    let prepared,tuning=true;
    const client={generation:1,owned:true,async ownedPolicy(){return {collection};},async transport(_action,request){
      calls.push(request);
      if(request.op==='publish_prepare')return prepared={collection,permit,target:request.target,operation:request.operation,
        fingerprint:'a'.repeat(64),quiet_blocked:change!=='approve',state:'prepared',name:'Desk',zone:'UTC'};
      return {...prepared,state:'published'};
    }};
    const note=noteSession({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{},()=>client);
    const confirm=review=>{shown.resolve(review);return held.promise;};
    bindNote(note,target);
    try{
      await note.selection.connect();
      connection.emit(frame,{publish_status:'delivery_uncertain'});
      const attempt=publish(note,()=>({strategy:tuning?'column':'row'}),confirm);
      const review=await shown.promise;
      assert.equal(review.uncertain,true);
      assert.equal(review.quiet,change!=='approve');
      assert.equal(canPublishEditor(note.selection.workspace),false);
      await publish(note);
      if(change==='pending')connection.emit(frame,{readback_status:'pending'});
      if(change==='sending')connection.emit(frame,{publish_status:'sending'});
      if(change==='uncertain')connection.emit(frame,{publish_status:'delivery_uncertain'});
      if(change==='idle')connection.emit(frame);
      if(change==='invalidate')connection.closeStream();
      if(change==='draft')note.selection.workspace.draft.type('A');
      if(change==='source')note.selection.workspace.draft.load(frame,note.selection.workspace.values,'other');
      if(change==='transition')tuning=false;
      if(change==='actor')hass.user.id='other';
      if(change==='target')note.selection.release();
      if(change==='authority')client.generation++;
      held.resolve(change!=='cancel');
      assert.equal(await attempt,approved,change);
      assert.deepEqual(calls.map(row=>row.op),approved?['publish_prepare','publish_execute']:['publish_prepare'],change);
      if(approved)assert.equal(calls[1].confirmed,change==='override');
      assert.equal(Boolean(note.selection.stream?.pendingPublication),false);
    }finally{note.selection.release();}
  }
});

for(const product of ['Note','Flagship'])for(const virtual of [false,true]){
test(`${product} ${virtual?'Playground':'hardware'} uses the reviewed permit after reopen, never a second dispatch`,async()=>{
  const snapshot=virtual&&product==='Note';
  const target={entry_id:snapshot?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:'desk',product,virtual,
    shared_board:snapshot?VIRTUAL_NOTE_PLAYBACK_TARGET_ID:'a0000000-0000-0000-0000-000000000001',appearance:'Black',
    ...(!virtual?{publication_mode:'connected'}:{})};
  const collection='a0000000-0000-0000-0000-000000000002',permit='a0000000-0000-0000-0000-000000000003';
  const source='a0000000-0000-0000-0000-000000000004',frame=new Draft({},product).message();
  const calls=[],native=[],values=new Set(['Blank','Heart']);
  let original;
  const client={owned:true,async ownedPolicy(){return {collection};},async transport(_action,request){
    calls.push(request);
    if(request.op==='publish_prepare'){
      assert.deepEqual(request.message,product==='Note'?{version:1,kind:'board',product:'Note',frame}:frame);
      assert.equal(request.source_id,source);
      assert.equal(request.target,target.shared_board);
      assert.equal(request.note_revision,snapshot?'1':undefined);
      original={collection,permit,target:request.target,operation:request.operation,
        fingerprint:'a'.repeat(64),quiet_blocked:true,state:'prepared',name:'Desk',zone:'UTC'};
      return original;
    }
    if(request.op==='publish_execute'){
      hass.connection.connected=false;
      throw new Error('Simulated lost response');
    }
    return {...original,state:'published'};
  }};
  const hass={user:{id:`stream-${product}-${virtual}`,is_admin:true},callWS:request=>{
    if(snapshot&&request.type==='vestahome/current')return {target_id:target.entry_id,visible:true,frame,revision:1};
    native.push(request);
  }};
  const open=(emitImmediately,binding=target)=>{
    const capabilities={glyphs:{},logical_values:[...values],shared_execution:true};
    const workspace={_hass:hass,capabilities,values,libraryPanel:{client},update(){},
      session:new BoardSession(()=>workspace.selectedBoard.observe()),editorDrafts:new EditorDrafts(()=>hass),
      readTransition:()=>({}),stopPreview(){},showPublicationAttempt:review=>review.quiet,
      notePlayground:new NotePlayground(capabilities,()=>hass,()=>{})};
    let sequence=0;
    hass.connection={connected:true,addEventListener(){},removeEventListener(){},async subscribeMessage(update,request){
      assert.equal(request.product??'Flagship',product);
      this.emit=changes=>update({sequence:++sequence,state:{current:frame,read_success:true,stale:false,virtual,
        publish_status:'idle',readback_status:'idle',...changes}});
      if(emitImmediately)this.emit();
      return ()=>{};
    }};
    workspace.selectedBoard=new SelectedBoardSession(workspace);
    workspace.selectedBoard.bind(binding);
    return workspace;
  };
  if(!snapshot){
    const missing=open(true,{...target,shared_board:undefined});
    await missing.selectedBoard.connect();
    assert.equal(canPublishEditor(missing),false);
    assert.equal(await publishEditorDraft(missing),false);
    assert.equal(missing.selectedBoard.readiness.schedule,false);
    missing.selectedBoard.release();
  }
  const adapter=w=>w.selectedBoard.activeAdapter??w.session;
  const first=open(true);
  await first.selectedBoard.connect();
  const held=Promise.withResolvers(),read=hass.callWS;
  hass.callWS=()=>held.promise;
  const refresh=first.selectedBoard.refresh();
  assert.deepEqual(first.selectedBoard.currentFrame,frame);
  assert.deepEqual(first.selectedBoard.readiness,{ready:false,schedule:false,publish:false});
  assert.equal(await publishEditorDraft(first),false);
  held.resolve(snapshot?{target_id:target.entry_id,visible:true,frame,revision:1}:first.session.state);
  assert.equal(await refresh,true);
  hass.callWS=read;
  assert.deepEqual(first.selectedBoard.readiness,{ready:true,schedule:true,publish:true});
  first.draft.load(frame,values,source);
  assert.equal(canPublishEditor(first),true);
  assert.equal(await publishEditorDraft(first),false);
  assert.equal(first.selectedBoard.busy,false);
  assert.equal(first.selectedBoard.connectionState,'offline');
  if(product==='Note')assert.equal(first.notePlayground.snapshot,undefined);
  hass.connection.connected=true;
  assert.equal(canPublishEditor(first),false);
  const pending=adapter(first).pendingPublication;
  assert.equal(pending?.operation??pending,original.operation);
  first.selectedBoard.release();
  // Subscription registration can precede the first cached pixels.
  const reopened=open(false);
  assert.equal(await reopened.selectedBoard.connect(),true);
  assert.equal(Boolean(adapter(reopened).pendingPublication),false);
  assert.match(adapter(reopened).notice,/Published/);
  if(!snapshot){
    assert.equal(canPublishEditor(reopened),false);
    hass.connection.emit({publish_status:'acknowledged',readback_status:'pending'});
    assert.equal(canPublishEditor(reopened),false);
    hass.connection.emit({publish_status:'acknowledged',readback_status:'matched'});
  }
  assert.equal(canPublishEditor(reopened),true);
  reopened.selectedBoard.release();
  assert.equal(calls[1].confirmed,true);
  assert.deepEqual(native,[]);
  assert.deepEqual(calls.map(request=>request.op),['publish_prepare','publish_execute','publish_original']);
  assert.equal(calls[2].operation,calls[1].operation);
  assert.equal(calls[2].permit,calls[1].permit);
});
}

for(const snapshot of [false,true])for(const lateReceipt of [false,true])
test(`${snapshot?'Virtual':'Physical'} Note review ${lateReceipt?'recovers a late receipt':'requires the same Current'}`,async()=>{
  const target={entry_id:'physical',shared_board:'a0000000-0000-0000-0000-000000000001',appearance:'Black'};
  const collection='a0000000-0000-0000-0000-000000000002';
  const permit='a0000000-0000-0000-0000-000000000003';
  const frame=value=>({version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill(value))});
  let original,current=frame('Blank'),executes=0,state='prepared',checks=0;
  const client={owned:true,async ownedPolicy(){return {collection};},async transport(_action,request){
    if(request.op==='publish_prepare')return original={collection,permit,target:snapshot?VIRTUAL_NOTE_PLAYBACK_TARGET_ID:target.shared_board,
      operation:request.operation,fingerprint:'a'.repeat(64),quiet_blocked:false,state:'prepared',name:'Desk Note',zone:'UTC'};
    if(request.op==='publish_execute'){executes++;throw new Error('Held original');}
    assert.equal(request.op,'publish_original');
    assert.equal(request.operation,original.operation);
    assert.equal(request.permit,permit);
    checks++;
    return state?{...original,state}:null;
  }};
  const hass={connection:snapshot?{connected:true}:physicalConnection(current),user:{id:'review-test',is_admin:true},
    async callWS(){return snapshot?{target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:true,frame:current}
      :{current,read_success:true,stale:false,publish_status:'idle',readback_status:'idle'};}};
  const open=async()=>{
    const note=noteSession({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{},()=>client,()=>true);
    if(!snapshot)bindNote(note,target);
    await note.selection.connect();
    return note;
  };
  const first=await open();
  await publish(first);
  first.selection.release();
  const note=await open();
  const pending=()=>snapshot?note.snapshotOriginal()?.operation:note.selection.stream.pendingPublication;
  for(state of ['prepared','publishing']){
    let confirmations=0;
    await note.selection.refresh(()=>{confirmations++;return true;});
    assert.equal(confirmations,0);
    assert.equal(pending(),original.operation);
    assert.equal(canPublishEditor(note.selection.workspace),false);
  }
  state='uncertain';
  const previous=checks;
  await note.selection.refresh(()=>{state='publishing';return true;});
  assert.equal(checks,previous+2);
  assert.equal(pending(),original.operation);
  state='uncertain';
  await note.selection.refresh(async review=>{
    assert.deepEqual(review.current,frame('Blank'));
    assert.equal(note.selection.busy,true);
    assert.equal(canPublishEditor(note.selection.workspace),false);
    current=frame('Heart');hass.connection.emit?.(current);
    return true;
  });
  assert.equal(pending(),original.operation);
  state=lateReceipt?null:'uncertain';
  await note.selection.refresh(async review=>{
    assert.deepEqual(review.current,frame('Heart'));
    assert.equal(note.selection.busy,true);
    if(lateReceipt)state='published';
    return true;
  });
  assert.equal(Boolean(pending()),false);
  assert.match((snapshot?note:note.selection.stream).notice,lateReceipt?/Published/:/acknowledged/);
  assert.equal(note.selection.busy,false);
  note.selection.release();
  assert.equal(executes,1);
});

test('Alternate Rotation Current observes invalidations, hiding and late reads without rebinding the editor',async()=>{
  let signal,reads=0;
  const held=Promise.withResolvers(),latest=Promise.withResolvers(),retired=Promise.withResolvers();
  const connection={connected:true,async subscribeMessage(callback){signal=callback;return ()=>{};},async sendMessagePromise(){}};
  const reply={target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:true,frame:new Draft({},'Note').message()};
  const hass={connection,user:{id:'alternate',is_admin:true},callWS:async request=>{
    assert.equal(request.type,'vestahome/current');return [held.promise,latest.promise,{...reply,revision:3},retired.promise][reads++];
  }};
  const workspace={_hass:hass,isConnected:true,values:new Set(['Blank']),capabilities:{boards:[],observation_version:1},session:{},entryId:'physical',
    boardSettings:{boards:[{entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note',virtual:true,visible:true,available:true,target_revision:1}]}};
  const editor={owner:{workspace,library:{open:true}},active:true,product:'Note',target:{value:VIRTUAL_NOTE_PLAYBACK_TARGET_ID},syncObservation(){}};
  const preview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor,update(){}});
  const invalidate=sequence=>signal({version:1,subscription:17,sequence,scopes:['note_current']});
  const work=preview.select(()=>{});await new Promise(resolve=>setImmediate(resolve));
  invalidate('1');held.resolve(reply);await work;
  const observation=preview.observation;
  assert.equal(preview.native().entry_id,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  assert.equal(observation.bound.entry_id,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  assert.equal(preview.canSchedule(),false);
  latest.resolve({...reply,revision:2,visible:false});await observation.watch.drain();
  assert.equal(observation.visibleSnapshot,null);assert.equal(preview.canSchedule(),false);
  invalidate('2');await observation.watch.drain();
  assert.equal(preview.canSchedule(),true);assert.equal(observation.visibleSnapshot.revision,3);
  let pending=true;
  workspace.notePlayground={snapshotOriginal:()=>pending};
  assert.equal(preview.canSchedule(),false);
  pending=false;assert.equal(preview.canSchedule(),true);
  invalidate('3');await new Promise(resolve=>setImmediate(resolve));
  assert.equal(observation.visibleSnapshot.revision,3);
  assert.deepEqual(observation.readiness,{ready:false,schedule:false,publish:false});
  assert.equal(preview.canSchedule(),false);
  const drained=observation.watch.drain();
  preview.retireObservation();retired.resolve({...reply,revision:4});await drained;
  assert.equal(reads,4);assert.equal(preview.canSchedule(),false);
  assert.equal(observation.visibleSnapshot,null);assert.equal(workspace.entryId,'physical');
});

test('A physical Note rotation draft cannot admit the virtual Note execution target',async()=>{
  const editor=Object.create(RotationEditor.prototype);
  let requests=0;
  editor.owner={client:{product:'Note'},workspace:{entryId:'physical-note',capabilities:{boards:[]},_hass:{callWS(){requests++;}}}};
  editor.target={value:'physical-note'};
  editor.targetPreview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor});
  await assert.rejects(editor.activateTarget(()=>{}),error=>error.code==='library_session_changed');
  assert.equal(requests,0);
});


test('Hidden Note Current is ineligible for rendering and Copy even when the authorized read has pixels',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Heart'))};
  const data={target_id:'urn:vestahome:assistant-playground:note:v1',revision:1,visible:true,frame};
  const hass={connection:{connected:true},user:{id:'hidden-current',is_admin:true},async callWS(){return data;}};
  const note=noteSession({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{});
  await note.selection.connect();
  assert.equal(note.visibleSnapshot.bits[0],'Heart');
  data.revision++;
  data.visible=false;
  await note.refreshObserved({strategy:'edges-to-center'});
  assert.equal(note.snapshot.visible,false);
  assert.equal(note.visibleSnapshot,null);
  assert.equal(note.visualTransition,null);
  assert.equal(Boolean(note.selection.currentFrame),false);
  assert.equal(canPublishEditor(note.selection.workspace),false);
});

test('Physical Note retains a verified frame during a retryable readback failure and keeps its acknowledgment',async()=>{
  const target={entry_id:'physical',shared_board:'a0000000-0000-0000-0000-000000000001',appearance:'Black'};
  const collection='a0000000-0000-0000-0000-000000000002',permit='a0000000-0000-0000-0000-000000000003';
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Heart'))};
  const calls=[];
  let original;
  const client={owned:true,async ownedPolicy(){return {collection};},async transport(_action,request){
    calls.push(request.op);
    if(request.op==='publish_prepare')return original={collection,permit,target:target.shared_board,operation:request.operation,
      fingerprint:'a'.repeat(64),quiet_blocked:false,state:'prepared',name:'Desk Note',zone:'UTC'};
    return {...original,state:'published'};
  }};
  const hass={connection:physicalConnection(frame),user:{id:'note-readback',is_admin:true},callWS:request=>calls.push(request.type)};
  const note=noteSession({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{},()=>client);
  bindNote(note,target);
  await note.selection.connect();
  await publish(note);
  assert.match(note.selection.stream.notice,/Published/);
  hass.connection.emit(frame,{publish_status:'acknowledged',readback_status:'pending'});
  const verified=note.selection.currentFrame;
  assert.equal(canPublishEditor(note.selection.workspace),false);
  hass.connection.emit(frame,{last_observed_at:'2026-12-25T00:05:00Z',read_success:false,stale:true,publish_status:'acknowledged',readback_status:'failed'});
  assert.equal(note.selection.currentFrame,verified);
  assert.equal(canPublishEditor(note.selection.workspace),false);
  assert.equal(note.selection.readiness.schedule,false);
  assert.equal(Boolean(note.selection.stream?.pendingPublication),false);
  assert.match(note.selection.stream.notice,/Published/);
  assert.deepEqual(calls,['publish_prepare','publish_execute']);
  hass.connection.emit(frame);
  assert.equal(canPublishEditor(note.selection.workspace),true);
  hass.connection.closeStream();
  assert.equal(note.selection.currentFrame,null);
});


test('Settings repaint the selected physical Note while retaining its verified target binding',async()=>{
  const initial={entry_id:'desk',product:'Note',name:'Desk',appearance:'Black',shared_board:'shared-target'};
  const current={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const read=Promise.withResolvers();
  const hass={connection:{...physicalConnection(),async subscribeMessage(update){
    const state=await read.promise;
    update({sequence:1,state:{...state,publish_status:'idle',readback_status:'idle'}});
    return ()=>{};
  }},user:{id:'note-profile',is_admin:true}};
  const note=noteSession({glyphs:{},logical_values:['Blank']},()=>hass,()=>{},()=>({}));
  bindNote(note,initial);
  const opened=note.selection.connect();
  const [board]=applyWorkspaceTargets({},{boards:[{...initial,product:'Note',available:true,name:'New name',appearance:'White'}]}).boards;
  assert.equal(board.shared_board,initial.shared_board);
  assert.equal(note.selection.updateTarget(board),true);
  read.resolve({current,read_success:true,stale:false});
  assert.equal(await opened,true);
  assert.equal(note.selection.target.name,'New name');
  assert.equal(note.selection.target.appearance,'White');
  assert.equal(note.selection.currentFrame,current);
  assert.equal(canPublishEditor(note.selection.workspace),true);
  assert.equal(note.selection.updateTarget({...board,shared_board:'different'}),false);
  assert.deepEqual(applyWorkspaceTargets({},{boards:[{...board,available:true,visible:false}]}).boards,[]);
});
