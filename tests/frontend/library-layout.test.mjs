import test from 'node:test';
import assert from 'node:assert/strict';
import {LIBRARY_RAIL,libraryRailWidth,libraryRailPreference,blankLibraryMessage,installLibraryLayout,installSaveCategoryAction,installCategoryAddOption,SAVE_CATEGORY_ADD,libraryDragPreview,reconcileCategoryRows} from '../../custom_components/vestahome/frontend/library-layout.js';
import {recordNode} from './record-test-dom.mjs';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {LibraryNavigation} from '../../custom_components/vestahome/frontend/library-navigation.js';
import {libraryEmptyText} from '../../custom_components/vestahome/frontend/library-board-rows.js';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';

test('Retained row bounds are all measured before the first animation starts',()=>{
  const host=recordNode(),rows=Array.from({length:20},()=>recordNode()),events=[],animations=[];
  host.append(...rows);host.scrollTop=123;host.scrollLeft=19;
  for(const row of rows){row.getBoundingClientRect=()=>{events.push('measure');return {top:host.children.indexOf(row)*50};};row.animate=frames=>{events.push('animate');animations.push(frames);return {cancel(){}};};}
  reconcileCategoryRows(host,rows.slice(1),{positions:new Map(rows.map((row,index)=>[row,index*50]))});
  assert.equal(events.indexOf('animate'),19);assert.equal(events.slice(19).includes('measure'),false);
  assert.equal(animations.length,19);assert.ok(animations.every(frames=>frames[0].transform==='translateY(50px)'));
  assert.deepEqual(host.children,rows.slice(1));assert.equal(host.scrollTop,123);assert.equal(host.scrollLeft,19);
});

test('Unchanged or nonanimated reconciliation never measures geometry; new rows have no animation origin',()=>{
  const host=recordNode(),a=recordNode(),b=recordNode(),added=recordNode();host.scrollTop=41;host.scrollLeft=19;host.append(a,b);
  let reads=0;for(const row of [a,b,added])row.getBoundingClientRect=()=>{reads++;return {top:host.children.indexOf(row)*50};};
  reconcileCategoryRows(host,[a,b]);assert.equal(reads,0);
  reconcileCategoryRows(host,[b,a],{animate:false});assert.equal(reads,0);assert.deepEqual(host.children,[b,a]);
  added.getBoundingClientRect=()=>assert.fail('A newly inserted row cannot animate from an old position');
  reconcileCategoryRows(host,[b,a,added]);assert.equal(reads,4);assert.equal(host.scrollTop,41);assert.equal(host.scrollLeft,19);
});

test('Explicit pre-update animation origins remain effective even when row membership is unchanged',()=>{
  const host=recordNode(),row=recordNode(),animations=[];host.append(row);row.getBoundingClientRect=()=>({top:50});row.animate=frames=>{animations.push(frames);return {};};
  reconcileCategoryRows(host,[row],{positions:new Map([[row,10]])});assert.equal(animations.length,1);assert.equal(animations[0][0].transform,'translateY(-40px)');
});

test('Opaque drag visual follows the pointer and removes its listeners on every exit path',()=>{
  for(const exit of ['drop','dragend','Escape','dispose']){
    const classes=new Set(['category-dragging']),removed=[],listeners=new Map(),image={style:{},setAttribute(){},remove(){this.attached=false;}};let captured,appended;
    const document={body:{append(node){node.attached=true;}},defaultView:{innerWidth:400,innerHeight:300},createElement:tag=>{assert.equal(tag,'canvas');return image;},addEventListener:(type,handler)=>listeners.set(type,handler),removeEventListener:(type,handler)=>{assert.equal(listeners.get(type),handler);listeners.delete(type);}};
    const preview={style:{},querySelectorAll:()=>[],getBoundingClientRect:()=>({width:170,height:44}),removeAttribute:name=>removed.push(name),setAttribute(){},classList:{add:name=>classes.add(name),remove:name=>classes.delete(name)},remove(){this.removed=true;}};
    const row={ownerDocument:document,cloneNode:()=>preview,getBoundingClientRect:()=>({width:170,height:44}),parentElement:{append:value=>appended=value}};
    const cleanup=libraryDragPreview(row,{clientX:100,clientY:60,dataTransfer:{setDragImage:(...args)=>{assert.equal(args[0].attached,true);captured=args;}}});
    assert.equal(appended,preview);assert.deepEqual(captured,[image,0,0]);assert.equal(image.width,1);assert.equal(image.height,1);assert.deepEqual(removed,['data-category-id','data-item','id','tabindex']);assert.ok(classes.has('library-drag-preview'));assert.ok(!classes.has('category-dragging'));assert.equal(preview.inert,true);assert.equal(preview.style.left,'116px');assert.notEqual(preview.removed,true);
    listeners.get('dragover')({clientX:390,clientY:290});assert.equal(preview.style.left,'222px');assert.equal(preview.style.top,'248px');
    if(exit==='dispose')cleanup();else if(exit==='Escape')listeners.get('keydown')({key:'Escape'});else listeners.get(exit)();
    assert.equal(preview.removed,true);assert.equal(image.attached,false);assert.equal(listeners.size,0);cleanup();
  }
  libraryDragPreview({cloneNode:()=>assert.fail('Unsupported drag image must not clone a row')},{dataTransfer:{}});
});

