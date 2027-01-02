import test from 'node:test';
import './library-session.mjs';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {CurrentVisual,Draft,EDIT_TEXT,PreviewPlayer} from '../../custom_components/vestahome/frontend/editor.js';
import {transitionPicker} from '../../custom_components/vestahome/frontend/transition-controls.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {applyWorkspaceTargets,boardDisplayName,workspaceTargets} from '../../custom_components/vestahome/frontend/board-identity.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {RotationTargetPreview} from '../../custom_components/vestahome/frontend/rotation-target-preview.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationComposerLayout} from '../../custom_components/vestahome/frontend/rotation-composer-layout.js';
import {friendlyDateTime} from '../../custom_components/vestahome/frontend/date-display.js';
import {flagshipPreviewGeometry} from '../../custom_components/vestahome/frontend/preview-geometry.js';
import {previewBitFace} from './preview-face.mjs';
import {prepareDashboardCard,retireDashboardCard} from '../../custom_components/vestahome/frontend/dashboard-handoff.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
import {VIRTUAL_NOTE_DISPLAY_NAME,VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import {NotePlayground} from '../../custom_components/vestahome/frontend/note-playground.js';
import {SchedulePanel} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {SelectedBoardSession,BoardSession,canPublishEditor,captureEditorSession} from '../../custom_components/vestahome/frontend/session.js';
import {EditorDrafts,discardReconnectDraft} from '../../custom_components/vestahome/frontend/reconnect-draft.js';
import {BoardSettingsPanel} from '../../custom_components/vestahome/frontend/board-settings-panel.js';

// Exercise production event routing without a DOM package, browser, clipboard or
// HA server. This supplements, not replaces, the authored actual-browser cases.
const registry=new Map(),saved=new Map();
for(const name of ['HTMLElement','customElements','window'])saved.set(name,Object.getOwnPropertyDescriptor(globalThis,name));
globalThis.HTMLElement=class {};
globalThis.customElements={get:name=>registry.get(name),define:(name,value)=>registry.set(name,value)};
globalThis.window={};
let Workspace,renderBoard,boardCard;
try {({renderBoard}=await import('../../custom_components/vestahome/frontend/index.js'));Workspace=registry.get('vestahome-workspace');boardCard=window.customCards.find(card=>card.type==='vestahome-board-card');}
finally {for(const [name,descriptor] of saved){if(descriptor)Object.defineProperty(globalThis,name,descriptor);else delete globalThis[name];}}

for(const product of ['Flagship','Note'])for(const virtual of [false,true])test(
  product+' '+(virtual?'virtual':'physical')+' Hide retires Current before the picker can accept a fallback',async()=>{
  for(const hold of ['idle','library','save','manage','refresh','loading'])for(const fallback of [false,true]){
    const isNote=product==='Note',workspace=Object.create(Workspace.prototype),reads=[],streams=[],listeners=new Map();
    const id=isNote&&virtual?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:'selected',replacement='visible';
    const board={entry_id:id,product,virtual,available:true,visible:true,name:'Selected',publication_mode:'direct'};
    const capabilities={glyphs:{A:'A'},logical_values:['A','Blank'],boards:isNote&&virtual?[]:[board]};
    const frame=new Draft({},product).message(),reply={target_id:id,revision:1,visible:true,frame};
    const state={current:frame,read_success:true,stale:false,virtual,publish_status:'idle',readback_status:'idle'};
    const held=Promise.withResolvers();
    const hass={user:{is_admin:true,id:'synthetic'},connection:{connected:true,
      addEventListener:(name,callback)=>listeners.set(name,callback),removeEventListener:name=>listeners.delete(name),
      subscribeMessage:async(callback,command)=>{streams.push({callback,command});return ()=>{};}},
      callWS:command=>{reads.push(command.type);return held.promise;}};
    const note=new NotePlayground(capabilities,()=>hass,()=>workspace.syncEditorTarget());
    const session=new BoardSession(()=>workspace.selectedBoard.observe()),draft=new Draft(capabilities.glyphs);
    workspace.selectedBoard=new SelectedBoardSession(workspace);
    const review={open:true,close(){this.open=false;}};
    Object.assign(workspace,{isConnected:true,_hass:hass,capabilities,session,notePlayground:note,publicationReview:review,
      editorDrafts:new EditorDrafts(()=>hass,draft),values:note.values,draft,
      picker:{},libraryPanel:{library:{open:hold==='library'},save:{open:hold==='save'},closeRecordLibrary(){}},
      managePanel:{dialog:{open:hold==='manage'},retire(){}},updatePicker(){this.syncEditorTarget();},
      stopPreview(){},stopCurrentMotion(){},startCurrentMotion(){},syncBoardHeading(){},applyBoardAppearance(){},
      update(){this.syncEditorTarget();}});
    workspace.selectedBoard.bind(board);
    if(isNote&&virtual)note.snapshot={visible:true,bits:frame.bits.flat(),revision:1};
    else await workspace.selectedBoard.connect();
    const hiddenDraft=workspace.draft;
    hiddenDraft.type('A');
    const old=streams[0];
    old?.callback({sequence:1,state});
    assert.equal(workspace.canCopyLive,true);
    const refreshing=hold==='refresh'?workspace.currentSession.refresh():null;
    workspace.loading=hold==='loading';
    const settings=Object.assign(Object.create(BoardSettingsPanel.prototype),{workspace});
    settings.updateMetadata({boards:[{...board,visible:false},...(fallback?[{entry_id:replacement,name:'Other',available:true}]:[])]});
    assert.equal(review.open,false);
    assert.equal(workspace.canCopyLive,false);
    assert.equal(session.state,null);
    assert.equal(note.snapshot,undefined);
    assert.equal(Boolean(note.active),false);
    if(!fallback||!['idle','refresh'].includes(hold)){
      assert.equal(workspace.entryId,null);
      assert.equal(workspace.picker.value,'');
    }
    workspace.libraryPanel.library.open=workspace.libraryPanel.save.open=workspace.managePanel.dialog.open=workspace.loading=false;
    workspace.syncEditorTarget();workspace.syncEditorTarget();
    old?.callback({sequence:2,state});
    held.resolve(isNote&&virtual?reply:state);
    await refreshing;
    assert.equal(workspace.entryId,fallback?replacement:null);
    assert.equal(workspace.canCopyLive,false);
    assert.equal(streams.filter(item=>item.command.entry_id===replacement).length,fallback?1:0);
    listeners.get('disconnected')?.();listeners.get('ready')?.();
    assert.ok(streams.every(item=>item.command.type==='vestahome/subscribe'));
    assert.equal(streams.filter(item=>item.command.entry_id===id).length,old?1:0);
    assert.ok(reads.every(type=>['vestahome/refresh','vestahome/current'].includes(type)));
    assert.notEqual(workspace.draft,hiddenDraft);
    assert.equal(workspace.draft.cells[0],'Blank');
    assert.equal(hiddenDraft.cells[0],'A');
    assert.equal(workspace.editorDrafts.entries.has(id)&&workspace.editorDrafts.entries.get(id).draft===hiddenDraft,false);
  }
});

test('Settings and picker retain the same authorized draft when Current and Settings arrive out of order',()=>{
  for(const revision of [9,10,11])for(const visible of [false,true])for(const saved of [false,true]){
    const entry_id=VIRTUAL_NOTE_WORKSPACE_TARGET_ID,bound={entry_id,virtual:true,product:'Note'};
    const hass={connection:{connected:true},user:{id:'synthetic',is_admin:true}};
    const editorDrafts=new EditorDrafts(()=>hass),draft=editorDrafts.select(bound,{});
    const workspace={hass,entryId:entry_id,editorDrafts,capabilities:{boards:[]},update(){},
      selectedBoard:{bound,updateTarget(){}},notePlayground:{available:true,snapshot:{revision,visible}},
      retireSelectedBoard(){this.entryId=null;this.notePlayground.snapshot=undefined;}};
    const panel=Object.assign(Object.create(BoardSettingsPanel.prototype),{workspace});
    panel.updateMetadata({boards:[{...bound,available:true,target_revision:10,visible:saved}]});
    const admitted=revision>10?visible:saved;
    assert.equal(workspace.entryId,admitted?entry_id:null);
    assert.equal(editorDrafts.current(bound),admitted?draft:null);
    assert.deepEqual(workspaceTargets(workspace).map(row=>row.entry_id),admitted?[entry_id]:[]);
  }
});

test('Picker fallback only selects a verified visible virtual Note and cannot override a new selection',async()=>{
  for(const mode of ['preferred','only-virtual','hidden','retired','account']){
    const workspace=Object.create(Workspace.prototype),selected=[];
    const response=Promise.withResolvers();
    workspace.isConnected=true;workspace.loadGeneration=1;
    workspace._hass={connection:{connected:true},user:{id:'synthetic',is_admin:true},callWS:()=>response.promise};
    const fallback={entry_id:'physical-note',product:'Note'};
    workspace.notePlayground={available:true,active:false,values:new Set(['Blank'])};
    workspace.capabilities={boards:[]};
    workspace.picker={};workspace.updatePicker=()=>{};
    workspace.selectEditorTarget=target=>selected.push(target);
    const panel=Object.assign(Object.create(BoardSettingsPanel.prototype),{workspace});
    panel.updateMetadata({boards:[{entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,available:true,visible:true,target_revision:0},
      ...mode==='only-virtual'?[]:[{...fallback,available:true}]],
      preferred_entry_id:mode==='only-virtual'?null:VIRTUAL_NOTE_STARTUP_ENTRY_ID});
    if(mode==='retired')workspace.entryId='manually-selected';
    if(mode==='account')workspace._hass.user.id='changed';
    response.resolve({target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:mode!=='hidden',
      frame:{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))}});
    await new Promise(resolve=>setImmediate(resolve));
    assert.deepEqual(selected,['retired','account'].includes(mode)?[]:
      [mode==='hidden'?fallback.entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID],mode);
  }
});

for(const product of ['Flagship','Note'])test(product+' Hide, Show and rebind read the current Settings route, including an initially hidden target',()=>{
  const workspace={capabilities:{boards:[]}};
  const board={entry_id:'physical',product,name:'Desk',available:true,publication_mode:'connected'};
  const preview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor:{owner:{workspace}}});
  preview.editor.product=product;
  const choices=()=>preview.choices();
  for(const binding of [null,'first',null,'second']){
    applyWorkspaceTargets(workspace,{boards:[binding?{...board,shared_board:binding}:{...board,visible:false}]});
    assert.deepEqual(choices().map(row=>row.shared_board),binding?[binding]:[]);
    assert.deepEqual(workspaceTargets(workspace),choices());
  }
});

for(const [product,virtual] of [['Flagship',false],['Note',false],['Flagship',true]])test(
  product+' '+(virtual?'virtual':'physical')+' Rotation-first roster changes reconcile the held editor',async()=>{
  for(const change of ['hide','replace','rename','activate','disconnected']){
    const activating=change==='activate'||change==='disconnected';
    const entry_id='selected',board={entry_id,product,virtual,name:'Before',...virtual?{}:{publication_mode:'connected'},
      ...activating?{}:{shared_board:'first'}};
    const next={...board,...change==='hide'?{visible:false}:change==='rename'?{name:'After'}:{shared_board:'second'}};
    const capabilities={boards:[board],glyphs:{A:'A'},logical_values:['A','Blank'],shared_execution:true,setup_status:'ready'};
    let deliver;
    const hass={user:{is_admin:true,id:'actor'},connection:{connected:true,addEventListener(){},removeEventListener(){},
      subscribeMessage:async callback=>{deliver=callback;return ()=>{};}},
      callWS:async command=>{assert.equal(command.type,'vestahome/capabilities');return {...capabilities,boards:[next]};}};
    const workspace=Object.assign(Object.create(Workspace.prototype),{_hass:hass,isConnected:true,capabilities,
      editorDrafts:new EditorDrafts(()=>hass),values:new Set(capabilities.logical_values),libraryPanel:{client:{}},
      session:new BoardSession(()=>{}),update(){},updatePicker(){},startCurrentMotion(){},stopCurrentMotion(){},stopPreview(){}});
    const selected=workspace.selectedBoard=new SelectedBoardSession(workspace);
    selected.bind(board);await selected.connect();workspace.draft.type('A');
    deliver({sequence:1,state:{current:workspace.draft.message(),read_success:true,stale:false,virtual,publish_status:'idle',readback_status:'idle'}});
    const review=captureEditorSession(workspace),draft=workspace.draft;
    assert.equal(review.current(),true);assert.equal(canPublishEditor(workspace),!activating);
    const preview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor:{owner:{workspace}}});
    if(change==='disconnected')workspace.session.disconnect();
    await preview.refreshTargets(()=>{},activating?entry_id:null);
    const kept=change==='rename'||change==='activate';
    assert.equal(review.current(),change==='rename');
    assert.equal(canPublishEditor(workspace,review),change==='rename');
    assert.equal(review.readiness.schedule,change==='rename');
    assert.equal(canPublishEditor(workspace),kept);
    assert.equal(workspace.editorDrafts.entries.size,Number(kept));
    assert.equal(workspace.canCopyLive,kept);
    if(kept){
      assert.equal(workspace.editorDrafts.current(next),draft);
      assert.equal(selected.publication.target,next.shared_board);
      assert.equal(selected.bound.name,next.name);
    }else{
      assert.equal(selected.bound,null);
      selected.bind(board);
      assert.notEqual(workspace.draft,draft);
      assert.equal(review.current(),false);
    }
    selected.release();
  }
});

