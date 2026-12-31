import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryKeyboardTarget,libraryViewportStep,libraryTypeAhead} from '../../custom_components/vestahome/frontend/library-panel.js';

// Routing and geometry inputs only; native render/key/pointer evidence is separate.
const fold=text=>text.toUpperCase();
async function authorDocument(action){const previous=globalThis.document;globalThis.document={createElement:()=>({setAttribute(){},append(){}})};try{await action();}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}}
function fixture(view='saved') {
  const events=[],entries=['Alpine','Apple','Beta','Candle','Delta','Echo'].map((name,index)=>({id:String(index),name,revision:'1',category_id:'category',is_original:false,trashed:view==='deleted',message:{synthetic:name}}));
  const rows=entries.map(entry=>({dataset:{item:entry.id},isConnected:true,disabled:false,hidden:false,focus(){this.focused=true;events.push('focus:'+entry.id);},matches:()=>false,closest(selector){return selector.includes('data-item')||selector.includes('data-saved-row')?this:null;},querySelector(){return null;},getBoundingClientRect:()=>({height:40,left:20,right:500,top:50,bottom:90}),getAttribute(key){return this[key];},setAttribute(){}}));
  const list={clientHeight:160,clientTop:0,scrollTop:0,getBoundingClientRect:()=>({top:0}),contains:row=>rows.includes(row)},status={textContent:'',replaceChildren(){}},library={open:true,dataset:{},contains:row=>rows.includes(row),querySelector:key=>key==='[data-items]'?list:key==='[data-item]'?rows[0]:status,querySelectorAll:()=>rows};
  const host={hidden:true,style:{},attributes:{},setAttribute(name,value){this.attributes[name]=value;},getBoundingClientRect:()=>({width:330,height:110})},board={replaceChildren(){events.push('clear-hover');}};
  const value=Object.assign(Object.create(LibraryPanel.prototype),{workspace:{isConnected:true,shadowRoot:{activeElement:null},ownerDocument:{defaultView:{innerWidth:800,innerHeight:600}}},library,view,epoch:1,librarySession:1,pageEntries:entries,pageScope:{authority:{collection:'library',policy_revision:'1'},generation:'9',category_id:null,trashed:view==='deleted',users_only:view==='saved'},categoryPage:{generation:'9'},galleryReady:true,galleryOffset:0,savedSelection:new Set(),deletedSelection:new Set(),hoverHost:host,hoverBoard:board,hoverTitle:{replaceChildren(){},append(){}},names:{key:fold},undo:[],
    client:{owned:true,ownedPolicy:async()=>({collection:'library',policy_revision:'1',generation:'9'}),catalog:true,unresolved:false,get:async id=>{events.push('get:'+id);return entries.find(entry=>entry.id===id);},page:async(op,args)=>{events.push({op,args});return {generation:'9'};}}});
  value.run=async(_dialog,operation)=>operation(()=>{});value.buttons=value.clearDrag=value.closeLibraryContext=value.closeInlineSaved=value.drawGraphicColors=()=>{};value.board=(_element,message)=>events.push(message);
  const event=(key,index=0,extra={})=>({key,target:rows[index],timeStamp:100,...extra,preventDefault(){this.defaultPrevented=true;},stopPropagation(){this.stopped=true;}});
  return {value,entries,rows,list,host,events,event};
}

test('Page Up/Down use bounded viewport-sized steps and clamp at current-page edges',async()=>{
  assert.equal(libraryViewportStep(220,40),5);assert.equal(libraryViewportStep(10000,1),64);for(const value of [0,NaN,Infinity,-1])assert.equal(libraryViewportStep(value,40),1);
  const {value,entries,event,rows}=fixture();assert.equal(libraryKeyboardTarget(entries,'0','PageDown',4),'4');assert.equal(libraryKeyboardTarget(entries,'5','PageDown',4),'5');assert.equal(libraryKeyboardTarget(entries,'5','PageUp',4),'1');
  await value.handleLibraryKey(event('PageDown'));assert.deepEqual([...value.savedSelection],['4']);assert.equal(rows[4].focused,true);
  await value.handleLibraryKey(event('PageUp',4,{shiftKey:true}));assert.deepEqual([...value.savedSelection],['0','1','2','3','4']);
});

