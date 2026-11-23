import test from 'node:test';
import assert from 'node:assert/strict';
import {LiveBoardFavorite} from '../custom_components/vestahome/frontend/live-board-favorite.js';
import {boardIdentityStyles} from '../custom_components/vestahome/frontend/board-identity.js';

function fixture({favorite=null}={}){
  const before={version:1,revision:'2',preferred_entry_id:favorite,boards:[{entry_id:'one',name:'One',virtual:true,available:true,appearance:'Black'},{entry_id:'two',name:'Two',virtual:false,available:true,appearance:'White'}]};
  const calls=[],attrs={},button={setAttribute:(key,value)=>attrs[key]=value};let release;
  const workspace={isConnected:true,entryId:'one',capabilities:{boards:before.boards,preferred_entry_id:favorite},hass:{connection:{connected:true},user:{is_admin:true}},shadowRoot:{querySelector:()=>button}};
  workspace.hass.callWS=async command=>{calls.push(command);return command.action==='read'?structuredClone(before):new Promise(resolve=>release=resolve);};
  const owner=new LiveBoardFavorite(workspace);owner.showFailure=()=>{owner.failures=(owner.failures||0)+1;};
  return {owner,workspace,calls,attrs,before,complete:()=>release({...before,revision:'3',preferred_entry_id:'one'})};
}

test('Main favorite saves only the startup preference with an exact settings revision and unchanged appearances',async()=>{
  const f=fixture(),draft={retained:true};f.workspace.draft=draft;
  const saving=f.owner.save();await Promise.resolve();await Promise.resolve();
  assert.equal(f.owner.busy,true);assert.equal(f.owner.button.disabled,true);await f.owner.save();assert.equal(f.calls.length,2);
  assert.deepEqual(JSON.parse(f.calls[1].settings),{revision:'2',preferred_entry_id:'one',appearances:[{entry_id:'one',appearance:'Black'},{entry_id:'two',appearance:'White'}]});
  f.complete();await saving;assert.equal(f.attrs['aria-pressed'],'true');assert.equal(f.workspace.entryId,'one');assert.equal(f.workspace.draft,draft);assert.equal(f.owner.failures,undefined);assert.equal(f.owner.client.uncertain,false);
});

test('Already-favorite board is a verified read-only no-op',async()=>{
  const f=fixture({favorite:'one'});await f.owner.save();assert.equal(f.calls.length,1);assert.equal(f.attrs['aria-pressed'],'true');
});

test('Favorite checks admin, connection and target before dispatch and rechecks target after its read',async()=>{
  for(const mode of ['admin','offline','missing']){const f=fixture();if(mode==='admin')f.workspace.hass.user.is_admin=false;if(mode==='offline')f.workspace.hass.connection.connected=false;if(mode==='missing')f.workspace.entryId='missing';await f.owner.save();assert.equal(f.calls.length,0,mode);}
  const f=fixture();let release;f.workspace.hass.callWS=command=>{f.calls.push(command);return new Promise(resolve=>release=resolve);};const saving=f.owner.save();f.workspace.entryId='two';release(f.before);await saving;assert.equal(f.calls.length,1);assert.equal(f.owner.failures,undefined);
});

test('A lost favorite reply retains uncertainty and repeated clicks cannot resend',async()=>{
  const f=fixture();f.workspace.hass.callWS=async command=>{f.calls.push(command);if(command.action==='save')throw new Error('synthetic transport loss');return f.before;};
  await f.owner.save();await f.owner.save();assert.equal(f.calls.length,2);assert.equal(f.owner.client.uncertain,true);assert.equal(f.owner.failures,1);assert.equal(f.attrs['aria-pressed'],'false');
});

test('Retired favorite reads never save and malformed confirmation never paints a favorite',async()=>{
  const f=fixture();let release;f.workspace.hass.callWS=command=>{f.calls.push(command);return new Promise(resolve=>release=resolve);};const pending=f.owner.save();f.workspace.isConnected=false;f.owner.disconnect();release(f.before);await pending;assert.equal(f.calls.length,1);assert.equal(f.owner.failures,undefined);
  const bad=fixture();bad.workspace.hass.callWS=async command=>command.action==='read'?bad.before:{...bad.before,revision:'3',preferred_entry_id:'two'};await bad.owner.save();assert.equal(bad.owner.failures,1);assert.equal(bad.attrs['aria-pressed'],'false');assert.equal(bad.owner.client.uncertain,true);
});

test('Board type and finish reserve the same left-aligned column',()=>{
  assert.match(boardIdentityStyles,/\.board-identity-details\{flex:0 0 64px;width:64px;white-space:pre-line;text-align:start;/);
});

test('Checking an uncertain favorite reads current settings without replaying a save',async()=>{
  const f=fixture({favorite:'one'});f.owner.client.uncertain=true;let closed=0;
  f.owner.dialog={close:()=>closed++,querySelector:()=>({textContent:''})};await f.owner.check();
  assert.equal(f.calls.length,1);assert.equal(f.calls[0].action,'read');assert.equal(f.owner.client.uncertain,false);assert.equal(closed,1);assert.equal(f.attrs['aria-pressed'],'true');
});

test('Failed favorite review keeps uncertainty and the popup available',async()=>{
  const f=fixture();f.owner.client.uncertain=true;f.workspace.hass.callWS=async()=>{throw new Error('synthetic failure');};const feedback={textContent:''};let closed=0;
  f.owner.dialog={close:()=>closed++,querySelector:()=>feedback};await f.owner.check();assert.equal(f.owner.client.uncertain,true);assert.equal(closed,0);assert.match(feedback.textContent,/Check the connection/);
});
