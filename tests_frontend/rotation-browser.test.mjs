import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationBrowser,ROTATION_BROWSER_PAGE_SIZE} from '../custom_components/vestahome/frontend/rotation-browser.js';
import {recordRow} from '../custom_components/vestahome/frontend/record-row.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';

test('Retained one-board rotations stay readable but publication buttons explain the two-board minimum',()=>withRecordDom(async()=>{
  const {browser,editor,host,items}=fixture(1),home=recordNode(),label=recordNode('label'),target=recordNode('select'),status=recordNode('p');label.append(target);home.append(label);editor.target=target;target.value=id(90);editor.host={querySelector:()=>status};items[0].available=true;items[0].definition.entries=items[0].definition.entries.slice(0,1);
  await browser.read(()=>{});editor.savedSelect.value=items[0].id;browser.sync();assert.equal(host.querySelectorAll('[data-rendered]').length,1);for(const button of host.querySelectorAll('[data-rotation-publication]')){assert.equal(button.disabled,true);assert.match(button.title,/at least two/);}assert.match(host.querySelector('[data-rotation-browser-status]').textContent,/at least two/);
}));
function fixture(count=2){
  const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))},definition={version:1,frequency_minutes:5,duration_minutes:20,entries:[1,2].map(n=>({id:id(n),board:id(99),message,transition:null}))};
  const items=Array.from({length:count},(_,n)=>({id:id(n+10),revision:'3',name:'Rotation '+n,category_id:id(3),created_utc:'2026-11-03T14:00:00Z',author:'Alex',author_accent:'#f59e0b',can_edit:true,trashed:false,definition})),calls=[],host=recordNode(),editor={active:true,epoch:1,entries:[{draft:'preserved'}],savedSelect:{value:''},rotationsNav:{open:true},navigation:{selected:'',items,byCategory:new Map([[id(3),items]])},
    owner:{working:false,client:{unresolved:false,async mutate(command,args){calls.push({command,args});return {status:'committed'};}},workspace:{values:new Set(['Blank'])},board(host,message){assert.equal(message.bits.length,6);host.dataset.rendered='';}},
    async request(op,args){calls.push({op,args});return structuredClone(items.find(row=>row.id===args.identity));},selectSaved(){calls.push('selection');},load(){calls.push('edit');},async refreshSources(){calls.push('refresh');},async run(action){this.owner.working=true;try{await action(()=>{if(this.retired)throw Error('retired');});}finally{this.owner.working=false;browser.sync();}}};
  Object.assign(editor.navigation,{loaded:true,collection:id(100),generation:'1',policyRevision:'1'});editor.owner.client.ownedPolicy=async()=>({collection:editor.navigation.collection,generation:editor.navigation.generation,policy_revision:editor.navigation.policyRevision});const browser=new RotationBrowser(editor,host);return {browser,editor,host,items,calls};
}

test('Rotation rows render bounded real carousels with author/name/date headers and themed actions',()=>withRecordDom(async()=>{
  const {browser,host,calls}=fixture(12);await browser.read(()=>{});assert.equal(calls.filter(call=>call.op==='rotation_get').length,ROTATION_BROWSER_PAGE_SIZE);assert.equal(browser.records.size,ROTATION_BROWSER_PAGE_SIZE);
  const row=host.querySelector('[data-record]');assert.equal(row.querySelector('.record-row-name').textContent,'Rotation 0');assert.equal(row.querySelector('.author-badge').attributes['aria-label'],'Alex');assert.doesNotMatch(row.querySelector('time').textContent,/:/);assert.equal(row.querySelectorAll('[data-rendered]').length,2);assert.equal(row.querySelector('[data-rotation-row-delete]').dataset.buttonFamily,'Destructive');assert.equal(row.querySelector('[data-rotation-row-edit]').dataset.buttonFamily,'Icon');
}));

test('Ctrl/Shift clicks inside carousels remain single-selection and never replace the draft',()=>withRecordDom(async()=>{
  const {browser,editor,host,calls,items}=fixture();await browser.read(()=>{});const draft=editor.entries;host.querySelectorAll('[data-occurrence]')[0].onclick({ctrlKey:true,shiftKey:true});assert.equal(editor.savedSelect.value,items[0].id);browser.select(browser.records.get(items[1].id));assert.equal(editor.savedSelect.value,items[1].id);assert.equal(host.querySelectorAll('[data-record]').filter(row=>row.dataset.selected==='true').length,1);assert.equal(editor.entries,draft);assert.equal(calls.includes('edit'),false);
}));

