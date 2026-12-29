import assert from 'node:assert/strict';
import test from 'node:test';
import './library-session.mjs';

import {createHash} from 'node:crypto';
import {NotePlayground} from '../../custom_components/vestahome/frontend/note-playground.js';
import {Draft} from '../../custom_components/vestahome/frontend/editor.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,readNoteSnapshot} from '../../custom_components/vestahome/frontend/note-board-settings.js';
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
    const note=new NotePlayground({glyphs:{},logical_values:['Blank']},()=>hass,()=>{},
      ()=>({owned:true,ownedPolicy:async()=>({collection:'test'}),transport:(_type,data)=>commands.push(data)}));
    note.selectTarget({entry_id:'desk',publication_mode:'connected',shared_board:'test'});
    try{
      await note.open();
      assert.equal(note.canPublish,false,publish_status);
      await note.publish();
      assert.deepEqual(commands,[]);
      assert.deepEqual(requests,[{type:'vestahome/subscribe',entry_id:'desk',product:'Note'}]);
    }finally{note.close();}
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
      throw new Error('reply lost');
    }
    if(command.operation)assert.equal(command.operation,original);
    return {target_id,visible:true,frame:stored,revision,profile,operation:command.operation,
      receipt:command.operation&&!missing?{expected:1,revision:2,committed:true,fingerprint:directFingerprint(stored)}:null};
  }};
  const note=new NotePlayground({glyphs:{A:'A','°':'Degree'},logical_values:['Blank','A','Degree','Heart']},()=>hass,()=>{});
  await note.open();
  note.draft.type('°');
  assert.equal(note.draft.cells[0],'Blank');
  note.draft.type('A');
  await note.publish();
  assert.equal(note.canPublish,false);
  assert.equal(await note.refreshObserved(),false);
  assert.equal(note.draft.cells[0],'A');
  await note.publish();
  await note.refresh();
  assert.equal(note.canPublish,false);
  missing=false;
  note.close();
  await note.open();
  assert.equal(note.snapshot.bits[0],'A');
  assert.deepEqual(note.snapshot.profile,profile);
  assert.equal(note.canPublish,true);
  assert.deepEqual(commands.map(command=>command.type),['vestahome/current','vestahome/send','vestahome/current','vestahome/current']);
  const load=note.loadCaptured();
  note.close();
  assert.equal(load(frame('Heart')),false);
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
  const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{},()=>client,async()=>reviewed,()=>true);
  await note.open();
  const saved=structuredClone(empty);saved.bits[0][0]='A';
  assert.equal(note.loadCaptured()(saved,source),true);
  assert.equal(note.draft.savedBoardSource,source);
  await note.publish(options);assert.deepEqual(calls,['publish_prepare']);
  reviewed=true;
  await note.publish(options);
  note.originals.clear();
  assert.equal(note.original().permit,permit);
  changedCollection=true;
  await note.refresh();
  assert.equal(note.canPublish,false);
  assert.deepEqual(calls,['publish_prepare','publish_prepare','publish_execute']);
  changedCollection=false;
  await note.refresh();
  assert.deepEqual(calls,['publish_prepare','publish_prepare','publish_execute','publish_original']);
  assert.equal(note.snapshot.bits[0],'A');assert.equal(note.canPublish,true);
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
  const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
  const options={strategy:'column',step_size:1};
  await note.open();
  note.draft.type('A');
  await note.publish(options);
  assert.equal(note.visualTransition.snapshot,note.snapshot);
  assert.deepEqual(note.visualTransition.options,options);
  note.close();
  returnedRevision=3;
  await note.open();
  await note.publish(options);
  assert.equal(note.snapshot.revision,3);
  assert.equal(note.visualTransition,null);
  note.close();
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
  const open=()=>new NotePlayground({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{});
  const note=open();
  await note.open();
  note.draft.replaceCells([...Array(44).fill('Blank'),'Heart']);
  await note.publish({strategy:'column',step_size:2,step_interval_ms:0});
  note.close();
  receipt={expected:0,revision:1,committed:true,fingerprint:fingerprint(stored)};
  const recovered=open();
  await recovered.open();
  assert.equal(recovered.canPublish,false);
  // Same direct Note vector as the SQLite restart case.
  receipt.fingerprint='59532929c9361a9c7a7557b67d3a3841e60fe0f30e6b7089f8ea51aa4de9f7b7';
  const published=stored;
  stored=frame;
  await recovered.refresh();
  assert.equal(recovered.canPublish,false);
  stored=published;
  await recovered.refresh();
  assert.equal(recovered.canPublish,true);
  assert.equal(recovered.original(),null);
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
  const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
  await note.open();
  const verified=note.snapshot;
  unavailable=true;
  assert.equal(await note.refreshObserved(),false);
  assert.equal(note.snapshot,verified);
  assert.equal(note.canPublish,false);
  unavailable=false;
  assert.equal(await note.refreshObserved(),true);
  note.draft.type('A');
  wrongReceipt=true;
  assert.equal(await note.publish(),false);
  assert.ok(note.original());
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
  const note=new NotePlayground({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{});
  await note.open();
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
  const note=new NotePlayground({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{});
  await note.open();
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

test('A reconnected Note uses a fresh read on the same HA connection and rejects late frames',async()=>{
  const pending=Promise.withResolvers(),listeners=new Set(),requests=[];
  const connection={connected:true,addEventListener:(_,fn)=>listeners.add(fn),removeEventListener:(_,fn)=>listeners.delete(fn)};
  const reply={target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,visible:true,revision:2,frame:new Draft({},'Note').message()};
  const hass={connection,user:{id:'reconnected',is_admin:true},callWS(command){
    requests.push(command.type);
    return requests.length===1?pending.promise:reply;
  }};
  const note=new NotePlayground({glyphs:{},logical_values:['Blank']},()=>hass,()=>{});
  const previous=note.open();
  const editor=Object.create(RotationEditor.prototype);
  editor.owner={workspace:{_hass:hass,values:['Blank']}};
  const reviewed=editor.currentNote(()=>{});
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
  assert.equal(note.canCopy,false);
  assert.equal(note.canPublish,false);
});

test('An inline Note reply cannot paint after connection replacement or removal of admin rights',async()=>{
  const pending=Promise.withResolvers();
  const original={connection:{},user:{id:'owner',is_admin:true},callWS:()=>pending.promise};
  let hass=original,changes=0;
  const note=new NotePlayground({glyphs:{},logical_values:['Blank']},()=>hass,()=>changes++);
  const read=note.open();
  hass={...original,connection:{}};
  pending.resolve({target_id:'urn:vestahome:assistant-playground:note:v1',revision:1,visible:true,
    frame:{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))}});
  await read;
  assert.equal(note.snapshot,undefined);
  assert.equal(note.canPublish,false);
  assert.equal(changes,2);
  note.reset();
  hass={...original,user:{id:'owner',is_admin:false}};
  assert.equal(note.open(),undefined);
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
  const note=new NotePlayground({glyphs:{},logical_values:['Blank']},()=>hass,()=>{});
  await note.open();
  await note.publish();
  await note.refresh(()=>false);
  assert.equal(note.canPublish,false);
  await note.refresh(()=>{committed=lateReceipt;return true;});
  assert.equal(note.canPublish,true);
  assert.match(note.notice,lateReceipt?/Published/:/acknowledged/);
  assert.equal(commands.filter(command=>command.type==='vestahome/send').length,1);
  assert.equal(commands.at(-1).operation,commands[1].operation);
});

test('Settings Hide retires a held Current reply and leaves draft and original recovery with the observer',async()=>{
  const held=Promise.withResolvers(),calls=[];
  const hass={connection:{},user:{id:'held-hide',is_admin:true},callWS:command=>{calls.push(command);return held.promise;}};
  const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
  const pending=note.open();
  note.draft.type('A');
  const original={operation:'retained'};
  note.originals.set(hass.user.id,original);
  let invalidations=0;
  note.observeSettings({target_revision:2,visible:false},{invalidate(){invalidations++;note.invalidateObserved();}});
  held.resolve({target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:true,frame:note.draft.message()});
  await pending;
  assert.equal(invalidations,1);
  assert.equal(note.snapshot,undefined);
  assert.equal(note.canPublish,false);
  assert.equal(note.original(),original);
  assert.equal(note.draft.cells[0],'A');
  assert.deepEqual(calls,[{type:'vestahome/current',product:'Note',entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID}]);
  assert.equal(await note.refresh(),false);
  assert.equal(note.original(),original);
  assert.equal(note.canCopy,false);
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
  const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
  await note.open();
  note.draft.type('A');
  visible=false;
  assert.equal(await note.refreshObserved(),true);
  assert.equal(note.snapshot.visible,false);
  assert.equal(note.canPublish,false);
  assert.equal(note.snapshot.revision,2);
  assert.equal(note.draft.cells[0],'A');
  assert.equal(calls.length,2);
  visible=true;
  assert.equal(await note.refresh(),false);
  assert.equal(note.snapshot.visible,false);
  assert.equal(note.canCopy,false);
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
  const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','Heart','A']},()=>hass,()=>{});
  note.draft.type('A');
  const target={entry_id:'physical',name:'Desk Note',appearance:'White',publication_mode:'connected'};
  note.selectTarget(target);
  await note.open();
  assert.deepEqual(commands,[{type:'vestahome/subscribe',product:'Note',entry_id:'physical'}]);
  assert.equal(note.draft.cells[0],'Blank');
  const state={current,read_success:true,stale:false,publish_status:'idle',readback_status:'idle'};
  callbacks[0]({sequence:2,state});
  callbacks[0]({sequence:1,state:{...state,current:new Draft({},'Note').message()}});
  assert.equal(note.snapshot.bits[0],'Heart');
  assert.equal(note.canCopy,true);
  assert.equal(note.canSchedule,false);
  await note.publish();
  assert.equal(commands.length,1);
  note.close();
  assert.equal(note.draft.cells[0],'A');
  note.selectTarget(target);
  await note.open();
  callbacks[0]({sequence:3,state});
  assert.equal(note.snapshot,undefined);
  callbacks[1]({sequence:1,state});
  assert.equal(note.snapshot.bits[0],'Heart');
  note.close();
});

test('Switching physical Notes preserves only the same target draft and edited source attribution',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const hass={connection:physicalConnection(frame),user:{id:'owner',is_admin:true},async callWS(command){
    assert.equal(command.type,'vestahome/refresh');
    return {current:frame,read_success:true,stale:false};
  }};
  const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
  const desk={entry_id:'desk',shared_board:'bound-desk'},hall={entry_id:'hall',publication_mode:'direct'};
  note.selectTarget(desk);
  await note.open();
  const load=note.loadCaptured(),saved=structuredClone(frame);
  saved.bits[0][0]='A';
  assert.equal(load(saved,'saved-desk'),true);
  const draft=note.draft;
  note.close();
  assert.equal(note.draft.cells[0],'Blank');
  note.selectTarget(hall);
  await note.open();
  assert.equal(note.draft.cells[0],'Blank');
  assert.equal(note.draft.savedBoardSource,null);
  note.draft.type('A');
  note.close();
  note.retainPhysicalDrafts([{...desk,name:'Renamed'}]);
  note.selectTarget({...desk,name:'Renamed'});
  assert.equal(note.snapshot,undefined);
  await note.open();
  assert.equal(note.draft,draft);
  assert.equal(note.draft.savedBoardSource,'saved-desk');
  assert.equal(load(frame),false);
  assert.equal(note.draft.cells[0],'A');
  note.draft.replaceCells(frame.bits.flat());
  assert.equal(note.draft.savedBoardSource,null);
  note.close();
  note.selectTarget(hall);
  assert.equal(note.draft.cells[0],'Blank');
});

