import test from 'node:test';
import assert from 'node:assert/strict';
import {BoardSession} from '../../custom_components/vestahome/frontend/session.js';
import {NotePlayground} from '../../custom_components/vestahome/frontend/note-playground.js';
import {VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';

const HTMLElementBefore=globalThis.HTMLElement;
globalThis.HTMLElement??=class {};
const {VestaHomeView}=await import('../../custom_components/vestahome/frontend/board-view.js');
if(HTMLElementBefore===undefined)delete globalThis.HTMLElement;

test('Implicit workspace selection prefers a physical Note over a virtual Flagship without overriding explicit targets',()=>{
  const view=Object.create(VestaHomeView.prototype);
  const playground={entry_id:'playground',virtual:true},note={entry_id:'desk',product:'Note',virtual:false};
  const roster={boards:[playground],note_boards:[note]};
  view.hasAttribute=name=>name==='workspace';
  assert.equal(view.resolveStartupTarget(roster),note);
  assert.equal(view.resolveStartupTarget(roster,'playground'),playground);
  assert.equal(view.resolveStartupTarget(roster,'unknown'),undefined);
  note.visible=false;
  assert.equal(view.resolveStartupTarget(roster),playground);
  note.visible=true;view.hasAttribute=()=>false;
  assert.equal(view.resolveStartupTarget(roster),playground);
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
      view.openNotePlayground=async()=>{view.notePlayground.active=true;selected.push('virtual Note');};
      view.connectStartupBoard=async entry=>selected.push(entry.entry_id);
      await view.load({boards:[{entry_id:'playground',virtual:true}],note_boards:[],preferred_entry_id:preferred,logical_values:['Blank']});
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
  const capabilities={preferred_entry_id:first.entry_id,boards:product==='Flagship'?[first,alternate]:[],
    note_boards:product==='Note'?[first,alternate]:[],has_hidden_boards:true};
  const resolve=VestaHomeView.prototype.resolveStartupTarget.bind({hasAttribute:name=>name==='workspace'});
  assert.equal(resolve(capabilities,capabilities.preferred_entry_id),first);
  assert.equal(resolve(capabilities,'hidden'),undefined);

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
  const editor=new NotePlayground({glyphs:{},logical_values:['Blank','A','B','C']},()=>hass,()=>{});
  const frame=letter=>({publish_status:'idle',readback_status:'idle',read_success:true,stale:false,current:{version:1,rows:3,columns:15,
    bits:Array.from({length:3},()=>Array(15).fill(letter))}});
  const open=id=>{editor.selectTarget({entry_id:id,appearance:'Black'});return editor.open();};
  const initial=open('startup');
  editor.close();
  const alternate=open('alternate');requests[1].resolve(frame('B'));assert.equal(await alternate,true);
  assert.equal(editor.visibleSnapshot.bits[0],'B');
  editor.close();
  const reopened=open('startup');
  requests[0].resolve(frame('A'));assert.equal(await initial,false);
  assert.equal(editor.visibleSnapshot,null);
  requests[2].resolve(frame('C'));assert.equal(await reopened,true);
  assert.equal(editor.visibleSnapshot.bits[0],'C');
  assert.deepEqual(requests.map(value=>value.request.entry_id),['startup','alternate','startup']);
  editor.close();
});
