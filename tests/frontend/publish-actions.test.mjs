import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {PublishActionsPanel,actionSnapshot,ACTION_TEXT} from '../../custom_components/vestahome/frontend/publish-actions-panel.js';
import {publishActionCard} from '../../custom_components/vestahome/frontend/publish-action-cards.js';
import {PublishActionPicker} from '../../custom_components/vestahome/frontend/publish-action-picker.js';
import {withRecordDom} from './record-test-dom.mjs';

const selected=()=>({version:1,registry_id:'registry',entity_id:'script.synthetic'});
const page=()=>({version:1,boards:[{entry_id:'physical',name:'Synthetic',baseline:'a'.repeat(64),selection:null,available:false,outcome:'idle'}],actions:[{...selected(),name:'Synthetic script',available:true}]});
const deferred=()=>{let resolve;const promise=new Promise(done=>resolve=done);return {promise,resolve};};
function panel(){const value=Object.create(PublishActionsPanel.prototype);Object.assign(value,{epoch:0,busy:false,current:null,settings:{dialog:{open:true},pageName:'home-assistant'},workspace:{isConnected:true},feedback:{dataset:{},classList:{toggle(){}},setAttribute(){}},lock(){},draw(){}});return value;}

test('Action snapshot rejects malformed, duplicate and content-bearing metadata',()=>{
  assert.deepEqual(actionSnapshot(page()),page());
  for(const invalid of [null,[],{...page(),message:'private'},{...page(),version:2},{...page(),boards:[...page().boards,...page().boards]}, {...page(),actions:[{...page().actions[0],entity_id:'light.unrelated'}]}, {...page(),actions:[...page().actions,...page().actions]}, {...page(),boards:[{...page().boards[0],outcome:'private error'}]}])assert.throws(()=>actionSnapshot(invalid));
});

test('Publish-action subtitle is indented, separated, and includes Playground targets',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/publish-actions-panel.js',import.meta.url),'utf8');
  const settings=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  const styles=readFileSync(new URL('../../custom_components/vestahome/frontend/styles.js',import.meta.url),'utf8');
  assert.match(source,/each Vestaboard or Playground/);assert.doesNotMatch(source,/No physical Vestaboards/);
  assert.doesNotMatch(source,/publish-actions-subtitle|replaceChildren\(help,divider\)/);
  assert.match(settings,/<p class="settings-subtitle">\$\{ACTION_TEXT.help\}<\/p><hr class="settings-section-divider"><div data-publish-actions>/);
  assert.match(styles,/--settings-title-subtitle-gap:6px/);
  assert.match(styles,/\.settings-section-heading\{[^\n]*margin:0 0 var\(--settings-title-subtitle-gap\)/);
  assert.match(styles,/\.settings-page-header>\.settings-subtitle\{[^\n]*color:var\(--vh-text-secondary\)/);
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

test('Per-board cards indent the selected script, distinguish running state, and keep an explicit attach action',()=>withRecordDom(()=>{
  const target={...page().boards[0],selection:selected(),available:true},action={...page().actions[0],state:'running'};let picked=null;
  const card=publishActionCard(target,[action],{text:ACTION_TEXT,choose:row=>picked=row,inspect(){}});
  assert.equal(card.querySelector('.publish-action-state').getAttribute('aria-label'),'Running');
  assert.equal(card.querySelector('.publish-action-name').href,'/vestahome?more-info-entity-id=script.synthetic');
  card.querySelector('.primary').click();assert.equal(picked,target);
  const empty=publishActionCard(page().boards[0],[],{text:ACTION_TEXT,choose(){},inspect(){}});
  assert.equal(empty.querySelector('button').dataset.buttonFamily,'Primary');
  assert.equal(empty.querySelector('button').textContent,'attach script');
  const styles=readFileSync(new URL('../../custom_components/vestahome/frontend/styles.js',import.meta.url),'utf8');
  assert.match(styles,/\.publish-action-card-content\{[^\n]*padding:16px 20px 16px 83px/);
}));

test('State metadata is optional for an older server, but new values have a closed shape',()=>{
  const value=page();value.actions[0].state='ready';assert.equal(actionSnapshot(value).actions[0].state,'ready');
  value.actions[0].state='PRIVATE';assert.throws(()=>actionSnapshot(value));
  for(const state of [['ready'],'enabled',null]){value.actions[0].state=state;assert.throws(()=>actionSnapshot(value));}
});

test('Picker browses and searches only scripts; stale popup cannot save',()=>withRecordDom(()=>{
  const owner=panel();owner.current=page();owner.current.actions.push({version:1,registry_id:'automation',entity_id:'automation.synthetic',name:'Synthetic automation',available:true,state:'enabled'});
  const picker=Object.create(PublishActionPicker.prototype);Object.assign(picker,{owner,current:owner.current,epoch:0,target:owner.current.boards[0],search:{value:''},choices:document.createElement('select'),list:document.createElement('div'),buttons:[],metadata:null,empty:{},confirm:{},key:'registry',close(){this.closed=true;}});
  picker.options();assert.equal(picker.choices.options.length,1);assert.equal(picker.choices.options[0].textContent,'Synthetic script');assert.equal(picker.confirm.disabled,false);
  picker.search.value='script.synthetic';picker.options();assert.equal(picker.choices.options.length,1);
  picker.search.value='missing';picker.options();assert.equal(picker.confirm.disabled,true);
  let writes=0;owner.persist=()=>writes++;owner.current=page();picker.commit('registry');assert.equal(writes,0);assert.equal(picker.closed,true);
}));

test('Automation catalogs and save attempts are rejected while retained assignments remain clearable',async()=>{
  const value=page(),automation={...selected(),registry_id:'old',entity_id:'automation.synthetic'};
  assert.throws(()=>actionSnapshot({...value,actions:[{...automation,name:'Old',available:true}]}));
  value.boards[0].selection=automation;assert.deepEqual(actionSnapshot(value).boards[0].selection,automation);
  const owner=panel(),requests=[];owner.current=value;owner.workspace.hass={callWS:async request=>{requests.push(request);return page();}};
  owner.current.actions.push({...automation,name:'Old',available:true});await owner.persist(value.boards[0],'old');assert.equal(requests.length,0);
  await owner.persist(value.boards[0],'');assert.equal(requests.length,1);assert.equal(requests[0].selection,null);
});

test('Inspect opens native HA entity information without calling a service or saving',()=>{
  const value=panel();value.current=page();const target=value.current.boards[0],action=value.current.actions[0];target.selection=selected();target.available=true;
  let closed=0,event;value.settings.dialog.close=()=>closed++;value.workspace.dispatchEvent=message=>event=message;
  value.inspect(target,action);assert.equal(closed,1);assert.equal(event.type,'hass-more-info');assert.deepEqual(event.detail,{entityId:'script.synthetic'});assert.equal(event.composed,true);
});
test('The real Settings owner supplies HA-blue navigation, fixed headers, footer and teardown',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8'),styles=readFileSync(new URL('../../custom_components/vestahome/frontend/tab-theme.js',import.meta.url),'utf8');
  assert.match(source,/settings-tab-home-assistant/);assert.match(source,/this\.actions=new PublishActionsPanel\(this\)/);assert.match(source,/this\.actions\.close\(\)/);assert.match(source,/'home-assistant':\['\[data-action-feedback\]'\]/);assert.match(styles,/#settings-tab-home-assistant[^\n]*background:var\(--vh-accent-color\)[^\n]*color:var\(--vh-text-on-accent\)/);
});
