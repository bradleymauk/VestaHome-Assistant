import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel,libraryMenuActions,libraryMenuPosition} from '../custom_components/vestahome/frontend/library-panel.js';
import {LibraryClient} from '../custom_components/vestahome/frontend/library-client.js';
import {UI_LABELS} from '../custom_components/vestahome/frontend/board-labels.js';
import {ColorPatternState,createColorPattern,PATTERN_COLORS} from '../custom_components/vestahome/frontend/color-pattern.js';

test('An admitted read hands focus to its new confirmation only after controls unlock; retirement still refuses focus',async()=>{
  for(const retire of [false,true]){
    const value=Object.create(LibraryPanel.prototype),error={textContent:''},status={textContent:''};let focused=0;
    const cancel={disabled:false,focus(){assert.equal(this.disabled,false);focused++;}};
    const parent={open:true,querySelectorAll:()=>[],querySelector:()=>error};
    const dialog={open:false,dataset:{},querySelectorAll:()=>[],querySelector:selector=>selector==='[data-error]'?error:selector==='[data-status]'?status:cancel};
    Object.assign(value,{epoch:2,workspace:{isConnected:true},client:{cancelReads(){}},working:false,library:parent,
      cancelLibraryHover(){},closeLibraryContext(){},closeInlineCategory(){},closeInlineSaved(){},clearDrag(){},
      buttons(){cancel.disabled=this.working;},getDialogLifecycle(){return {present(target){target.open=true;}};}});
    await value.run(parent,async valid=>{valid();value.show(dialog);if(retire)value.epoch++;});
    assert.equal(focused,retire?0:1);assert.equal(value.working,false);
  }
});

// Deliberately small DOM double: tests assert ownership/routing, not rendering
// or native browser focus. Installed-interface cases remain a separate gate.
function node(tag='div') {
  const value={tag,children:[],dataset:{},style:{},attributes:{},classList:{add(){},remove(){}},listeners:new Map(),isConnected:true,disabled:false,open:false,value:'',focused:0,
    setAttribute(key,value){this.attributes[key]=value;},removeAttribute(key){delete this.attributes[key];},getAttribute(key){return this.attributes[key]??null;},hasAttribute(key){return key==='data-item'?this.dataset.item!==undefined:this.attributes[key]!==undefined;},
    append(...children){for(const child of children){child.parentElement=this;this.children.push(child);}},replaceChildren(...children){this.children=[];this.append(...children);},
    querySelectorAll(selector){const all=this.children.flatMap(child=>[child,...child.querySelectorAll('*')]);return selector.startsWith('[data-delete],')?all.filter(child=>selector.includes('[data-context-action="delete"]')&&child.dataset.contextAction==='delete'):selector==='button'?all.filter(child=>child.tag==='button'):selector==='[data-category-id]'?all.filter(child=>child.dataset.categoryId!==undefined):all;},querySelector(selector){return this.querySelectorAll(selector)[0];},
    insertBefore(child,before){if(child.parentElement)child.parentElement.children=child.parentElement.children.filter(value=>value!==child);const index=before?this.children.indexOf(before):this.children.length;this.children.splice(index,0,child);child.parentElement=this;},
    addEventListener(key,listener){this.listeners.set(key,listener);},removeEventListener(key,listener){if(this.listeners.get(key)===listener)this.listeners.delete(key);},
    focus(){this.focused++;if(this.shadow)this.shadow.activeElement=this;},select(){this.selectedText=true;},remove(){this.isConnected=false;if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(child=>child!==this);},
    showModal(){this.open=true;},close(){this.open=false;},getBoundingClientRect(){return {left:20,top:30,bottom:70,right:220,width:200,height:40};},contains(candidate){return candidate===this||this.children.some(child=>child.contains(candidate));},closest(){return this;}
  };return value;
}
async function withDocument(operation) {
  const previous=globalThis.document;globalThis.document={createElement:tag=>node(tag)};
  try{await operation();}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
}

test('Use in playground loads the selected verified variant instead of the original default',()=>withDocument(async()=>{
  const {value,item}=fixture();value.selected={...item,colors:['Red','Blue'],color:'Blue',replacement_id:null};value.client.get=()=>assert.fail('Do not fetch the default original');
  value.client.variant=async(id,color)=>{assert.equal(id,item.id);assert.equal(color,'Blue');return {...value.selected,message:{verified:'Blue'}};};
  value.workspace.edit=operation=>{value.events.push('edit');operation();};value.workspace.draft={load:message=>value.events.push(message)};
  await value.loadSelected();assert.deepEqual(value.events,['edit',{verified:'Blue'}]);assert.equal(value.loaded,true);assert.equal(value.library.open,false);
}));

test('Variant load refuses changed identity revision category lifecycle link selection session or generation',()=>withDocument(async()=>{
  for(const mode of ['identity','revision','category','hidden','link','color','type','selection','session','generation']){
    const {value,item}=fixture();value.selected={...item,colors:['Blue'],color:'Blue',replacement_id:null};const captured=value.selected;
    value.client.variant=async()=>{const reply={...captured};const fields={identity:'id',revision:'revision',category:'category_id',hidden:'hidden',link:'replacement_id',color:'color',type:'is_original'};if(fields[mode])reply[fields[mode]]=mode==='hidden'?true:mode==='type'?false:'changed';if(mode==='selection')value.selected={...captured};return reply;};
    if(mode==='generation')value.client.page=async()=>({generation:'10'});if(mode==='session')value.run=async(_dialog,operation)=>operation(()=>{throw {code:'library_session_changed'};});
    value.workspace.edit=()=>assert.fail('Do not load stale content');await assert.rejects(value.loadSelected(),{code:mode==='generation'?'stale_generation':mode==='session'?'library_session_changed':'stale_revision'});assert.equal(value.library.open,true);assert.equal(value.loaded,undefined);
  }
}));