test('Type-ahead wraps within metadata, cycles repeated letters, extends prefixes and bounds timeout/input',()=>{
  const {entries}=fixture();let match=libraryTypeAhead(entries,'0','a',null,1,fold);assert.equal(match.identity,'1');match=libraryTypeAhead(entries,'1','a',match.state,2,fold);assert.equal(match.identity,'0');
  match=libraryTypeAhead(entries,'0','p',match.state,3,fold);assert.equal(match.identity,'1');assert.equal(match.state.prefix,'ap');
  assert.equal(libraryTypeAhead(entries,'1','b',match.state,2000,fold).identity,'2');assert.equal(libraryTypeAhead(entries,null,'a',null,0,fold).identity,'0');
  for(const key of ['Dead','Process',' ','\ud800'])assert.equal(libraryTypeAhead(entries,'0',key,null,1,fold),null);
  assert.equal(libraryTypeAhead(entries,'0','z',null,1,fold),null);assert.equal(libraryTypeAhead(entries,'0','a',null,NaN,fold),null);
  assert.equal(libraryTypeAhead(entries,'0','\u00a0',null,1,()=>{throw {code:'invalid_library_name'};}),null);
});

test('List type-ahead reuses pointed selection but Ctrl letters and IME never search or mutate',async()=>{
  for(const view of ['saved','deleted']){const {value,event,events,rows}=fixture(view),key=event('b');await value.handleLibraryKey(key);assert.equal(key.defaultPrevented,true);assert.equal(rows[2].focused,true);assert.ok(events.includes('get:2'));assert.equal(events.some(event=>event.command),false);}
  const upper=fixture();await upper.value.handleLibraryKey(upper.event('B',0,{shiftKey:true}));assert.deepEqual([...upper.value.savedSelection],['2']);
  for(const extra of [{ctrlKey:true},{metaKey:true},{altKey:true},{isComposing:true},{keyCode:229}]){const {value,event,events}=fixture();await value.handleLibraryKey(event('b',0,extra));assert.deepEqual(events,[]);}
});

test('Saved and Deleted name jumps route from row actions but leave editors and composition alone',async()=>{
  for(const view of ['saved','deleted']){
    const {value,rows,event}=fixture(view),frame={querySelector:()=>rows[0]};
    const action={matches:()=>false,closest:selector=>selector==='[data-saved-row],[data-deleted-row]'?frame:null};
    const key=event('b',0,{target:action});await value.handleLibraryKey(key);
    assert.equal(key.defaultPrevented,true);assert.equal(rows[2].focused,true);
  }
  for(const mode of ['input','editable','composing','handled']){
    const {value,event,events}=fixture(),target={matches:()=>mode==='input',closest:selector=>mode==='editable'&&selector.startsWith('[contenteditable]')?{}:null};
    const key=event('b',0,{target,isComposing:mode==='composing',defaultPrevented:mode==='handled'});
    await value.handleLibraryKey(key);assert.deepEqual(events,[]);
  }
});

test('Extracted key owner borrows new page state and delegates append boundaries with the current anchor',async()=>{
  const {value,rows,event}=fixture(),calls=[];
  value.itemNext='next';value.savedAnchor='4';value.navigateLibraryPage=(...args)=>calls.push(args);
  const frame={querySelector:()=>rows.at(-1)},action={matches:()=>false,closest:selector=>selector==='[data-saved-row],[data-deleted-row]'?frame:null};
  await value.handleLibraryKey(event('ArrowDown',5,{target:action,shiftKey:true}));
  assert.deepEqual(calls,[[1,{selectionOffset:0,modifiers:{shiftKey:true,selectionAnchor:'4'}}]]);
  const owner=value.getListKeyboard();value.pageEntries=[];value.itemNext=null;
  await value.handleLibraryKey(event('b'));assert.equal(value.getListKeyboard(),owner);
  assert.equal(value.savedSelection.size,0);assert.equal(calls.length,1);
});

test('Hover paints only its separate tooltip after point and generation validation',()=>authorDocument(async()=>{
  for(const view of ['saved','deleted']){const {value,rows,host,events,entries}=fixture(view),selected={id:'selected'};value.selected=selected;await value.requestLibraryHover(rows[0]);assert.equal(host.hidden,false);assert.equal(value.selected,selected);assert.equal(value.savedSelection.size,0);assert.equal(value.deletedSelection.size,0);assert.equal(events.filter(event=>typeof event==='string'&&event.startsWith('get:')).length,1);assert.ok(events.includes(entries[0].message));assert.ok(Number.parseInt(host.style.left)>=12);assert.equal(value.hoverTask,null);value.cancelLibraryHover();assert.equal(host.hidden,true);}
}));