for(const reason of ['hide','account','generation','startup'])test('A delayed Rotation capabilities read cannot restore an older roster after '+reason,async()=>{
  const pending=Promise.withResolvers();
  const workspace={_hass:{connection:{connected:true},callWS:()=>pending.promise},capabilities:{boards:[]}};
  const preview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor:{owner:{workspace}}});
  const roster={boards:[{entry_id:'peer',available:true,shared_board:'current'}]};
  if(reason!=='hide')applyWorkspaceTargets(workspace,roster);
  const read=preview.refreshTargets(()=>{});
  if(reason==='hide')applyWorkspaceTargets(workspace,roster);
  if(reason==='account')workspace._hass.user={id:'other'};
  if(reason==='generation')workspace.loadGeneration=2;
  if(reason==='startup')workspace.capabilities.boards=[...workspace.capabilities.boards];
  pending.resolve({boards:[{entry_id:'hidden',product:'Flagship'},{entry_id:'peer',product:'Flagship',shared_board:'stale'}]});
  await assert.rejects(read,error=>error.code==='library_session_changed');
  assert.deepEqual(preview.choices().map(row=>row.shared_board),['current']);
});

test('A selected physical Note never supplies virtual peer name, finish or visibility to the picker and Rotation',()=>{
  const workspace={capabilities:{boards:[]},entryId:'desk',session:{entryId:'desk'},notePlayground:{available:true}};
  const preview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor:{owner:{workspace}}});
  preview.editor.product='Note';
  const board={entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note',name:'Virtual peer',virtual:true,available:true,appearance:'White',target_revision:4};
  for(const visible of [false,true,false]){
    applyWorkspaceTargets(workspace,{boards:[{...board,visible}]});
    for(const rows of [workspaceTargets(workspace),preview.choices()])assert.deepEqual(rows.map(row=>[row.name,row.appearance]),visible?[['Virtual peer','White']]:[]);
  }
});

async function physicalEditor(product){
  const workspace=Object.create(Workspace.prototype),sent=[],reviews=[];
  const board={entry_id:'synthetic',name:'Synthetic board',publication_mode:'direct',product};
  let update,sequence=0,review,options={strategy:'column'},quiet=false;
  const connection={connected:true,addEventListener(){},removeEventListener(){},async subscribeMessage(callback,request){
    assert.equal(request.entry_id,board.entry_id);
    assert.equal(request.product??'Flagship',product);
    update=callback;
    return ()=>{};
  }};
  const hass={connection,user:{is_admin:true,id:'synthetic'},async callWS(command){
    assert.equal(command.type,'vestahome/send');
    sent.push(command);
    if(quiet)throw Object.assign(new Error('Quiet Hours'),{code:'quiet_hours'});
    return {publish_status:'acknowledged',operation:command.operation};
  }};
  Object.assign(workspace,{_hass:hass,entryId:board.entry_id,capabilities:{boards:[board]},error:{},
    readTransition:()=>options,stopPreview(){},
    showWorkspacePublicationReview(value){
      reviews.push(value);
      review=Promise.withResolvers();
      return review.promise;
    },
  });
  const capabilities={...workspace.capabilities,glyphs:{A:'A'},logical_values:['Blank','A']};
  const note=new NotePlayground(capabilities,()=>hass,()=>{});
  const session=new BoardSession(()=>workspace.selectedBoard.observe());
  Object.assign(workspace,{capabilities,session,notePlayground:note,editorDrafts:new EditorDrafts(()=>hass),
    values:note.values,selectedBoard:new SelectedBoardSession(workspace),update(){}});
  workspace.selectedBoard.bind(board);
  await workspace.selectedBoard.connect();
  const {draft}=workspace;
  return {draft,session,sent,reviews,hass,
    status(publish_status,readback_status='idle'){update({sequence:++sequence,state:{
      current:draft.message(),read_success:true,stale:false,publish_status,readback_status}});},
    get enabled(){return canPublishEditor(workspace);},
    publish(){
      return workspace.publishDraft();
    },
    approve:value=>review.resolve(value),quiet:value=>{quiet=value;},tune:()=>{options={strategy:'row'};},
    close:()=>workspace.selectedBoard.release(),
  };
}

for(const product of ['Flagship','Note']){
  test(product+' fresh tab follows peer publication and readback before any local checkpoint',async()=>{
    const editor=await physicalEditor(product);
    try{
      for(const [publish,readback] of [['sending','idle'],['acknowledged','pending'],['unrecognized','idle'],['idle',undefined]]){
        editor.status(publish,readback??'unknown');
        assert.equal(editor.enabled,false);
        await editor.publish();
      }
      assert.deepEqual(editor.sent,[]);
      editor.status('delivery_uncertain');
      const cancelled=editor.publish();
      assert.match(editor.reviews[0].title,/new publication attempt/);
      assert.equal(editor.reviews[0].details,'Synthetic board');
      editor.approve(false);await cancelled;
      assert.deepEqual(editor.sent,[]);
      const accepted=editor.publish();
      editor.approve(true);await accepted;
      assert.equal(editor.sent.length,1);
      assert.equal(editor.sent[0].quiet_override,undefined);
      assert.deepEqual(JSON.parse(editor.sent[0].message),editor.draft.message());
      editor.status('acknowledged','matched');
      await editor.publish();
      assert.equal(editor.sent.length,2);
      assert.notEqual(editor.sent[0].operation,editor.sent[1].operation);
      assert.equal(editor.reviews.length,2);
    }finally{editor.close();}
  });

  test(product+' held approval cannot outlive the target, actor, transition, draft or peer observation',async()=>{
    for(const change of ['draft','target','actor','transition','peer']){
      const editor=await physicalEditor(product);
      try{
        editor.status('delivery_uncertain');
        const held=editor.publish();
        await editor.publish();
        assert.equal(editor.reviews.length,1);
        if(change==='draft')editor.draft.type('A');
        if(change==='target')editor.close();
        if(change==='actor')editor.hass.user.id='replacement';
        if(change==='transition')editor.tune();
        if(change==='peer')editor.status('delivery_uncertain');
        editor.approve(true);await held;
        assert.deepEqual(editor.sent,[],change);
      }finally{editor.close();}
    }
  });

  test(product+' Quiet Hours override covers one reviewed draft and discloses peer uncertainty',async()=>{
    const editor=await physicalEditor(product);
    try{
      editor.status('idle');editor.quiet(true);await editor.publish();
      editor.quiet(false);editor.status('delivery_uncertain');
      const held=editor.publish();
      editor.draft.type('A');
      editor.approve(true);await held;
      assert.equal(editor.sent.length,1);
      const fresh=editor.publish();
      assert.match(editor.reviews[1].help,/uncertain.*Quiet Hours/);
      editor.approve(true);await fresh;
      editor.status('acknowledged','matched');await editor.publish();
      assert.deepEqual(editor.sent.map(row=>row.quiet_override),[undefined,true,undefined]);
    }finally{editor.close();}
  });
}

for(const outcome of ['acknowledged','quiet_hours'])test(
  'A previous Flagship '+outcome+' cannot change the next board’s Quiet Hours review',async()=>{
    const workspace=Object.create(Workspace.prototype),commands=[],callbacks=[],reviews=[];
    const draft=new Draft({A:'A'}),session=new BoardSession(()=>{});
    const connection={connected:true,addEventListener(){},removeEventListener(){},
      async subscribeMessage(callback){callbacks.push(callback);return ()=>{};}};
    let resolvePrevious,rejectPrevious,blocked=false;
    const previous=new Promise((resolve,reject)=>{resolvePrevious=resolve;rejectPrevious=reject;});
    const hass={connection,user:{is_admin:true,id:'test'},async callWS(command){
      commands.push(command);
      if(command.entry_id==='previous')return previous;
      if(!blocked){blocked=true;throw Object.assign(new Error('Quiet Hours'),{code:'quiet_hours'});}
      return {publish_status:'acknowledged',operation:command.operation};
    }};
    Object.assign(workspace,{draft,session,entryId:'previous',capabilities:{boards:[{entry_id:'next',name:'Next board'}]},error:{},
      readTransition:()=>({strategy:''}),stopPreview(){},
      async showWorkspacePublicationReview(review){reviews.push(review.details);return true;}});
    const snapshot=()=>({sequence:1,state:{current:draft.message(),read_success:true,stale:false,
      publish_status:'idle',readback_status:'idle'}});
    try{
      const values=new Set(['Blank','A']);
      Object.assign(workspace,{_hass:hass,values,editorDrafts:new EditorDrafts(()=>hass,draft),update(){},
        selectedBoard:new SelectedBoardSession(workspace)});
      workspace.selectedBoard.bind({entry_id:'previous'});
      await workspace.selectedBoard.connect();
      callbacks[0](snapshot());
      const sending=workspace.publishDraft();
      workspace.selectedBoard.bind(workspace.capabilities.boards[0]);
      await workspace.selectedBoard.connect();
      callbacks[1](snapshot());
      if(outcome==='acknowledged')await workspace.publishDraft();
      if(outcome==='acknowledged')resolvePrevious({publish_status:outcome});
      else rejectPrevious(Object.assign(new Error('Previous Quiet Hours'),{code:outcome}));
      await sending;
      assert.equal(session.quietBlocked,outcome==='acknowledged');
      if(outcome==='quiet_hours')await workspace.publishDraft();
      assert.match(session.notice,/Quiet hours blocked/);
      assert.deepEqual(reviews,[]);
      assert.equal(commands.length,2);
      await workspace.publishDraft();
      assert.deepEqual(reviews,['Next board']);
      assert.deepEqual(commands.map(({entry_id,quiet_override})=>[entry_id,quiet_override]),
        [['previous',undefined],['next',undefined],['next',true]]);
      assert.equal(session.quietBlocked,false);
      assert.match(session.notice,/Acknowledged/);
    }finally{session.disconnect();}
  });

test('Losing administrator status on the same socket retires every workspace collection',()=>{
  const workspace=Object.create(Workspace.prototype),connection={},dialog={open:true};
  let roomReadsRetired=0;
  const retired=[];
  Object.assign(workspace,{_hass:{connection,user:{id:'owner',is_admin:true}},isConnected:false,
    boardSettings:{boards:[{entry_id:'synthetic'}]},
    stopCurrentMotion(){},session:{disconnect(){}},
    libraryPanel:{disconnect(){retired.push('Library');}},historyPanel:{disconnect(){retired.push('History');}},
    schedulePanel:{disconnect(){retired.push('Schedule');}},managePanel:{retire(){retired.push('Manage');}},
    settingsPanel:{disconnect(){dialog.open=false;}},
    nativeRoomRefresh:{disconnect(){roomReadsRetired++;},changed(){}}});
  workspace.hass={connection,user:{id:'owner',is_admin:false}};
  assert.equal(workspace.hass.connection,connection);
  assert.equal(dialog.open,false);
  assert.equal(roomReadsRetired,1);
  assert.equal(workspace.boardSettings,null);
  assert.deepEqual(retired,['Manage','Library','History','Schedule']);
});

test('Replacing the workspace connection retires an open Schedule and its pending preview',async()=>{
  const workspace=Object.create(Workspace.prototype),connection={},replacement={};
  const preview=Object.create(SchedulePanel.prototype),dialog={open:true,close(){this.open=false;}};
  const row={isConnected:true,append(){assert.fail('A retired preview painted');}};
  let resolve,calls=0;
  Object.assign(workspace,{_hass:{connection},isConnected:true,schedulePanel:preview,session:{disconnect(){}},
    stopCurrentMotion(){},load(){assert.equal(preview.connection,null);assert.equal(dialog.open,false);}});
  Object.assign(preview,{workspace,connection,dialog,epoch:0,working:false,selectedId:'schedule',cancelSelection:new Set(),
    page:{store_id:'test',generation:1,connected:true},edit:{close(){}},confirm:{close(){}},q:()=>({}),
    clearEntryPreviews(){},clearScheduleRows(){},client:{generation:0,
      disconnect(){this.generation++;},request(){calls++;return new Promise(done=>{resolve=done;});}}});
  const pending=preview.readEntryPreview({id:'schedule'},row,{});
  await Promise.resolve();
  assert.equal(calls,1);
  workspace.hass={connection:replacement};
  resolve({message:{kind:'board'}});
  await pending;
  assert.equal(workspace.hass.connection,replacement);
  assert.equal(preview.working,false);
});