test('Carousel rename opens a name-only popup without replacing its tile or mutating content',()=>withDocument(async()=>{
  const {value,row,item}=fixture();item.is_original=false;await value.openLibraryContext(row);
  const fields=new Map(),popup=node('dialog');for(const selector of ['h2','[data-name-label]','[data-rename-field]','[data-move-field]','[data-library-name]'])fields.set(selector,node());
  popup.querySelector=selector=>fields.get(selector);value.edit=popup;let shown=null;value.show=dialog=>{shown=dialog;};
  await value.chooseLibraryContext('edit');
  assert.equal(shown,popup);assert.equal(value.editMode,'rename');assert.equal(value.editTarget,item);assert.equal(value.editGeneration,'9');
  assert.equal(fields.get('[data-library-name]').value,item.name);assert.equal(fields.get('[data-move-field]').hidden,true);
  assert.equal(value.focusAfterElement,fields.get('[data-library-name]'));assert.equal(value.inlineCarousel,undefined);assert.equal(row.isConnected,true);assert.deepEqual(value.events,['preview']);
}));

test('Duplicate name/category feedback marks the actual name field and focuses correction',()=>{
  const value=Object.create(LibraryPanel.prototype),dialog=node('dialog'),input=node('input');value.library=node('dialog');dialog.querySelector=()=>input;
  value.markNameError(dialog,'duplicate_category');assert.equal(input.attributes['aria-invalid'],'true');assert.equal(value.focusAfterElement,input);assert.equal(dialog.dataset.validationError,'duplicate_category');
  input.removeAttribute('aria-invalid');value.focusAfterElement=null;value.markNameError(dialog,'library_busy');assert.equal(input.attributes['aria-invalid'],undefined);assert.equal(value.focusAfterElement,null);
});

test('User item load keeps its typed point read and does not request an original variant',()=>withDocument(async()=>{
  const {value,item}=fixture();value.selected={...item,is_original:false,trashed:false};value.client.get=async(id,op)=>{assert.equal(id,item.id);assert.equal(op,'get');return value.selected;};value.client.variant=()=>assert.fail('A user board is not a package variant');value.workspace.edit=operation=>operation();value.workspace.draft={load:message=>value.events.push(message)};
  await value.loadSelected();assert.deepEqual(value.events,[item.message]);assert.equal(value.loaded,true);
}));

test('A held Flagship draft load rechecks display authority before editing',()=>withDocument(async()=>{
  const {value,item}=fixture();
  value.selected={...item,is_original:false,trashed:false};
  value.pageScope.authority={collection:'catalog',policy_revision:'1'};
  const entered=Promise.withResolvers(),release=Promise.withResolvers();
  let revision='1';
  value.client.get=async()=>{entered.resolve();await release.promise;return value.selected;};
  value.client.ownedPolicy=async()=>({collection:'catalog',generation:'9',policy_revision:revision});
  value.workspace.edit=operation=>operation();
  value.workspace.draft={load:message=>value.events.push(message)};
  const rejected=assert.rejects(value.loadSelected(),{code:'connected_unauthorized'});
  await entered.promise;
  revision='2';
  release.resolve();
  await rejected;
  assert.deepEqual(value.events,[]);
  assert.equal(value.library.open,true);
  revision='1';
  await value.loadSelected();
  assert.deepEqual(value.events,[item.message]);
}));

test('Graphic solid colors use admitted order, readable tooltips and selection; other artwork has no controls',()=>withDocument(async()=>{
  const {value,item}=fixture();value.graphicColors=node();const colors=['Red','Orange','Yellow','Green','Blue','Violet','White','Black'];value.selected={...item,color_pattern:true,colors,color:'Blue'};
  value.drawGraphicColors();assert.equal(value.graphicColors.style.visibility,'visible');assert.equal(value.graphicColors.children[0].textContent,UI_LABELS.GraphicColorMode);
  const buttons=value.patternControls.buttons;assert.deepEqual(buttons.map(button=>button.attributes['aria-label']),colors);assert.equal(buttons[4].attributes['aria-pressed'],'true');assert.equal(buttons[4].children[1].children[1].textContent,'Blue');assert.equal(buttons[4].children[1].children[0].dataset.color,'Blue');
  value.selected={...item,color_pattern:false,colors,color:'Blue'};value.drawGraphicColors();assert.equal(value.graphicColors.style.visibility,'hidden');assert.equal(value.patternControls.buttons,buttons);assert.equal(buttons.every(button=>button.disabled),true);assert.equal(value.patternControls.swatches.style.visibility,'hidden');assert.equal(value.patternControls.swatches.inert,true);assert.equal(value.patternControls.swatches.attributes['aria-hidden'],'true');
  value.selected={...item,color_pattern:true,colors,color:'Red',hidden:true};value.drawGraphicColors();assert.equal(value.graphicColors.style.visibility,'hidden');
  assert.equal(value.patternControls.swatches.style.visibility,'hidden');
  value.selected={...item,color_pattern:true,colors,color:'Blue'};value.library.open=false;value.syncGraphicPatternControls();assert.equal(value.patternControls.swatches.style.visibility,'hidden');
  value.library.open=true;value.drawGraphicColors();assert.equal(value.patternControls.swatches.style.visibility,'visible');assert.equal(value.patternControls.swatches.inert,false);
}));

test('Deleted multi-selection revalidates the pointed item/page without mutation and refuses stale reads',()=>withDocument(async()=>{
  const {value,item}=fixture();value.view='deleted';item.hidden=true;const other={...item,id:'second'};value.pageEntries=[item,other];value.client.get=async id=>id===item.id?item:other;
  await value.selectDeletedItem(item);assert.deepEqual([...value.deletedSelection],[item.id]);await value.selectDeletedItem(other,{ctrlKey:true});assert.deepEqual([...value.deletedSelection],[item.id,other.id]);assert.equal(value.selected,other);assert.deepEqual(value.events,['preview','preview']);
  value.client.page=async()=>({generation:'10'});await assert.rejects(value.selectDeletedItem(item),{code:'stale_generation'});assert.equal(value.selected,null);assert.equal(value.deletedSelection.size,0);
  value.client.unresolved=true;await value.selectDeletedItem(item);assert.equal(value.selected,null);
}));

