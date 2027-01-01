import test from 'node:test';
import assert from 'node:assert/strict';
import {SelectedBoardSession,BoardSession} from '../../custom_components/vestahome/frontend/session.js';
import {EditorDrafts} from '../../custom_components/vestahome/frontend/reconnect-draft.js';
import {WorkspaceStartupRecovery} from '../../custom_components/vestahome/frontend/workspace-startup-recovery.js';
import {applyWorkspaceTargets,workspaceTargets,resolveRosterTarget} from '../../custom_components/vestahome/frontend/board-identity.js';
import {VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';

const HTMLElementBefore=globalThis.HTMLElement;
globalThis.HTMLElement??=class {};
const {VestaHomeView}=await import('../../custom_components/vestahome/frontend/board-view.js');
if(HTMLElementBefore===undefined)delete globalThis.HTMLElement;

test('Discovery and reviewed Settings give every native target to one picker and startup resolver',async()=>{
  const view=Object.create(VestaHomeView.prototype);
  const playground={entry_id:'playground',product:'Flagship',virtual:true},note={entry_id:'desk',product:'Note',virtual:false};
  const raw={boards:[playground,note],preferred_entry_id:'desk'};
  const roster=view.capabilities=await new WorkspaceStartupRecovery(view).readInitial({async callWS({type}){
    assert.equal(type,'vestahome/capabilities');return raw;
  }});
  assert.deepEqual(roster,{boards:[playground,note],preferred_entry_id:'desk'});
  assert.deepEqual(workspaceTargets(view),[playground,note]);
  assert.equal(resolveRosterTarget([note,{...note,name:'Duplicate'}],'desk'),undefined);
  assert.equal(resolveRosterTarget([playground,note],'same',null,()=> 'same'),undefined);
  assert.equal(resolveRosterTarget(roster.boards),note);
  assert.equal(resolveRosterTarget(roster.boards,'playground'),playground);
  assert.equal(resolveRosterTarget(roster.boards,'unknown'),undefined);
  const settings={boards:[{...note,available:true},{...playground,available:true}],preferred_entry_id:'desk'};
  assert.deepEqual(applyWorkspaceTargets(view,settings),{boards:[note,playground],preferred_entry_id:'desk'});
  settings.boards[0].visible=false;
  applyWorkspaceTargets(view,settings);
  assert.deepEqual(workspaceTargets(view),[playground]);
  assert.equal(resolveRosterTarget(view.capabilities.boards,'desk'),undefined);
  assert.deepEqual(resolveRosterTarget(view.capabilities.boards),playground);
});

test('Discovery refuses conflicting, oversized or malformed native rosters before selection',async()=>{
  const startup=new WorkspaceStartupRecovery({});
  const first={entry_id:'one',product:'Flagship'};
  for(const boards of [{},[first,{entry_id:'one',product:'Note'}],[{entry_id:'other'}],
    [{entry_id:'other',product:'Note',virtual:true}],[{entry_id:'other',product:'Unknown'}],
    [{entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,product:'Note'}],[{entry_id:VIRTUAL_NOTE_STARTUP_ENTRY_ID,product:'Note'}],
    Array.from({length:257},(_,i)=>({entry_id:String(i),product:'Note'}))]){
    await assert.rejects(startup.readInitial({async callWS(){return {boards};}}));
  }
});

test('HA workspace opens virtual Note only for a visible shared startup preference',async()=>{
  const prior=Object.getOwnPropertyDescriptor(globalThis,'location');
  globalThis.location={search:''};
  try{
    for(const [preferred,expected,visible=true] of [
      [null,'playground'],['playground','playground'],
      [VIRTUAL_NOTE_STARTUP_ENTRY_ID,'virtual Note'],
      [VIRTUAL_NOTE_STARTUP_ENTRY_ID,'playground',false],
    ]){
      const selected=[],requests=[];
      const view=Object.create(VestaHomeView.prototype);
      view._hass={connection:{connected:true},user:{id:'synthetic',is_admin:true},async callWS(request){
        requests.push(request.entry_id);
        return {target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:0,visible,
          frame:{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))}};
      }};
      view.notePlayground={available:true,active:false,values:new Set(['Blank'])};
      Object.defineProperty(view,'isConnected',{value:true});
      view.hasAttribute=name=>name==='workspace';
      view.loadGeneration=0;view.draft={};view.session={ready:true};
      view.build=view.update=view.updateLiveBoardAction=view.applyBoardAppearance=view.startCurrentMotion=view.settingsLinkHandler=view.syncBoardHeading=()=>{};
      view.nativeRoomRefresh={refresh:async()=>{}};view.initialRoomSetup={check(){}};
      view.metadataWatch={resume(){}};
      view.connectStartupBoard=async entry=>selected.push(entry.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID?'virtual Note':entry.entry_id);
      await view.load({boards:[{entry_id:'playground',virtual:true}],preferred_entry_id:preferred,logical_values:['Blank']});
      assert.deepEqual(selected,[expected]);
      assert.deepEqual(requests,preferred===VIRTUAL_NOTE_STARTUP_ENTRY_ID?[VIRTUAL_NOTE_WORKSPACE_TARGET_ID]:[]);
    }
  }finally{
    if(prior)Object.defineProperty(globalThis,'location',prior);
    else delete globalThis.location;
  }
});