test('Only the selected Current session receives refresh and a retired read cannot acknowledge an original',async()=>{
  for(const product of ['Note','Flagship']){
    const workspace=Object.create(Workspace.prototype),release=Promise.withResolvers();
    const selected={ready:true,generation:1,refresh:async confirm=>{await release.promise;return confirm({});}};
    const other={refresh:()=>assert.fail('Inactive Current received a refresh')};
    Object.assign(workspace,{isConnected:true,refresh:{},shadowRoot:{},_hass:{connection:{connected:true}},
      selectedBoard:{...selected,product},session:other,
      confirmMissingOriginal:()=>assert.fail('Stale original reached review')});
    const pending=workspace.refreshCurrent();
    workspace.selectedBoard.generation++;
    release.resolve();
    await pending;
  }
});

for(const product of ['Flagship','Note'])for(const route of ['direct','connected','unregistered'])test(
  product+' '+route+' physical Current drives both previews and holds only this board’s Schedule controls',()=>withRecordDom(async()=>{
    const mode=route==='unregistered'?'connected':route;
    const isNote=product==='Note',workspace=Object.create(Workspace.prototype),calls=[],streams=[],painted=[];
    const hass={user:{id:'admission-'+product+mode,is_admin:true},connection:{connected:true,
      addEventListener(){},removeEventListener(){},async subscribeMessage(update,wire){streams.push({update,wire});return ()=>{};}},
      callWS(request){calls.push(request);throw Error('Unexpected network call');}};
    const board={entry_id:'desk',shared_board:'10000000-1111-4111-8111-111111111111',name:'Desk',product,publication_mode:mode,visible:true};
    if(route==='unregistered')delete board.shared_board;
    const capabilities={glyphs:{},logical_values:['Blank','Red'],boards:[board]};
    const client={},note=new NotePlayground(capabilities,()=>hass,()=>workspace.update());
    const session=new BoardSession(()=>workspace.selectedBoard.observe()),library=recordNode('dialog'),target=recordNode('select'),label=recordNode('label');
    library.open=true;label.append(target);library.append(label);
    target.value=mode==='direct'?board.entry_id:board.shared_board??board.entry_id;
    target.append(new Option('Desk',target.value));
    const submit=recordNode('button'),schedule=recordNode('button'),inline=recordNode('button');
    const footer={querySelector:key=>key==='[data-mode-schedule]'?schedule:submit};
    const pageScope={collection:'20000000-1111-4111-8111-111111111111'};
    Object.assign(client,{product,hass});
    const owner={workspace,library,client,pageScope,board:(_,frame)=>painted.push(frame)};
    const rotation=Object.assign(Object.create(RotationEditor.prototype),{owner,target,active:true,entries:[{},{}],scheduleMode:true});
    rotation.targetPreview=new RotationTargetPreview(rotation);
    rotation.layout=Object.assign(Object.create(RotationComposerLayout.prototype),{editor:rotation,footer});
    const panel=Object.assign(Object.create(SchedulePanel.prototype),{workspace,scheduledMode:true,client:{}});
    const libraryPanel=Object.assign(Object.create(LibraryPanel.prototype),{workspace,client,rotation,syncSaveAvailability(){}});
    Object.assign(workspace,{isConnected:true,_hass:hass,session,notePlayground:note,values:new Set(capabilities.logical_values),
      entryId:board.entry_id,capabilities,libraryPanel,schedulePanel:panel,
      current:recordNode(),health:recordNode(),notice:recordNode(),picker:recordNode('select'),currentVisual:new CurrentVisual(()=>{}),
      getAttribute:()=>'Black',toggleAttribute(){},applyBoardAppearance(){assert.fail('Current changed appearance');},
      send:{},shadowRoot:{querySelector:key=>key==='[data-schedule]'?inline:recordNode('button')},syncPublicationLabels(){},
      syncWorkspaceError(){},renderPreview(){}});
    workspace.selectedBoard=new SelectedBoardSession(workspace);
    workspace.editorDrafts=new EditorDrafts(()=>hass);
    workspace.selectedBoard.bind(board);
    await workspace.selectedBoard.connect();
    const original=globalThis.sessionStorage,stored=new Map();
    globalThis.sessionStorage={getItem:key=>stored.get(key)??null};
    const key=entry=>'vestahome.direct-publication.'+JSON.stringify([hass.user.id,product,entry]);
    const frame=new Draft({},product).message(),dot=rotation.targetPreview.dot;
    frame.bits[0][0]='Red';
    let sequence=0;
    const emit=changes=>streams.at(-1).update({sequence:++sequence,state:{current:frame,read_success:true,stale:false,
      publish_status:'idle',readback_status:'idle',...changes}});
    const expectReady=ready=>{
      assert.equal(inline.disabled,!ready);
      assert.equal(panel.canSubmitInline(),ready);
      assert.equal(schedule.disabled,!ready);
      assert.equal(submit.disabled,!ready);
      assert.equal(canPublishEditor(workspace),ready);
      if(mode==='direct')assert.equal(Boolean(rotation.targetPreview.reviewedCurrent?.()),ready);
    };
    try{
      const first='2026-12-25T00:00:00Z',second='2026-12-25T00:05:00Z';
      if(route==='unregistered'){
        emit({});assert.equal(inline.disabled,true);assert.equal(canPublishEditor(workspace),false);
        assert.equal(schedule.disabled,false,'only explicit Rotation review may request registration');
        assert.equal(submit.disabled,false);
        emit({publish_status:'sending'});expectReady(false);
        emit({stale:true});expectReady(false);
        assert.deepEqual(calls,[],'observing an unregistered board has no side effects');
        return;
      }
      emit({last_observed_at:first,history_status:'failed'});expectReady(true);
      const step=workspace.stepSize=recordNode('input'),delay=workspace.stepDelay=recordNode('input');
      recordNode().append(step,delay);workspace.strategy={value:'column'};
      step.value='';step.focus();
      workspace.picker.syncSelectionPicker=()=>assert.fail('Unchanged Current resynchronized the picker');
      const draft=workspace.draft,visual=workspace.currentVisual.cells;
      for(let index=0;index<100;index++)emit({last_observed_at:first,history_status:'failed'});
      assert.equal(step.value,'');assert.equal(step.focused,true);
      assert.equal(workspace.currentVisual.cells,visual);
      assert.equal(workspace.draft,draft);
      assert.equal(workspace.selectedBoard.currentFrame,frame);
      assert.equal(note.active,false);
      assert.equal(libraryPanel.canOpenEditorLibrary,true);
      assert.equal(note.snapshot,undefined);
      assert.equal(workspace.selectedBoard.activeAdapter,null);
      expectReady(true);
      delete workspace.picker.syncSelectionPicker;
      assert.match(workspace.notice.textContent,/History save was not confirmed/);
      assert.equal(workspace.notice.getAttribute('role'),'alert');
      assert.equal(workspace.currentVisual.cells[0],'Red');
      assert.equal(dot.dataset.state,'connected');assert.ok(dot.title.endsWith(friendlyDateTime(first)));
      emit({last_observed_at:first,stale:true,read_success:false});expectReady(false);
      assert.match(workspace.health.textContent,/stale/);
      assert.equal(workspace.notice.textContent,'');
      assert.equal(dot.dataset.state,'stale');assert.equal(dot.title,dot.getAttribute('aria-label'));
      emit({last_observed_at:first,stale:true,read_success:false,publish_status:'acknowledged',readback_status:'failed'});
      assert.match(workspace.notice.textContent,/Acknowledged.*Readback failed/);
      emit({last_observed_at:second});expectReady(true);
      assert.ok(workspace.health.textContent.endsWith(friendlyDateTime(second)));
      assert.equal(dot.dataset.state,'connected');assert.ok(dot.getAttribute('aria-label').endsWith(friendlyDateTime(second)));
      stored.set(key('other'),JSON.stringify({operation:'other'}));
      for(const pending of [false,true]){
        if(pending)stored.set(key('desk'),JSON.stringify({operation:'held'}));
        emit({});expectReady(!pending);
        emit({publish_status:'sending'});expectReady(false);
        emit({publish_status:'acknowledged',readback_status:'pending'});expectReady(false);
      }
      stored.clear();emit({publish_status:'acknowledged',readback_status:'matched'});expectReady(true);
      const operation='30000000-1111-4111-8111-111111111111';
      const receipt=mode==='direct'?{operation}:{operation,collection:pageScope.collection,target:board.shared_board};
      stored.set(mode==='direct'?rotation.nativeOriginalKey():rotation.publicationKey,JSON.stringify(receipt));
      emit({});assert.equal(inline.disabled,true);assert.equal(panel.canSubmitInline(),false);
      assert.equal(schedule.disabled,true);
      assert.equal(rotation.hasPublicationHold({...board,entry_id:'peer',shared_board:'other'}),false);
      if(mode==='connected')rotation.pending=null;
      stored.clear();emit({});expectReady(true);
      assert.equal(painted.length,1,'status updates do not replace identical frames');
      hass.connection.connected=false;session.onLost();
      assert.equal(libraryPanel.canOpenEditorLibrary,false);
      assert.equal(workspace.currentVisual.cells[0],'Red');
      assert.equal(workspace.copySource.bits[0][0],'Red');
      hass.connection.connected=true;await session.subscribe(session.generation);
      assert.equal(streams.length,2);
      board.visible=false;emit({});assert.equal(inline.disabled,true);assert.equal(schedule.disabled,true);
      board.visible=true;emit({});expectReady(true);
      streams.at(-1).update({closed:true,code:'unauthorized'});expectReady(false);
      assert.ok(workspace.currentVisual.cells.every(bit=>bit==='Blank'));
      assert.equal(workspace.copySource,null);
      emit({});expectReady(false);
      assert.equal(dot.dataset.state,'unavailable');assert.equal(streams.length,2);assert.deepEqual(calls,[]);
    }finally{globalThis.sessionStorage=original;workspace.selectedBoard.release();}
  }));