test('Bundled recovery reviews an immutable exact global snapshot before one explicitly confirmed batch',()=>withDocument(async()=>{
  const {value,item}=fixture(),nodes=new Map();value.view='deleted';value.purge=node('dialog');value.purge.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,node());return nodes.get(selector);};
  const entries=[{...item,name:'Candle'},{...item,id:'second',name:'Other'}];value.client.deletedOriginals=async()=>({generation:'11',entries});value.show=dialog=>{dialog.open=true;};
  await value.openBulkRecovery(true);assert.equal(value.purge.open,true);assert.equal(nodes.get('[data-close]').focused,1);assert.equal(value.bulkCapture.generation,'11');assert.deepEqual(value.events,[]);assert.match(nodes.get('p').textContent,/Active replacements stay in Saved as name - revised/);assert.match(nodes.get('p').textContent,/Newer boards are never overwritten/);assert.doesNotMatch(nodes.get('p').textContent,/nothing is published/i);assert.equal(nodes.get('h2').textContent,'Restore deleted boards?');
  entries[0].id='changed';assert.equal(value.bulkCapture.entries[0].id,'original');assert.equal(Object.isFrozen(value.bulkCapture.entries),true);
  value.finishBulkRecovery=async(result,_valid,capture)=>value.events.push({count:result.affected,names:capture.entries.map(entry=>entry.name)});value.mutation=async(command,args)=>{value.events.push({command,args});return {affected:'2',references:[]};};
  await value.restoreBulkSelection();assert.deepEqual(value.events,[{command:'restore_selected',args:{identities:['original','second'],generation:'11'}},{count:'2',names:['Candle','Other']}]);assert.equal(value.bulkCapture,null);assert.equal(value.purge.open,false);
  await value.restoreBulkSelection();assert.equal(value.events.length,2);
}));

test('Selected recovery refuses stale page scope and reports a committed restore separately from refresh failure',()=>withDocument(async()=>{
  const {value,item}=fixture();value.view='deleted';value.deletedSelection=new Set([item.id]);value.client.page=async()=>({generation:'10'});
  await assert.rejects(value.openBulkRecovery(false),{code:'stale_generation'});assert.deepEqual(value.events,[]);
  const nodes=new Map();value.library.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,{textContent:''});return nodes.get(selector);};value.categories=async()=>{throw {code:'library_unavailable'};};await value.finishBulkRecovery({affected:'2'},()=>{});
  assert.equal(nodes.get('[data-status]').textContent,'');assert.match(nodes.get('[data-error]').textContent,/Restore committed/);assert.deepEqual(value.events,[]);
}));

test('Bulk permanent deletion reviews immutable current-page names, focuses Cancel and mutates only on confirmation',()=>withDocument(async()=>{
  const {value,item}=fixture(),nodes=new Map();value.view='deleted';value.purge=node('dialog');value.purge.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,node());return nodes.get(selector);};
  const entries=[{...item,name:'Candle'},{...item,id:'second',name:'Saved copy',is_original:false},{...item,id:'unselected',name:'Keep'}];value.pageEntries=entries;value.deletedSelection=new Set(['original','second']);value.show=dialog=>{dialog.open=true;};
  await value.openBulkPurge();assert.equal(value.purge.open,true);assert.equal(value.purgeMode,'purge-selected');assert.equal(nodes.get('[data-close]').focused,1);assert.equal(value.bulkCapture.command,'purge_selected');assert.deepEqual(value.bulkCapture.entries.map(entry=>entry.name),['Candle','Saved copy']);assert.deepEqual(value.events,[]);
  assert.equal(nodes.get('p').textContent,'Delete the 2 selected boards? This cannot be undone.');assert.deepEqual(nodes.get('[data-recovery-items]').children.map(row=>row.textContent),['Candle','Saved copy']);assert.equal(nodes.get('[data-recovery-items]').children.length,2);
  entries[0].id='changed';value.deletedSelection.clear();assert.equal(value.bulkCapture.entries[0].id,'original');assert.equal(Object.isFrozen(value.bulkCapture.entries[0]),true);
  value.finishBulkPurge=async(result,_valid,capture)=>value.events.push({count:result.affected,ids:capture.entries.map(entry=>entry.id)});value.mutation=async(command,args)=>{value.events.push({command,args});return {affected:'2',references:[]};};
  await value.restoreBulkSelection();assert.deepEqual(value.events,[]);
  await value.purgeBulkSelection();assert.deepEqual(value.events,[{command:'purge_selected',args:{identities:['original','second'],generation:'9'}},{count:'2',ids:['original','second']}]);assert.equal(value.bulkCapture,null);assert.equal(value.purge.open,false);
  await value.purgeBulkSelection();assert.equal(value.events.length,2);
}));

test('Bulk purge rejects stale or empty review and cannot act while an outcome is unresolved',()=>withDocument(async()=>{
  const {value,item}=fixture();value.view='deleted';value.deletedSelection=new Set([item.id]);value.client.page=async()=>({generation:'10'});
  await assert.rejects(value.openBulkPurge(),{code:'stale_generation'});assert.equal(value.bulkCapture,undefined);assert.deepEqual(value.events,[]);
  value.client.page=async()=>({generation:'9'});value.deletedSelection.clear();await assert.rejects(value.openBulkPurge(),{code:'invalid_deleted_selection'});
  value.deletedSelection=new Set([item.id,'off-page']);await assert.rejects(value.openBulkPurge(),{code:'invalid_deleted_selection'});assert.deepEqual(value.events,[]);
  value.bulkCapture={command:'purge_selected',entries:[item],generation:'9'};value.client.unresolved=true;await value.purgeBulkSelection();assert.deepEqual(value.events,[]);
}));