test('Authorized Board hover checks closing authority without rereading the row page',()=>authorDocument(async()=>{
  const {value,rows,entries,host,events}=fixture();
  const entered=Promise.withResolvers(),release=Promise.withResolvers();
  let revision='1',policyReads=0;
  value.pageScope.authority={collection:'catalog',policy_revision:'1'};
  value.client.ownedPolicy=async()=>{
    policyReads++;
    return {collection:'catalog',generation:'9',policy_revision:revision};
  };
  value.client.get=async()=>{entered.resolve();await release.promise;return entries[0];};
  const stale=value.requestLibraryHover(rows[0]);
  await entered.promise;
  revision='2';
  release.resolve();
  await stale;
  assert.equal(host.hidden,true);
  assert.equal(policyReads,1);
  revision='1';
  await value.requestLibraryHover(rows[0]);
  assert.equal(host.hidden,false);
  assert.equal(policyReads,2);
  assert.equal(events.some(event=>event?.op==='page_items'),false);
}));

test('Library hover wakes deferred observation only after its complete point and page read releases ownership',()=>authorDocument(async()=>{
  const {value,rows,events}=fixture();let wakeups=0;
  value.policyWatch={poke(){assert.equal(value.hoverTask,null);assert.ok(events.some(event=>typeof event==='string'&&event.startsWith('get:')));wakeups++;}};
  await value.requestLibraryHover(rows[0]);assert.equal(wakeups,1);
}));

test('Visible hover owns and releases its viewport callback when resized or cancelled',()=>authorDocument(async()=>{
  const {value,rows,host}=fixture(),listeners=new Map(),viewport=value.workspace.ownerDocument.defaultView;viewport.addEventListener=(event,callback)=>listeners.set(event,callback);viewport.removeEventListener=(event,callback)=>{if(listeners.get(event)===callback)listeners.delete(event);};
  await value.requestLibraryHover(rows[0]);assert.equal(listeners.size,1);listeners.get('resize')();assert.equal(host.hidden,true);assert.equal(listeners.size,0);assert.equal(value.getLibraryHover().viewport,null);
}));

test('Actual Saved and Deleted previews stay outside the complete action row and defer to inline boards',()=>authorDocument(async()=>{
  for(const view of ['saved','deleted'])for(const mode of ['below','above','no-room','inline','late-inline']){
    const {value,rows,host,events,entries}=fixture(view),viewport=value.workspace.ownerDocument.defaultView;
    let inline=mode==='inline';const group={querySelector:()=>inline?{}:null,getBoundingClientRect:()=>({top:mode==='above'?200:50,bottom:mode==='above'?260:90})};rows[0].closest=()=>group;
    if(mode==='above')viewport.innerHeight=300;if(mode==='no-room')viewport.innerHeight=200;
    let release;if(mode==='late-inline')value.client.get=()=>new Promise(resolve=>{release=resolve;});
    const task=value.requestLibraryHover(rows[0]);if(mode==='late-inline'){inline=true;release(entries[0]);}await task;
    assert.equal(host.hidden,!['below','above'].includes(mode));
    if(mode==='below')assert.equal(host.style.top,'98px');if(mode==='above')assert.equal(host.style.top,'82px');
    if(mode==='inline')assert.equal(events.some(event=>String(event).startsWith('get:')),false);
  }
}));

test('Late hover reads after leave/session/page/close/drag changes cannot paint, queue or steal selection',async()=>{
  for(const mode of ['leave','session','scope','closed','drag']){const {value,rows,entries,host}=fixture();let release;value.client.get=()=>new Promise(resolve=>{release=resolve;});const task=value.requestLibraryHover(rows[0]);assert.equal(value.requestLibraryHover(rows[1]),undefined);if(mode==='leave')value.cancelLibraryHover();if(mode==='session')value.librarySession++;if(mode==='scope')value.pageScope={...value.pageScope};if(mode==='closed')value.library.open=false;if(mode==='drag')value.drag={};release(entries[0]);await task;assert.equal(host.hidden,true);assert.equal(value.hoverTask,null);}
});