test('The workspace reports verified virtual and physical status from the selected product',()=>{
  const workspace=Object.create(Workspace.prototype);
  workspace.current={dataset:{}};
  workspace.session={ready:true,entryId:'active',state:{read_success:true,virtual:true}};
  workspace.selectedBoard=new SelectedBoardSession(workspace);
  workspace.selectedBoard.bound={entry_id:'active',product:'Flagship'};
  const verify=state=>{
    workspace.syncLiveBoardConnectivity();
    assert.equal(workspace.current.dataset.connectionState,state);
  };
  verify('virtual');
  workspace.session.state.virtual=false;
  verify('connected');
  workspace.selectedBoard.bound={entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note'};
  workspace.notePlayground={visibleSnapshot:{}};
  verify('virtual');
  workspace.notePlayground.currentReadFailed=true;
  verify('stale');
  workspace.notePlayground.visibleSnapshot=null;
  verify('offline');
  workspace.selectedBoard.bound={entry_id:'active',product:'Note'};
  verify('connected');
  workspace.session.state.stale=true;
  verify('stale');
  workspace.session.ready=false;
  verify('offline');
});

test('Shared board picker selects Note, preserves the Flagship draft and drops a held read on return',()=>withRecordDom(async()=>{
  const workspace=Object.create(Workspace.prototype),flagship=new Draft({A:'A'});
  flagship.type('A');
  const root=recordNode(),picker=recordNode('select'),editor=recordNode('input');
  const main=recordNode('main'),copy=recordNode('button'),unavailable=recordNode('button');
  unavailable.disabled=true;
  root.append(main);main.append(picker,editor,copy,unavailable);
  const transition=transitionPicker({replaceWith(){}},()=>recordNode('span'));
  const [summary,list]=transition.picker.children,classic=summary.children[0],first=list.children[0],count=list.children.length;
  Object.assign(workspace,{transitionControl:transition,strategy:transition.strategy,stepSize:{value:'1'},stepDelay:{value:'0'},updateTransitionControls(){}});
  let release;
  const reads=[],connections=[];
  const hass={connection:{connected:true},user:{id:'admin',is_admin:true},callWS:request=>{
    reads.push(request);return new Promise(resolve=>release=resolve);
  }};
  const capabilities={logical_values:['Blank','A'],glyphs:{A:'A'},boards:[
    {entry_id:'flagship',name:'Flagship'},{entry_id:'second',name:'Second'},
  ]};
  const note=new NotePlayground(capabilities,()=>workspace.hass,()=>{
    workspace.syncEditorTarget();
    workspace.setDisabled(copy,!workspace.canCopyLive);
  });
  Object.assign(workspace,{_hass:hass,isConnected:true,draft:flagship,notePlayground:note,input:editor,picker,capabilities,entryId:'flagship',
    session:{entryId:'flagship',ready:true,setNotice(){},retireTarget(){this.ready=false;this.entryId=null;},disconnect(){},async connect(_hass,target){connections.push(target);this.entryId=target;}},
    shadowRoot:root,preview:{getBoundingClientRect:()=>({left:0,top:0,width:100,height:100})},
    libraryPanel:{library:{},save:{},closeRecordLibrary(){},disconnect(){}},managePanel:{dialog:{},retire(){}},
    stopPreview(){},stopCurrentMotion(){},startCurrentMotion(){},applyBoardAppearance(){},update(){this.syncEditorTarget();}});
  workspace.boardSettings={boards:[{entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note',name:VIRTUAL_NOTE_DISPLAY_NAME,virtual:true,appearance:'Black',visible:true,target_revision:0}]};
  workspace.editorDrafts=new EditorDrafts(()=>hass,flagship);
  workspace.selectedBoard=new SelectedBoardSession(workspace);
  workspace.selectedBoard.bind(capabilities.boards[0]);
  workspace.updatePicker();
  const dropdown=workspace.boardPicker;
  const trigger=dropdown.querySelector('.area-trigger');
  const option=dropdown.querySelectorAll('[data-area-value]').find(row=>row.dataset.areaValue===VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  assert.ok(option);
  assert.equal(option.querySelector('strong').textContent,VIRTUAL_NOTE_DISPLAY_NAME);
  assert.equal(option.querySelector('.board-identity-details').textContent,'Note\nBlack');
  picker.dispatchEvent=event=>{
    if(event.type==='change'){const result=workspace.selectEditorTarget(picker.value);picker.listeners?.get('change')?.();workspace.selection=result;}
  };
  trigger.onkeydown({key:'ArrowDown',preventDefault(){}});
  const popup=dropdown.querySelector('.area-options');
  const previous=dropdown.querySelectorAll('[data-area-value]').find(row=>row.dataset.areaValue==='second');
  popup.onkeydown({key:'ArrowDown',target:previous,preventDefault(){}});
  assert.equal(option.focused,true);
  option.click();
  const held=workspace.selection;
  assert.equal(copy.disabled,true);
  assert.equal(copy.dataset.retainedReadControl,'');
  assert.equal(unavailable.dataset.retainedReadControl,undefined);
  assert.equal(main.dataset.switchingBoard,'');
  assert.equal(summary.children[0],classic);
  assert.equal(list.children[0],first);
  assert.ok(list.children.length<count);
  assert.equal(workspace.draft,note.draft);
  assert.equal(workspace.cellAt({clientX:100,clientY:100}),44);
  assert.equal(picker.value,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  assert.equal(workspace.entryId,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  assert.equal(picker.disabled,false);
  assert.equal(editor.focused,true);
  assert.deepEqual(reads,[{type:'vestahome/current',product:'Note',entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID}]);
  workspace.updatePicker();assert.equal(workspace.boardPicker,dropdown);
  note.publishing=true;
  await workspace.selectEditorTarget('second');
  assert.equal(picker.value,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  assert.deepEqual(connections,[]);
  note.publishing=false;
  note.changed();
  assert.equal(picker.disabled,false);

  assert.equal(picker.value,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  assert.equal(workspace.draft,note.draft);
  const second=dropdown.querySelectorAll('[data-area-value]').find(row=>row.dataset.areaValue==='second');
  second.onclick();
  assert.notEqual(workspace.selection,held);
  assert.equal(main.dataset.switchingBoard,'');
  await workspace.selection;
  assert.equal(main.dataset.switchingBoard,undefined);
  assert.equal(copy.dataset.retainedReadControl,undefined);
  assert.ok(summary.children[0]===classic);
  assert.ok(list.children[0]===first);
  assert.equal(list.children.length,count);
  release({target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:2,visible:true,frame:new Draft({},'Note').message()});
  await held;
  assert.deepEqual(connections,['second']);
  assert.equal(note.snapshot,undefined);
  assert.equal(picker.value,'second');
  assert.notEqual(workspace.draft,flagship);
  assert.equal(workspace.draft.cells[0],'Blank');
  assert.equal(workspace.editorDrafts.select(capabilities.boards[0],capabilities.glyphs),flagship);
  assert.equal(flagship.cells[0],'A');
  assert.equal(trigger.focused,true);
  workspace.boardSettings={boards:[{entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,name:VIRTUAL_NOTE_DISPLAY_NAME,
    product:'Note',virtual:true,visible:false,target_revision:3}]};
  workspace.capabilities={...capabilities,boards:[{...capabilities.boards[0],visible:false},capabilities.boards[1]]};
  workspace.updatePicker();
  assert.deepEqual([...picker.options].map(row=>row.value),['second']);
  workspace.load=()=>{workspace.capabilities=capabilities;workspace.updatePicker();};
  workspace.hass={...hass,user:{id:'viewer',is_admin:false}};
  assert.equal(workspace.draft,null);
  assert.equal(note.draft,null);
  assert.equal(picker.options.some(row=>row.value===VIRTUAL_NOTE_WORKSPACE_TARGET_ID),false);
  assert.equal(workspace.boardPicker.querySelectorAll('[data-area-value]').some(row=>row.dataset.areaValue===VIRTUAL_NOTE_WORKSPACE_TARGET_ID),false);
}));

test('Board picker gives each visible target one foreground activation and never mounts a temporary editor',()=>withRecordDom(async()=>{
  const workspace=Object.create(Workspace.prototype),root=recordNode(),main=recordNode('main'),button=recordNode('button');
  root.append(main);main.append(button);
  const virtual=VIRTUAL_NOTE_WORKSPACE_TARGET_ID;
  const entries=[],opened=[],streams=new Map(),subscriptions=new Set(),listeners=new Map();
  const capabilities={glyphs:{A:'A'},logical_values:['Blank','A'],boards:[{entry_id:'flag'},{entry_id:'local',virtual:true},{entry_id:'small',product:'Note'}]};
  let read;
  const hass={user:{id:'admin',is_admin:true},connection:{connected:true,
    addEventListener:(k,v)=>listeners.set(k,v),removeEventListener:(k,v)=>{if(listeners.get(k)===v)listeners.delete(k);},
    async subscribeMessage(update,request){
      const id=request.entry_id;
      opened.push(id);streams.set(id,update);subscriptions.add(id);
      await read.promise;
      return ()=>subscriptions.delete(id);
    }},callWS:request=>{opened.push(request.entry_id);return read.promise;}};
  Object.assign(workspace,{shadowRoot:root,_hass:hass,capabilities,isConnected:true,
    session:new BoardSession(()=>workspace.selectedBoard.observe()),values:new Set(capabilities.logical_values),
    notePlayground:new NotePlayground(capabilities,()=>hass,()=>{}),editorDrafts:new EditorDrafts(()=>hass),
    selectedBoard:new SelectedBoardSession(workspace),
    boardSettings:{boards:[{entry_id:virtual,product:'Note',virtual:true,visible:true,available:true}]},
    stopPreview(){},stopCurrentMotion(){},startCurrentMotion(){},clearEditorInput(){},
    switchTransitionSettings(product){entries.push(product);},syncEditorTarget(){},
    applyBoardAppearance(){},syncBoardHeading(){},update(){},
    toggleAttribute(name,value){if(name==='note-playground')this.noteGeometry=value;},
  });
  const event=(product,n)=>({sequence:n,state:{read_success:true,stale:false,publish_status:'idle',readback_status:'idle',current:new Draft({},product).message()}});
  for(const id of ['flag',virtual,'small','local','small','flag']){
    read=Promise.withResolvers();
    const old=streams.get(workspace.entryId),prior=workspace.draft?.product;
    const change=workspace.selectEditorTarget(id);
    assert.equal(workspace.selectedEditorId,id);
    assert.equal(workspace.noteGeometry,id==='small'||id===virtual);
    assert.equal(button.dataset.retainedReadControl,'');
    await workspace.selectEditorTarget(id);
    old?.(event(prior,2));
    assert.equal(workspace.canCopyLive,false);
    const frame=workspace.draft.message();
    read.resolve({target_id:virtual,revision:1,visible:true,frame});await change;
    if(id!==virtual)streams.get(id)(event(workspace.draft.product,1));
    assert.equal(workspace.canCopyLive,true);
    assert.deepEqual([...subscriptions],id===virtual?[]:[id]);
    assert.equal(button.dataset.retainedReadControl,undefined);
  }
  assert.deepEqual(entries,['Flagship','Note','Note','Flagship','Note','Flagship']);
  assert.deepEqual(opened,['flag',virtual,'small','local','small','flag']);
  listeners.get('disconnected')();listeners.get('ready')();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(opened.at(-1),'flag');
  assert.equal(opened.length,7);
  workspace.selectedBoard.release();
  assert.equal(subscriptions.size,0);
  assert.equal(listeners.size,0);
}));

for(const first of ['Flagship','Note'])test(first+' delayed subscription cannot reactivate after switching frame sizes and returning',async()=>{
  const callbacks=[],listeners=new Map(),hass={user:{id:'actor',is_admin:true},connection:{connected:true,
    addEventListener:(key,cb)=>listeners.set(key,cb),
    removeEventListener:(key,cb)=>{if(listeners.get(key)===cb)listeners.delete(key);},
    subscribeMessage(update,request){
      const opening={...Promise.withResolvers(),update,request,closed:0};
      callbacks.push(opening);return opening.promise.then(()=>()=>opening.closed++);
    }},callWS:()=>assert.fail('An observed switch may not send or poll')};
  const capabilities={glyphs:{A:'A'},logical_values:['A','Blank']};
  const workspace={capabilities,_hass:hass,editorDrafts:new EditorDrafts(()=>hass),values:new Set(capabilities.logical_values),
    session:new BoardSession(()=>selection.observe()),notePlayground:new NotePlayground(capabilities,()=>hass,()=>{}),update(){}};
  const selection=workspace.selectedBoard=new SelectedBoardSession(workspace);
  const event=product=>({sequence:1,state:{current:new Draft({},product).message(),read_success:true,stale:false,publish_status:'idle',readback_status:'idle'}});
  const select=product=>{selection.bind({entry_id:product,product,publication_mode:'direct'});return selection.connect();};
  const other=first==='Note'?'Flagship':'Note';
  const delayed=select(first),draft=workspace.draft;
  draft.type('A');
  const fresh=select(other);
  assert.equal(workspace.draft.product,other);assert.equal(workspace.draft.cells[0],'Blank');
  callbacks[1].resolve();callbacks[1].update(event(other));await fresh;
  assert.equal(selection.currentFrame.rows,other==='Note'?3:6);
  const reopened=select(first);
  callbacks[0].update(event(first));callbacks[0].resolve();await delayed;
  assert.equal(callbacks[0].closed,1);assert.equal(callbacks[1].closed,1);
  assert.equal(selection.currentFrame,null);assert.equal(canPublishEditor(workspace),false);
  assert.equal(workspace.draft,draft);assert.equal(draft.cells[0],'A');
  callbacks[2].update(event(first));callbacks[2].resolve();await reopened;
  assert.equal(canPublishEditor(workspace),true);
  const reattached=selection.reconnectStream();
  assert.equal(callbacks.length,4);
  assert.ok(callbacks.every(({request})=>request.entry_id===(request.product??'Flagship')));
  callbacks[3].update(event(first));callbacks[3].resolve();await reattached;
  assert.equal(workspace.draft,draft);
  selection.release();assert.equal(listeners.size,0);assert.ok(callbacks.every(entry=>entry.closed===1));
});

test('Only the owning board read can release control appearance, independent of elapsed time',()=>withRecordDom(async()=>{
  const workspace=Object.create(Workspace.prototype),root=recordNode(),main=recordNode('main'),button=recordNode('button');
  root.append(main);main.append(button);workspace.shadowRoot=root;
  const first=Promise.withResolvers(),second=Promise.withResolvers();
  const schedule=globalThis.setTimeout,timers=[];
  let late,held;
  try{
    globalThis.setTimeout=fn=>timers.push(fn);
    late=workspace.activateEditorTarget(()=>first.promise);
    held=workspace.activateEditorTarget(()=>{button.disabled=true;return second.promise;});
  }finally{globalThis.setTimeout=schedule;}
  first.resolve();await late;
  for(const expire of timers)expire();
  assert.equal(button.dataset.retainedReadControl,'');
  assert.equal(main.getAttribute('aria-busy'),'true');
  assert.equal(button.disabled,true);
  second.resolve();await held;
  assert.equal(button.dataset.retainedReadControl,undefined);
  assert.equal(main.dataset.switchingBoard,undefined);
  assert.equal(main.hasAttribute('aria-busy'),false);
  button.disabled=false;
  await assert.rejects(workspace.activateEditorTarget(()=>{throw new Error('read failed');}),/read failed/);
  assert.equal(button.dataset.retainedReadControl,undefined);
  assert.equal(main.dataset.switchingBoard,undefined);
}));

test('Pending inline scheduling keeps focus in the date and time controls',()=>{
  const workspace=Object.create(Workspace.prototype),send={},picker={},other={};
  const root=workspace.shadowRoot={activeElement:send,querySelector(selector){
    if(selector==='[data-refresh]')return refresh;
    if(selector==='.publish-group .inline-schedule-date .schedule-calendar-field > button')return calendar;
    return null;
  }};
  const calendar={focus(){root.activeElement=this;}},refresh={focus(){root.activeElement=this;}};
  const schedulePanel=Object.assign(Object.create(SchedulePanel.prototype),{workspace,scheduledMode:true,working:true,client:{}});
  Object.assign(workspace,{send,picker,entryId:'desk',capabilities:{boards:[{entry_id:'desk'}]},
    session:{},selectedBoard:{readiness:{schedule:true}},schedulePanel,
    syncWorkspaceError(){},renderPreview(){}});

  workspace.update();
  assert.equal(send.disabled,true);
  assert.equal(root.activeElement,calendar);

  root.activeElement=other;
  workspace.schedulePanel.working=false;
  workspace.update();
  assert.equal(send.disabled,false);
  assert.equal(root.activeElement,other);

  workspace.schedulePanel.scheduledMode=false;
  workspace.selectedBoard.readiness.publish=false;
  root.activeElement=send;
  workspace.update();
  assert.equal(root.activeElement,refresh);
});

test('dashboard suggests the exact physical board using its HA device identity',()=>{
  const entityId='binary_sensor.renamed_connection';
  const hass={user:{is_admin:true},entities:{[entityId]:{platform:'vestahome',translation_key:'connection',device_id:'device'}},devices:{device:{identifiers:[['vestahome','board-entry']]}},states:{[entityId]:{attributes:{vestahome_visible:true}}}};
  assert.deepEqual(boardCard.getEntitySuggestion(hass,entityId),{config:{type:'custom:vestahome-board-card',entry_id:'board-entry'}});
  assert.equal(boardCard.getEntitySuggestion({...hass,user:{is_admin:false}},entityId),null);
  hass.states[entityId].attributes.vestahome_visible=false;
  assert.equal(boardCard.getEntitySuggestion(hass,entityId),null);
  hass.states[entityId].attributes.vestahome_visible=true;
  hass.devices.device.identifiers.push(['vestahome','second-entry']);
  assert.equal(boardCard.getEntitySuggestion(hass,entityId),null);
  assert.equal(boardCard.getEntitySuggestion(hass,'binary_sensor.unrelated'),null);
});

test('dashboard editor discards a board catalog returned after disconnection',async()=>{
  const Editor=registry.get('vestahome-board-card-editor');
  const editor=Object.create(Editor.prototype);
  editor.status={};
  editor.render=()=>{};
  let release;
  const pending=editor.loadBoards({callWS:request=>{
    assert.deepEqual(request,{type:'vestahome/capabilities'});
    return new Promise(resolve=>{release=resolve;});
  }});
  editor.disconnectedCallback();
  release({boards:[{entry_id:'old-entry',name:'Old board'}]});
  await pending;
  assert.deepEqual(editor.boards,[]);
});

test('dashboard editor submits a named board choice through HA config-changed',()=>{
  const Editor=registry.get('vestahome-board-card-editor');
  const editor=Object.create(Editor.prototype);
  const initial={type:'custom:vestahome-board-card',finish:'White'};
  editor.render=()=>{};
  editor.setConfig(initial);
  editor.boards=[{entry_id:'board-entry'}];
  editor.dispatchEvent=event=>{
    assert.equal(event.type,'config-changed');
    assert.equal(event.bubbles,true);
    assert.equal(event.composed,true);
    assert.deepEqual(event.detail.config,{type:'custom:vestahome-board-card',entry_id:'board-entry'});
  };
  editor.change('entry_id','board-entry');
  assert.equal(Object.hasOwn(initial,'entry_id'),false);
});

test('An open dashboard editor removes hidden targets and leaves the saved card config intact',async()=>{
  const Editor=registry.get('vestahome-board-card-editor');
  const editor=Object.create(Editor.prototype);
  const visible={entry_id:'board-entry',product:'Flagship'};
  const noteFrame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  let subscription,physicalVisible=true,noteVisible=true,noteProfile,release,boardReads=0;
  const connection={connected:true,async subscribeMessage(handler){subscription=handler;return ()=>{};},async sendMessagePromise(){}};
  const hass={connection,user:{id:'owner',is_admin:true},async callWS(request){
    if(request.type==='vestahome/current')return {target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:noteVisible,
      frame:noteFrame,...(noteProfile?{profile:noteProfile}:{})};
    boardReads++;
    return {boards:physicalVisible?[visible]:[],logical_values:['Blank'],observation_version:1};
  }};
  Object.assign(editor,{_hass:hass,isConnected:true,status:{},render(){},dispatchEvent(){assert.fail('A visibility change rewrote the card');}});
  editor.setConfig({entry_id:visible.entry_id});
  await editor.loadBoards(hass);
  assert.deepEqual(editor.boards.map(board=>board.entry_id),[visible.entry_id,VIRTUAL_NOTE_WORKSPACE_TARGET_ID]);
  const signal=async(sequence,scopes)=>{
    subscription({version:1,subscription:3,sequence:String(sequence),scopes});
    await editor.boardWatch.drain();
    await editor.noteBoardWatch.drain();
  };
  const call=hass.callWS;
  hass.callWS=request=>request.type==='vestahome/current'?call.call(hass,request):new Promise(resolve=>{release=resolve;});
  const pending=editor.loadBoards(hass);
  physicalVisible=false;
  hass.callWS=call;
  await signal(1,['boards']);
  release({boards:[visible],logical_values:['Blank'],observation_version:1});
  await pending;
  assert.deepEqual(editor.boards.map(board=>board.entry_id),[VIRTUAL_NOTE_WORKSPACE_TARGET_ID]);
  assert.equal(editor.config.entry_id,visible.entry_id);
  editor.change('entry_id',visible.entry_id);
  noteProfile={appearance:'White',area_id:'office'};
  const previousBoardReads=boardReads;
  await signal(2,['note_current']);
  assert.equal(boardReads,previousBoardReads);
  assert.equal(editor.boards[0].appearance,'White');
  assert.equal(editor.boards[0].area_id,'office');
  noteVisible=false;
  const hidden=signal(3,['note_current','note_schedules']);
  editor.change('entry_id',VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
  await hidden;
  assert.deepEqual(editor.boards,[]);
  physicalVisible=true;
  noteVisible=true;
  await signal(4,['boards','note_current','note_schedules']);
  assert.deepEqual(editor.boards.map(board=>board.entry_id),[visible.entry_id,VIRTUAL_NOTE_WORKSPACE_TARGET_ID]);
  editor.disconnectedCallback();
});

function cardEditorFixture(document){
  const create=document.createElement;
  document.createElement=tag=>{
    const node=create(tag);
    Object.defineProperty(node,'outerHTML',{get:()=>JSON.stringify([node.tag,node.textContent,node.attributes,node.children.map(child=>child.outerHTML??child.textContent)])});
    return node;
  };
  const Editor=registry.get('vestahome-board-card-editor'),editor=Object.create(Editor.prototype),events=[];
  const parent=document.createElement('label');editor.board=document.createElement('select');parent.append(editor.board);editor.status=document.createElement('p');
  editor.isConnected=true;editor._hass={connection:{},user:{id:'admin',is_admin:true},devices:{one:{identifiers:[['vestahome','one']],config_entries:['one'],name_by_user:'Living room board'}},areas:{office:{name:'Office',icon:'mdi:laptop'},living:{name:'Living room',icon:'mdi:sofa'}}};
  editor.boards=[{entry_id:'one',name:'Vestaboard',appearance:'White',virtual:false,area_id:'living'},{entry_id:'two',name:'Virtual board',appearance:'Black',virtual:true,area_id:'office'}];
  editor.board.onchange=()=>editor.change('entry_id',editor.board.value);
  editor.board.dispatchEvent=event=>{if(event.type==='change')editor.board.onchange();editor.board.listeners?.get(event.type)?.(event);return true;};
  editor.dispatchEvent=event=>events.push(event.detail.config);
  editor.setConfig({type:'custom:vestahome-board-card',entry_id:'one',finish:'Black'});
  return {editor,events};
}

test('Dashboard board choice reuses workspace identity and popover while emitting only board configuration',()=>withRecordDom(document=>{
  const {editor,events}=cardEditorFixture(document),picker=editor.boardPicker,trigger=picker.querySelector('.area-trigger');
  assert.equal(editor.board.hidden,true);assert.ok(picker.className.includes('board-target-picker'));
  assert.equal(trigger.querySelector('strong').textContent,'Living room board');
  assert.equal(trigger.querySelector('.board-identity-details').textContent,'Flagship\nWhite');
  assert.equal(trigger.querySelector('.board-identity-room').children[1].textContent,'Living room');
  const choices=picker.querySelectorAll('[data-area-value]');assert.equal(choices.length,2);
  trigger.onkeydown({key:'ArrowDown',preventDefault(){}});assert.equal(picker.querySelector('.area-options').hidden,false);
  choices[1].onclick();assert.equal(editor.boardPicker,picker);assert.equal(editor.config.entry_id,'two');
  assert.deepEqual(events,[{type:'custom:vestahome-board-card',entry_id:'two'}]);
  assert.equal(trigger.querySelector('strong').textContent,'Virtual board');
  assert.equal(trigger.querySelector('.board-identity-details').textContent,'Flagship\nBlack');
  assert.equal(trigger.querySelector('.board-identity-bit').dataset.virtual,'true');
  editor.disconnectedCallback();choices[0].onclick();assert.equal(events.length,1);assert.equal(editor.boardPicker,null);
}));

test('Dashboard picker follows native names and rooms and preserves unavailable board identity',()=>withRecordDom(document=>{
  const {editor,events}=cardEditorFixture(document),old=editor.boardPicker;
  editor.hass={...editor._hass,devices:{one:{identifiers:[['vestahome','one']],name_by_user:'Renamed board'}},areas:{...editor._hass.areas,living:{name:'Den',icon:'mdi:sofa'}}};
  assert.notEqual(editor.boardPicker,old);
  assert.equal(editor.boardPicker.querySelector('strong').textContent,'Renamed board');
  assert.equal(editor.boardPicker.querySelector('.board-identity-room').children[1].textContent,'Den');
  editor.boards=editor.boards.slice(1);editor.render();
  assert.equal(editor.board.value,'one');assert.equal(editor.boardPicker.querySelector('.area-trigger').children[0].textContent,'Selected Vestaboard is unavailable');
  editor.boards=[];editor.render();assert.equal(editor.boardPicker.querySelector('.area-trigger').disabled,true);
  assert.equal(events.length,0);editor.disconnectedCallback();
}));

test('Dashboard card editor exposes no fallback board-finish control',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/index.js',import.meta.url),'utf8');
  assert.doesNotMatch(source,/Fallback board finish|data-finish/);
});

test('Native card picker uses the verified selected-board stub and its editor consumes that intent',async()=>{
  const Card=registry.get('vestahome-board-card'),Editor=registry.get('vestahome-board-card-editor'),calls=[];
  const hass={connection:{connected:true},user:{id:'admin',is_admin:true},callWS:async request=>{calls.push(request);return {boards:[{entry_id:'selected-entry',product:'Flagship'}]};}};
  prepareDashboardCard(hass,'selected-entry','White');
  const config=await Card.getStubConfig(hass);assert.deepEqual(config,{entry_id:'selected-entry'});
  const editor=Object.create(Editor.prototype);editor.render=()=>{};editor.setConfig({type:'custom:vestahome-board-card',...config});editor.hass=hass;
  assert.deepEqual(await Card.getStubConfig(hass),{});assert.deepEqual(calls,[{type:'vestahome/capabilities'}]);retireDashboardCard();
});

test('Current tracks only the selected device name without repainting or replacing the draft',()=>withRecordDom(()=>{
  for(const product of ['Flagship','Note'])for(const virtual of [false,true]){
    const w=workspace(),note=product==='Note',id=note&&virtual?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:'physical-or-flagship';
    const board={entry_id:id,product,virtual,name:'Registered board',special_bit:'Degree'};
    const connection={},device={identifiers:[['vestahome',id]],name:board.name};
    Object.assign(w,{_hass:{connection,devices:{device}},
      capabilities:{glyphs:{A:'A'},logical_values:['Blank','A'],boards:note?[]:[board],display:{A:'A'}},session:{state:{virtual}},
      current:recordNode(),send:recordNode('button')});
    w.notePlayground=new NotePlayground(w.capabilities,()=>w._hass,()=>{});
    w.editorDrafts=new EditorDrafts(()=>w._hass);
    w.selectedBoard=new SelectedBoardSession(w);
    w.selectedBoard.bind(board);
    if(note)w.notePlayground.snapshot={name:board.name};
    const cells=Array(note?45:132).fill('Blank');
    cells.splice(0,3,'A','Red',note?'Heart':'Degree');
    w.currentVisual=new CurrentVisual(bits=>w.paintCurrentVisual(bits));
    w.currentVisual.accept(cells,{product,context:'initial',animate:false});
    const draft=w.draft,original=w.current.getAttribute('aria-label'),first=w.current.children[0];
    assert.ok(original.startsWith(board.name+'. '),product);
    assert.ok(original.includes(note?'♥':'°'));
    w.paintCurrentVisual=()=>assert.fail('Registry metadata must not repaint Current');
    for(const alias of ['Library. North','Window',null]){
      w.hass={connection,devices:{device:{...device,name_by_user:alias},other:{identifiers:[['vestahome','other']],name_by_user:'Other'}}};
      const expected=alias??board.name;
      assert.equal(w.current.getAttribute('aria-label'),expected+original.slice(board.name.length));
      assert.ok(w.send.title.includes(expected));
      assert.equal(w.current.children[0],first);assert.equal(w.draft,draft);
      assert.deepEqual(w.currentVisual.cells,cells);
    }
  }
}));

test('a device registry rename updates the board label without changing its identity or registration name',()=>{
  const board={entry_id:'entry-a',name:'Registered name'};
  const View=registry.get('vestahome-board-card');
  const view=Object.create(View.prototype);
  view.entryId=board.entry_id;
  view.capabilities={boards:[board]};
  view.name={textContent:''};
  const connection={};
  view._hass={connection,devices:{}};
  const device={identifiers:[['vestahome',board.entry_id]],name_by_user:'Board by the door'};
  view.hass={connection,devices:{device}};
  assert.equal(view.name.textContent,'Board by the door');
  assert.equal(view.entryId,'entry-a');
  assert.equal(board.name,'Registered name');
  for(const product of ['Flagship','Note'])for(const virtual of [false,true])
    assert.equal(boardDisplayName({...board,virtual,product},view.hass),'Board by the door');
  assert.equal(boardDisplayName({...board,entry_id:'other-entry'},view.hass),'Registered name');
  for(const invalid of ['x'.repeat(101),'😀'.repeat(51),'bad\u000bnative name'])
    assert.equal(boardDisplayName(board,{devices:{device:{...device,name_by_user:invalid}}}),'Registered name');
  view.hass={connection,devices:{device:{...device,name_by_user:null}}};
  assert.equal(view.name.textContent,'Registered name');
  assert.equal(boardDisplayName({...board,virtual:true},view.hass),'Registered name');
  view.hass={connection,devices:{device:{...device,name:'Renamed in Services',name_by_user:null}}};
  assert.equal(view.name.textContent,'Renamed in Services');
});
function workspace(){
  const w=Object.create(Workspace.prototype);w.draft=new Draft({A:'A',R:'R',' ':'Blank'});w.capabilities={display:{}};w.shadowRoot={querySelector:()=>null};
  w.removeAttribute=()=>{};w.hasAttribute=()=>false;
  w.settingsLinkHandler=()=>{};
  w.error={textContent:''};w.copyNotice={textContent:''};w.edit=fn=>{try{fn();w.error.textContent='';}catch(error){w.error.textContent=error.message;}};return w;
}
function key(w,value,modifiers={}){let prevented=false;w.key({key:value,...modifiers,preventDefault(){prevented=true;}});return prevented;}

for(const product of ['Note','Flagship'])test(product+' Backspace reopens the final bit without reselecting or wrapping',()=>{
  for(const overflow of ['', 'A', 'ARA']){
    const w=workspace(),d=w.draft=new Draft({A:'A',R:'R',' ':'Blank'},product),last=d.cellCount-1;
    const type=value=>{w.input={value};w.flushInput();assert.equal(w.error.textContent,'');};
    d.select(last-1);type('R');type('A');
    const full=d.snapshot(),revision=d.revision;
    for(const char of overflow)type(char);
    for(const k of ['Delete','Enter'])assert.ok(key(w,k));
    assert.deepEqual(d.snapshot(),full);assert.equal(d.revision,revision);
    assert.ok(key(w,'Backspace'));
    assert.deepEqual(d.cells.slice(-2),['R','Blank']);assert.equal(d.cells[0],'Blank');
    assert.equal(d.caret,last);assert.equal(d.anchor,last);assert.equal(d.exhausted,false);
    assert.equal(d.revision,revision+1);
    const reopened=d.snapshot();
    key(w,'z',{ctrlKey:true});assert.deepEqual(d.snapshot(),full);
    key(w,'y',{ctrlKey:true});assert.deepEqual(d.snapshot(),reopened);
    type('R');assert.deepEqual(d.message().bits.at(-1).slice(-2),['R','R']);
    key(w,'Backspace');key(w,'Backspace');assert.equal(d.caret,last-1);
    key(w,'Backspace');assert.deepEqual(d.cells.slice(-2),['Blank','Blank']);
    d.select(last);const before=d.snapshot();
    w.input={value:'AR'};w.flushInput();assert.match(w.error.textContent,/Not enough cells/);
    assert.deepEqual(d.snapshot(),before);
    d.select(0);key(w,'Backspace');assert.equal(d.caret,0);
  }
});

test('Playground pointer selection uses the rendered housing rectangle and fitted bit geometry',()=>{
  const w=workspace(),rect={left:41.125,top:137.625,width:717.953125,height:717.953125*flagshipPreviewGeometry.height/flagshipPreviewGeometry.width};
  let reads=0;w.preview={getBoundingClientRect:()=>{reads++;return rect;}};
  for(let row=0;row<6;row++)for(let column=0;column<22;column++){
    const face=previewBitFace(rect.width,rect.height,row,column);
    const index=w.cellAt({clientX:rect.left+face.x+face.width/2,clientY:rect.top+face.y+face.height/2});
    w.draft.select(index);assert.equal(w.draft.caret,row*22+column);
  }
  assert.equal(reads,132,'Each selection measures one housing, without scanning 132 DOM faces.');
});

test('Escape collapses forward and reverse multi-bit selections to their starting anchor without changing content or undo',()=>{
  for(const [start,end] of [[12,49],[49,12],[0,131],[131,0]]){
    const w=workspace();w.draft.cells[44]='A';w.draft.select(start);w.draft.select(end,true);const cells=[...w.draft.cells],undo=w.draft.undoStack.length;
    assert.equal(key(w,'Escape'),true);assert.equal(w.draft.caret,start);assert.equal(w.draft.anchor,start);assert.deepEqual(w.draft.indices(),[start]);assert.deepEqual(w.draft.cells,cells);assert.equal(w.draft.undoStack.length,undo);
  }
});

for(const product of ['Flagship','Note'])for(const virtual of [false,true])test(
  product+' '+(virtual?'virtual':'physical')+' transition preview uses selected Current or local blank, and never dispatches',()=>withRecordDom(()=>{
  const w=workspace(),hass={user:{id:'preview',is_admin:true},connection:{connected:true},callWS:()=>assert.fail('Preview is local')};
  const order=JSON.parse(readFileSync(new URL('../../contracts/spec/test-vectors/animation-v1.json',import.meta.url),'utf8'));
  const capabilities={glyphs:{A:'A'},logical_values:['Blank','A'],display:{Blank:'',A:'A'},
    preview_order:['A',...order.bits.find(item=>item.source==='Violet'&&item.target==='Blue').expected.slice(1),'Violet']};
  const owner=new SelectedBoardSession(w),stream=new BoardSession(()=>{}),note=new NotePlayground(capabilities,()=>w._hass,()=>{});
  const entry_id=virtual&&product==='Note'?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:'selected';
  Object.assign(w,{_hass:hass,session:stream,notePlayground:note,selectedBoard:owner,capabilities,
    editorDrafts:new EditorDrafts(()=>w._hass),preview:recordNode(),position:recordNode(),getAttribute:()=>'Black',
    playButton:{dataset:{},querySelector:()=>({toggleAttribute(){}})},readTransition:()=>({}),update:()=>w.renderPreview()});
  const paints=[];
  w.player=new PreviewPlayer(cells=>{paints.push(cells);w.previewCells=cells;w.renderPreview();},
    ()=>assert.fail('Expected a held preview'),{now:()=>0,set:()=>1,clear(){}});
  assert.deepEqual(owner.transitionPreviewSource(),w.draft.cells);
  owner.bind({entry_id,virtual,product,visible:true});
  const blank=[...w.draft.cells],frame=w.draft.message();
  w.draft.cells[1]='A';
  const draft=[...w.draft.cells];
  assert.deepEqual(owner.transitionPreviewSource(),blank);
  frame.bits[0][0]='A';
  if(owner.snapshotTransport)note.snapshot={visible:true,bits:frame.bits.flat(),revision:1};
  else Object.assign(stream,{entryId:entry_id,ready:true,state:{read_success:true,stale:false,virtual,current:frame}});
  w.renderPreview();
  assert.equal(w.playButton.disabled,false);
  w.toggleTransitionPreview();
  assert.deepEqual(paints[0],frame.bits.flat());
  assert.equal(w.player.active,true);
  w.publicationReview={open:true};w.renderPreview();
  assert.equal(w.playButton.disabled,false,'Stop remains available');
  w.toggleTransitionPreview();
  assert.equal(w.player.active,false);
  assert.deepEqual(w.draft.cells,draft);
  assert.equal(w.playButton.disabled,true);
  w.toggleTransitionPreview();assert.equal(w.player.active,false);
  w.publicationReview.open=false;
  let held='other';
  w.libraryPanel={rotation:{hasPublicationHold:target=>target.entry_id===held}};
  w.renderPreview();assert.equal(w.playButton.disabled,false);
  held=entry_id;w.renderPreview();assert.equal(w.playButton.disabled,true);
  assert.equal(owner.transitionPreviewSource(),null);
  held=null;
  owner.updateTarget({...owner.bound,visible:false});
  assert.equal(owner.transitionPreviewSource(),null);
  owner.updateTarget({...owner.bound,visible:true});
  if(owner.snapshotTransport)note.currentReadFailed=true;
  else stream.state.stale=true;
  assert.deepEqual(owner.transitionPreviewSource(),blank);
  if(owner.snapshotTransport)note.currentReadFailed=false;
  else {stream.state.stale=false;stream.entryId='other';assert.deepEqual(owner.transitionPreviewSource(),blank);stream.entryId=entry_id;}
  w.toggleTransitionPreview();assert.equal(w.player.active,true);
  w._hass={...hass,user:{...hass.user,id:'replacement'}};
  w.renderPreview();
  assert.equal(w.player.active,false);
  assert.equal(w.playButton.disabled,true);
  assert.equal(owner.transitionPreviewSource(),null);
  assert.deepEqual(w.draft.cells,draft);
  assert.equal(w.error.textContent,'');
  owner.release();
}));

test('Clear cannot stop a transition preview or change its retained draft',()=>{
  const w=workspace();w.player={active:true};w.draft.cells[0]='A';w.input={focus:()=>assert.fail('A blocked clear cannot move focus.')};
  w.clearDraft();assert.equal(w.draft.cells[0],'A');assert.equal(w.copyNotice.textContent,'');
  w.player.active=false;w.input.focus=()=>{};w.clearDraft();assert.ok(w.draft.cells.every(value=>value==='Blank'));assert.equal(w.copyNotice.textContent,'');
});

test('Ctrl+A selects all 132 editor cells without changing the draft content',()=>{
  const w=workspace();w.draft.cells[44]='A';w.draft.select(44);
  const before=[...w.draft.cells];
  assert.equal(key(w,'a',{ctrlKey:true}),true);
  assert.equal(w.draft.indices().length,132);
  assert.deepEqual(w.draft.cells,before);
  w.draft.select(44);
  assert.equal(key(w,'a',{ctrlKey:true,altKey:true}),false);
  assert.equal(w.draft.indices().length,1);
});

test('Detached previews use the explicit board variant and style Heart as a red glyph, not a red face',()=>{
  const original=globalThis.document;globalThis.document={createElement:()=>({dataset:{}})};
  try{
    for(const variant of ['Heart','Degree']){
      const attributes=new Map(),element={replaceChildren(...children){this.children=children;},setAttribute(name,value){attributes.set(name,value);},getAttribute(name){return attributes.get(name)??null;}};
      renderBoard(element,['Heart','Degree'],{},-1,[],'Preview',variant);
      assert.deepEqual(element.children.map(cell=>cell.textContent),Array(2).fill(variant==='Heart'?'♥':'°'));
      assert.deepEqual(element.children.map(cell=>cell.dataset.color),Array(2).fill(variant==='Heart'?'Heart':undefined));
    }
  }finally{if(original===undefined)delete globalThis.document;else globalThis.document=original;}
});

test('Playground context menu removes Blank and offers a working Heart only for Heart boards',()=>{
  const names=['document','innerWidth','innerHeight'],saved=names.map(name=>Object.getOwnPropertyDescriptor(globalThis,name));
  const rect=()=>({left:0,bottom:40,width:200,height:200});
  const node=tag=>({tag,children:[],dataset:{},style:{},addEventListener(){},append(...children){this.children.push(...children);},setAttribute(){},focus(){},close(){this.open=false;},showModal(){this.open=true;},getBoundingClientRect:rect,querySelectorAll(){return this.children.flatMap(child=>[...(child.tag==='button'&&child.dataset.bitChoice?[child]:[]),...child.querySelectorAll()]);}});
  globalThis.document={createElement:node};globalThis.innerWidth=1200;globalThis.innerHeight=800;
  try{
    for(const variant of ['Heart','Degree']){
      const w=workspace();w.isConnected=true;w.entryId='synthetic';w.capabilities.boards=[{entry_id:'synthetic',special_bit:variant}];w.shadowRoot.append=()=>{};w.preview={children:[{getBoundingClientRect:rect}]};
      w.buildColorPicker();w.openColors();
      assert.equal(w.colorDialog.children.some(child=>child.tag==='h2'||child.tag==='button'),false);
      const choices=w.colorDialog.querySelectorAll(),heart=choices.find(choice=>choice.dataset.bitChoice==='Heart');
      assert.equal(choices.some(choice=>choice.dataset.bitChoice==='Blank'),false);
      assert.equal(heart.hidden,variant!=='Heart');heart.onclick();
      assert.equal(w.draft.cells[0],variant==='Heart'?'Heart':'Blank');
    }
  }finally{names.forEach((name,index)=>{if(saved[index])Object.defineProperty(globalThis,name,saved[index]);else delete globalThis[name];});}
});

test('Flagship Shift+H uses the selected physical special bit without changing H on Degree boards',()=>{
  for(const [variant,expected] of [['Heart','Heart'],['Degree','H']]){
    const w=workspace();w.draft=new Draft({H:'H'});w.entryId='synthetic';w.capabilities.boards=[{entry_id:'synthetic',special_bit:variant}];
    if(!key(w,'H',{shiftKey:true}))w.draft.type('H');assert.equal(w.draft.cells[0],expected);
  }
});

test('Per-board appearance overrides the legacy fallback without changing the board or active target',()=>{
  const w=workspace(),before=w.draft.snapshot();let finish='Black';
  w.entryId='board-a';w.legacyFinish='Black';w.capabilities={boards:[{entry_id:'board-a',appearance:'Black'}]};w.boardSettings={boards:[{entry_id:'board-a',appearance:'White'}]};
  w.getAttribute=()=>finish;w.setAttribute=(_name,value)=>{finish=value;};w.stopPreview=()=>{};w.stopCurrentMotion=()=>{};w.startCurrentMotion=()=>{};
  w.applyBoardAppearance();assert.equal(finish,'White');assert.equal(w.entryId,'board-a');assert.deepEqual(w.draft.snapshot(),before);
  w.legacyFinish='White';w.boardSettings.boards[0].appearance='Black';w.applyBoardAppearance();assert.equal(finish,'Black');
});

test('Reapplying card configuration cannot override the saved board appearance',()=>{
  const Card=registry.get('vestahome-board-card'),w=Object.create(Card.prototype);let finish='Black';
  w.entryId='board-a';w.capabilities={boards:[{entry_id:'board-a',appearance:'White'}]};
  w.getAttribute=()=>finish;w.setAttribute=(_name,value)=>{finish=value;};w.stopPreview=()=>{};w.stopCurrentMotion=()=>{};w.startCurrentMotion=()=>{};
  w.session={disconnect(){}};w.loadGeneration=0;
  w.setConfig({entry_id:'board-a',finish:'Black'});
  assert.equal(finish,'White');assert.equal(w.legacyFinish,'Black');assert.equal(w.entryId,'board-a');
  assert.deepEqual(w.config,{entry_id:'board-a'});
});

test('Startup default is used only without an explicit or active target; missing defaults do not select another board',async()=>{
  const descriptor=Object.getOwnPropertyDescriptor(globalThis,'location');globalThis.location={search:''};
  try{
    for(const [explicit,active,preferred,expected] of [[null,null,'board-b','board-b'],['board-a',null,'board-b','board-a'],[null,'board-a','board-b','board-a'],[null,null,'removed',null]]){
      const w=workspace(),connected=[];let finish='Black';w.entryId=active;w.config=explicit?{entry_id:explicit}:null;w.isConnected=true;w.loadGeneration=0;
      w._hass={connection:{},user:{id:'startup',is_admin:true},callWS:async()=>({logical_values:['Blank','A'],glyphs:{A:'A'},boards:[{entry_id:'board-a',product:'Flagship',name:'A'},{entry_id:'board-b',product:'Flagship',name:'B',appearance:'White'}],preferred_entry_id:preferred})};
      w.session={connect:async(_hass,id)=>connected.push(id),disconnect(){},setNotice(text,error=false){this.notice=text;this.noticeIsError=error;}};w.name={textContent:''};w.build=()=>{};w.startCurrentMotion=()=>{};w.stopCurrentMotion=()=>{};w.stopPreview=()=>{};w.update=()=>{};
      w.editorDrafts=new EditorDrafts(()=>w._hass,w.draft);
      w.selectedBoard=new SelectedBoardSession(w);
      w.getAttribute=()=>finish;w.setAttribute=(_name,value)=>{finish=value;};await w.load();
      assert.equal(w.selectedBoard.target?.entry_id??null,expected);
      assert.deepEqual(connected,expected?[expected]:[]);if(expected==='board-b')assert.equal(finish,'White');
    }
  }finally{if(descriptor)Object.defineProperty(globalThis,'location',descriptor);else delete globalThis.location;}
});

test('Playground repaint capture retains cells and observes edits, selection, display, variant and external clears',()=>withRecordDom(()=>{
  const w=workspace();w.preview=recordNode();w.position=recordNode();w.capabilities={boards:[{entry_id:'native',special_bit:'Heart'}],display:{Blank:'',A:'A'}};w.entryId='native';w.getAttribute=()=> 'Black';w.player={active:false};let paints=0;
  const labels=[],label={get textContent(){return labels.at(-1);},set textContent(value){labels.push(value);}};
  w.playButton={dataset:{},querySelector:selector=>selector==='[data-preview-label]'?label:{toggleAttribute(){}}};
  w.paintBoard=(...args)=>{paints++;renderBoard(...args);};w.renderPreview();const first=w.preview.children[0];
  for(let index=0;index<200;index++)w.renderPreview();assert.equal(paints,1);assert.equal(w.preview.children[0],first);
  w.draft.cells[0]='A';w.renderPreview();assert.equal(paints,2);assert.equal(w.preview.children[0],first);assert.equal(first.textContent,'A');
  w.draft.select(3,true);w.renderPreview();assert.equal(paints,3);assert.match(w.preview.children[3].className,/active/);
  w.capabilities.display.A='new';w.renderPreview();assert.equal(paints,4);assert.equal(first.textContent,'new');
  w.capabilities.boards[0].special_bit='Degree';w.renderPreview();assert.equal(paints,5);
  w.preview.replaceChildren();w.renderPreview();assert.equal(paints,6);assert.equal(w.preview.children.length,132);assert.notEqual(w.preview.children[0],first);
  assert.equal(w.playButton.dataset.previewActive,'false');
  w.player.active=true;w.renderPreview();w.renderPreview();
  assert.equal(w.playButton.dataset.previewActive,'true');
  assert.deepEqual(labels,[UI_LABELS.PreviewTransition,UI_LABELS.StopTransitionPreview]);
}));

test('Workspace detach and remount select the exact saved edit with one live observer and no publication',async()=>{
  const descriptor=Object.getOwnPropertyDescriptor(globalThis,'location');
  try{
    for(const product of ['Flagship','Note'])for(const virtual of [true,false]){
      const note=product==='Note',local=note&&virtual;
      const target={entry_id:local?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:'selected',product,virtual,publication_mode:'direct'};
      const metadata={boards:local?[{entry_id:'other',product:'Flagship'}]:[target],setup_status:'ready',
        observation_version:1,glyphs:{A:'A'},logical_values:['Blank','A']};
      const location=globalThis.location={pathname:'/vestahome',search:local?'?entry_id='+target.entry_id:''};
      const ownerDocument={defaultView:{location}},subscriptions=new Set(),listeners=new Set(),commands=[];
      const connection={connected:true,
        addEventListener:(_,listener)=>listeners.add(listener),removeEventListener:(_,listener)=>listeners.delete(listener),
        async subscribeMessage(_,request){
          subscriptions.add(request);
          return ()=>subscriptions.delete(request);
        }};
      const hass={user:{id:'synthetic',is_admin:true},connection,async callWS(command){
        commands.push(command.type);
        return {target_id:target.entry_id,revision:1,visible:true,frame:new Draft({},product).message()};
      }};
      const mount=async()=>{
        const w=Object.assign(workspace(),{ownerDocument,isConnected:true,_hass:hass,loadGeneration:0,
          session:new BoardSession(()=>{}),input:{focus(){}},hasAttribute:()=>true,dispatchEvent:()=>true,
          build(){
            this.editorDrafts=new EditorDrafts(()=>this.hass,this.draft);
            this.notePlayground=new NotePlayground(this.capabilities,()=>this.hass,()=>this.update());
            this.selectedBoard=new SelectedBoardSession(this);
          },
          startCurrentMotion(){},stopCurrentMotion(){},stopPreview(){},syncWorkspaceError(){},syncSelectedBoard(){},
          syncEditorTarget(){},switchTransitionSettings(){},applyBoardAppearance(){},syncBoardHeading(){},updateLiveBoardAction(){},
          nativeRoomRefresh:{refresh(){},disconnect(){}},metadataWatch:{resume(){},stop(){}},
        });
        await w.load(metadata);
        await new Promise(resolve=>setImmediate(resolve));
        assert.equal(w.workspaceFailure,null,product+' '+virtual);
        assert.equal(w.draft.product,product);
        assert.deepEqual([...subscriptions].map(request=>request.type),[local?'vestahome/observe':'vestahome/subscribe']);
        return w;
      };
      try{
        for(let turn=0;turn<3;turn++){
          const w=await mount();
          if(!turn){
            const frame=w.draft.message();frame.bits[0][0]='A';
            w.draft.load(frame,w.values,{id:'source'});
          }else{
            assert.equal(w.draft.cells[0],'A');
            assert.deepEqual(w.draft.savedBoardSource,{id:'source'});
            if(turn===2){w.draft.history(false);assert.equal(w.draft.cells[0],'Blank');}
          }
          connection.connected=turn===2;
          w.isConnected=false;w.disconnectedCallback();
          await new Promise(resolve=>setImmediate(resolve));
          assert.equal(subscriptions.size,0);
          assert.equal(listeners.size,0);
          connection.connected=true;
        }
        assert.deepEqual(commands,local?Array(3).fill('vestahome/current'):[]);
      }finally{discardReconnectDraft({ownerDocument});}
    }
  }finally{if(descriptor)Object.defineProperty(globalThis,'location',descriptor);else delete globalThis.location;}
});

test('Detachment clears the repaint capture after preview-stop callbacks, preserving the draft',()=>{
  const w=workspace(),draft=w.draft;w.previewPaint={old:true};w.stopPreview=()=>{w.previewPaint={stopped:true};};w.stopCurrentMotion=()=>{};w.dispatchEvent=()=>true;w.session={disconnect(){}};w.loadGeneration=1;
  w.disconnectedCallback();assert.equal(w.previewPaint,null);assert.equal(w.draft,draft);
});

test('Main Current presentation observes display mutation, special bit and physical/virtual identity',()=>{
  const w=workspace(),contexts=[];w.current={};w.isConnected=true;w.entryId='native';w.capabilities={boards:[{entry_id:'native',special_bit:'Heart'}],display:{A:'A'}};
  w.session={generation:1,stream:2,ready:true,state:{current:{bits:Array.from({length:6},()=>Array(22).fill('A'))},virtual:false,read_success:true}};
  w.currentVisual={accept:(_bits,options)=>contexts.push(options.context)};w.getAttribute=()=> 'Black';w.health={textContent:''};w.notice={setAttribute(){},classList:{add(){}}};w.updateLiveBoardAction=()=>{};
  const update=Object.getPrototypeOf(Workspace.prototype).update;update.call(w);w.capabilities.display.A='changed';update.call(w);w.capabilities.boards[0].special_bit='Degree';update.call(w);w.session.state.virtual=true;update.call(w);
  assert.equal(new Set(contexts).size,4);
});

test('Initial setup_retry starts one bounded discovery owner, and explicit reload retires its timer',async()=>{
  const oldSet=globalThis.setTimeout,oldClear=globalThis.clearTimeout,oldLocation=Object.getOwnPropertyDescriptor(globalThis,'location');
  const timers=new Map();let sequence=0;
  globalThis.setTimeout=(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;};globalThis.clearTimeout=id=>timers.delete(id);globalThis.location={search:''};
  let w;
  try{
    w=workspace();w.isConnected=true;w.loadGeneration=0;w._hass={connection:{},callWS:async()=>({setup_status:'setup_retry',boards:[],logical_values:['Blank'],glyphs:{}})};
    w.session={ready:false,disconnect(){},setNotice(){}};w.build=()=>{};w.startCurrentMotion=()=>{};w.update=()=>{};w.syncWorkspaceError=()=>{};
    await w.load();assert.equal(timers.size,1);const first=[...timers.keys()][0];assert.equal([...timers.values()][0].ms,1000);
    await w.load();assert.equal(timers.size,1);assert.equal(timers.has(first),false);
  }finally{w?.startupRecovery?.stop();globalThis.setTimeout=oldSet;globalThis.clearTimeout=oldClear;if(oldLocation)Object.defineProperty(globalThis,'location',oldLocation);else delete globalThis.location;}
});

test('Only a verified fallback in the current roster retires the setup retry overlay',()=>{
  for(const state of ['connected','virtual']){
    const w=workspace(),row={entry_id:'fallback',product:'Flagship',virtual:state==='virtual'};
    let stopped=0;
    w.workspaceFailure='setup_retry';w.entryId=row.entry_id;w.errorOverlay={syncWorkspace(){}};
    w.startupRecovery={stop(){stopped++;}};
    w.selectedBoard={bound:row,connectionState:state};
    w.syncWorkspaceError();assert.equal(w.workspaceFailure,'setup_retry');
    w.capabilities.boards=[row];w.selectedBoard.connectionState='stale';
    w.syncWorkspaceError();assert.equal(w.workspaceFailure,'setup_retry');
    w.selectedBoard.connectionState=state;w.syncWorkspaceError();
    assert.equal(w.workspaceFailure,null);assert.equal(stopped,1);
  }
});

test('Delayed startup board adoption retains editor, Library, metadata identity and focus owners',async()=>{
  const w=workspace(),cap={boards:[],setup_status:'setup_retry'},draft=w.draft,library={selected:'kept'},connected=[];
  w.isConnected=true;w.capabilities=cap;w.libraryPanel=library;w._hass={connection:{},user:{id:'startup',is_admin:true}};w.session={connect:async(_hass,id)=>connected.push(id),setNotice(){}};
  w.editorDrafts=new EditorDrafts(()=>w._hass,w.draft);
  w.selectedBoard=new SelectedBoardSession(w);
  w.startCurrentMotion=()=>{};w.stopCurrentMotion=()=>{};w.stopPreview=()=>{};
  w.build=()=>assert.fail('Startup recovery must not rebuild the workspace');w.updatePicker=()=>{};w.syncBoardHeading=()=>{};w.applyBoardAppearance=()=>{};w.update=()=>{};w.syncWorkspaceError=()=>{};
  const fresh={boards:[{entry_id:'native',appearance:'White'}],setup_status:'ready',logical_values:['Blank','A']};
  assert.equal(typeof w.adoptStartupBoard,'function');await w.adoptStartupBoard(fresh,fresh.boards[0],()=>true);
  assert.equal(w.draft,draft);assert.equal(w.libraryPanel,library);assert.equal(w.capabilities,cap);assert.equal(w.entryId,'native');assert.deepEqual(connected,['native']);
  await w.adoptStartupBoard(fresh,fresh.boards[0],()=>false);assert.equal(connected.length,1);
});

for(const product of ['Flagship','Note'])test(product+' Copy Live drops the prior Saved source even for identical bits and blocks during preview',()=>{
  const w=workspace(),hass={connection:{connected:true},user:{id:'test',is_admin:true}};
  w.input={focus(){}};w.values=new Set(['Blank']);
  Object.assign(w.capabilities,{glyphs:{},logical_values:[...w.values]});
  const note=w.notePlayground=new NotePlayground(w.capabilities,()=>hass,()=>{});
  w.selectedBoard=new SelectedBoardSession(w);w.editorDrafts=new EditorDrafts(()=>hass);
  w.selectedBoard.bind({entry_id:product==='Note'?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:'flag',product});
  const frame=w.draft.message(),source={id:'previous'};
  note.snapshot={visible:true,bits:frame.bits.flat()};
  w.session={entryId:w.entryId,state:{read_success:true,current:frame}};
  w.draft.load(frame,w.values,source);w.draft.anchor=2;w.draft.caret=4;
  w.player={active:true};w.copyLive();
  assert.equal(w.canCopyLive,false);assert.equal(w.draft.savedBoardSource,source);assert.equal(w.draft.caret,4);
  w.player.active=false;w.copyLive();
  assert.equal(w.error.textContent,'');assert.equal(w.draft.savedBoardSource,null);
  assert.equal(w.draft.anchor,0);assert.equal(w.draft.caret,0);
});

test('Copy Live uses the accepted snapshot, not a visual animation frame or clipboard, with one undo',()=>{
  const w=workspace();w.values=new Set(['Blank','A','Red']);let focused=0;w.input={focus(){focused++;}};
  w.session={state:{read_success:true,current:{version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Red'))}}};
  w.copyLive();assert.equal(w.draft.cells[0],'Red');assert.equal(w.draft.undoStack.length,1);assert.equal(focused,1);
  w.session.state.current.bits[0][0]='A';assert.equal(w.draft.cells[0],'Red');w.draft.history(false);assert.equal(w.draft.cells[0],'Blank');
  w.session.state.read_success=false;w.copyLive();assert.equal(w.draft.cells[0],'Blank');
  w.session.state.last_observed_at='2026-10-20T14:00:00Z';w.copyLive();assert.equal(w.draft.cells[0],'A');
  w.player={active:true};assert.equal(w.canCopyLive,false);
});

test('Escape cancels running preview without changing the draft or selection, including button focus',()=>{
  const w=workspace();w.draft.select(3);w.draft.select(25,true);const before=w.draft.snapshot();let updated=0,prevented=0,stopped=0;
  w.player={active:true};w.stopPreview=()=>{w.player.active=false;stopped++;};w.update=()=>updated++;w.edit=()=>assert.fail('Preview cancellation is not an edit');
  const event={key:'Escape',preventDefault(){prevented++;},stopPropagation(){stopped++;}};
  assert.equal(w.cancelPreviewKey(event),true);assert.equal(updated,1);assert.equal(prevented,1);assert.equal(stopped,2);assert.deepEqual(w.draft.snapshot(),before);
  w.player.active=true;w.key(event);assert.equal(updated,2);assert.deepEqual(w.draft.snapshot(),before);
});

test('An inner dialog or handled/composing Escape keeps keyboard ownership ahead of preview cancellation',()=>{
  for(const mode of ['dialog','handled','composing','idle','other']){
    const w=workspace();w.player={active:mode!=='idle'};w.shadowRoot.querySelector=()=>mode==='dialog'?{}:null;w.stopPreview=()=>assert.fail('Inner interaction owns Escape');
    assert.equal(w.cancelPreviewKey({key:mode==='other'?'Enter':'Escape',defaultPrevented:mode==='handled',isComposing:mode==='composing',preventDefault(){assert.fail('Do not consume');}}),false);
  }
});

test('Actual key routing handles Shift colors, quiet Enter, modified deletion and both redo shortcuts',()=>{
  const w=workspace();assert.equal(key(w,'R',{shiftKey:true}),true);assert.equal(w.draft.cells[0],'Red');
  for(const modifier of ['ctrlKey','altKey','metaKey','shiftKey'])for(const value of ['Backspace','Delete']){const before=w.draft.snapshot();key(w,value,{[modifier]:true});assert.deepEqual(w.draft.snapshot(),before);}
  key(w,'z',{ctrlKey:true});assert.equal(w.draft.cells[0],'Blank');key(w,'Z',{ctrlKey:true,shiftKey:true});assert.equal(w.draft.cells[0],'Red');
  key(w,'z',{ctrlKey:true});key(w,'y',{ctrlKey:true});assert.equal(w.draft.cells[0],'Red');w.draft.select(131);key(w,'Enter');assert.equal(w.draft.caret,131);assert.equal(w.error.textContent,'');
});

test('Production Cut writes exact selection first; failures do not mutate content/selection/history or claim success',()=>{
  for(const size of [1,4]){
    const w=workspace();w.draft.cells.fill('Red');w.draft.select(0);if(size===4)w.draft.select(23,true);const before=w.draft.snapshot();let copied;
    w.copyClipboardEvent({preventDefault(){},clipboardData:{setData(type,text){assert.equal(type,'text/plain');assert.deepEqual(w.draft.snapshot(),before);copied=text;}}},true);
    assert.ok(copied);assert.ok(w.draft.indices().every(i=>w.draft.cells[i]==='Blank'));assert.equal(w.draft.undoStack.length,1);w.draft.history();assert.deepEqual(w.draft.snapshot(),before);
    for(const channel of [undefined,{setData(){throw Error('Synthetic unavailable');}}]){
      const original=w.draft.snapshot(),undo=w.draft.undoStack.length,redo=w.draft.redoStack.length;
      w.copyClipboardEvent({preventDefault(){},clipboardData:channel},true);assert.deepEqual(w.draft.snapshot(),original);assert.equal(w.draft.undoStack.length,undo);assert.equal(w.draft.redoStack.length,redo);assert.equal(w.error.textContent,EDIT_TEXT.clipboardUnavailable);assert.equal(w.copyNotice.textContent,'');
    }
  }
});

test('Production Copy failure leaves board unchanged and clears previous success feedback',()=>{
  const w=workspace();w.draft.fill('Red');const before=w.draft.snapshot();w.copyNotice.textContent='Old success';
  w.copyClipboardEvent({preventDefault(){},clipboardData:{setData(){throw Error('Synthetic blocked');}}});
  assert.equal(w.error.textContent,EDIT_TEXT.clipboardUnavailable);assert.equal(w.copyNotice.textContent,'');assert.deepEqual(w.draft.snapshot(),before);
});

test('Clear returns focus to the editor so immediate keyboard undo restores content and selection',()=>{
  const w=workspace();let focused=0;w.input={focus(){focused++;}};
  w.draft.select(22);w.draft.fill('Red');const before=w.draft.snapshot();w.clearDraft();
  assert.equal(focused,1);assert.equal(w.draft.caret,22);assert.equal(w.draft.cells[22],'Blank');assert.equal(w.copyNotice.textContent,'');
  key(w,'z',{ctrlKey:true});assert.deepEqual(w.draft.snapshot(),before);
});

test('A new failed editing action removes stale success feedback before showing its error',()=>{
  const w=workspace();w.stopPreview=()=>{};w.update=()=>{};w.copyNotice.textContent='Pasted 2 bits at the selected position.';
  Workspace.prototype.edit.call(w,()=>{throw new Error(EDIT_TEXT.pasteOverflow);});
  assert.equal(w.copyNotice.textContent,'');assert.equal(w.error.textContent,EDIT_TEXT.pasteOverflow);
});