test('Committed bulk purge never rereads purged payloads or offers retry after a refresh failure',()=>withDocument(async()=>{
  const {value}=fixture(),nodes=new Map();value.library.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,{textContent:''});return nodes.get(selector);};value.undo=[{id:'original',revision:'2'},{id:'keep',revision:'1'}];value.client.get=()=>assert.fail('No read of a purged payload');value.categories=async()=>{throw {code:'library_unavailable'};};
  await value.finishBulkPurge({affected:'2'},()=>{},{entries:[{id:'original'},{id:'second'}]});assert.deepEqual(value.undo,[{id:'keep',revision:'1'}]);assert.equal(nodes.get('[data-status]').textContent,'');assert.match(nodes.get('[data-error]').textContent,/Deletion committed/);assert.match(nodes.get('[data-error]').textContent,/do not repeat/);
}));

test('Lost bulk-purge reply reconciles the original count after its dialog/capture was closed',()=>withDocument(async()=>{
  const {value}=fixture(),events=[];value.client.pending={descriptor:{command:'purge_selected',arguments:{identities:['original','second']}}};value.recordResult=()=>{};value.purge=node('dialog');value.bulkCapture=null;value.finishBulkPurge=async(result,_valid,capture)=>events.push([result.affected,capture]);
  await value.confirmRecovered(value.library,{affected:'2',references:[]},()=>{});assert.deepEqual(events,[['2',{entries:[{id:'original'},{id:'second'}]}]]);
}));

test('Pattern gestures change only local previews, retain the same native inputs and preserve session controls',()=>withDocument(async()=>{
  const {value,item}=fixture();value.graphicColors=node();const original={...item,color_pattern:true,colors:PATTERN_COLORS,color:'Red'};value.selected=original;let draws=0;value.patternState=new ColorPatternState({color:'Red',seedSource:()=>++draws});value.drawGraphicColors();const controls=value.patternControls;
  value.client.variant=value.client.get=value.client.page=()=>assert.fail('No API reads for local pattern gestures');value.events=[];assert.equal(value.selectGraphicColor('Blue'),true);assert.equal(original.color,'Red');assert.equal(original.message,item.message);assert.equal(value.selected.message.bits.flat().every(cell=>cell==='Blue'),true);assert.equal(draws,1);
  controls.range.valueAsNumber=37.5;controls.range.oninput();const solid=value.selected.message;assert.equal(draws,2);assert.equal(controls.range.attributes['aria-valuetext'],'37.5%');assert.equal(value.patternControls,controls);
  controls.random.checked=true;controls.random.onchange();assert.equal(draws,2);assert.equal(controls.swatches.style.visibility,'hidden');assert.equal(controls.swatches.inert,true);assert.equal(controls.swatches.attributes['aria-hidden'],'true');assert.notEqual(controls.swatches.hidden,true);assert.ok(controls.buttons.every(button=>button.disabled));assert.equal(controls.range.attributes.list,undefined);assert.equal(value.graphicColors.children.some(child=>child.tag==='datalist'),false);assert.deepEqual(value.selected.message.bits.flat().map(cell=>cell==='Blank'),solid.bits.flat().map(cell=>cell==='Blank'));
  assert.equal(value.selectGraphicColor('Red'),false);controls.solid.checked=true;controls.solid.onchange();assert.equal(controls.swatches.style.visibility,'visible');assert.equal(controls.swatches.inert,false);assert.equal(controls.swatches.attributes['aria-hidden'],'false');assert.equal(value.patternState.color,'Blue');assert.equal(value.patternControls.range,controls.range);
  value.selected=null;value.drawGraphicColors();value.selected=original;value.drawGraphicColors();assert.equal(value.patternState.color,'Blue');assert.equal(value.patternState.percent,37.5);assert.equal(draws,2);
  value.working=true;value.syncGraphicPatternControls();assert.equal(controls.range.disabled,true);assert.equal(value.configureGraphicPattern({percent:50}),false);assert.equal(draws,2);
}));

test('Generated pattern load checks original admission before loading the captured full logical board',()=>withDocument(async()=>{
  for(const mode of ['ok','flag','palette','revision','generation','selection']){
    const {value,item}=fixture();value.graphicColors=node();const original={...item,color_pattern:true,colors:PATTERN_COLORS,color:'Orange',replacement_id:null};value.selected=original;value.patternState=new ColorPatternState({seedSource:()=>42});value.drawGraphicColors();value.configureGraphicPattern({randomColors:true,percent:37.5});const expected=createColorPattern(value.patternState.snapshot());value.events=[];
    value.client.variant=()=>assert.fail('Do not replace a generated preview with a solid variant');value.client.get=async(_id,op)=>{assert.equal(op,'get_original');const result={...original};if(mode==='flag')result.color_pattern=false;if(mode==='palette')result.colors=['Blue'];if(mode==='revision')result.revision='changed';if(mode==='selection')value.selected={...value.selected};return result;};if(mode==='generation')value.client.page=async()=>({generation:'10'});value.workspace.edit=operation=>operation();value.workspace.draft={load:message=>value.events.push(message)};
    if(mode==='ok'){await value.loadSelected();assert.deepEqual(value.events,[expected]);assert.equal(value.loaded,true);}else{await assert.rejects(value.loadSelected(),{code:mode==='generation'?'stale_generation':'stale_revision'});assert.deepEqual(value.events,[]);}
  }
}));
function fixture(kind='item') {
  const value=Object.create(LibraryPanel.prototype),row=node('button'),library=node('dialog'),shadow=node(),viewport=node(),detail=node(),error=node();
  viewport.innerWidth=1000;viewport.innerHeight=700;library.open=true;library.append(row);row.dataset[kind==='item'?'item':'categoryId']=kind==='item'?'original':'category';row.shadow=shadow;
  const category={id:'category',revision:'2',name:'Birthday'},item={id:'original',revision:'3',name:'Candle',is_original:true,category_id:'category',hidden:false,purged:false,message:{synthetic:true}};
  Object.assign(value,{workspace:{isConnected:true,shadowRoot:shadow,ownerDocument:{defaultView:viewport}},library,view:'boards',epoch:1,librarySession:2,savedId:'saved',working:false,railReady:true,pageScope:{generation:'9',category_id:'category'},categoryPage:{generation:'9',entries:[category]},pageEntries:[item],selected:{id:'old'},client:{unresolved:false,get:async(id,op)=>op==='get_category'?category:item,page:async()=>({generation:'9',entries:[]})},events:[]});
  library.querySelector=selector=>selector==='[data-detail]'?detail:error;library.querySelectorAll=()=>[row];
  value.run=async(_dialog,operation)=>operation(()=>{});value.board=()=>value.events.push('preview');value.clearSelection=()=>{value.selected=null;value.savedSelection=new Set();value.deletedSelection=new Set();value.savedAnchor=value.deletedAnchor=null;};value.buttons=()=>{};value.clearDrag=()=>{};
  value.client.originalReview=async()=>({generation:'11',overlay_revision:'3',target_id:'replacement'});
  value.mutation=async(command,args)=>{value.events.push({command,args});return {references:[]};};value.categories=value.items=async()=>{};
  value.names={normalize:name=>{if(!name.trim())throw {code:'invalid_library_name'};return name.trim();}};
  value.installLibraryContext();return {value,row,library,shadow,viewport,item,category};
}