test('A board drag clones only verified preview pixels, without its tile label or live identity',()=>{
  const classes=new Set(),removed=[],listeners=new Map();let appended;
  const preview={style:{},querySelectorAll:()=>[],getBoundingClientRect:()=>({width:210,height:70}),removeAttribute:name=>removed.push(name),setAttribute(){},classList:{add:name=>classes.add(name),remove(){}},remove(){this.removed=true;}};
  const board={cloneNode:()=>preview,getBoundingClientRect:()=>({width:210,height:70})};
  const document={body:{append(){}},defaultView:{innerWidth:900,innerHeight:700},createElement:()=>({style:{},setAttribute(){},remove(){}}),addEventListener:(name,handler)=>listeners.set(name,handler),removeEventListener:name=>listeners.delete(name)};
  const row={ownerDocument:document,cloneNode:()=>assert.fail('The board label and actions must not enter its drag visual'),querySelector:selector=>{assert.equal(selector,'[data-thumbnail]');return board;},parentElement:{append:node=>appended=node}};
  const cleanup=libraryDragPreview(row,{clientX:20,clientY:20,dataTransfer:{setDragImage(){}}});
  assert.equal(appended,preview);assert.equal(preview.style.width,'210px');assert.equal(preview.inert,true);assert.ok(classes.has('library-board-drag-preview'));assert.ok(removed.includes('data-thumbnail'));cleanup();assert.equal(preview.removed,true);assert.equal(listeners.size,0);
  row.querySelector=()=>({cloneNode:()=>assert.fail('Do not drag a different visible carousel board')});
  const endRotation=libraryDragPreview(row,{clientX:20,clientY:20,dataTransfer:{setDragImage(){}}},{label:'',board});
  assert.equal(appended,preview);endRotation();
  document.createElement=tag=>recordNode(tag);
  const endEmpty=libraryDragPreview(row,{clientX:20,clientY:20,dataTransfer:{setDragImage(){}}},{label:'',board:null});
  assert.equal(appended.hidden,true);endEmpty();
});

test('Saved drag upgrades its compact label to board pixels only while the gesture is active',async()=>{
  for(const cancelled of [false,true]){
    const listeners=new Map(),body=recordNode(),host=recordNode(),row=recordNode(),board=recordNode();host.append(row);
    const decorate=node=>{node.getBoundingClientRect=()=>({width:210,height:70});return node;};
    row.ownerDocument={body,defaultView:{innerWidth:500,innerHeight:300},createElement:tag=>decorate(recordNode(tag)),addEventListener:(name,handler)=>listeners.set(name,handler),removeEventListener:name=>listeners.delete(name)};
    row.cloneNode=()=>assert.fail('A Saved record should not clone its action buttons');
    let complete;const loaded=new Promise(resolve=>complete=resolve);
    const cleanup=libraryDragPreview(row,{clientX:20,clientY:20,dataTransfer:{setDragImage(){}}},{label:'Saved fixture',loadBoard:()=>loaded});
    const placeholder=host.children[1];assert.equal(placeholder.textContent,'Saved fixture');
    placeholder.replaceWith=next=>{placeholder.remove();host.append(next);};decorate(board);
    await Promise.resolve();if(cancelled)cleanup();complete(board);
    await loaded;await Promise.resolve();await Promise.resolve();
    assert.equal(host.children.includes(board),!cancelled);
    if(!cancelled)assert.match(board.className,/\blibrary-board-drag-preview\b/);
    cleanup();assert.deepEqual(host.children,[row]);assert.equal(listeners.size,0);
  }
});

