import test from 'node:test';
import assert from 'node:assert/strict';
import {WorkspaceErrorOverlay} from '../../custom_components/vestahome/frontend/workspace-error.js';

function fixture(){
  const nodes=new Map(),events=new Map(),attributes=new Map(),navigations=[];let creates=0,shows=0,closes=0,focus=0,retries=0;
  const dialog={isConnected:false,open:false,setAttribute:(key,value)=>attributes.set(key,value),addEventListener:(type,handler)=>events.set(type,handler),querySelector:key=>{if(!nodes.has(key))nodes.set(key,{focus(){focus++;}});return nodes.get(key);},showModal(){this.open=true;shows++;},close(){this.open=false;closes++;},remove(){this.isConnected=false;}};
  const host={isConnected:true,draft:{cells:['A']},ownerDocument:{defaultView:{open:(...args)=>navigations.push(args)},createElement(){creates++;return dialog;}},shadowRoot:{append(node){node.isConnected=true;}},toggleAttribute:(key,value)=>value?attributes.set(key,true):attributes.delete(key),removeAttribute:key=>attributes.delete(key)};
  return {host,dialog,events,attributes,nodes,navigations,overlay:new WorkspaceErrorOverlay(host,()=>{retries++;}),counts:()=>({creates,shows,closes,focus,retries})};
}

test('Healthy workspaces materialize no error dialog',()=>{
  const f=fixture();f.overlay.sync(null);assert.equal(f.counts().creates,0);assert.equal(f.attributes.has('workspace-error'),false);
});
test('Setup failure owns one blocking accessible dialog with local read-only recovery',()=>{
  const f=fixture(),draft=f.host.draft;f.overlay.sync('setup_error');
  assert.equal(f.dialog.open,true);assert.equal(f.attributes.get('role'),'alertdialog');assert.equal(f.attributes.get('workspace-error'),true);
  assert.equal(f.nodes.get('h2').textContent,'VestaHome Assistant could not start');
  f.nodes.get('[data-workspace-retry]').onclick();assert.equal(f.counts().retries,1);assert.equal(f.host.draft,draft);
  f.nodes.get('[data-open-logs]').onclick();f.nodes.get('[data-open-integration]').onclick();
  assert.deepEqual(f.navigations,[['/config/logs?filter=vestahome','_blank','noopener'],['/config/integrations/integration/vestahome','_blank','noopener']]);
  let prevented=false;f.events.get('cancel')({preventDefault(){prevented=true;}});assert.equal(prevented,true);
  f.overlay.sync('setup_error',true);assert.equal(f.nodes.get('[data-workspace-retry]').disabled,true);assert.equal(f.counts().shows,1);assert.equal(f.counts().focus,1);
  f.overlay.sync(null);assert.equal(f.dialog.open,false);assert.equal(f.attributes.has('workspace-error'),false);assert.equal(f.host.draft,draft);
});
test('Setup retry and unconfigured guidance remain distinct and contain no supplied error text',()=>{
  const f=fixture();f.overlay.sync('setup_retry');assert.match(f.nodes.get('h2').textContent,/waiting/);
  f.overlay.sync('reconnecting');assert.equal(f.nodes.get('h2').textContent,'Reconnecting to VestaHome');assert.equal(f.nodes.get('[data-workspace-retry]').textContent,'Reconnect');
  f.overlay.sync('not_configured');assert.equal(f.nodes.get('[data-log-help]').hidden,true);assert.match(f.nodes.get('#workspace-error-help').textContent,/Add a Vestaboard/);
  f.overlay.sync('<private payload>');assert.equal(f.nodes.get('h2').textContent.includes('private'),false);assert.equal(f.nodes.get('[data-log-help]').hidden,false);
});
test('Transport loss presents one reconnecting card and retains the draft through recovery',()=>{
  const f=fixture(),connection=new EventTarget(),draft=f.host.draft;
  connection.connected=true;
  f.host._hass={connection};f.host.notePlayground={active:true};
  f.host.capabilities={note_boards:[{entry_id:'synthetic'}]};f.host.session={reconnecting:false};
  const sync=()=>f.overlay.syncWorkspace(sync);
  sync();assert.equal(f.dialog.open,false);
  connection.connected=false;connection.dispatchEvent(new Event('disconnected'));
  assert.equal(f.dialog.open,true);assert.equal(f.attributes.has('workspace-reconnecting'),true);
  assert.equal(f.nodes.get('[data-workspace-retry]').hidden,true);
  assert.equal(f.nodes.get('[data-open-integration]').hidden,true);
  connection.connected=true;connection.dispatchEvent(new Event('ready'));
  assert.equal(f.dialog.open,false);assert.equal(f.host.draft,draft);assert.equal(f.counts().retries,0);
  f.overlay.dispose();connection.dispatchEvent(new Event('disconnected'));
  assert.equal(f.counts().shows,1);
});

test('Detachment closes the overlay and removes its owned element',()=>{
  const f=fixture();f.overlay.sync('setup_error');f.overlay.dispose();assert.equal(f.dialog.open,false);assert.equal(f.dialog.isConnected,false);assert.equal(f.attributes.has('workspace-error'),false);
});