test('Note uses the shared category commands with exact review and keeps mixed deletion explicit',()=>withDocument(async()=>{
  const {value,row,category}=fixture('category'),actions=[],refreshed=[];
  const second={id:'second',name:'Other',revision:'1',active_count:'0'};
  const entries=[{...category,active_count:'1'},second];
  const dialog=()=>{const target=node('dialog'),nodes=new Map();target.querySelector=selector=>{
    if(!nodes.has(selector))nodes.set(selector,node());
    return nodes.get(selector);
  };return target;};
  Object.assign(value,{view:'saved',noteLibraryOpener:row,
    categoryCreate:dialog(),categoryEdit:dialog(),categoryDelete:dialog(),show:target=>target.showModal(),
    refreshCategoryNameFeedback:()=>false,rotation:{active:false},
    boardPresentation:{epoch:1,category:category.id,reviewPage:{collection:'catalog',generation:'9',revision:'2',connection:1},
      categoryProjection:{generation:'9',entries},client:{generation:1},refresh:async(...args)=>refreshed.push(args)}});
  Object.assign(value.client,{owned:true,ownedPolicy:async()=>({collection:'catalog',generation:'9',policy_revision:'2',manage_categories:true}),
    page:async op=>({generation:'9',entries:op==='page_categories'?entries:[],next_cursor:null})});
  value.mutation=async(command,args,valid,options)=>{
    valid();options.checkCurrent();assert.equal(options.expectedCollection,'catalog');assert.equal(options.expectedGeneration,'9');
    actions.push({command,args});return {references:[{id:'new'}]};
  };

  value.openAddCategory();
  value.categoryCreate.querySelector('[data-category-name]').value='New';
  await value.createCategory();
  assert.equal(refreshed[0][1],'new');

  await value.openLibraryContext(row);
  await value.chooseLibraryContext('edit');
  value.categoryEdit.querySelector('[data-library-name]').value='Renamed';
  await value.submitCategoryChange('rename_category',value.categoryEdit);

  await value.openLibraryContext(row);
  await value.chooseLibraryContext('down');

  await value.openLibraryContext(row);
  await value.chooseLibraryContext('delete');
  assert.equal(value.categoryDelete.open,true);
  assert.equal(actions.length,3);
  await value.submitCategoryChange('delete_category',value.categoryDelete,'keep');
  assert.deepEqual(actions,[
    {command:'add_category',args:{name:'New'}},
    {command:'rename_category',args:{identity:'category',revision:'2',name:'Renamed'}},
    {command:'reorder_categories',args:{identities:['second','category'],generation:'9'}},
    {command:'delete_category',args:{identity:'category',revision:'2',generation:'9',disposition:'keep'}}
  ]);

  await value.openLibraryContext(row);
  await value.chooseLibraryContext('edit');
  value.boardPresentation.epoch++;
  await assert.rejects(value.submitCategoryChange('rename_category',value.categoryEdit),{code:'stale_generation'});
  assert.equal(actions.length,4);
}));

test('Library menu entries and label case match WPF exactly, with no Saved/All/Deleted menu',()=>{
  assert.deepEqual(libraryMenuActions('item','original','saved','boards'),[{action:'delete',label:'delete'}]);
  assert.deepEqual(libraryMenuActions('category','category','saved','boards'),[{action:'edit',label:'edit'},{action:'delete',label:'delete'}]);
  for(const [kind,id,view] of [['category','saved','boards'],['category','','saved'],['item','user','deleted'],['category','category','deleted']])assert.deepEqual(libraryMenuActions(kind,id,'saved',view),[]);
  assert.equal(UI_LABELS.LibraryPreviewLabel,'preview');assert.equal(UI_LABELS.Save,'save');
});

test('Context position clamps to the viewport instead of overflowing at the pointer',()=>{
  assert.deepEqual(libraryMenuPosition({x:980,y:690},{width:140,height:80},{width:1000,height:700}),{left:848,top:608});
  assert.deepEqual(libraryMenuPosition({x:-100,y:-20},{width:140,height:80},{width:1000,height:700}),{left:12,top:12});
});

test('Carousel offers name editing only for saved records and no actions for Color field',()=>withDocument(async()=>{
  const {value,item}=fixture();assert.equal(value.contextActions('item',item.id,'boards').some(action=>action.action==='edit'),false);
  item.is_original=false;for(const view of ['boards','saved'])assert.deepEqual(value.contextActions('item',item.id,view).map(action=>[action.action,action.label]),[['edit','edit'],['delete','delete']]);
  item.is_original=true;item.id='b34fa6e0-4d76-4fcb-9f82-51dad74b0001';assert.deepEqual(value.contextActions('item',item.id,'boards'),[]);
}));