test('Saved focus encloses its row, editors contrast, and Add category advertises drag and drop',()=>shell(async value=>{
  installLibraryLayout(value.root,value.layout,value.sidebar,value.content);const css=value.root.children.at(-1).textContent;
  assert.match(css,/saved-board-row:has\(>\[data-item\]:focus-visible\)\{outline:2px solid/);
  assert.match(css,/\.deleted-board-origin:has\(\.bundled-row-label\)\{margin-inline-end:25px\}/);
  assert.match(css,/\.deleted-row-selection:has\(>\[data-item\]:focus\)\{outline:none\}/);
  assert.match(styles,/\[data-record-list-row\]:focus-within,[^{]+\[data-record-list-selection\]>\[data-record-list-choice\]/);
  assert.match(css,/\.saved-row-selection\{[^}]*grid-template-columns:minmax\(0,1fr\) var\(--library-record-category-width\)/);
  assert.doesNotMatch(css,/\.deleted-row-selection\{[^}]*grid-template-columns:/);
  assert.match(css,/\.deleted-row-selection>\.deleted-board-origin\{margin-inline-end:0\}/);
  assert.match(css,/\.saved-inline-editor\{[^}]*minmax\(0,3fr\) minmax\(0,2fr\) max-content;[^}]*align-items:center/);
  assert.match(css,/saved-inline-editor :is\(input,select\)\{[^}]*height:40px;[^}]*background-color:var\(--vh-surface-inset\);border:1px solid transparent/);
  assert.match(css,/\.saved-inline-editor \.saved-edit-actions>button\{height:36px;min-height:36px;max-height:36px/);
  assert.match(styles,/\[data-record-list-row\]:has\(>\[data-saved-editor\]\)>:not\(\[data-saved-editor\]\)\{display:none/);
  assert.match(css,/saved-board-row\.library-record-board-row\{grid-template-columns:minmax\(0,1fr\) auto\}/);
  assert.match(styles,/\[data-record-list-row\]:not\(:has\(\[data-saved-editor\]\)\)\{[^}]*grid-template-columns:minmax\(0,1fr\) max-content/);
  assert.doesNotMatch(css,/saved-board-row\.library-record-board-row:where[^{]*\{[^}]*grid-template-columns/);
  assert.match(css,/library-dragging \[data-add-category\]\{border:2px dotted/);
  assert.match(css,/data-add-category\]\[data-drop-position="move"\].*outline:2px solid var\(--vh-text-accent\).*border-radius:4px/);
}));

test('Dropdown category creation leaves no stale separate-button references in Library startup',async()=>{
  const {readFileSync}=await import('node:fs');const source=readFileSync(new URL('../../custom_components/vestahome/frontend/library-panel.js',import.meta.url),'utf8');
  assert.doesNotMatch(source,/data-save-add-category/);
});

test('Saved and Deleted pin shared lowercase board wording in a centered collection overlay',()=>shell(async value=>{
  for(const product of ['Flagship','Note'])for(const rotations of [false,true]){
    const items=rotations?'rotations':'boards';
    assert.equal(libraryEmptyText('boards',{product,rotations}),`no ${product} ${items} in this category`);
    for(const view of ['saved','deleted']){
      assert.equal(libraryEmptyText(view,{product,rotations}),`no ${view} ${product} ${items}`);
      assert.equal(libraryEmptyText(view,{product,rotations,category:'category'}),`no ${product} ${items} in this category`);
    }
  }
  installLibraryLayout(value.root,value.layout,value.sidebar,value.content);const css=value.root.children.at(-1).textContent;
  assert.match(css,/\[data-library-content\]\{display:grid;grid-template-rows:auto minmax\(0,1fr\);overflow:hidden/);
  assert.match(css,/\[data-items\]\{grid-row:2;grid-column:1;margin:0;border:1px solid var\(--divider-color\);border-radius:6px/);
  assert.doesNotMatch(styles,/data-record-rotations\]\)\{margin-block-start:/);
  assert.match(css,/\[data-empty\]\{grid-row:2;grid-column:1;display:grid;place-items:center;text-align:center;color:var\(--vh-text-secondary\);margin:0/);
  assert.match(css,/\[data-empty\]:empty\{display:none\}/);
}));

test('Library category rail and idle rows are unshaded while hover and selection remain distinct',()=>shell(async value=>{
  installLibraryLayout(value.root,value.layout,value.sidebar,value.content);const css=value.root.children.at(-1).textContent;
  assert.match(css,/\[data-library-sidebar\],\.desktop-library \[data-category-rail\]\{background:transparent\}/);
  assert.match(css,/\[data-library-sidebar\] \[data-category-id\]\{background:transparent;border-color:transparent\}/);
  assert.match(css,/\[data-category-id\]:hover:not\(:disabled\)\{background:var\(--vh-surface-action\)/);
  assert.match(css,/\[data-category-id\]\[aria-pressed="true"\]\{background:var\(--vh-surface-selected\);border-color:var\(--vh-text-accent\)/);
}));

test('Save category shares the divider and add footer without a separate action button',()=>{
  const previous=globalThis.document,priorOption=globalThis.Option;globalThis.document={createElement:()=>({dataset:{}})};globalThis.Option=class {constructor(text,value){this.textContent=text;this.value=value;this.dataset={};}};
  try {
    const picker={dataset:{},value:'saved',children:[],append(...items){this.children.push(...items);}},dialog={dataset:{},querySelector:()=>picker};let opened=0;
    assert.equal(installSaveCategoryAction(dialog,()=>opened++,'Create a new Library category.'),picker);
    assert.equal(picker.children[0].dataset.categoryAddSeparator,'');assert.equal(picker.children[1].textContent,'add');picker.value='__add_category__';picker.onchange();assert.equal(opened,1);assert.equal(picker.value,'saved');
    assert.equal(dialog.dataset.saveBoard,'');assert.match(styles,/\[data-save-board\]>label>:is\(input,select,\.library-category-picker\)\{[^}]*width:calc\(100% - 60px\);margin-inline:30px/);
  } finally {if(previous===undefined)delete globalThis.document;else globalThis.document=previous;if(priorOption===undefined)delete globalThis.Option;else globalThis.Option=priorOption;}
});

test('Saved category picker appends a separator and add action without submitting the sentinel as a category',()=>{
  const priorDocument=globalThis.document,priorOption=globalThis.Option;globalThis.document={createElement:()=>({dataset:{}})};globalThis.Option=class {constructor(text,value){this.textContent=text;this.value=value;this.dataset={};}};
  try{const select={dataset:{},value:'saved',children:[],append(...items){this.children.push(...items);}};let called=0;installCategoryAddOption(select,()=>called++);assert.equal(select.children.length,2);assert.equal(select.children[0].dataset.categoryAddSeparator,'');assert.equal(select.children[1].dataset.categoryAdd,'');assert.equal(select.children[1].textContent,'add');select.value='custom';select.onchange();select.value='__add_category__';select.onchange();assert.equal(select.value,'custom');assert.equal(called,1);}
  finally{if(priorDocument===undefined)delete globalThis.document;else globalThis.document=priorDocument;if(priorOption===undefined)delete globalThis.Option;else globalThis.Option=priorOption;}
});

test('Library follow-up spacing uses shared icon width, ten-pixel metadata/rail insets and a twenty-pixel Save gap',()=>shell(async value=>{
  installLibraryLayout(value.root,value.layout,value.sidebar,value.content);const css=value.root.children.at(-1).textContent;
  assert.match(css,/\[data-add-category\]\{[^}]*align-self:center[^}]*margin: auto auto 10px/);assert.match(css,/\.saved-board-row :is\(time,\.deleted-board-type\)\{margin-inline-start:10px/);
  assert.match(styles,/dialog footer button\.delete-button\[data-icon-only="true"\]\{width:46px;min-width:46px;max-width:46px;padding:4px;flex:0 0 46px/);
  assert.match(styles,/dialog\[data-compact-save\]>footer\{margin-top:20px/);
}));

function node() {
  const classes=new Set(),capture=new Set();
  return {children:[],dataset:{},attributes:{},listeners:new Map(),open:false,isConnected:true,
    classList:{add:value=>classes.add(value),remove:value=>classes.delete(value),toggle(value,on){if(on)classes.add(value);else classes.delete(value);},contains:value=>classes.has(value)},
    style:{setProperty(key,value){this[key]=value;}},
    append(...children){this.children.push(...children);},insertBefore(child,before){this.children.splice(this.children.indexOf(before),0,child);},
    replaceChildren(...children){this.children=children;},showModal(){this.open=true;},close(){this.open=false;this.onclose?.();},
    setAttribute(key,value){this.attributes[key]=value;},getBoundingClientRect(){return {width:960};},
    setPointerCapture:id=>capture.add(id),hasPointerCapture:id=>capture.has(id),releasePointerCapture:id=>capture.delete(id),
    addEventListener(type,listener){this.listeners.set(type,listener);},focus(){this.focused=true;},querySelector(){return null;}};
}
async function shell(action) {
  const previous=globalThis.document;globalThis.document={createElement:()=>node()};
  try {
    const root=node(),layout=node(),sidebar=node(),content=node(),detail=node(),utilities=node();layout.append(sidebar,content);
    root.querySelector=()=>detail;sidebar.querySelector=()=>utilities;
    await action({root,layout,sidebar,content,detail,utilities});
  } finally {if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
}

test('Saved and Deleted keep the inset list mounted while switching and never expose the previous contents',()=>shell(async value=>{
  const {root,content,sidebar,layout,utilities,detail}=value;
  const list=node(),category=node(),status=node(),previous=node(),add=node();
  list.append(previous);content.append(list);sidebar.append(utilities,add);
  sidebar.querySelector=key=>key==='[data-add-category]'?add:null;
  root.querySelector=key=>key==='[data-items]'?list:key==='[data-category]'?category:key==='[data-status]'?status:detail;
  root.open=true;root.dataset.deletedCategories='true';
  const writes=[],carousel={hidden:true},prev={disabled:true},next={disabled:true};
  const nav=new LibraryNavigation({get view(){return root.dataset.libraryView;},surface:{querySelector:key=>({
    '[data-items]':list,'[data-carousel]':carousel,'[data-carousel-prev]':prev,'[data-carousel-next]':next,
  })[key]}});
  layout.style.setProperty=(key,v)=>writes.push([key,v]);
  const controller=installLibraryLayout(root,layout,sidebar,content,{onResize:()=>nav.syncCarouselButtons()});
  controller.view('boards');writes.length=0;
  let measurements=0;
  Object.defineProperty(list,'clientWidth',{get(){measurements++;return 120;}});
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{library:root,workspace:{isConnected:true},
    client:{},view:'boards',libraryLayout:controller,run:(_dialog,read)=>read(()=>{})});
  let reads=0;
  for(const view of ['saved','deleted','saved']){
    const held=Promise.withResolvers(),rows=[...list.children];
    panel.navigateLibraryItems=async()=>{reads++;await held.promise;list.replaceChildren(node());controller.view(view);};
    const opening=panel.switchLibraryView(view),before=reads;
    assert.equal(root.dataset.librarySwitching,'true');assert.equal(root.dataset.libraryView,view);
    assert.equal(content.children[0],list);assert.deepEqual(list.children,rows);
    panel.activateLibraryTab({dataset:{view}},true);assert.equal(reads,before);
    held.resolve();await opening;
    assert.equal(root.dataset.librarySwitching,undefined);assert.equal(content.children[0],list);
    const current=list.children[0];list.scrollTop=82;current.focus();
    panel.activateLibraryTab({dataset:{view}},true);
    assert.equal(list.children[0],current);assert.equal(current.focused,true);assert.equal(list.scrollTop,82);
  }
  assert.equal(reads,3);assert.deepEqual(writes,[]);assert.equal(measurements,0);
  assert.equal(carousel.hidden,true);assert.equal(prev.disabled,true);assert.equal(next.disabled,true);
  assert.match(styles,/data-library-switching="true"\] :is\(\[data-items\],\.library-record-rotation-list\)>\*[^{}]*\{visibility:hidden/);
  assert.doesNotMatch(styles,/data-library-switching="true"\] :is\(\[data-items\],\[data-detail\]/);
}));

test('Category divider uses WPF bounds and protects the available board width',()=>{
  assert.deepEqual(LIBRARY_RAIL,{minimum:130,maximum:360,initial:170});
  assert.equal(libraryRailWidth(NaN),170);assert.equal(libraryRailWidth(-500),130);assert.equal(libraryRailWidth(10000),360);
  assert.equal(libraryRailWidth(360,500),160);assert.equal(libraryRailWidth(360,300),130);
});

test('Category scrolling does not reserve duplicate gutters between counts and divider',()=>shell(async value=>{
  installLibraryLayout(value.root,value.layout,value.sidebar,value.content);const css=value.root.children.at(-1).textContent;
  assert.match(css,/data-category-rail\]\{box-sizing:border-box;grid-template-columns:minmax\(0,1fr\);overflow-x:hidden\}/);
  assert.match(css,/:is\(\[data-category-rail\],\.rotation-categories\)\{padding-inline-end:8px;scrollbar-gutter:stable\}/);
  assert.match(css,/grid-template-columns:var\(--library-rail,170px\) 6px/);
}));

test('Busy-control rule outranks the carousel disabled opacity without brightening all disabled buttons',()=>shell(async({root,layout,sidebar,content})=>{
  installLibraryLayout(root,layout,sidebar,content,{preference:{read:()=>170,write(){}}});
  const css=root.children.find(child=>child.textContent?.includes('data-library-busy'))?.textContent;
  assert.match(css,/\.desktop-library\[data-library-view\] button\[data-library-busy\]:disabled\{opacity:1;cursor:progress\}/);
  assert.match(css,/\.desktop-library \.library-expander:disabled\{opacity:1;cursor:default\}/);
  assert.match(css,/\[data-category-rail\]\[data-category-pending\] \.category-count\{visibility:hidden\}/);
  assert.doesNotMatch(css,/data-library-loading="true"\] button:disabled/);
}));
test('Empty Graphics preview is a complete independent 132-bit logical board',()=>{
  const first=blankLibraryMessage(),second=blankLibraryMessage();assert.equal(first.rows,6);assert.equal(first.columns,22);assert.equal(first.bits.flat().length,132);assert(first.bits.flat().every(value=>value==='Blank'));
  first.bits[0][0]='A';assert.equal(first.bits[1][0],'Blank');assert.equal(second.bits[0][0],'Blank');
});

test('Main desktop shell alone is resizable and thumbnails stretch independently of label length',()=>shell(async value=>{
  installLibraryLayout(value.root,value.layout,value.sidebar,value.content);const css=value.root.children.at(-1).textContent;
  assert.match(css,/\.desktop-library\{[^}]*min-width:var\(--library-start-width\)[^}]*max-width:calc\(100% - 40px\)[^}]*resize:both/);
  assert.match(css,/thumbnail-list button\{grid-template-columns:minmax\(0,1fr\);justify-content:stretch;background:transparent;border-color:transparent\}/);
  assert.match(css,/\[data-thumbnail\]\{width:210px;height:auto;min-width:0;aspect-ratio:888\/329\}/);
}));

test('Recovery chrome is absent when healthy but returns for errors or unresolved receipts',()=>{
  const value=Object.create(LibraryPanel.prototype),nodes=new Map();value.client={unresolved:false};
  const dialog={querySelector:key=>{if(!nodes.has(key))nodes.set(key,{textContent:''});return nodes.get(key);}};
  value.syncRecoveryControls(dialog);assert.equal(nodes.get('.outcome').hidden,true);assert.equal(nodes.get('[data-retry-library]').hidden,true);
  dialog.querySelector('[data-error]').textContent='Storage not available';value.syncRecoveryControls(dialog);assert.equal(nodes.get('.outcome').hidden,false);
  dialog.querySelector('[data-error]').textContent='';value.client.unresolved=true;value.syncRecoveryControls(dialog);assert.equal(nodes.get('.outcome').hidden,false);
  value.client.unresolved=false;value.syncRecoveryControls(dialog);assert.equal(nodes.get('.outcome').hidden,true);
});

test('Library read failure uses its dedicated Refresh action while unresolved outcomes retain their recovery controls',()=>{
  const value=Object.create(LibraryPanel.prototype),retry={},outcome={},error={textContent:'Unavailable'};
  value.client={unresolved:false};value.refreshRecovery={};value.library={querySelector:selector=>selector==='[data-retry-library]'?retry:selector==='.outcome'?outcome:error};
  value.syncRecoveryControls(value.library);assert.equal(retry.hidden,true);assert.equal(outcome.hidden,true);
  value.client.unresolved=true;value.syncRecoveryControls(value.library);assert.equal(retry.hidden,false);assert.equal(outcome.hidden,false);
});

test('Divider exposes keyboard bounds, Home/End and coarse/fine arrow changes',()=>shell(async value=>{
  const shell=installLibraryLayout(value.root,value.layout,value.sidebar,value.content),split=shell.splitter;
  let prevented=0;const key=(key,shiftKey=false)=>split.onkeydown({key,shiftKey,preventDefault(){prevented++;},stopPropagation(){}});
  assert.equal(split.attributes.role,'separator');assert.equal(split.attributes['aria-orientation'],'vertical');key('End');assert.equal(shell.width(),360);key('Home');assert.equal(shell.width(),130);key('ArrowRight');assert.equal(shell.width(),140);key('ArrowRight',true);assert.equal(shell.width(),160);key('x');assert.equal(prevented,4);
  value.layout.getBoundingClientRect=()=>({width:500});key('End');assert.equal(shell.width(),160);assert.equal(split.attributes['aria-valuemax'],'160');
}));
test('Divider pointer capture is single-owner and releases on cancellation or dialog close',()=>shell(async value=>{
  const shell=installLibraryLayout(value.root,value.layout,value.sidebar,value.content),split=shell.splitter;
  const down={button:0,pointerId:1,clientX:100,preventDefault(){}};split.onpointerdown(down);split.onpointerdown({...down,pointerId:2});assert.equal(split.hasPointerCapture(2),false);
  split.onpointermove({pointerId:1,clientX:130});assert.equal(shell.width(),200);split.onpointercancel();assert.equal(split.hasPointerCapture(1),false);split.onpointermove({pointerId:1,clientX:500});assert.equal(shell.width(),170);
  split.onpointerdown(down);shell.retire();assert.equal(split.hasPointerCapture(1),false);
}));

test('Width preference reads only its versioned scalar and rejects malformed or out-of-range storage',()=>{
  const key='vestahome.library.category-width.v1';
  for(const value of [null,'',' ','129','361','NaN','Infinity','230px','230.5','0230','{"width":230}','9'.repeat(1000)]){
    const preference=libraryRailPreference(()=>({getItem:requested=>{assert.equal(requested,key);return value;}}));assert.equal(preference.read(),170);
  }
  for(const value of ['130','230','360'])assert.equal(libraryRailPreference(()=>({getItem:()=>value})).read(),Number(value));
  const writes=[];libraryRailPreference(()=>({setItem:(...args)=>writes.push(args)})).write(999);
  assert.deepEqual(writes,[[key,'360']]);
  for(const source of [()=>undefined,()=>{throw new Error('denied');},()=>({getItem(){throw new Error('denied');},setItem(){throw new Error('quota');}})]){
    const preference=libraryRailPreference(source);assert.equal(preference.read(),170);assert.doesNotThrow(()=>preference.write(230));
  }
});

test('Completed pointer and keyboard adjustments survive controller recreation; cancelled drags never write',()=>shell(async value=>{
  let stored='230';const writes=[],preference=libraryRailPreference(()=>({getItem:()=>stored,setItem:(_key,next)=>{stored=next;writes.push(next);}}));
  const controller=installLibraryLayout(value.root,value.layout,value.sidebar,value.content,{preference}),split=controller.splitter;
  assert.equal(controller.width(),230);const down={button:0,pointerId:1,clientX:100,preventDefault(){}};
  split.onpointerdown(down);split.onpointermove({pointerId:1,clientX:130});assert.deepEqual(writes,[]);
  split.onpointerup({pointerId:2});assert.deepEqual(writes,[]);split.onpointerup({pointerId:1});assert.deepEqual(writes,['260']);
  for(const cancel of [()=>split.onpointercancel(),()=>split.onlostpointercapture(),()=>controller.retire()]){
    split.onpointerdown(down);split.onpointermove({pointerId:1,clientX:180});cancel();assert.equal(controller.width(),260);assert.deepEqual(writes,['260']);
  }
  split.onkeydown({key:'ArrowRight',preventDefault(){},stopPropagation(){}});assert.equal(stored,'270');
  const reopened=installLibraryLayout(value.root,value.layout,value.sidebar,value.content,{preference});assert.equal(reopened.width(),270);
}));

test('Resize clamps rendered width without saving it, restores preferred width, and releases observer ownership',()=>shell(async value=>{
  const previous=globalThis.ResizeObserver,events=[];let callback;globalThis.ResizeObserver=class {constructor(action){callback=action;}observe(target){assert.equal(target,value.layout);events.push('observe');}disconnect(){events.push('disconnect');}};
  try{
    const preference={read:()=>300,write:()=>assert.fail('Viewport changes never replace the saved width')},controller=installLibraryLayout(value.root,value.layout,value.sidebar,value.content,{preference});
    value.root.open=true;controller.view('boards');assert.equal(controller.width(),300);value.layout.getBoundingClientRect=()=>({width:500});callback();assert.equal(controller.width(),160);assert.equal(controller.splitter.attributes['aria-valuemax'],'160');
    controller.view('saved');assert.equal(events.at(-1),'disconnect');value.layout.getBoundingClientRect=()=>({width:960});controller.view('boards');assert.equal(controller.width(),300);
    const retired=callback;controller.retire();assert.equal(events.at(-1),'disconnect');controller.view('boards');assert.equal(events.at(-1),'observe');
    value.layout.getBoundingClientRect=()=>({width:500});retired();assert.equal(controller.width(),300);callback();assert.equal(controller.width(),160);
  }finally{if(previous===undefined)delete globalThis.ResizeObserver;else globalThis.ResizeObserver=previous;}
}));
test('Dragging highlights the category drop target until drop or close',()=>shell(async value=>{
  const controller=installLibraryLayout(value.root,value.layout,value.sidebar,value.content);
  for(const finish of [value.root.listeners.get('drop'),controller.retire]){
    value.root.listeners.get('dragstart')({target:{closest:()=>node()}});
    assert.equal(value.root.classList.contains('library-dragging'),true);
    finish();assert.equal(value.root.classList.contains('library-dragging'),false);
  }
}));
test('Shared shell keeps fixed geometry, scopes it to the main Library, and keeps secondary category dialogs compact',()=>shell(async value=>{
  const controller=installLibraryLayout(value.root,value.layout,value.sidebar,value.content);const css=value.root.children.at(-1).textContent;
  assert.match(css,/\.dialog-titlebar>\[data-library-product-title\]\{[^}]*inset-inline:0[^}]*text-align:center[^}]*pointer-events:none[^}]*color:var\(--vh-text-primary\)/);
  assert.match(css,/--library-start-width:min\(1175px,calc\(100% - 40px\)\);width:var\(--library-start-width\)/);assert.match(css,/height:min\(900px,calc\(100dvh - 48px\)\)/);assert.match(css,/height:fit-content/);assert.match(css,/data-library-detail/);
  assert.match(css,/data-category-id\]\{[^}]*justify-content:space-between[^}]*text-align:left/);assert.match(css,/category-count\{[^}]*flex:none[^}]*margin-left:auto[^}]*text-align:right[^}]*tabular-nums/);assert.match(css,/span:first-child\{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis/);
  controller.view('saved');assert(value.layout.classList.contains('flat'));controller.view('boards');assert.equal(value.layout.classList.contains('flat'),false);
  assert.equal(value.detail.dataset.libraryDetail,'');
  assert.match(css,/saved-board-row>\[data-item\]\{display:block;text-align:left/);
  assert.match(css,/not\(\[data-library-view="boards"\]\) \.graphic-colors\{display:none/);
}));
test('Graphics divider retains the desktop category rail and resizing',()=>shell(async value=>{
  const controller=installLibraryLayout(value.root,value.layout,value.sidebar,value.content),css=value.root.children.at(-1).textContent;
  assert.match(css,/grid-template-columns:var\(--library-rail,170px\) 6px minmax\(0,1fr\)/);
  assert.match(css,/data-library-splitter\]\{display:flex/);assert.match(css,/data-library-splitter\]::after\{[^}]*width:4px;height:40px/);
  assert.doesNotMatch(css,/data-category-rail\]\{display:flex;gap:8px;overflow-x:auto;overflow-y:hidden/);assert.match(controller.splitter.title,/Drag to resize/);
  value.layout.getBoundingClientRect=()=>({width:570});controller.apply(190);assert.equal(controller.width(),190);
}));