test('Stale type/revision/lifecycle/generation or busy/modal hover admission never exposes a preview',async()=>{
  for(const mode of ['revision','type','lifecycle','generation','busy','modal','uncertain']){const {value,rows,entries,host}=fixture();if(mode==='revision')entries[0]={...entries[0],revision:'2'};const original=value.pageEntries[0];value.client.get=async()=>({...original,...(mode==='revision'?{revision:'3'}:mode==='type'?{is_original:true}:mode==='lifecycle'?{trashed:true}:{})});if(mode==='generation')value.client.page=async()=>({generation:'10'});if(mode==='busy')value.client.busy=true;if(mode==='modal')value.purge={open:true};if(mode==='uncertain')value.client.unresolved=true;await value.requestLibraryHover(rows[0]);assert.equal(host.hidden,true);}
});

test('Foreground work cancels visual hover and drains its one retained read before using the client',async()=>{
  const {value,rows,entries,events,host}=fixture();let release;value.client.get=()=>new Promise(resolve=>{release=resolve;});const hover=value.requestLibraryHover(rows[0]);value.run=LibraryPanel.prototype.run;
  for(const row of rows)row.removeAttribute=()=>{};
  const action=value.run(value.library,async()=>events.push('foreground'));assert.equal(events.includes('foreground'),false);assert.equal(host.hidden,true);release(entries[0]);await hover;await action;assert.equal(events.at(-1),'foreground');assert.equal(value.working,false);assert.equal(value.hoverTask,null);
});

test('Hover scheduling is single-owner/cancellable and Escape dismisses a tooltip without closing Library',()=>{
  const {value,rows,event,host}=fixture(),timers=new Map();let next=0;const priorSet=globalThis.setTimeout,priorClear=globalThis.clearTimeout;
  globalThis.setTimeout=callback=>{timers.set(++next,callback);return next;};globalThis.clearTimeout=id=>timers.delete(id);
  try{const requests=[];value.requestLibraryHover=row=>requests.push(row);value.scheduleLibraryHover(rows[0]);const obsolete=timers.get(next);value.scheduleLibraryHover(rows[1]);assert.equal(timers.size,1);obsolete();assert.equal(requests.length,0);timers.get(next)();assert.deepEqual(requests,[rows[1]]);host.hidden=false;const key=event('Escape');value.handleLibraryKey(key);assert.equal(host.hidden,true);assert.equal(value.library.open,true);assert.equal(key.defaultPrevented,true);}finally{globalThis.setTimeout=priorSet;globalThis.clearTimeout=priorClear;}
});

test('A synchronous speculative reader failure clears its retained task and allows a later hover',()=>authorDocument(async()=>{
  const {value,rows,host}=fixture(),read=value.client.get;
  value.client.get=()=>{throw Error('synthetic read failure');};
  await value.requestLibraryHover(rows[0]);assert.equal(value.hoverTask,null);assert.equal(host.hidden,true);
  value.client.get=read;await value.requestLibraryHover(rows[0]);assert.equal(host.hidden,false);
  value.cancelLibraryHover();assert.equal(host.hidden,true);
}));

test('Carousel window navigation retains bounded windows and focuses a verified cross-window identity only',async()=>{
  const {value,rows,events}=fixture('boards');value.drawItems=async()=>events.push('window');value.selectLibraryItem=async(entry,row)=>events.push({id:entry.id,row});
  await value.focusCarouselIdentity('5');assert.equal(value.galleryOffset,4);assert.equal(events[0],'window');assert.deepEqual(events[1],{id:'5',row:rows[5]});
  events.length=0;await value.navigateLibraryCarousel(1);assert.deepEqual(events,[]);await value.navigateLibraryCarousel(-1);assert.equal(value.galleryOffset,0);assert.deepEqual(events,['window']);
});

test('Failed or obsolete carousel windows cannot select a row or load a board',async()=>{
  for(const mode of ['failed','session','scope']){const {value}=fixture('boards');value.drawItems=async()=>{if(mode==='failed')value.galleryReady=false;if(mode==='session')value.librarySession++;if(mode==='scope')value.pageScope={...value.pageScope};};value.selectLibraryItem=()=>assert.fail('No obsolete selection');await value.focusCarouselIdentity('5');}
});

test('Keyboard and carousel navigation cannot interrupt an admitted Library drag',async()=>{
  for(const view of ['saved','deleted','boards']){const {value,event,events}=fixture(view),drag={id:'captured'};value.drag=drag;await value.handleLibraryKey(event(view==='boards'?'End':'PageDown'));await value.navigateLibraryCarousel(1);await value.focusCarouselIdentity('5');assert.deepEqual(events,[]);assert.equal(value.drag,drag);}
});
