import test from 'node:test';
import './library-session.mjs';
import assert from 'node:assert/strict';
import {BoardHover} from '../../custom_components/vestahome/frontend/board-hover.js';
import {HistoryPanel} from '../../custom_components/vestahome/frontend/history-panel.js';
import {ManagePanel} from '../../custom_components/vestahome/frontend/manage-panel.js';
import {ScheduleClient,schedulePage} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/shared-labels.js';

const id='00000000-0000-4000-8000-000000000001',operation='00000000-0000-4000-8000-000000000002';
const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
const quiet={enabled:false,periods:Array.from({length:7},()=>({enabled:true,start:'20:30',end:'07:00'}))};
const page=()=>({state:'ready',store_id:id,generation:'1',quiet,entries:[{id,series_id:id,revision:1,target_id:'synthetic',local:'2026-10-19T13:00',repeat:'once',zone:'UTC',state:'active',reason:''}]});
const deferred=()=>{let resolve;return {promise:new Promise(yes=>resolve=yes),resolve};};

test('HA-003 help comes from the authenticated WPF inventory including escaped multi-paragraph guide text',()=>{
  assert.equal(UI_LABELS.ClearPlaygroundTooltip,'Clear the playground board');assert.equal(UI_LABELS.OpenLibraryTooltip,'Open the library');assert.match(UI_LABELS.TransitionStepSizeTooltip,/Number of rows, columns/);assert.match(UI_LABELS.PlaygroundGuideClipboardBody,/\n\nCtrl\+V/);assert.match(UI_LABELS.UseTemplateTooltip,/playground/);
});
test('Schedules reject malformed metadata and never accept board payloads in row lists',()=>{
  assert.equal(schedulePage(page()).entries.length,1);assert.equal(schedulePage({state:'uninitialized'}).state,'uninitialized');
  for(const change of [value=>value.entries.push(value.entries[0]),value=>value.generation='01',value=>value.entries[0].state='published',value=>value.entries[0].message=message,value=>value.quiet.periods[0].start='26:00']){const value=structuredClone(page());change(value);assert.throws(()=>schedulePage(value));}
});
test('Schedule lost reply retains the exact original operation and blocks unrelated writes until explicitly checked',async()=>{
  let lose=true;const calls=[],hass={connection:{},user:{is_admin:true,id:'test'},callWS:async command=>{
    calls.push(JSON.parse(command.payload));
    if(lose)throw new Error('synthetic lost reply');
    return {payload:JSON.stringify({...page(),operation_id:operation,original_outcome:'committed'})};
  }};
  const client=new ScheduleClient(()=>hass,new Set(['Blank'])),payload=Object.freeze({op:'delete',request_id:operation,id,store_id:id,generation:'1',confirm:true});
  const scope={page:page()};
  await assert.rejects(client.change(payload,scope),/synthetic lost reply/);
  assert.ok(client.pending);
  await assert.rejects(client.change({...payload,request_id:id},scope),{code:'schedule_action_pending'});
  lose=false;
  const reopened=new ScheduleClient(()=>hass,new Set(['Blank']));
  assert.deepEqual(reopened.pending,client.pending);
  await reopened.reconcile();
  assert.deepEqual(calls,[payload,{op:'original',request:client.pending},{op:'list'}]);
  assert.equal(reopened.pending,null);
});
test('Schedule detail reads and replies are fenced to their displayed store and connection',async()=>{
  let hass={connection:{},callWS:async()=>({payload:JSON.stringify({state:'ready',store_id:id,generation:'2',entry:{id,message}})})};
  const client=new ScheduleClient(()=>hass,new Set(['Blank']));await assert.rejects(client.request({op:'get',store_id:id,generation:'1',id}));
  const wait=deferred();hass.callWS=()=>wait.promise;const operation=client.list();hass={connection:{}};wait.resolve({payload:JSON.stringify(page())});await assert.rejects(operation);
});