test('Graphics cards retain WPF-sized previews and single-line names when the category rail resizes',()=>shell(async value=>{
  let resized=0;const controller=installLibraryLayout(value.root,value.layout,value.sidebar,value.content,{onResize:()=>resized++}),css=value.root.children.at(-1).textContent;
  assert.match(css,/\.thumbnail-list>\[data-item\]\{[^}]*flex:0 0 230px/);
  assert.match(css,/\.thumbnail-list \.item-label\{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis/);
  assert.equal(resized,1);controller.apply(130);assert.equal(resized,2);
}));
test('Empty Graphics message overlays the fixed gallery slot instead of moving the preview',()=>shell(async value=>{
  installLibraryLayout(value.root,value.layout,value.sidebar,value.content);const css=value.root.children.at(-1).textContent;
  assert.match(css,/grid-template-rows:var\(--library-carousel-height\) auto auto minmax\(0,1fr\)/);
  assert.match(css,/graphic-colors\{[^}]*min-height:156px;[^}]*overflow:visible/);
  assert.match(css,/input\[type="range"\]\{[^}]*width:calc\(100% - 40px\);max-width:100%;min-width:0;margin:0 20px;padding:0/);
  assert.match(css,/footer\{display:grid;grid-template-columns:auto minmax\(0,1fr\) auto;align-items:center/);
  assert.match(css,/data-library-view="boards"\] \[data-items\]\{grid-row:1;grid-column:1;box-sizing:border-box;height:100%;min-height:0/);
  assert.match(css,/data-library-view="boards"\] \[data-empty\]\{grid-row:1;grid-column:1;display:grid;place-items:center;margin:0/);
  assert.match(css,/data-library-content\]\{position:relative/);
  assert.match(css,/data-library-sidebar\]\{[^}]*padding:0;[^}]*scrollbar-gutter:auto/);
  assert.match(css,/data-library-content\]\{[^}]*padding-inline-start:var\(--library-content-inset,8px\)/);
}));

