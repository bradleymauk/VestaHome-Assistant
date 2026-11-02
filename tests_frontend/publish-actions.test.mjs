import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {PublishActionsPanel,actionSnapshot} from '../custom_components/vestahome/frontend/publish-actions-panel.js';

const selected=()=>({version:1,registry_id:'registry',entity_id:'script.synthetic'});
const page=()=>({version:1,boards:[{entry_id:'physical',name:'Synthetic',baseline:'a'.repeat(64),selection:null,available:false,outcome:'idle'}],actions:[{...selected(),name:'Synthetic script',available:true}]});
const deferred=()=>{let resolve;const promise=new Promise(done=>resolve=done);return {promise,resolve};};
function panel(){const value=Object.create(PublishActionsPanel.prototype);Object.assign(value,{epoch:0,busy:false,current:null,settings:{dialog:{open:true},pageName:'home-assistant'},workspace:{isConnected:true},feedback:{dataset:{},classList:{toggle(){}},setAttribute(){}},lock(){},draw(){}});return value;}

test('Action snapshot rejects malformed, duplicate and content-bearing metadata',()=>{
  assert.deepEqual(actionSnapshot(page()),page());
  for(const invalid of [null,[],{...page(),message:'private'},{...page(),version:2},{...page(),boards:[...page().boards,...page().boards]}, {...page(),actions:[{...page().actions[0],entity_id:'light.unrelated'}]}, {...page(),actions:[...page().actions,...page().actions]}, {...page(),boards:[{...page().boards[0],outcome:'private error'}]}])assert.throws(()=>actionSnapshot(invalid));
});
test('Closing a page fences a delayed read and clears retained metadata',async()=>{
  const value=panel(),pending=deferred();const read=value.run(()=>pending.promise);value.close();pending.resolve(page());await read;assert.equal(value.current,null);assert.equal(value.busy,false);
});
test('Failed saves are not retried and require a fresh read',async()=>{
  const value=panel();let attempts=0;value.current=page();await value.run(async()=>{attempts++;throw Error('PRIVATE FAILURE');});assert.equal(attempts,1);assert.equal(value.current,null);assert.doesNotMatch(value.feedback.textContent,/PRIVATE FAILURE/);
});
test('A save captures the displayed board baseline and selected registry identity',async()=>{
  const value=panel(),requests=[];value.current=page();value.target=value.current.boards[0];value.choices={value:'registry'};value.workspace.hass={callWS:async request=>{requests.push(request);return page();}};await value.persist();assert.equal(requests.length,1);assert.deepEqual(requests[0],{type:'vestahome/publish_actions',action:'save',entry_id:'physical',baseline:'a'.repeat(64),selection:selected()});
});
test('Clear is an explicit null selection and unavailable actions cannot save',async()=>{
  const value=panel(),requests=[];value.current=page();value.target=value.current.boards[0];value.choices={value:''};value.workspace.hass={callWS:async request=>{requests.push(request);return page();}};await value.persist();assert.equal(requests[0].selection,null);value.current.actions[0].available=false;value.choices.value='registry';await value.persist();assert.equal(requests.length,1);
});
test('The real Settings owner supplies HA-blue navigation, fixed headers, footer and teardown',()=>{
  const source=readFileSync(new URL('../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8'),styles=readFileSync(new URL('../custom_components/vestahome/frontend/tab-theme.js',import.meta.url),'utf8');
  assert.match(source,/settings-tab-home-assistant/);assert.match(source,/this\.actions=new PublishActionsPanel\(this\)/);assert.match(source,/this\.actions\.close\(\)/);assert.match(source,/'home-assistant':\['\[data-action-feedback\]'\]/);assert.match(styles,/\.settings-ha-tab[^\n]*var\(--vh-accent-color\)/);
});
