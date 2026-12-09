import test from 'node:test';
import assert from 'node:assert/strict';
import {TemplateClient,templateStatus,templateParameters,templateRequestId,PRESET_IDS} from '../../custom_components/vestahome/frontend/template-client.js';
import {TemplatePanel} from '../../custom_components/vestahome/frontend/template-panel.js';

const store='00000000-0000-4000-8000-000000000001',requestId='00000000-0000-4000-8000-000000000002';
const parameters={heading:'WELCOME',message:'HELLO'};
const message=()=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))});
const state=()=>({state:'ready',store_id:store,generation:'0',entries:PRESET_IDS.map(id=>({id,revision:'1',hidden:false,purged:false})),catalog:PRESET_IDS.map(id=>({id,name:id,category:'Category',description:'Description',defaults:{...parameters}}))});
function clientFixture(respond){
  const calls=[],connection={},hass={connection,callWS:async command=>{calls.push(JSON.parse(command.payload));return {payload:JSON.stringify(await respond(calls.at(-1)))};}};
  const client=new TemplateClient(()=>hass,new Set(['Blank']));return {client,calls,hass};
}

test('Templates codec admits exactly the shipped catalog, typed state and bounded named parameters',()=>{
  assert.equal(templateStatus(state()).state,'ready');assert.equal(templateStatus({state:'uninitialized',catalog:state().catalog}).state,'uninitialized');
  for(const mutate of [value=>value.entries.pop(),value=>value.entries[0].purged=true,value=>value.generation=0,value=>value.catalog.reverse(),value=>value.catalog[0].source='private',value=>value.entries[1].id=value.entries[0].id]){const value=state();mutate(value);assert.throws(()=>templateStatus(value),{code:'invalid_template_response'});}
  for(const value of [{},[],{...parameters,source:'X'},{...parameters,message:'\n'},{...parameters,heading:'X'.repeat(81)},{...parameters,heading:'\ud800'}])assert.equal(templateParameters(value),false);
  assert.match(templateRequestId(bytes=>bytes.fill(3)),/^[a-f0-9-]{36}$/);
});

test('Preview requires exact parameter/store/generation echoes and a complete logical board',async()=>{
  const reply=args=>({id:args.id,store_id:args.store_id,generation:args.generation,parameters:args.parameters,message:message(),warning_count:0});
  const {client,calls}=clientFixture(reply);assert.deepEqual((await client.preview(state(),PRESET_IDS[0],parameters)).message,message());assert.equal(calls[0].op,'preview');
  for(const mode of ['store','generation','parameters','cells','native','extra']){
    const {client}=clientFixture(args=>{const value=reply(args);if(mode==='store')value.store_id=requestId;if(mode==='generation')value.generation='1';if(mode==='parameters')value.parameters.message='OTHER';if(mode==='cells')value.message.bits.pop();if(mode==='native')value.message.bits[0][0]=0;if(mode==='extra')value.source='private';return value;});
    await assert.rejects(client.preview(state(),PRESET_IDS[0],parameters));
  }
});

test('Unknown mutation replies retain one frozen descriptor; explicit retry never allocates another action',async()=>{
  let lost=true;const {client,calls}=clientFixture(()=>{if(lost)throw new Error('Synthetic reply loss');return {store_id:store,generation:'1'};});
  await assert.rejects(client.change(state(),'hide',[PRESET_IDS[0]],{requestId}));assert.ok(client.pending);assert.ok(Object.isFrozen(client.pending.identities));
  await assert.rejects(client.change(state(),'hide',[PRESET_IDS[1]],{requestId}));assert.equal(calls.length,1);
  lost=false;await client.retryOriginal();assert.equal(client.pending,null);assert.deepEqual(calls[0],calls[1]);
});

test('Connection changes cannot adopt private replies and keep unknown mutation ownership',async()=>{
  let release;const {client,hass}=clientFixture(()=>new Promise(resolve=>{release=resolve;}));
  const operation=client.change(state(),'hide',[PRESET_IDS[0]],{requestId});hass.connection={};release({store_id:store,generation:'1'});
  await assert.rejects(operation,{code:'library_session_changed'});assert.ok(client.pending);
});

test('Known stale/store/revision admission failures clear only the rejected original action',async()=>{
  for(const code of ['stale_templates','template_missing','template_store_changed','unauthorized']){
    const {client}=clientFixture(()=>{throw Object.assign(new Error('constant'),{code});});await assert.rejects(client.change(state(),'hide',[PRESET_IDS[0]],{requestId}),{code});assert.equal(client.pending,null);
  }
});