test('Graphics configuration uses WPF-referenced insets and wider group/swatch spacing',()=>shell(async value=>{
  installLibraryLayout(value.root,value.layout,value.sidebar,value.content);const css=value.root.children.at(-1).textContent;
  assert.match(css,/graphic-color-options\{[^}]*gap:12px 18px;margin-inline:20px;padding:8px 12px/);
  assert.match(css,/graphic-swatches\{[^}]*gap:8px/);
  assert.match(css,/graphic-density-label\{margin-top:20px/);
  assert.match(css,/category-inline-editor\{[^}]*grid-template-columns:minmax\(0,1fr\) auto/);
  assert.match(css,/data-category-id\]\[hidden\]\{display:none/);
}));

test('Product carousel flanks the thumbnail track with WPF-sized arrows',()=>shell(async value=>{
  installLibraryLayout(value.root,value.layout,value.sidebar,value.content);const css=value.root.children.at(-1).textContent;
  assert.match(css,/data-library-view="boards"\] \[data-library-content\]\{--library-carousel-height:168px;[^}]*padding-top:24px;display:grid/);
  assert.match(css,/data-carousel\]\{grid-row:1;grid-column:1;display:grid;grid-template-columns:32px minmax\(0,1fr\) 32px/);
  assert.match(css,/data-items\]\{grid-row:1;grid-column:1;[^}]*margin:0 38px;padding-inline:0/);
  assert.match(css,/data-carousel\] button\{width:32px;min-width:32px;height:72px;[^}]*pointer-events:auto/);
  assert.match(css,/data-items\]\{[^}]*display:flex;align-items:center;[^}]*padding-block:4px;overflow-x:auto;overflow-y:hidden/);
  assert.match(css,/data-carousel-prev\]\{grid-column:1\}/);assert.match(css,/data-carousel-next\]\{grid-column:3\}/);
  assert.match(css,/data-carousel-position\]\{position:absolute;[^}]*clip-path:inset\(50%\)/);
  assert.match(css,/data-carousel\]\{[^}]*background:transparent/);
  assert.match(css,/thumbnail-list>\[data-item\]\+\[data-item\]::before\{[^}]*width:1px;[^}]*pointer-events:none/);
}));