test('Modified row navigation moves focus without changing selection or invoking Edit',()=>withRecordDom(async()=>{
  const {browser,host,editor,items,calls}=fixture();await browser.read(()=>{});browser.select(browser.records.get(items[0].id));const first=host.querySelector('.record-row-select');let prevented=false;browser.key({target:first,key:'ArrowDown',ctrlKey:true,shiftKey:true,preventDefault(){prevented=true;},stopPropagation(){}});assert.equal(prevented,true);assert.equal(editor.savedSelect.value,items[0].id);assert.equal(host.querySelectorAll('[data-record]').filter(row=>row.dataset.selected==='true').length,1);assert.equal(host.querySelectorAll('.record-row-select')[1].focused,true);assert.equal(calls.includes('edit'),false);
}));

test('Explicitly unknown last-saver metadata never falls back to the owning group author',()=>withRecordDom(()=>{
  for(const last_saver of [null,{name:null,accent:null}]){const {row}=recordRow({id:'unknown',name:'Record',author:'Ownership name',last_saver,created_utc:null});const badge=row.querySelector('.author-badge');assert.equal(badge.textContent,'V');assert.equal(badge.title,undefined);assert.equal(row.querySelector('time').textContent,'date unavailable');}
}));

test('Row double-click and pencil share guarded Edit; nested actions do not invoke it twice',()=>withRecordDom(async()=>{
  const {browser,host,calls}=fixture();await browser.read(()=>{});const row=host.querySelector('[data-record]'),choice=row.querySelector('.record-row-select'),edit=row.querySelector('[data-rotation-row-edit]');row.ondblclick({target:choice});edit.onclick();assert.equal(calls.filter(call=>call==='edit').length,2);row.ondblclick({target:edit});assert.equal(calls.filter(call=>call==='edit').length,2);
}));

test('A stale revision, moved category or deleted record cannot leave partially enabled preview rows',()=>withRecordDom(async()=>{
  for(const changed of [{revision:'4'},{category_id:id(8)},{trashed:true}]){const {browser,editor,host,items}=fixture();editor.request=async()=>({...items[0],...changed});await assert.rejects(browser.read(()=>{}),/changed/);assert.equal(browser.records.size,0);assert.equal(host.children.length,0);assert.equal(host.attributes['aria-busy'],undefined);}
}));

test('Closing or changing folders during a preview read discards late private results',()=>withRecordDom(async()=>{
  for(const mode of ['close','folder']){const {browser,editor,host,items}=fixture();let finish;editor.request=()=>new Promise(resolve=>{finish=resolve;});const pending=browser.read(()=>{});await Promise.resolve();if(mode==='close')browser.clear();else editor.navigation.selected='empty';finish(items[0]);await assert.rejects(pending,/changed/);assert.equal(host.children.length,0);assert.equal(browser.records.size,0);}
}));

test('A held Saved category read retains disabled verified carousels and reuses unchanged rows and scroll on adoption',()=>withRecordDom(async()=>{
  const {browser,editor,host}=fixture();await browser.read(()=>{});const list=host.querySelector('.rotation-browser-rows'),row=host.querySelector('[data-record]'),carousel=row.querySelector('[data-occurrence]');list.scrollTop=153;
  let finish;const original=editor.request;editor.request=async(...args)=>{await new Promise(resolve=>finish=resolve);return original.apply(editor,args);};
  const pending=browser.read(()=>{},{reset:false});await Promise.resolve();assert.equal(host.querySelector('[data-record]'),row);assert.equal(carousel.disabled,true);assert.equal(browser.current(browser.records.values().next().value),false);
  editor.request=original;finish();await pending;assert.equal(host.querySelector('[data-record]'),row);assert.equal(row.querySelector('[data-occurrence]'),carousel);assert.equal(list.scrollTop,153);assert.equal(carousel.disabled,false);
}));
test('Authority turnover after Saved point reads clears retained rows instead of adopting their payloads',()=>withRecordDom(async()=>{
  const {browser,editor,host}=fixture();await browser.read(()=>{});let reads=0;editor.owner.client.ownedPolicy=async()=>({collection:id(100),generation:'1',policy_revision:++reads===1?'1':'2'});
  await assert.rejects(browser.read(()=>{}),/changed/);assert.equal(browser.records.size,0);assert.equal(host.querySelectorAll('[data-record]').length,0);
}));