test('Right-click reads/selects the actual original without mutation; Delete uses its dedicated owner',()=>withDocument(async()=>{
  const {value,row,item}=fixture();await value.openLibraryContext(row,{clientX:980,clientY:690});
  assert.equal(value.selected,item);assert.deepEqual(value.events,['preview']);assert.equal(value.contextMenu.open,true);assert.equal(value.contextChoices.children[0].textContent,'delete');assert.equal(value.contextTarget.is_original,true);
  await value.chooseLibraryContext('delete');assert.deepEqual(value.events.at(-1),{command:'hide_original',args:{identity:'original',revision:'3',generation:'9'}});assert.equal(value.contextMenu.open,false);
}));

test('Category menu generation probe accepts an actual zero-position cursor through the real client codec',()=>withDocument(async()=>{
  for(const catalog of [false,true]){
    const {value,row}=fixture('category'),client=new LibraryClient(new Set(['Blank'])),id='00000000-0000-4000-8000-000000000001',calls=[];
    client.connect({connection:{},callWS:async request=>{
      const query=JSON.parse(request.payload);calls.push(query);assert.equal(query.op,'page_categories');assert.equal(query.limit,1);
      return {payload:JSON.stringify({generation:'9',entries:[{id,name:'First category',revision:'1',category_id:null}],next_cursor:{collection_id:id,generation:'9',scope:[(catalog?'catalog-':'')+'categories',null,false],position:'0',identity:id}})};
    }});client.catalog=catalog;
    value.client.page=(...args)=>client.page(...args);
    await value.openLibraryContext(row);
    assert.equal(value.contextMenu.open,true);assert.deepEqual(value.contextChoices.children.map(button=>button.textContent),['edit','delete']);assert.equal(calls.length,1);assert.deepEqual(value.events,[]);
  }
}));

test('Context dismissal clears private targets/listeners and restores only a still-connected origin',()=>withDocument(async()=>{
  const {value,row,viewport}=fixture();await value.openLibraryContext(row);assert.equal(viewport.listeners.has('resize'),true);value.closeLibraryContext();
  assert.equal(value.contextTarget,null);assert.equal(value.contextChoices.children.length,0);assert.equal(viewport.listeners.has('resize'),false);assert.equal(row.focused,1);
  await value.openLibraryContext(row);row.isConnected=false;value.closeLibraryContext();assert.equal(row.focused,1);
}));

test('Queued pre-opening scroll does not dismiss a menu; actual later scrolling retires it',()=>withDocument(async()=>{
  const {value}=fixture();value.library.scrollLeft=0;value.library.scrollTop=12;await value.openLibraryContext(value.library.querySelectorAll('[data-item]')[0]);
  value.contextController.scroll({target:value.library});assert.equal(value.contextMenu.open,true);
  value.library.scrollTop=24;value.contextController.scroll({target:value.library});assert.equal(value.contextMenu.open,false);assert.equal(value.contextTarget,null);assert.equal(value.contextController.scrollPositions,null);
}));


test('Replaced menu retires old callbacks and ignores detached action buttons',()=>withDocument(async()=>{
  const {value,row,viewport}=fixture();await value.openLibraryContext(row);
  const oldButton=value.contextChoices.children[0],oldResize=viewport.listeners.get('resize');
  await value.openLibraryContext(row);const target=value.contextTarget;
  oldButton.onclick();oldResize();
  assert.equal(value.contextTarget,target);assert.equal(value.contextMenu.open,true);
  assert.deepEqual(value.events,['preview','preview']);
  value.closeLibraryContext();assert.equal(viewport.listeners.size,0);
}));

test('Menu presentation failure clears its private target and choices before returning',()=>withDocument(async()=>{
  const {value,row,viewport}=fixture();value.contextMenu.showModal=()=>{throw new Error('synthetic dialog failure');};
  await assert.rejects(value.openLibraryContext(row),/synthetic dialog failure/);
  assert.equal(value.contextTarget,null);assert.equal(value.contextChoices.children.length,0);
  assert.equal(viewport.listeners.size,0);assert.deepEqual(value.events,['preview']);
}));
test('Removed category ordering actions cannot dispatch even from a stale menu',()=>withDocument(async()=>{
  for(const action of ['order-up','order-down']){
    const {value,row}=fixture('category');
    await value.openLibraryContext(row);await value.chooseLibraryContext(action);
    assert.deepEqual(value.events,[]);
  }
}));

test('Removed item organization actions never order or open a move dialog',()=>withDocument(async()=>{
  for(const action of ['order-up','move-new']){
    const {value,row}=fixture();await value.openLibraryContext(row);value.librarySession++;
    assert.equal(value.chooseLibraryContext(action),undefined);assert.deepEqual(value.events,['preview']);
  }
}));

test('Changed identity, revision, lifecycle, type, category, generation or session never admits a menu action',()=>withDocument(async()=>{
  for(const mode of ['identity','revision','lifecycle','type','category','generation','session','detached']){
    const {value,row,item}=fixture();await value.openLibraryContext(row);const changed={...item};
    if(mode==='identity')changed.id='other';if(mode==='revision')changed.revision='4';if(mode==='lifecycle')changed.hidden=true;if(mode==='type')changed.is_original=false;if(mode==='category')changed.category_id='other';
    value.client.get=async()=>changed;if(mode==='generation')value.client.page=async()=>({generation:'10'});if(mode==='session')value.librarySession++;if(mode==='detached')row.isConnected=false;
    await assert.rejects(value.chooseLibraryContext('delete'),{code:['session','detached'].includes(mode)?'library_session_changed':mode==='generation'?'stale_generation':'stale_revision'});
    assert.deepEqual(value.events,['preview']);assert.equal(value.contextTarget,null);
  }
}));