function panelFixture(){
  const fields=new Map([['[data-template-heading]',{value:parameters.heading}],['[data-template-message]',{value:parameters.message}]]),events=[],value=Object.create(TemplatePanel.prototype);
  const node=selector=>{if(!fields.has(selector))fields.set(selector,{classList:{toggle(){}},textContent:''});return fields.get(selector);};
  Object.assign(value,{host:{querySelector:node},deleted:{querySelector:node},state:state(),selected:PRESET_IDS[0],client:{pending:null,preview:async()=>({message:message(),warning_count:0})}});
  value.status=node('[data-template-status]');value.retry=node('[data-template-retry]');
  value.owner={working:false,library:{open:true,close(){this.open=false;}},workspace:{values:new Set(['Blank']),draft:{revision:4,load:board=>events.push(board)},loadGeneration:7,edit:action=>action()},board(){},run:async(_dialog,action)=>action(()=>{})};
  value.preview={signature:value.signature(),reply:{message:message()}};return {value,events};
}

test('Selecting another Template retains existing list nodes and updates only fixed editor slots',async()=>{
  const {value}=panelFixture(),items=[{id:'first',name:'First',description:'Short',defaults:parameters},{id:'second',name:'Second',description:'A longer description '.repeat(12),defaults:{heading:'SECOND',message:'NEW'}}],rows=items.map(item=>({dataset:{templateId:item.id},setAttribute(key,text){this[key]=text;}}));
  value.active=()=>items;value.host.querySelectorAll=()=>rows;value.paintBlank=()=>{};value.previewSelected=async()=>{};value.draw=()=>assert.fail('Selection must not rebuild the list');
  await value.choose('second');assert.equal(value.selected,'second');assert.equal(rows[0]['aria-pressed'],'false');assert.equal(rows[1]['aria-pressed'],'true');assert.equal(value.host.querySelector('[data-template-heading]').value,'SECOND');assert.equal(value.host.querySelector('[data-template-description]').textContent,items[1].description);
});

test('Use in Playground revalidates one snapshot and is one undoable edit, never a publish',async()=>{
  const {value,events}=panelFixture();await value.load();assert.deepEqual(events,[message()]);assert.equal(value.owner.library.open,false);assert.equal(value.owner.loaded,true);
});

test('Late parameter/draft/target changes, failed previews and pending mutations cannot load stale content',async()=>{
  for(const mode of ['parameter','draft','target','failed','pending']){
    const {value,events}=panelFixture();value.client.preview=async()=>{if(mode==='parameter')value.host.querySelector('[data-template-heading]').value='OTHER';if(mode==='draft')value.owner.workspace.draft.revision++;if(mode==='target')value.owner.workspace.loadGeneration++;if(mode==='failed')throw Object.assign(new Error('constant'),{code:'text_overflow'});return {message:message(),warning_count:0};};
    if(mode==='pending')value.client.pending={};await value.load();assert.deepEqual(events,[]);assert.equal(value.owner.library.open,true);
  }
});

test('Templates supports single-selection WPF-style list keys without hijacking input or modified keys',()=>{
  const {value}=panelFixture(),chosen=[];value.owner.view='templates';value.confirm={open:false};value.host.contains=()=>true;value.choose=id=>chosen.push(id);
  const event=key=>({key,target:{dataset:{templateId:PRESET_IDS[1]},closest(){return this;}},preventDefault(){this.prevented=true;},stopPropagation(){}});
  for(const key of ['ArrowUp','ArrowDown','Home','End','PageUp','PageDown'])value.handleKey(event(key));
  assert.deepEqual(chosen,[PRESET_IDS[0],PRESET_IDS[2],PRESET_IDS[0],PRESET_IDS[3],PRESET_IDS[0],PRESET_IDS[3]]);
  for(const modifier of ['ctrlKey','shiftKey','metaKey','altKey','isComposing']){const input=event('End');input[modifier]=true;value.handleKey(input);assert.equal(input.prevented,undefined);}
});

test('Metadata refresh rejects obsolete sessions before adoption and parameter errors keep the editable draft',async()=>{
  const first=panelFixture(),old=first.value.state;let draws=0;first.value.draw=()=>draws++;first.value.client.status=async()=>state();
  await assert.rejects(first.value.refresh(()=>{throw new Error('obsolete');}),/obsolete/);assert.equal(first.value.state,old);assert.equal(draws,0);
  const {value}=panelFixture();value.owner.view='templates';value.draw=()=>{};value.client.status=async()=>state();value.client.preview=async()=>{throw Object.assign(new Error('constant'),{code:'text_overflow'});};
  await value.refresh(()=>{});assert.equal(value.state.state,'ready');assert.deepEqual(value.parameters(),parameters);assert.equal(value.preview,null);
});