test('Paging replaces the bounded preview window and detached row callbacks have no authority',()=>withRecordDom(async()=>{
  const {browser,host,editor}=fixture(12);await browser.read(()=>{});const old=host.querySelector('[data-record]'),oldValue=browser.records.values().next().value;await host.querySelectorAll('[data-rotation-page]').find(button=>button.dataset.rotationPage==='1').onclick();assert.equal(browser.offset,8);assert.equal(browser.records.size,4);assert.equal(browser.current(oldValue),false);old.onclick({target:old});assert.equal(editor.savedSelect.value,'');
}));

test('Deleting a browse row captures its revision, preserves the editable draft and holds noncommitted results',()=>withRecordDom(async()=>{
  for(const committed of [true,false]){const {browser,editor,items,calls}=fixture();await browser.read(()=>{});const value=browser.records.get(items[0].id),draft=editor.entries;editor.saved={id:value.id};editor.owner.client.mutate=async(command,args)=>{calls.push({command,args});return {status:committed?'committed':'uncertain'};};await browser.remove(value);assert.equal(editor.entries,draft);assert.deepEqual(calls.find(call=>call.command).args,{identity:value.id,revision:'3'});assert.equal(calls.includes('refresh'),committed);assert.equal(editor.saved===null,committed);}
}));

test('Empty folders use secondary empty text and busy/retired rows cannot act',()=>withRecordDom(async()=>{
  const {browser,editor,host,items,calls}=fixture();await browser.read(()=>{});const value=browser.records.get(items[0].id);editor.owner.working=true;browser.select(value);await browser.remove(value);assert.equal(editor.savedSelect.value,'');assert.equal(calls.some(call=>call.command),false);editor.owner.working=false;editor.navigation.selected='empty';await browser.read(()=>{});assert.equal(host.querySelector('.rotation-browser-empty').textContent,'no saved rotations');assert.equal(host.querySelector('.rotation-browser-empty').className.includes('text-secondary'),true);
}));

test('Rotation drag carries only a scoped identity and Escape retires the gesture without changing the draft',()=>withRecordDom(async()=>{
  const {browser,editor,host,items}=fixture();editor.scope='scope';editor.owner.library=recordNode();await browser.read(()=>{});const value=browser.records.get(items[0].id),row=host.querySelector('[data-record]'),data=new Map(),event={target:row,preventDefault(){assert.fail('Valid drag rejected');},stopPropagation(){},dataTransfer:{clearData(){data.clear();},setData:(key,value)=>data.set(key,value)}};browser.startDrag(value,row,event);assert.deepEqual([...data],[['text/vestahome-rotation','scope:'+value.id]]);assert.equal(event.dataTransfer.effectAllowed,'move');assert.equal(browser.drag.revision,'3');browser.key({key:'Escape',preventDefault(){},stopPropagation(){}});assert.equal(browser.drag,null);assert.equal(editor.entries[0].draft,'preserved');
}));

test('Browser publication borrows one target selector and restores its exact composer action order on close',()=>withRecordDom(async()=>{
  const {browser,editor,host,items,calls}=fixture();items.forEach(row=>row.available=true);const home=recordNode(),label=recordNode('label'),target=recordNode('select'),anchor=recordNode('button'),status=recordNode('p');target.value='board';label.append(target);home.append(label,anchor);editor.target=target;editor.host=recordNode();status.dataset.rotationStatus='';editor.host.append(home,status);editor.publish=value=>calls.push({published:value.id});await browser.read(()=>{});browser.select(browser.records.get(items[0].id));assert.equal(host.querySelectorAll('select').length,1);assert.equal(home.children.includes(label),false);await host.querySelector('[data-rotation-publication="publish"]').onclick();assert.equal(calls.at(-1).published,items[0].id);editor.pending={operation:'held'};browser.sync();assert.equal(host.querySelector('[data-rotation-publication="publish"]').disabled,true);browser.clear();assert.deepEqual(home.children,[label,anchor]);
}));

test('Unavailable metadata never presents a successfully empty rotation collection',()=>withRecordDom(async()=>{
  const {browser,editor,host}=fixture();editor.navigation.loaded=false;await assert.rejects(browser.read(()=>{}),/unavailable/);assert.equal(host.querySelector('.rotation-browser-empty'),null);
}));