test('Saved and unresolved menus do no reads; failed opening clears an old selected destructive target',()=>withDocument(async()=>{
  const {value,row}=fixture('category');row.dataset.categoryId='saved';value.client.get=()=>assert.fail('No protected-category read');await value.openLibraryContext(row);assert.equal(value.contextMenu.open,false);
  const second=fixture();second.value.client.unresolved=true;second.value.client.get=()=>assert.fail('No unresolved action read');await second.value.openLibraryContext(second.row);assert.equal(second.value.contextMenu.open,false);
  const third=fixture();third.value.client.get=async()=>{throw {code:'stale_revision'};};await assert.rejects(third.value.openLibraryContext(third.row),{code:'stale_revision'});assert.equal(third.value.selected,null);assert.equal(third.value.contextTarget,undefined);
}));

test('Category Edit stays inline, captures its identity/revision, and saves without changing the filter',()=>withDocument(async()=>{
  const {value,row,category}=fixture('category'),parent=node();parent.append(row);await value.openLibraryContext(row);assert.equal(value.selected.id,'old');
  await value.chooseLibraryContext('edit');const editing=value.inlineCategory;assert.equal(editing.input.value,category.name);assert.equal(editing.input.attributes['aria-label'],'Category name');assert.equal(editing.save.textContent,'save');assert.equal(row.draggable,false);assert.equal(value.focusAfterElement,editing.input);
  assert.equal(row.hidden,true);assert.equal(editing.element.parentElement,parent);assert.equal(editing.element.children[0],editing.input);assert.equal(editing.element.children[1].dataset.categoryInlineCancel,'');assert.equal(editing.element.children[1].dataset.buttonFamily,'Secondary');assert.equal(editing.element.children[2],editing.save);assert.equal(editing.save.dataset.buttonFamily,'Primary');
  editing.input.value=' Renamed ';await value.saveInlineCategory();assert.deepEqual(value.events,[{command:'rename_category',args:{identity:'category',revision:'2',name:'Renamed'}}]);assert.equal(value.inlineCategory,null);assert.equal(value.railFocus,'category');assert.equal(row.hidden,false);
}));

test('Inline invalid/duplicate names keep the editor; Escape changes nothing and cannot cancel an admitted save',()=>withDocument(async()=>{
  const {value,row}=fixture('category'),parent=node();parent.append(row);await value.openLibraryContext(row);await value.chooseLibraryContext('edit');let editing=value.inlineCategory;
  editing.input.value=' ';await assert.rejects(value.saveInlineCategory(),{code:'invalid_library_name'});assert.equal(value.inlineCategory,editing);assert.deepEqual(value.events,[]);
  editing.input.value='Duplicate';value.mutation=async()=>{throw {code:'duplicate_category'};};await assert.rejects(value.saveInlineCategory(),{code:'duplicate_category'});assert.equal(value.inlineCategory,editing);
  const event={key:'Escape',preventDefault(){},stopPropagation(){}};value.working=true;editing.input.onkeydown(event);assert.equal(value.inlineCategory,editing);assert.equal(row.hidden,true);value.working=false;editing.input.onkeydown(event);assert.equal(value.inlineCategory,null);assert.equal(row.hidden,false);assert.equal(row.focused,1);
}));


test('Retired category editor buttons and Enter cannot submit a replacement draft',()=>withDocument(async()=>{
  const {value,row}=fixture('category');await value.openLibraryContext(row);await value.chooseLibraryContext('edit');const old=value.inlineCategory;
  value.closeInlineCategory(false);await value.openLibraryContext(row);await value.chooseLibraryContext('edit');const current=value.inlineCategory;
  current.input.value='Retained category draft';old.save.onclick();old.input.onkeydown({key:'Enter',preventDefault(){},stopPropagation(){}});
  assert.equal(value.inlineCategory,current);assert.equal(current.input.value,'Retained category draft');assert.equal(row.hidden,true);
  assert.equal(old.input.value,'');assert.deepEqual(value.events,[]);
}));

test('Category Delete targets the menu category, not a previously selected filter, and stale review is rejected',()=>withDocument(async()=>{
  const {value,row}=fixture('category');await value.openLibraryContext(row);await value.chooseLibraryContext('delete');
  assert.deepEqual(value.events,[{command:'delete_category',args:{identity:'category',revision:'2',generation:'9',disposition:'empty'}}]);
  const changed=fixture('category');await changed.value.openLibraryContext(changed.row);changed.value.client.get=async()=>({...changed.category,revision:'3'});await assert.rejects(changed.value.chooseLibraryContext('delete'),{code:'stale_revision'});assert.deepEqual(changed.value.events,[]);
}));

test('Context-menu keyboard entry, arrow navigation and Escape operate without a mutation',()=>withDocument(async()=>{
  const {value,row,library,shadow}=fixture('category');let task;const open=value.openLibraryContext.bind(value);value.openLibraryContext=(...args)=>(task=open(...args));
  let prevented=false;library.listeners.get('keydown')({key:'F10',shiftKey:true,target:row,preventDefault(){prevented=true;}});await task;assert.equal(prevented,true);
  const buttons=value.contextChoices.children;buttons.forEach(button=>button.shadow=shadow);buttons[0].focus();value.contextMenu.onkeydown({key:'ArrowDown',preventDefault(){}});assert.equal(shadow.activeElement,buttons[1]);value.contextMenu.onkeydown({key:'Home',preventDefault(){}});assert.equal(shadow.activeElement,buttons[0]);
  value.contextMenu.onkeydown({key:'Escape',preventDefault(){}});assert.equal(value.contextMenu.open,false);assert.deepEqual(value.events,[]);assert.equal(row.focused,1);
}));

