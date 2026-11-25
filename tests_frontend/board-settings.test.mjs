import test from 'node:test';
import assert from 'node:assert/strict';
import {BoardSettingsClient,boardSettingsSnapshot} from '../custom_components/vestahome/frontend/board-settings-client.js';
import {BoardSettingsPanel} from '../custom_components/vestahome/frontend/board-settings-panel.js';
import {UI_LABELS} from '../custom_components/vestahome/frontend/board-labels.js';
import {readFileSync} from 'node:fs';

const row=(id='board-a',appearance='Black')=>({entry_id:id,name:'Synthetic '+id,virtual:false,available:true,appearance});
const snapshot=(extra={})=>({version:1,revision:'0',preferred_entry_id:null,boards:[row()],...extra});
const draft=()=>({revision:'0',preferred_entry_id:'board-a',appearances:[{entry_id:'board-a',appearance:'White'}]});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};

test('Every referenced shared Boards label is present in the authenticated label set',()=>{
  const source=readFileSync(new URL('../custom_components/vestahome/frontend/board-settings-panel.js',import.meta.url),'utf8');
  for(const [,name] of source.matchAll(/UI_LABELS\.([A-Za-z]+)/g))assert.equal(typeof UI_LABELS[name],'string',name);
  assert.equal(UI_LABELS.StartupBoard,'Set as startup default');
});

test('Board-settings replies strictly admit bounded metadata, exact revisions, and nullable legacy appearance',()=>{
  assert.ok(Object.isFrozen(boardSettingsSnapshot(snapshot())));
  assert.ok(Object.isFrozen(boardSettingsSnapshot(snapshot()).boards[0]));
  assert.equal(boardSettingsSnapshot(snapshot({boards:[row('board-a',null)]})).boards[0].appearance,null);
  assert.equal(boardSettingsSnapshot(snapshot({boards:[{...row(),name:'😀'.repeat(256)}]})).boards[0].name.length,512);
  for(const value of [null,[],snapshot({revision:0}),snapshot({revision:'01'}),snapshot({revision:'9223372036854775808'}),snapshot({version:2}),snapshot({api_key:'synthetic'}),snapshot({preferred_entry_id:'../bad'}),snapshot({boards:[row(),row()]}),snapshot({boards:[{...row(),available:1}]}),snapshot({boards:[{...row(),name:'😀'.repeat(257)}]}),snapshot({boards:[row('board-a','white')]})])assert.throws(()=>boardSettingsSnapshot(value));
});

test('Save captures one immutable JSON draft, refuses concurrent work, and never replays after lost reply',async()=>{
  const wait=deferred(),calls=[],hass={connection:{},callWS:async command=>{calls.push(command);return wait.promise;}},client=new BoardSettingsClient(()=>hass),value=draft();
  const pending=client.save(value);value.appearances[0].appearance='Black';
  assert.equal(JSON.parse(calls[0].settings).appearances[0].appearance,'White');
  await assert.rejects(client.save(draft()));assert.equal(calls.length,1);
  wait.reject(new Error('synthetic private endpoint'));await assert.rejects(pending,/not confirmed/);
  assert.equal(client.uncertain,true);await assert.rejects(client.save(draft()));assert.equal(calls.length,1);
  hass.callWS=async()=>snapshot({revision:'1'});await client.read();assert.equal(client.uncertain,false);
});

test('Malformed success replies and replaced connections cannot falsely clear an unconfirmed Save',async()=>{
  for(const mode of ['invalid','connection','closed']){
    const wait=deferred();let hass={connection:{},callWS:()=>wait.promise};const client=new BoardSettingsClient(()=>hass),pending=client.save(draft());
    if(mode==='connection')hass={connection:{}};if(mode==='closed')client.invalidate();
    wait.resolve(mode==='invalid'?snapshot({api_key:'synthetic'}):snapshot({revision:'1'}));await assert.rejects(pending);
    assert.equal(client.uncertain,true);await assert.rejects(client.save(draft()));
  }
});

test('Known before-write refusals are redacted and read-only refresh never writes',async()=>{
  const calls=[],hass={connection:{},callWS:async command=>{calls.push(command);if(command.action==='save')throw {code:'stale_board_settings',message:'synthetic private detail'};return snapshot();}};
  const client=new BoardSettingsClient(()=>hass);await assert.rejects(client.save(draft()),error=>error.code==='stale_board_settings'&&!error.message.includes('private'));
  assert.equal(client.uncertain,false);await client.read();assert.deepEqual(calls.map(command=>command.action),['save','read']);
  hass.callWS=async()=>{throw {code:'private-key-value'};};await assert.rejects(client.read(),error=>error.code==='settings_unavailable');
});

