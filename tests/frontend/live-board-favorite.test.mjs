import test from 'node:test';
import assert from 'node:assert/strict';
import {VIRTUAL_NOTE_STARTUP_ENTRY_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import {LiveBoardFavorite} from '../../custom_components/vestahome/frontend/live-board-favorite.js';
import {boardIdentityStyles} from '../../custom_components/vestahome/frontend/board-identity.js';

function fixture({favorite=null}={}){
  const before={version:2,revision:'2',baseline:'a'.repeat(64),areas:[],recovery:null,preferred_entry_id:favorite,boards:[{entry_id:'one',name:'One',virtual:true,available:true,appearance:'Black',device_id:null,area_id:null,polling:false},{entry_id:'two',name:'Two',virtual:false,available:true,appearance:'White',device_id:null,area_id:null,polling:false}]};
  const calls=[],attrs={},button={setAttribute:(key,value)=>attrs[key]=value};let release;
  const workspace={isConnected:true,entryId:'one',capabilities:{boards:structuredClone(before.boards),preferred_entry_id:favorite},hass:{connection:{connected:true},user:{id:'synthetic-admin',is_admin:true}},shadowRoot:{querySelector:()=>button}};
  const envelope={boards:before,note:{target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,device_id:'note-device',visible:true,revision:1,profile:{appearance:'Black',area_id:null}}};
  workspace.hass.callWS=async command=>{calls.push(command);return command.action==='read_workspace'?structuredClone(envelope):new Promise(resolve=>release=resolve);};
  const owner=new LiveBoardFavorite(workspace);owner.showFailure=()=>{owner.failures=(owner.failures||0)+1;};
  return {owner,workspace,calls,attrs,before,envelope,complete:(entry='one')=>release({...envelope,boards:{...before,revision:'3',preferred_entry_id:entry}})};
}

test('Main favorite sends only the startup target and reviewed management baseline',async()=>{
  const f=fixture(),draft={retained:true};f.workspace.draft=draft;
  const saving=f.owner.save();await Promise.resolve();await Promise.resolve();
  assert.equal(f.owner.busy,true);assert.equal(f.owner.button.disabled,true);await f.owner.save();assert.equal(f.calls.length,2);
  assert.deepEqual(f.calls[1],{type:'vestahome/board_management',action:'set_startup',settings:JSON.stringify({revision:'2',baseline:'a'.repeat(64),preferred_entry_id:'one'})});
  f.complete();await saving;assert.equal(f.attrs['aria-pressed'],'true');assert.equal(f.workspace.entryId,'one');assert.equal(f.workspace.draft,draft);assert.equal(f.owner.failures,undefined);assert.equal(f.owner.client.uncertain,false);
});

test('A physical Note uses the same startup favorite command and reviewed revision as Flagship',async()=>{
  const f=fixture({favorite:'one'}),physical={entry_id:'two',product:'Note'};
  f.workspace.capabilities={boards:[f.before.boards[0]],note_boards:[physical],preferred_entry_id:'one'};
  f.workspace.notePlayground={active:true,physicalTarget:physical};
  const saving=f.owner.button.onclick();
  await Promise.resolve();await Promise.resolve();
  assert.deepEqual(f.calls.map(call=>call.type),['vestahome/board_management','vestahome/board_management']);
  assert.equal(JSON.parse(f.calls[1].settings).preferred_entry_id,'two');
  f.complete('two');await saving;
  assert.equal(f.attrs['aria-pressed'],'true');
  assert.equal(f.workspace.capabilities.preferred_entry_id,'two');
});

test('Virtual Note and Flagship use one startup preference and a hidden Note cannot save',async()=>{
  const f=fixture({favorite:'one'});
  const note=f.workspace.notePlayground={active:true,canBrowse:true,snapshot:{visible:true}};
  const saving=f.owner.button.onclick();
  await Promise.resolve();await Promise.resolve();
  assert.deepEqual(f.calls.map(call=>call.type),['vestahome/board_management','vestahome/board_management']);
  assert.equal(JSON.parse(f.calls[1].settings).preferred_entry_id,VIRTUAL_NOTE_STARTUP_ENTRY_ID);
  f.complete(VIRTUAL_NOTE_STARTUP_ENTRY_ID);await saving;
  assert.equal(f.attrs['aria-pressed'],'true');
  note.snapshot.visible=false;
  await f.owner.button.onclick();
  assert.equal(f.calls.length,2);
  assert.equal(f.owner.button.disabled,true);
  note.active=false;f.owner.sync();
  assert.equal(f.attrs['aria-pressed'],'false');
});

test('Favorite confirmation requires a selectable target and never replays a missing or hidden target',async()=>{
  for(const virtualNote of [false,true]){
    const f=fixture();
    if(virtualNote)f.workspace.notePlayground={active:true,canBrowse:true,snapshot:{visible:true}};
    const pending=f.owner.save();
    await Promise.resolve();await Promise.resolve();
    if(virtualNote)f.envelope.note=null;
    else f.before.boards[0].visible=false;
    f.complete(virtualNote?VIRTUAL_NOTE_STARTUP_ENTRY_ID:'one');
    await pending;await f.owner.save();
    assert.equal(f.owner.needsReview,true);
    assert.equal(f.attrs['aria-pressed'],'false');
    assert.deepEqual(f.calls.map(command=>command.action),['read_workspace','set_startup']);
  }
});

test('Favorite admission rechecks peer visibility for both products before dispatch',async()=>{
  for(const virtualNote of [false,true]){
    const f=fixture();
    if(virtualNote){
      f.workspace.notePlayground={active:true,canBrowse:true,snapshot:{visible:true}};
      f.envelope.note.visible=false;
    }else f.envelope.boards.boards[0].visible=false;
    await f.owner.save();
    assert.deepEqual(f.calls.map(command=>command.action),['read_workspace']);
    assert.equal(f.owner.needsReview,false);
  }
});

test('A held shared favorite cannot repaint Flagship or a reopened Note after a peer change',async()=>{
  const f=fixture();
  const note=f.workspace.notePlayground={active:true,canBrowse:true,snapshot:{visible:true,revision:1}};
  const saving=f.owner.save();await Promise.resolve();await Promise.resolve();
  assert.equal(f.calls[1].action,'set_startup');
  note.active=false;f.owner.sync();
  note.active=true;note.snapshot={visible:true,revision:3};f.owner.sync();
  f.complete(VIRTUAL_NOTE_STARTUP_ENTRY_ID);await saving;
  assert.equal(note.snapshot.revision,3);
  assert.equal(f.attrs['aria-pressed'],'false');
  assert.equal(f.owner.needsReview,true);
  await f.owner.save();
  assert.equal(f.calls.length,2);
});

test('Already-favorite board is a verified read-only no-op',async()=>{
  const f=fixture({favorite:'one'});await f.owner.save();assert.equal(f.calls.length,1);assert.equal(f.attrs['aria-pressed'],'true');
});

test('Favorite checks admin, connection and target before dispatch and rechecks target after its read',async()=>{
  for(const mode of ['admin','offline','missing']){const f=fixture();if(mode==='admin')f.workspace.hass.user.is_admin=false;if(mode==='offline')f.workspace.hass.connection.connected=false;if(mode==='missing')f.workspace.entryId='missing';await f.owner.save();assert.equal(f.calls.length,0,mode);}
  const f=fixture();let release;f.workspace.hass.callWS=command=>{f.calls.push(command);return new Promise(resolve=>release=resolve);};const saving=f.owner.save();f.workspace.entryId='two';release(f.envelope);await saving;assert.equal(f.calls.length,1);assert.equal(f.owner.failures,undefined);
});

for(const product of ['Flagship','Note'])test(`${product} rejects a held favorite request after leaving and reopening its target`,async()=>{
  const f=fixture(),physical={entry_id:'two',product:'Note'};
  if(product==='Note'){
    f.workspace.capabilities={boards:[f.before.boards[0]],note_boards:[physical]};
    f.workspace.notePlayground={active:true,physicalTarget:physical};
  }
  let release;
  f.workspace.hass.callWS=command=>{
    f.calls.push(command);
    assert.equal(command.action,'read_workspace');
    return new Promise(resolve=>release=resolve);
  };
  const pending=f.owner.save();
  if(product==='Note')f.workspace.notePlayground.active=false;
  else f.workspace.entryId='two';
  f.owner.sync();
  if(product==='Note')f.workspace.notePlayground.active=true;
  else f.workspace.entryId='one';
  f.owner.sync();
  release(f.envelope);await pending;
  assert.equal(f.calls.length,1);
  assert.equal(f.owner.needsReview,false);
  assert.equal(f.attrs['aria-pressed'],'false');
});

test('Reopening a target after dispatch requires a verified favorite read and never repeats the save',async()=>{
  const f=fixture();
  const pending=f.owner.save();
  await Promise.resolve();await Promise.resolve();
  f.workspace.entryId='two';f.owner.sync();
  f.workspace.entryId='one';f.owner.sync();
  f.complete();await pending;
  assert.equal(f.attrs['aria-pressed'],'false');
  assert.equal(f.owner.needsReview,true);
  await f.owner.save();
  assert.deepEqual(f.calls.map(call=>call.action),['read_workspace','set_startup']);
});

test('A held favorite across reconnect can be checked immediately and cannot unlock or repeat the write',async()=>{
  const f=fixture(),check={};
  const sent=f.owner.save();await Promise.resolve();await Promise.resolve();
  f.owner.dialog={close(){},querySelector:()=>check};
  f.owner.disconnect();
  f.workspace.hass.connection={connected:true};
  const held=Promise.withResolvers();
  f.workspace.hass.callWS=command=>{f.calls.push(command);return held.promise;};
  const checking=f.owner.check();
  assert.deepEqual(f.calls.map(command=>command.action),['read_workspace','set_startup','read_workspace']);
  f.complete();await sent;
  assert.equal(f.owner.busy,true);
  assert.equal(f.attrs['aria-pressed'],'false');
  assert.equal(f.owner.needsReview,true);
  held.resolve({...f.envelope,boards:{...f.before,revision:'3',preferred_entry_id:'one'}});await checking;
  assert.equal(f.owner.busy,false);
  assert.equal(f.owner.needsReview,false);
  assert.equal(f.attrs['aria-pressed'],'true');
});

test('A lost favorite reply retains uncertainty and repeated clicks cannot resend',async()=>{
  const f=fixture();f.workspace.hass.callWS=async command=>{f.calls.push(command);if(command.action==='set_startup')throw new Error('synthetic transport loss');return f.envelope;};
  await f.owner.save();await f.owner.save();assert.equal(f.calls.length,2);assert.equal(f.owner.client.uncertain,true);assert.equal(f.owner.failures,1);assert.equal(f.attrs['aria-pressed'],'false');
});

test('Retired favorite reads never save and malformed confirmation never paints a favorite',async()=>{
  const f=fixture();let release;f.workspace.hass.callWS=command=>{f.calls.push(command);return new Promise(resolve=>release=resolve);};const pending=f.owner.save();f.workspace.isConnected=false;f.owner.disconnect();release(f.envelope);await pending;assert.equal(f.calls.length,1);assert.equal(f.owner.failures,undefined);
  const bad=fixture();bad.workspace.hass.callWS=async command=>command.action==='read_workspace'?bad.envelope:{...bad.envelope,boards:{...bad.before,revision:'3',preferred_entry_id:'two'}};await bad.owner.save();assert.equal(bad.owner.failures,1);assert.equal(bad.attrs['aria-pressed'],'false');assert.equal(bad.owner.client.uncertain,true);
});

test('A held favorite preflight cannot open recovery for another admin on the same connection',async()=>{
  const f=fixture();
  let release;
  f.workspace.hass.callWS=command=>{f.calls.push(command);return new Promise(resolve=>release=resolve);};
  const pending=f.owner.save();
  f.workspace.hass={...f.workspace.hass,user:{id:'replacement-admin',is_admin:true}};
  release(f.envelope);
  await pending;
  assert.deepEqual(f.calls.map(call=>call.action),['read_workspace']);
  assert.equal(f.owner.failures,undefined);
  assert.equal(f.owner.client.uncertain,false);
});

test('A dispatched favorite stays bound to its original admin across an actor change',async()=>{
  const f=fixture(),originalAdmin=f.workspace.hass.user;
  const pending=f.owner.save();
  await Promise.resolve();await Promise.resolve();
  f.workspace.hass={...f.workspace.hass,user:{id:'replacement-admin',is_admin:true}};
  f.complete();
  await pending;
  assert.equal(f.owner.needsReview,false);
  assert.equal(f.owner.failures,undefined);
  f.workspace.hass={...f.workspace.hass,user:originalAdmin};
  assert.equal(f.owner.needsReview,true);
  await f.owner.save();
  assert.deepEqual(f.calls.map(call=>call.action),['read_workspace','set_startup']);
});

test('Board type and finish reserve the same left-aligned column',()=>{
  assert.match(boardIdentityStyles,/\.board-identity-details\{flex:0 0 64px;width:64px;white-space:pre-line;text-align:start;/);
});

test('Checking an uncertain favorite reads current settings without replaying a save',async()=>{
  const f=fixture({favorite:'one'});f.owner.client.uncertain=true;f.owner.reviewActors.add(f.workspace.hass.user.id);let closed=0;
  f.owner.dialog={close:()=>closed++,querySelector:()=>({textContent:''})};await f.owner.check();
  assert.equal(f.calls.length,1);assert.equal(f.calls[0].action,'read_workspace');assert.equal(f.owner.client.uncertain,false);assert.equal(closed,1);assert.equal(f.attrs['aria-pressed'],'true');
});

test('Failed favorite review keeps uncertainty and the popup available',async()=>{
  const f=fixture();f.owner.client.uncertain=true;f.owner.reviewActors.add(f.workspace.hass.user.id);f.workspace.hass.callWS=async()=>{throw new Error('synthetic failure');};const feedback={textContent:''};let closed=0;
  f.owner.dialog={close:()=>closed++,querySelector:()=>feedback};await f.owner.check();assert.equal(f.owner.client.uncertain,true);assert.equal(closed,0);assert.match(feedback.textContent,/Check the connection/);
});

test('A pending Board Settings save blocks startup writes and keeps the review open',async()=>{
  const f=fixture(),feedback={textContent:''};
  f.before.recovery={can_finish:true,requested:{preferred_entry_id:null,boards:[]}};
  await f.owner.save();
  assert.deepEqual(f.calls.map(call=>call.action),['read_workspace']);
  assert.equal(f.owner.needsReview,true);
  f.owner.dialog={close:()=>assert.fail('Pending save still needs review'),querySelector:()=>feedback};
  await f.owner.check();
  assert.deepEqual(f.calls.map(call=>call.action),['read_workspace','read_workspace']);
  assert.equal(f.owner.needsReview,true);
  assert.match(feedback.textContent,/pending Board Settings save/);
});