for(const product of ['Flagship','Note'])test(`${product} startup preference and return ignore the retired stream`,async()=>{
  const first={entry_id:'startup',product},alternate={entry_id:'alternate',product};
  const capabilities={preferred_entry_id:first.entry_id,boards:[first,alternate],
    has_hidden_boards:true};
  assert.equal(resolveRosterTarget(capabilities.boards,capabilities.preferred_entry_id),first);
  assert.equal(resolveRosterTarget(capabilities.boards,'hidden'),undefined);

  const openings=[];
  const connection={connected:true,addEventListener(){},removeEventListener(){},subscribeMessage(callback,request){
    const opening={callback,request,closed:false};openings.push(opening);
    return Promise.resolve(()=>{opening.closed=true;});
  }};
  const hass={connection,user:{id:'synthetic',is_admin:true}};
  const adopted=[];
  const session=new BoardSession(()=>{if(session.ready)adopted.push(session.state.current.bits[0][0]);});
  const values=new Set(['A','B','C']);
  const connect=target=>session.connect(hass,target.entry_id,values,{product});
  const event=letter=>({sequence:1,state:{current:{version:1,rows:product==='Note'?3:6,columns:product==='Note'?15:22,
    bits:Array.from({length:product==='Note'?3:6},()=>Array(product==='Note'?15:22).fill(letter))},
    read_success:true,stale:false,publish_status:'idle',readback_status:'idle'}});
  try{
    await connect(first);await connect(alternate);
    openings[1].callback(event('B'));
    await connect(first);
    openings[0].callback(event('A'));openings[1].callback(event('B'));
    assert.equal(session.ready,false);
    openings[2].callback(event('C'));
    assert.deepEqual(adopted,['B','C']);
    assert.deepEqual(openings.map(row=>row.request.entry_id),['startup','alternate','startup']);
  }finally{session.disconnect();}
  assert.ok(openings.every(row=>row.closed));
});

test('Physical Note workspace reopens its favorite while the previous Current reply is held',async()=>{
  const requests=[];
  const connection={connected:true,addEventListener(){},removeEventListener(){},
    async subscribeMessage(callback,request){
      const {promise,resolve}=Promise.withResolvers();
      requests.push({request,resolve});
      callback({sequence:1,state:await promise});
      return ()=>{};
    }};
  const hass={connection,user:{id:'synthetic',is_admin:true}};
  const capabilities={glyphs:{},logical_values:['Blank','A','B','C']};
  const workspace={capabilities,values:new Set(capabilities.logical_values),_hass:hass,update(){},editorDrafts:new EditorDrafts(()=>hass),
    session:new BoardSession(()=>selection.observe())};
  const selection=new SelectedBoardSession(workspace);
  const frame=letter=>({publish_status:'idle',readback_status:'idle',read_success:true,stale:false,current:{version:1,rows:3,columns:15,
    bits:Array.from({length:3},()=>Array(15).fill(letter))}});
  const open=id=>{selection.bind({entry_id:id,product:'Note',appearance:'Black'});return selection.connect();};
  const initial=open('startup');
  selection.release();
  const alternate=open('alternate');requests[1].resolve(frame('B'));assert.equal(await alternate,true);
  assert.equal(selection.currentFrame.bits[0][0],'B');
  selection.release();
  const reopened=open('startup');
  requests[0].resolve(frame('A'));assert.equal(await initial,false);
  assert.equal(selection.currentFrame,null);
  requests[2].resolve(frame('C'));assert.equal(await reopened,true);
  assert.equal(selection.currentFrame.bits[0][0],'C');
  assert.deepEqual(requests.map(value=>value.request.entry_id),['startup','alternate','startup']);
  selection.release();
});