test('A retired authority, reset or rebound physical Note cannot inherit an earlier draft',()=>{
  for(const change of ['connection','user','reset','binding']){
    const hass={connection:{connected:true},user:{id:'owner',is_admin:true}};
    const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{});
    const target={entry_id:'desk',shared_board:'old'};
    note.selectTarget(target);
    note.draft.type('A');
    note.close();
    if(change==='connection')hass.connection={connected:true};
    if(change==='user')hass.user.id='other';
    if(change==='reset')note.reset();
    if(change==='binding')target.shared_board='new';
    note.selectTarget(target);
    assert.equal(note.draft.cells[0],'Blank',change);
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
  const note=new NotePlayground({glyphs:{},logical_values:['Blank']},()=>hass,()=>{},undefined,()=>held.promise);
  note.selectTarget({entry_id:'desk',publication_mode:'direct'});
  const event=(sequence,publish_status='idle')=>({sequence,state:{current:frame,read_success:true,stale:false,publish_status,readback_status:'idle'}});
  try{
    await note.open();
    assert.equal(note.canPublish,false);
    streams[0](event(1,'delivery_uncertain'));
    const attempt=note.publish();
    connection.connected=false;handlers.get('disconnected')();
    connection.connected=true;handlers.get('ready')();
    streams[1](event(1));
    held.resolve(true);await attempt;
    assert.equal(note.canPublish,true);
    streams[1]({closed:true,code:'board_visibility_changed'});
    assert.equal(note.visibleSnapshot,null);
    assert.equal(note.canPublish,false);
    await note.openPhysical();
    streams[1](event(2));
    assert.equal(note.visibleSnapshot,null);
    streams[2](event(1));
    assert.equal(note.canPublish,true);
    assert.deepEqual(calls,[]);
  }finally{note.close();}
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
    const note=new NotePlayground({glyphs:{},logical_values:['Blank']},()=>hass,()=>{});
    note.selectTarget({entry_id:'desk-note',publication_mode:'direct'});
    return note;
  };
  const first=open();await first.open();await first.publish();first.close();
  const reopened=open();
  assert.equal(await reopened.open(),false);
  assert.equal(await reopened.refresh(async()=>false),false);
  assert.equal(reopened.canPublish,false);
  const reviews=[];
  assert.equal(await reopened.refresh(async review=>{reviews.push(review);return true;}),true);
  assert.deepEqual(reviews[0].frame,frame);assert.equal(reopened.canPublish,true);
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
  const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{},
    ()=>assert.fail('Opened paired publication for a direct Note'),async review=>{reviews.push(review);return true;});
  note.selectTarget({entry_id:'desk-note',publication_mode:'direct'});
  assert.equal(await note.open(),true);
  assert.equal(note.canSchedule,true);
  note.draft.type('A');
  const sends=()=>calls.filter(command=>command.type==='vestahome/send');
  assert.equal(await note.publish({strategy:'column'}),false);
  assert.equal(sends().length,1);
  assert.equal(sends()[0].entry_id,'desk-note');
  assert.equal(sends()[0].quiet_override,undefined);
  refusal=null;
  assert.equal(await note.publish({strategy:'column'}),true);
  assert.equal(sends().length,2);
  assert.equal(sends()[1].quiet_override,true);
  assert.equal(JSON.parse(sends()[1].message).bits[0][0],'A');
  assert.equal(reviews.length,1);
  refusal='disconnected';
  assert.equal(await note.publish(),false);
  assert.equal(await note.refreshObserved(),true);
  assert.equal(note.canPublish,false);
  await note.publish();
  assert.equal(sends().length,3);
  assert.equal(await note.refresh(),true);
  assert.equal(note.canPublish,true);
  assert.equal(sends().length,3);
  assert.deepEqual(calls.filter(c=>c.type==='vestahome/current'&&c.operation).map(c=>c.operation),[sends()[2].operation]);
  assert.equal(note.updatePhysicalTarget({entry_id:'desk-note',publication_mode:'connected'}),false);
  note.close();
  note.selectTarget({entry_id:'desk-note',publication_mode:'connected'});
  await note.open();
  assert.equal(note.needsPhysicalBinding,true);
  assert.equal(note.canPublish,false);
  assert.equal(note.canSchedule,false);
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
    const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{},()=>client,
      review=>{shown.resolve(review);return held.promise;},()=>true);
    if(physical)note.selectTarget({entry_id:'desk',publication_mode:'connected',shared_board:'a0000000-0000-0000-0000-000000000001'});
    try{
      await note.open();
      if(physical)connection.emit(frame);
      const attempt=note.publish();
      assert.equal((await shown.promise).quiet,true);
      if(change==='authority')client.generation++;
      if(change==='replacement')client={...client};
      held.resolve(change!=='cancel');
      assert.equal(await attempt,false);
      assert.deepEqual(calls,['publish_prepare']);
      assert.equal(note.original(),null);
      assert.equal(note.canPublish,true);
    }finally{note.close();}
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
    const note=new NotePlayground({glyphs:{A:'A'},logical_values:['Blank','A']},()=>hass,()=>{},()=>client,
      review=>{shown.resolve(review);return held.promise;});
    note.selectTarget(target);
    try{
      await note.open();
      connection.emit(frame,{publish_status:'delivery_uncertain'});
      const attempt=note.publish({strategy:'column'},()=>tuning);
      const review=await shown.promise;
      assert.equal(review.uncertain,true);
      assert.equal(review.quiet,change!=='approve');
      assert.equal(note.canPublish,false);
      await note.publish();
      if(change==='pending')connection.emit(frame,{readback_status:'pending'});
      if(change==='sending')connection.emit(frame,{publish_status:'sending'});
      if(change==='uncertain')connection.emit(frame,{publish_status:'delivery_uncertain'});
      if(change==='idle')connection.emit(frame);
      if(change==='invalidate')note.invalidateObserved();
      if(change==='draft')note.draft.type('A');
      if(change==='source')note.draft.load(frame,note.values,'other');
      if(change==='transition')tuning=false;
      if(change==='actor')hass.user.id='other';
      if(change==='target')note.close();
      if(change==='authority')client.generation++;
      held.resolve(change!=='cancel');
      assert.equal(await attempt,approved,change);
      assert.deepEqual(calls.map(row=>row.op),approved?['publish_prepare','publish_execute']:['publish_prepare'],change);
      if(approved)assert.equal(calls[1].confirmed,change==='override');
      assert.equal(note.original(),null);
    }finally{note.close();}
  }
});