test('Cold tab and expander switches use the visible scrollport before any category rows arrive',()=>shell(async value=>{
  const ownerDocument={defaultView:{getComputedStyle:()=>({paddingInlineEnd:'8px'})}};
  const rails=new Map(['[data-category-rail]','.rotation-categories','.library-record-rotation-categories'].map(selector=>[
    selector,{ownerDocument,clientWidth:0,children:[],getBoundingClientRect:()=>({left:100})}
  ]));
  value.sidebar.getBoundingClientRect=()=>({left:100,right:300});
  value.sidebar.querySelector=selector=>rails.get(selector)??null;
  value.root.dataset.deletedCategories='true';
  const controller=installLibraryLayout(value.root,value.layout,value.sidebar,value.content);
  for(const [view,selector] of [['boards','[data-category-rail]'],['saved','[data-category-rail]'],
    ['saved','.library-record-rotation-categories'],['deleted','[data-category-rail]'],['boards','.rotation-categories']]){
    for(const rail of rails.values()){rail.clientWidth=0;rail.children=[];}
    const rail=rails.get(selector);
    rail.clientWidth=185;
    controller.view(view);
    assert.equal(value.layout.style['--library-content-inset'],'23px');
    rail.children.push(node());
    controller.syncInsets();
    assert.equal(value.layout.style['--library-content-inset'],'23px');
  }
}));