test('Category selection refresh retains the row for a native double-click, which opens inline edit directly',()=>withDocument(async()=>{
  const {value,library}=fixture('category'),host=node(),select={value:'category',selectedOptions:[{textContent:'Birthday'}]};
  value.categoryPage={generation:'9',entries:[{id:'category',name:'Birthday',revision:'2',active_count:'3',deleted_count:'0'},{id:'saved',name:'Saved',revision:'1',active_count:'0',deleted_count:'0'}],counts:{active:'3',deleted:'0',saved_active:'0',saved_deleted:'0'}};
  library.querySelector=selector=>selector==='[data-category-rail]'?host:select;
  value.drawCategoryRail(true);const row=host.children[1].children[0],label=row.children[0];value.drawCategoryRail(false);value.drawCategoryRail(true);assert.equal(host.children[1].children[0],row);assert.equal(row.children[0],label);
  assert.equal(row.title,undefined);
  const events=[];value.run=()=>events.push('selection');value.openLibraryContext=(source,event,action)=>events.push([source,event,action]);
  row.onclick({detail:2});assert.deepEqual(events,[]);row.ondblclick();assert.deepEqual(events,[[row,undefined,'edit']]);
}));

test('A rejected Library refresh retires category gestures and disables stale counts while retaining row identity',()=>withDocument(async()=>{
  const {value,library}=fixture('category'),host=node(),select={value:'category',selectedOptions:[{textContent:'Birthday'}]},controls=new Map();
  value.categoryPage={generation:'9',entries:[{id:'category',name:'Birthday',revision:'2',active_count:'3',deleted_count:'0'}],counts:{active:'3',deleted:'0',saved_active:'0',saved_deleted:'0'}};
  library.querySelector=selector=>{if(selector==='[data-category-rail]')return host;if(selector==='[data-category]')return select;if(!controls.has(selector))controls.set(selector,node());return controls.get(selector);};
  value.drawCategoryRail(true);const row=host.children[0].children[0];value.categorySelection={row,pendingEdit:true};
  value.readCatalogBoardWindow=async()=>{throw Object.assign(new Error('Synthetic generation disagreement'),{code:'stale_page'});};
  await assert.rejects(LibraryPanel.prototype.items.call(value,null,()=>{}),{code:'stale_page'});
  assert.equal(value.railReady,false);assert.equal(value.categorySelection,null);assert.equal(value.pageScope,null);assert.deepEqual(value.pageEntries,[]);
  assert.equal(host.children[0].children[0],row);assert.equal(row.disabled,true);assert.equal(row.children[1].textContent,'—');
  assert.equal(row.attributes['aria-label'],'All categories (count unavailable)');assert.equal(library.attributes['aria-busy'],undefined);
}));


test('Category rail retires callbacks from old pages views detached rows and disabled rows',()=>withDocument(async()=>{
  for(const mode of ['page','view','detached','disabled']){
    const {value,library}=fixture('category'),host=node(),select={value:'category',selectedOptions:[{textContent:'Birthday'}]},events=[];
    value.categoryPage={generation:'9',entries:[{id:'category',name:'Birthday',revision:'2',active_count:'3',deleted_count:'0'}],counts:{active:'3',deleted:'0',saved_active:'0',saved_deleted:'0'}};
    library.querySelector=selector=>selector==='[data-category-rail]'?host:select;value.drawCategoryRail(true);
    const button=host.children[1].children[0],click=button.onclick,double=button.ondblclick;
    value.selectCategoryRow=()=>events.push('select');value.doubleClickCategory=()=>events.push('edit');
    if(mode==='page'){value.categoryPage={...value.categoryPage};value.drawCategoryRail(true);assert.equal(host.children[1].children[0],button);}
    if(mode==='view')value.view='deleted';if(mode==='detached')host.replaceChildren();if(mode==='disabled')button.disabled=true;
    click({detail:1});double();assert.deepEqual(events,[],mode);
    if(mode==='page'){button.onclick({detail:1});button.ondblclick();assert.deepEqual(events,['select','edit']);}
  }
}));

test('A successful context deletion returns keyboard focus to the gallery instead of a tab',()=>withDocument(async()=>{
  const {value,row,library}=fixture(),remaining=node('button');await value.openLibraryContext(row);
  value.run=LibraryPanel.prototype.run;value.items=async()=>{row.isConnected=false;library.querySelectorAll=()=>[remaining];};
  await value.chooseLibraryContext('delete');assert.equal(remaining.focused,1);assert.equal(row.focused,0);
}));

test('Refreshing a carousel after deletion retains a valid window and clamps only an emptied last window',()=>withDocument(async()=>{
  for(const [size,requested,expected] of [[10,4,4],[8,8,4],[1,12,0],[0,4,0]]){
    const {value,library}=fixture();const selector={value:'category'};const base=library.querySelector.bind(library);library.querySelector=key=>key==='[data-category]'?selector:base(key);
    value.client.page=async()=>({generation:'9',entries:Array.from({length:size},(_,index)=>({id:String(index),revision:'1',category_id:'category'})),next_cursor:null});value.drawCategoryRail=()=>{};value.drawItems=async()=>{};value.items=LibraryPanel.prototype.items;
    await value.items(null,()=>{},requested);assert.equal(value.galleryOffset,expected);
  }
}));

test('One explicit double-click intent survives a slow selection read, but not failure or an obsolete context',()=>withDocument(async()=>{
  for(const mode of ['good','generation','session','closed','detached','failure']){
    const {value,row,category}=fixture('category'),opened=[];let release;const gate=new Promise(resolve=>{release=resolve;});
    value.run=async(_dialog,operation)=>{value.working=true;try{await operation(()=>{});}catch{assert.equal(mode,'failure');}finally{value.working=false;}};
    value.items=async()=>{await gate;if(mode==='failure')throw new Error('synthetic selection read');};value.openLibraryContext=(...args)=>opened.push(args);
    const selecting=value.selectCategoryRow(category,row,{detail:1});assert.equal(value.working,true);value.doubleClickCategory(row);value.doubleClickCategory(row);assert.equal(value.categorySelection.pendingEdit,true);assert.deepEqual(opened,[]);
    if(mode==='generation')value.pageScope.generation='10';if(mode==='session')value.librarySession++;if(mode==='closed')value.library.open=false;if(mode==='detached')row.isConnected=false;
    release();await selecting;assert.equal(value.categorySelection,null);assert.deepEqual(opened,mode==='good'?[[row,undefined,'edit']]:[]);
  }
}));