function node(){return {children:[],listeners:new Map(),hidden:false,open:true,isConnected:true,style:{},append(...nodes){this.children.push(...nodes);},replaceChildren(...nodes){this.children=nodes;},setAttribute(){},addEventListener(name,callback){this.listeners.set(name,callback);},getBoundingClientRect(){return {right:100,top:20,width:330,height:120};}};}
async function documentFixture(action){const before=globalThis.document;globalThis.document={createElement:()=>node()};try{await action();}finally{if(before===undefined)delete globalThis.document;else globalThis.document=before;}}
test('Shared board hover admits only a current read, never changes selection, and clears on close/scroll/Escape',()=>documentFixture(async()=>{
  const dialog=node(),row=node(),view={innerWidth:1000,innerHeight:600,addEventListener(){},removeEventListener(){}};row.ownerDocument={defaultView:view};const paints=[],hover=new BoardHover(dialog,(_,board)=>paints.push(board));
  await hover.show(row,async()=>({name:'Template',message}),()=>true);assert.equal(hover.host.hidden,false);assert.deepEqual(paints,[message]);dialog.listeners.get('scroll')();assert.equal(hover.host.hidden,true);
  const wait=deferred(),read=()=>wait.promise;hover.bind(row,read);const task=hover.show(row,read,()=>true);row.listeners.get('blur')();wait.resolve({name:'Stale',message});await task;assert.equal(paints.length,1);
  await hover.show(row,async()=>({name:'History',message}),()=>false);assert.equal(paints.length,1);
  await hover.show(row,async()=>({name:'History',message}),()=>true);let stopped=0;dialog.listeners.get('keydown')({key:'Escape',preventDefault(){stopped++;},stopPropagation(){stopped++;}});assert.equal(stopped,2);assert.equal(hover.host.hidden,true);
}));

test('A History push received during hover waits for the complete preview and wakes when it settles',()=>documentFixture(async()=>{
  let receive,reads=0;const connection={connected:true,addEventListener(){},removeEventListener(){},async subscribeMessage(callback){receive=callback;return ()=>{};},async sendMessagePromise(){}};
  const workspace={isConnected:true,_hass:{connection},capabilities:{observation_version:1}},dialog=node(),row=node(),scope={revision:'1',entries:[]};
  row.ownerDocument={defaultView:{innerWidth:1000,innerHeight:600,addEventListener(){},removeEventListener(){}}};
  const manager=Object.assign(Object.create(ManagePanel.prototype),{workspace,dialog:{open:true},active:'history'});
  const panel=manager.history=Object.assign(Object.create(HistoryPanel.prototype),{workspace,scope,dialog,confirm:{open:false},client:{busy:false,pending:null,list:async()=>{reads++;return scope;}},epoch:1,working:false});
  const hover=panel.hover=new BoardHover(dialog,()=>{},{settled:()=>manager.historyWatch.poke()});manager.watchHistory();await new Promise(resolve=>setImmediate(resolve));
  const gate=deferred(),preview=hover.show(row,async()=>{panel.client.busy=true;try{await gate.promise;return {name:'History',message};}finally{panel.client.busy=false;}},()=>true);
  receive({version:1,subscription:1,sequence:'1',scopes:['history']});await Promise.resolve();assert.equal(reads,0);
  gate.resolve();await preview;await manager.historyWatch.drain();assert.equal(reads,1);manager.stopHistoryWatch();
}));

test('Saved, Deleted and History hover never cover row actions or duplicate an inline preview',()=>documentFixture(async()=>{
  for(const kind of ['saved','deleted','history']){
    const dialog=node(),row=node(),group=node(),view={innerWidth:1000,innerHeight:600,addEventListener(){},removeEventListener(){}};group.dataset={[kind+'Row']:'target'};group.querySelector=()=>null;group.getBoundingClientRect=()=>({top:100,bottom:160});row.getBoundingClientRect=()=>({left:20,right:400,top:100,bottom:160});row.closest=selector=>selector.split(',').includes(kind==='history'?'.history-row':`[data-${kind}-row]`)?group:null;row.ownerDocument={defaultView:view};const hover=new BoardHover(dialog,()=>{});
    await hover.show(row,async()=>({name:'Preview',message}),()=>true);assert.equal(hover.host.style.top,'168px');assert.equal(hover.host.style.left,'20px');hover.cancel();
    group.querySelector=()=>node();await hover.show(row,()=>assert.fail('Inline previews need no hover read'),()=>true);assert.equal(hover.host.hidden,true);
    group.querySelector=()=>null;view.innerHeight=180;group.getBoundingClientRect=()=>({top:10,bottom:70});await hover.show(row,async()=>({name:'Preview',message}),()=>true);assert.equal(hover.host.hidden,true);
  }
}));

test('Managed History hover cancels without consuming the same Escape needed by its owning window',()=>documentFixture(async()=>{
  const dialog=node(),row=node();row.ownerDocument={defaultView:{innerWidth:1000,innerHeight:600,addEventListener(){},removeEventListener(){}}};
  const hover=new BoardHover(dialog,()=>{},{escapeThrough:()=>true});await hover.show(row,async()=>({name:'History',message}),()=>true);
  dialog.listeners.get('keydown')({key:'Escape',preventDefault(){assert.fail('Window must receive Escape');},stopPropagation(){assert.fail('Window must receive Escape');}});
  assert.equal(hover.host.hidden,true);
}));
