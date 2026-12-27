import test from 'node:test';
import assert from 'node:assert/strict';
import {WorkspaceErrorOverlay} from '../../custom_components/vestahome/frontend/workspace-error.js';

function fixture(){
  const nodes=new Map(),events=new Map(),attributes=new Map(),navigations=[];let creates=0,shows=0,closes=0,focus=0,retries=0;
  const editor={inert:false},root={children:[editor],activeElement:editor,append(node){this.children.push(node);node.isConnected=true;},
    querySelectorAll(selector){assert.equal(selector,'dialog:modal');return this.children.filter(node=>node.modal);}};
  const dialog={isConnected:false,get open(){return !!this.visible;},set open(value){if(value)shows++;this.visible=value;},
    setAttribute:(key,value)=>attributes.set(key,value),addEventListener:(type,handler)=>events.set(type,handler),
    querySelector:key=>{if(!nodes.has(key))nodes.set(key,{focus(){focus++;root.activeElement=this;}});return nodes.get(key);},
    contains(node){return [...nodes.values()].includes(node);},showModal(){assert.fail('Recovery must not block Home Assistant');},
    close(){this.open=false;closes++;},remove(){this.isConnected=false;}};
  const host={isConnected:true,getClientRects:()=>[{}],draft:{cells:['A']},ownerDocument:{defaultView:{open:(...args)=>navigations.push(args)},createElement(){creates++;return dialog;}},shadowRoot:root,toggleAttribute:(key,value)=>value?attributes.set(key,true):attributes.delete(key),removeAttribute:key=>attributes.delete(key)};
  return {host,dialog,events,attributes,nodes,navigations,overlay:new WorkspaceErrorOverlay(host,()=>{retries++;}),counts:()=>({creates,shows,closes,focus,retries})};
}

test('Healthy workspaces materialize no error dialog',()=>{
  const f=fixture();f.overlay.sync(null);assert.equal(f.counts().creates,0);assert.equal(f.attributes.has('workspace-error'),false);
});
test('Setup failure pauses only the workspace with accessible read-only recovery',()=>{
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

test('Checking after a retry preserves editor focus unless the user leaves the panel',()=>{
  for(const leave of [false,true]){
    const f=fixture(),root=f.host.shadowRoot,editor=root.activeElement;
    Object.assign(editor,{isConnected:true,focus(){assert.equal(this.inert,false);root.activeElement=this;}});
    f.overlay.sync('reconnecting');
    f.nodes.get('[data-workspace-retry]').focus();
    f.overlay.sync('reconnecting',true);
    assert.equal(root.activeElement,f.nodes.get('h2'));
    if(leave)root.activeElement=null;
    f.overlay.sync(null);
    assert.equal(root.activeElement,leave?null:editor);
  }
});

test('A retained workspace cannot steal sidebar focus or remove unrelated inert state',()=>{
  const f=fixture(),root=f.host.shadowRoot,disabled={inert:true};
  root.activeElement=null;root.children.push(disabled);
  f.overlay.sync('reconnecting',false,true);
  assert.equal(f.counts().focus,0);assert.equal(root.children[0].inert,true);
  assert.ok(!f.dialog.inert);
  f.overlay.sync(null);
  assert.equal(root.children[0].inert,false);assert.equal(disabled.inert,true);
});

test('A workspace modal releases HA on disconnect and resumes its existing draft once',()=>{
  const f=fixture();let restored=0,dismissed=0;
  const popup=Object.assign(new EventTarget(),{open:true,modal:true,value:'draft',
    close(){this.open=false;this.modal=false;this.dispatchEvent(new Event('close'));},
    showModal(){assert.equal(this.open,false);this.modal=true;this.open=true;restored++;}});
  f.host.shadowRoot.append(popup);
  f.overlay.sync('reconnecting',false,true);
  assert.equal(popup.inert,true);assert.equal(popup.modal,false);assert.equal(popup.open,true);
  f.overlay.sync('reconnecting',true);f.overlay.sync(null);f.overlay.sync(null);
  assert.equal(restored,1);assert.equal(popup.inert,false);assert.equal(popup.value,'draft');
  popup.addEventListener('close',()=>dismissed++);popup.close();assert.equal(dismissed,1);
});

test('Detachment closes the overlay and removes its owned element',()=>{
  const f=fixture();f.overlay.sync('setup_error');f.overlay.dispose();assert.equal(f.dialog.open,false);assert.equal(f.dialog.isConnected,false);assert.equal(f.attributes.has('workspace-error'),false);
});