test('Physical Note Publish Now checks a lost reply by original operation and never executes again',async()=>{
  const target={entry_id:'physical',shared_board:'a0000000-0000-0000-0000-000000000001',appearance:'Black'};
  const collection='a0000000-0000-0000-0000-000000000002',permit='a0000000-0000-0000-0000-000000000003';
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const calls=[];
  let original;
  const client={owned:true,async ownedPolicy(){return {collection};},async transport(_action,request){
    calls.push(request);
    if(request.op==='publish_prepare'){
      assert.deepEqual(request.message,{version:1,kind:'board',product:'Note',frame});
      original={collection,permit,target:target.shared_board,operation:request.operation,
        fingerprint:'a'.repeat(64),quiet_blocked:false,state:'prepared',name:'Desk Note',zone:'UTC'};
      return original;
    }
    if(request.op==='publish_execute'){
      hass.connection.connected=false;
      throw new Error('Simulated lost response');
    }
    return {...original,state:'published'};
  }};
  const hass={connection:physicalConnection(frame),user:{id:'physical-test',is_admin:true},
    callWS:request=>calls.push(request)};
  const note=new NotePlayground({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{},()=>client);
  note.selectTarget(target);
  await note.open();
  assert.equal(note.canPublish,true);
  await note.publish();
  assert.equal(note.pending,false);
  assert.equal(note.snapshot,undefined);
  hass.connection.connected=true;
  assert.equal(note.canPublish,false);
  note.close();
  // The reload acknowledges the subscription before delivering cached pixels.
  hass.connection=physicalConnection();
  const reopened=new NotePlayground({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{},()=>client);
  reopened.selectTarget(target);
  assert.equal(await reopened.open(),true);
  assert.equal(reopened.original(),null);
  assert.equal(reopened.canPublish,false);
  hass.connection.emit(frame,{publish_status:'acknowledged',readback_status:'pending'});
  assert.equal(reopened.canPublish,false);
  hass.connection.emit(frame,{publish_status:'acknowledged',readback_status:'matched'});
  assert.equal(reopened.canPublish,true);
  reopened.close();
  assert.deepEqual(calls.map(request=>request.op),['publish_prepare','publish_execute','publish_original']);
  assert.equal(calls[2].operation,calls[1].operation);
  assert.equal(calls[2].permit,calls[1].permit);
});

for(const lateReceipt of [false,true])test(`Physical Note review ${lateReceipt?'recovers a late receipt':'requires the same Current'}`,async()=>{
  const target={entry_id:'physical',shared_board:'a0000000-0000-0000-0000-000000000001',appearance:'Black'};
  const collection='a0000000-0000-0000-0000-000000000002';
  const permit='a0000000-0000-0000-0000-000000000003';
  const frame=value=>({version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill(value))});
  let original,current=frame('Blank'),executes=0,state='publishing';
  const client={owned:true,async ownedPolicy(){return {collection};},async transport(_action,request){
    if(request.op==='publish_prepare')return original={collection,permit,target:target.shared_board,operation:request.operation,
      fingerprint:'a'.repeat(64),quiet_blocked:false,state:'prepared',name:'Desk Note',zone:'UTC'};
    if(request.op==='publish_execute'){executes++;throw new Error('Held original');}
    assert.equal(request.operation,original.operation);
    return {...original,state};
  }};
  const hass={connection:physicalConnection(current),user:{id:'review-test',is_admin:true},
    async callWS(){return {current,read_success:true,stale:false,publish_status:'idle',readback_status:'idle'};}};
  const note=new NotePlayground({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{},()=>client);
  note.selectTarget(target);
  await note.open();
  await note.publish();
  let confirmations=0;
  await note.refresh(()=>{confirmations++;return true;});
  assert.equal(confirmations,0);
  assert.equal(note.canPublish,false);
  state='uncertain';
  await note.refresh(async review=>{
    assert.deepEqual(review.frame,frame('Blank'));
    assert.equal(note.pending,true);
    assert.equal(note.canPublish,false);
    current=frame('Heart');hass.connection.emit(current);
    return true;
  });
  assert.equal(note.original().operation,original.operation);
  await note.refresh(async review=>{
    assert.deepEqual(review.frame,frame('Heart'));
    assert.equal(note.pending,true);
    if(lateReceipt)state='published';
    return true;
  });
  assert.equal(note.original(),null);
  assert.match(note.notice,lateReceipt?/Published/:/acknowledged/);
  assert.equal(note.pending,false);
  assert.equal(executes,1);
});

test('A physical Note rotation draft cannot admit the virtual Note execution target',async()=>{
  const editor=Object.create(RotationEditor.prototype);
  let requests=0;
  editor.owner={workspace:{notePlayground:{physicalTarget:{entry_id:'physical-note'}},_hass:{callWS(){requests++;}}}};
  await assert.rejects(editor.currentNote(()=>{}),error=>error.code==='library_session_changed');
  assert.equal(requests,0);
});


test('Physical Rotation admission and review read only the selected shared physical Note',async()=>{
  const editor=Object.create(RotationEditor.prototype);
  const physical={entry_id:'physical-note',product:'Note',shared_board:'physical-shared'};
  const calls=[];
  const workspace={notePlayground:{physicalTarget:physical},capabilities:{note_boards:[physical]},
    values:new Set(['Blank']),_hass:{async callWS(request){calls.push(request);return {
      read_success:true,stale:false,publish_status:'idle',readback_status:'idle',
      current:{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))},
    };}}};
  editor.owner={noteLibraryOpener:true,boardPresentation:{},workspace};
  editor.target={value:physical.shared_board};
  assert.equal(await editor.activateTarget(()=>{}),physical.shared_board);
  assert.deepEqual(calls,[{type:'vestahome/current',product:'Note',entry_id:physical.entry_id}]);
  workspace.capabilities.note_boards=[{...physical,shared_board:'new-binding'}];
  await assert.rejects(editor.activateTarget(()=>{}),error=>error.code==='library_session_changed');
  assert.equal(calls.length,1);
});