test('Only the existing add-category button opens new-category move review on a board drop',()=>{
  for(const permanent of [true]){
    const value=Object.create(LibraryPanel.prototype),library=node(),nodes=new Map(),opened=[];
    library.open=true;library.querySelectorAll=()=>[];library.contains=()=>true;library.querySelector=key=>{if(!nodes.has(key))nodes.set(key,node());return nodes.get(key);};
    Object.assign(value,{library,view:'boards',epoch:1,librarySession:2,workspace:{isConnected:true},client:{unresolved:false},working:false,railReady:true,savedId:'saved',pageScope:{category_id:'saved',generation:3},categoryPage:{generation:3,entries:[]},pageEntries:[{id:'item',revision:1,category_id:'saved'}],cancelLibraryHover(){},openNewCategory:source=>opened.push(source),model:{generation:3,savedId:'saved',records:new Map([['item',{revision:1}]]),create(){assert.fail('Drop must not create a category');}},newCategory:{querySelector:()=>node()}});
    const source=node(),add=node(),dataTransfer={types:[],clearData(){this.types=[];},setData(type){this.types.push(type);}};
    source.dataset.item='item';source.hasAttribute=key=>key==='data-item';source.closest=()=>source;add.hasAttribute=key=>key==='data-add-category';add.closest=()=>add;add.getBoundingClientRect=()=>({x:0,y:0,width:100,height:40});
    value.installLibraryDrag();
    library.listeners.get('dragstart')({target:source,dataTransfer,preventDefault(){assert.fail('Valid board drag');}});
    let accepted=false;library.listeners.get('drop')({target:add,dataTransfer,clientX:20,clientY:20,preventDefault(){accepted=true;},stopPropagation(){}});
    assert(accepted);assert.equal(opened.length,1);assert.equal(opened[0].id,'item');assert.equal(opened[0].revision,1);
    assert.equal([...nodes.keys()].some(key=>key.includes('move-new')||key.includes('item-new-category')),false);
  }
});