function fixture(){
  const nodes=new Map();for(const selector of ['[data-board-rows]','[data-preferred]','[data-board-error]','[data-board-status]','[data-board-save]','[data-board-refresh]','[data-board-missing-default]'])nodes.set(selector,{textContent:'',value:'',replaceChildren(...children){this.children=children;},querySelector(){return null;}});
  const value=Object.create(BoardSettingsPanel.prototype);value.generation=0;value.busy=false;value.snapshot=null;value.inputs=new Map();value.q=selector=>nodes.get(selector);
  value.host={querySelectorAll:()=>[]};
  value.workspace={isConnected:true,hass:{connection:{}},entryId:'board-a',draft:{cells:['A']},capabilities:{display:{}},libraryPanel:{renderer(){}},update(){},renderPreview(){},applyBoardAppearance(){},stopPreview(){},stopCurrentMotion(){},startCurrentMotion(){}};
  value.settings={dialog:{open:true},current:{finish:'White'}};return {value,nodes};
}

test('Settings uses the actual native area icon instead of inferring Kitchen artwork from its name',()=>dom(()=>{
  const {value,nodes}=fixture();value.client={uncertain:false};
  value.snapshot=snapshot({areas:[{area_id:'kitchen',name:'Kitchen'}],boards:[{...row(),area_id:'kitchen'}]});
  value.inputs.set('board-a',{value:'Black'});value.workspace.hass.areas={kitchen:{name:'Kitchen',icon:'mdi:countertop-outline'}};
  value.thumbnail=()=>document.createElement('div');value.draw();
  const card=nodes.get('[data-board-rows]').children[0],location=card.children[0].children[1];
  assert.equal(location.children[0].icon,'mdi:countertop-outline');assert.equal(location.children[1].textContent,'Kitchen');
}));
function dom(callback){
  const saved=new Map(['document','Option'].map(name=>[name,Object.getOwnPropertyDescriptor(globalThis,name)]));
  const node=()=>({children:[],dataset:{},classList:{add(){}},append(...children){this.children.push(...children);},insertBefore(child,before){this.children.splice(this.children.indexOf(before),0,child);},setAttribute(name,value){this[name]=value;},addEventListener(){},querySelector(){return null;},querySelectorAll(){return [];},showModal(){this.open=true;},close(){this.open=false;},remove(){},focus(){}});
  globalThis.document={createElement:()=>({...node(),replaceChildren(...children){this.children=[...children];}})};globalThis.Option=class{constructor(text,value){this.textContent=text;this.value=value;}};
  const restore=()=>{for(const [name,descriptor] of saved){if(descriptor)Object.defineProperty(globalThis,name,descriptor);else delete globalThis[name];}};
  try{const result=callback();if(result?.then)return result.finally(restore);restore();return result;}catch(error){restore();throw error;}
}

test('Boards render names as text, keep each appearance, and retain unavailable defaults without publishing',()=>dom(()=>{
  const {value,nodes}=fixture(),before=structuredClone(value.workspace.draft);value.client={uncertain:false};
  value.adopt(boardSettingsSnapshot(snapshot({preferred_entry_id:'removed-board',boards:[{...row('board-a',null),name:'<img src=synthetic>'}, {...row('board-b','Black'),available:false}]})));
  assert.equal(value.inputs.get('board-a').value,'White');assert.equal(value.inputs.get('board-b').value,'Black');
  assert.equal(nodes.get('[data-preferred]').value,'removed-board');assert.equal(nodes.get('[data-board-rows]').children[0].children[0].children[0].textContent,'<img src=synthetic>');
  assert.equal(value.workspace.entryId,'board-a');assert.deepEqual(value.workspace.draft,before);
}));