test('Hidden Note Current is ineligible for rendering and Copy even when the authorized read has pixels',async()=>{
  const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Heart'))};
  const data={target_id:'urn:vestahome:assistant-playground:note:v1',revision:1,visible:true,frame};
  const hass={connection:{connected:true},user:{id:'hidden-current',is_admin:true},async callWS(){return data;}};
  const note=new NotePlayground({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{});
  await note.open();
  assert.equal(note.visibleSnapshot.bits[0],'Heart');
  data.revision++;
  data.visible=false;
  await note.refreshObserved({strategy:'edges-to-center'});
  assert.equal(note.snapshot.visible,false);
  assert.equal(note.visibleSnapshot,null);
  assert.equal(note.visualTransition,null);
  assert.equal(note.canCopy,false);
  assert.equal(note.canPublish,false);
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
  const note=new NotePlayground({glyphs:{},logical_values:['Blank','Heart']},()=>hass,()=>{},()=>client);
  note.selectTarget(target);
  await note.open();
  await note.publish();
  assert.match(note.notice,/Published/);
  hass.connection.emit(frame,{publish_status:'acknowledged',readback_status:'pending'});
  const verified=note.visibleSnapshot;
  assert.equal(note.canPublish,false);
  hass.connection.emit(frame,{read_success:false,stale:true,publish_status:'acknowledged',readback_status:'failed'});
  assert.equal(note.visibleSnapshot,verified);
  assert.equal(note.canPublish,false);
  assert.equal(note.canSchedule,false);
  assert.equal(note.original(),null);
  assert.match(note.notice,/Published/);
  assert.deepEqual(calls,['publish_prepare','publish_execute']);
  hass.connection.emit(frame);
  assert.equal(note.canPublish,true);
  hass.connection.closeStream();
  assert.equal(note.visibleSnapshot,null);
  assert.equal(note.canCopy,false);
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
  const note=new NotePlayground({glyphs:{},logical_values:['Blank']},()=>hass,()=>{},()=>({}));
  note.selectTarget(initial);
  const opened=note.open();
  const [board]=applyWorkspaceTargets({},{boards:[{...initial,product:'Note',available:true,name:'New name',appearance:'White'}]}).note_boards;
  assert.equal(board.shared_board,initial.shared_board);
  assert.equal(note.updatePhysicalTarget(board),true);
  read.resolve({current,read_success:true,stale:false});
  assert.equal(await opened,true);
  assert.equal(note.physicalTarget.name,'New name');
  assert.equal(note.visibleSnapshot.appearance,'White');
  assert.equal(note.canPublish,true);
  assert.equal(note.updatePhysicalTarget({...board,shared_board:'different'}),false);
  assert.deepEqual(applyWorkspaceTargets({},{boards:[{...board,available:true,visible:false}]}).note_boards,[]);
});