function categoryDropFixture(original=true,usersOnly=false) {
  const value=Object.create(LibraryPanel.prototype),library=node(),nodes=new Map(),source=node(),add=node(),reads=[],writes=[];
  const item={id:'graphic',revision:'1',category_id:'category',is_original:original,trashed:false,hidden:false};
  library.open=true;library.querySelectorAll=()=>[];library.contains=()=>true;library.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,node());return nodes.get(selector);};
  source.dataset.item=item.id;source.hasAttribute=key=>key==='data-item';source.closest=()=>source;add.closest=()=>add;add.hasAttribute=key=>key==='data-add-category';add.getBoundingClientRect=()=>({x:0,y:0,width:100,height:44});
  const edit=node();edit.querySelector=library.querySelector;
  const authority={collection:'collection',policy_revision:'2'};
  Object.assign(value,{library,edit,view:'boards',epoch:1,librarySession:2,workspace:{isConnected:true},working:false,railReady:true,savedId:'saved',pageScope:{category_id:'category',generation:'3',users_only:usersOnly,authority},categoryPage:{generation:'3',entries:[]},pageEntries:[item],cancelLibraryHover(){},getCarouselMutations:()=>({canAccept:()=>true}),show:dialog=>{dialog.open=true;},mutation:(...args)=>writes.push(args)});
  value.client={owned:true,unresolved:false,get:async(id,op)=>{reads.push({id,op});return {...item};},page:async(op,args)=>{reads.push({op,args});return {generation:'3'};}};
  let pending;value.run=(_dialog,operation)=>(pending=operation(()=>{}));value.installLibraryDrag();
  const dataTransfer={types:[],clearData(){this.types=[];},setData(type){this.types.push(type);}};
  const start=()=>library.listeners.get('dragstart')({target:source,dataTransfer,preventDefault(){assert.fail('Valid board drag');}});
  const drop=()=>{library.listeners.get('drop')({target:add,dataTransfer,clientX:20,clientY:20,preventDefault(){},stopPropagation(){}});return pending;};
  return {value,item,source,nodes,reads,writes,start,drop};
}

test('Actual original and saved-board drops admit the new-category editor without mutation',async()=>{
  for(const original of [true,false]){
    const f=categoryDropFixture(original,!original);f.start();await f.drop();
    assert.equal(f.value.edit.open,true);assert.equal(f.value.editMode,'new-category');assert.equal(f.value.editTarget.id,f.item.id);assert.equal(f.value.editGeneration,'3');assert.equal(f.nodes.get('[data-library-name]').focused,true);assert.deepEqual(f.writes,[]);
    assert.equal(f.reads[0].op,original?'get_original':'get');assert.equal(f.reads[1].args.users_only,!original?true:undefined);
  }
});

test('Detached, revised, reclassified and generation-changed dragged items cannot open category review',async()=>{
  for(const mode of ['detached','revision','category','generation','authority']){
    const f=categoryDropFixture();f.start();
    if(mode==='detached')f.source.isConnected=false;
    f.value.client.get=async()=>{const scope=f.value.pageScope;if(mode==='generation')f.value.pageScope={...scope,generation:'4'};if(mode==='authority')f.value.pageScope={...scope,authority:{...scope.authority,policy_revision:'3'}};return {...f.item,...(mode==='revision'?{revision:'2'}:mode==='category'?{category_id:'other'}:{})};};
    const code={detached:'library_session_changed',generation:'stale_generation',authority:'connected_unauthorized'}[mode]??'stale_revision';
    await assert.rejects(f.drop(),{code});assert.equal(f.value.edit.open,false);assert.deepEqual(f.writes,[]);
  }
});
test('Permanent Graphics clearing renders a blank preview without changing the editor or invoking storage',()=>{
  const value=Object.create(LibraryPanel.prototype),nodes=new Map(),boards=[];
  value.library={querySelector:key=>{if(!nodes.has(key))nodes.set(key,{replaceChildren(){}});return nodes.get(key);},querySelectorAll:()=>[]};value.closeInlineSaved=value.drawGraphicColors=()=>{};value.view='boards';value.selected={id:'previous'};value.board=(_element,message)=>boards.push(message);
  value.clearSelection();assert.equal(value.selected,null);assert.equal(boards.length,1);assert.equal(boards[0].bits.flat().length,132);
});
test('New permanent category uses the receipted mutation and selects its exact returned identity',async()=>{
  const value=Object.create(LibraryPanel.prototype),events=[],input={value:'  New category  '},select={options:[],value:'',add(option){this.options.push(option);}};
  value.working=false;value.client={unresolved:false,get:async(id,op)=>{events.push([id,op]);return {id,name:'New category'};}};value.names={normalize:name=>name.trim(),key:name=>name.trim().toUpperCase()};
  value.categoryCreate={open:true,dataset:{},querySelector:()=>input,close(){this.open=false;events.push('close');}};value.library={querySelector:()=>select};value.run=async(_dialog,action)=>action(()=>{});
  value.mutation=async(command,args)=>{events.push([command,args]);return {references:[{id:'returned-category'}]};};value.categories=async()=>events.push('categories');value.items=async()=>events.push('items');
  const previous=globalThis.Option;globalThis.Option=class {constructor(text,value){this.text=text;this.value=value;}};
  try{await value.createCategory();assert.deepEqual(events,[['add_category',{name:'New category'}],['returned-category','get_category'],'categories','items','close']);assert.equal(select.value,'returned-category');assert.equal(value.railFocus,'returned-category');assert.equal(value.focusAfterElement,null);}finally{if(previous===undefined)delete globalThis.Option;else globalThis.Option=previous;}
});