test('Playground uses the same card and star draft as a physical board, with cancellable modal appearance edits',()=>dom(()=>{
  const {value,nodes}=fixture();let saves=0;value.client={uncertain:false,save(){saves++;}};
  value.adopt(boardSettingsSnapshot(snapshot({boards:[{...row('virtual','Black'),virtual:true},row('physical','White')]})));
  let rows=nodes.get('[data-board-rows]').children;
  assert.equal(rows[0].className,rows[1].className);assert.equal(rows[0].children[2].children.length,2);assert.equal(rows[1].children[2].children[2].textContent,'Automatic Reads:\noff');
  rows[0].children[2].children[1].onclick();assert.equal(nodes.get('[data-preferred]').value,'virtual');assert.equal(saves,0);
  rows=nodes.get('[data-board-rows]').children;assert.equal(rows[0].children[2].children[1]['aria-pressed'],'true');
  rows[0].children[2].children[0].onclick();assert.equal(value.editing,'virtual');
  value.inputs.get('virtual').value='White';value.cancelEditor();assert.equal(value.inputs.get('virtual').value,'Black');assert.equal(value.editing,null);assert.equal(saves,0);
  rows=nodes.get('[data-board-rows]').children;rows[0].children[2].children[1].onclick();assert.equal(nodes.get('[data-preferred]').value,'');
}));

test('Cancel/close invalidates pending adoption and never calls Save or changes active selection',()=>{
  const {value}=fixture();let invalidated=0;value.client={invalidate(){invalidated++;},save(){assert.fail('Cancel must not Save');}};
  value.snapshot=snapshot();value.inputs.set('board-a',{value:'White'});value.close();
  assert.equal(invalidated,1);assert.equal(value.snapshot,null);assert.equal(value.inputs.size,0);assert.equal(value.workspace.entryId,'board-a');
});

test('Refresh refuses to discard an unsubmitted board draft',async()=>{
  const {value,nodes}=fixture();value.snapshot=boardSettingsSnapshot(snapshot());value.inputs.set('board-a',{value:'White'});nodes.get('[data-preferred]').value='board-a';
  const before=value.snapshot;value.client={uncertain:false,read(){assert.fail('Dirty refresh must not issue a read');}};
  await value.open();assert.equal(value.snapshot,before);assert.equal(value.inputs.get('board-a').value,'White');assert.equal(nodes.get('[data-board-refresh]').disabled,true);
});

test('Unknown Save preserves drafts, blocks another Save, and explicit Refresh admits authoritative metadata',async()=>{
  const {value,nodes}=fixture();value.snapshot=boardSettingsSnapshot(snapshot());value.inputs.set('board-a',{value:'White'});nodes.get('[data-preferred]').value='board-a';
  let saves=0;value.client={uncertain:false,async save(){saves++;this.uncertain=true;throw new Error('synthetic');}};
  await value.save();assert.equal(saves,1);assert.equal(nodes.get('[data-board-save]').disabled,true);assert.equal(value.inputs.get('board-a').value,'White');
  await value.save();assert.equal(saves,1);assert.match(nodes.get('[data-board-error]').textContent,/not confirmed/);
  value.client.read=async()=>{value.client.uncertain=false;return boardSettingsSnapshot(snapshot({revision:'1'}));};
  value.adopt=result=>{value.snapshot=result;};await value.open();assert.equal(value.snapshot.revision,'1');assert.equal(nodes.get('[data-board-save]').disabled,false);assert.equal(saves,1);
});

test('Successful Save captures every appearance and the default while preserving the active board/draft',()=>dom(async()=>{
  const {value,nodes}=fixture(),before=structuredClone(value.workspace.draft);value.snapshot=boardSettingsSnapshot(snapshot({boards:[row('board-a'),row('board-b')]}));
  value.inputs.set('board-a',{value:'White'});value.inputs.set('board-b',{value:'Black'});nodes.get('[data-preferred]').value='board-b';let captured;
  value.client={uncertain:false,async save(draft){captured=structuredClone(draft);return boardSettingsSnapshot(snapshot({revision:'1',preferred_entry_id:'board-b',boards:[row('board-a','White'),row('board-b','Black')]}));}};
  await value.save();assert.deepEqual(captured.appearances,[{entry_id:'board-a',appearance:'White'},{entry_id:'board-b',appearance:'Black'}]);
  assert.equal(value.workspace.entryId,'board-a');assert.deepEqual(value.workspace.draft,before);assert.equal(value.snapshot.preferred_entry_id,'board-b');assert.equal(nodes.get('[data-board-status]').textContent,'');
}));

test('Late read/save replies cannot overwrite a closed Settings draft or display success',async()=>{
  const {value,nodes}=fixture(),wait=deferred();value.client={read:()=>wait.promise,invalidate(){}};
  const read=value.open();value.close();value.settings.dialog.open=false;wait.resolve(snapshot({revision:'3'}));await read;
  assert.equal(value.snapshot,null);assert.equal(nodes.get('[data-board-status]').textContent,'');
});
