import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryCategoryRail} from '../../custom_components/vestahome/frontend/library-category-rail.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {reconcileCategoryRows} from '../../custom_components/vestahome/frontend/library-layout.js';

// DOM/animation boundary doubles, not a second category-selection implementation.
// Layout moves, focus scrolling and animation completion are controlled explicitly.
function fixture(){
  const root={activeElement:null},animations=[],selected=[];let host;
  const document={defaultView:{getComputedStyle:()=>({display:'grid'}),matchMedia:()=>({matches:false})},
    createElement:tag=>new Element(tag)};
  class Element{
    constructor(tag){this.tagName=tag;this.children=[];this.dataset={};this.attributes={};this.ownerDocument=document;this.isConnected=true;this.scrollTop=0;this.scrollLeft=0;}
    append(...nodes){for(const node of nodes){node.parentElement=this;this.children.push(node);}}
    replaceChildren(...nodes){this.children=[];this.append(...nodes);}
    setAttribute(name,value){this.attributes[name]=value;}
    getAttribute(name){return this.attributes[name]??null;}
    getRootNode(){return root;}
    contains(node){return this===node||this.children.some(child=>child.contains(node));}
    querySelectorAll(){return this.children.flatMap(child=>child.dataset.categoryId!==undefined?[child]:child.querySelectorAll());}
    remove(){this.parentElement.children=this.parentElement.children.filter(child=>child!==this);this.isConnected=false;}
    insertBefore(node,before){this.children=this.children.filter(child=>child!==node);this.children.splice(before?this.children.indexOf(before):this.children.length,0,node);node.parentElement=this;root.activeElement=null;if(this.anchorShift){this.scrollTop+=11;this.scrollLeft+=5;}}
    focus(options){root.activeElement=this;if(!options?.preventScroll)host.scrollTop=0;}
    getBoundingClientRect(){const top=(this.parentElement===host?host.children.indexOf(this)*44:this.parentElement?.getBoundingClientRect().top||0)- (this.parentElement===host?host.scrollTop:0);return {top:top+(this.animation?.active?this.animation.offset:0),left:0};}
    animate(frames){const match=/translateY\((-?[\d.]+)px\)/.exec(frames[0].transform);const animation={active:true,offset:Number(match?.[1]||0),cancel(){this.active=false;this.cancelled=true;},finish(){this.active=false;}};this.animation=animation;animations.push(animation);return animation;}
  }
  host=new Element('aside');
  const entries=[{id:'1108a',name:'1108a',active_count:'0',deleted_count:'0'},
    ...Array.from({length:48},(_,index)=>({id:'category-'+index,name:'Category '+index,active_count:'1',deleted_count:'0'})),
    {id:'restore',name:'Restore Test Boards',active_count:'59',deleted_count:'16'},
    {id:'saved',name:'Saved',active_count:'4',deleted_count:'1'}];
  const api={host,view:'deleted',working:false,savedId:'saved',selector:{value:'restore',selectedOptions:[{textContent:'Restore Test Boards'}]},
    page:{entries,counts:{active:'337',deleted:'20',saved_active:'4',saved_deleted:'1'}},
    closeEditor(){},syncInsets(){},select(row){selected.push(row.id);this.selector.value=row.id;},doubleClick(){}};
  const rail=new LibraryCategoryRail(api);
  const row=id=>host.querySelectorAll().find(button=>button.dataset.categoryId===id);
  const hit=top=>[...host.children].reverse().find(container=>{const y=container.getBoundingClientRect().top;return top>=y&&top<y+44;})?.children[0];
  return {root,document,host,api,rail,row,hit,animations,selected};
}
function withDOM(operation){const previous=globalThis.document,value=fixture();globalThis.document=value.document;try{return operation(value);}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}}

test('The rail rejects a held page even when its same source is reactivated',async()=>{
  const {rail,api}=fixture();
  const held=Promise.withResolvers();
  const read=rail.read(api,{page:()=>held.promise},{},()=>{});
  rail.activate(api);
  held.resolve(api.page);
  await assert.rejects(read,error=>error.code==='library_session_changed');
});

test('Deleted to Boards expansion cannot change the category beneath a resolved pointer target',()=>withDOM(value=>{
  value.rail.draw(true);value.api.view='boards';value.rail.draw(true);
  const target=value.row('restore'),point=target.parentElement.getBoundingClientRect().top+22;
  const resolved=value.hit(point);assert.equal(resolved,target);
  for(const animation of value.animations)animation.finish();
  const recipient=value.hit(point);assert.equal(recipient,target,'Category moved beneath the pointer during tab transition');
  recipient.onclick({detail:1});assert.deepEqual(value.selected,['restore']);
}));

for(const view of ['saved','deleted'])test(`Entering ${view} hides outgoing counts until its verified rows are ready`,()=>withDOM(({rail,host,api,row,animations})=>{
  api.view='boards';rail.draw(true);
  const previous=row('restore');host.scrollTop=80;
  assert.equal(previous.children[1].textContent,'59');
  rail.beginView(view);
  api.view=view;rail.draw(false,null,true);
  assert.equal(host.inert,true);
  assert.equal(host.dataset.categoryPending,'');
  assert.equal(row('restore'),previous);
  assert.equal(previous.children[0].textContent,'Restore Test Boards');
  previous.onclick({detail:1});assert.equal(api.selector.value,'restore');
  assert.equal(host.scrollTop,80);
  assert.equal(previous.children[1].textContent,'59');
  api.page={...api.page,entries:api.page.entries.map(entry=>entry.id==='restore'?{...entry,active_count:'3',deleted_count:'3'}:entry)};
  rail.draw(true);
  assert.equal(host.inert,false);
  assert.equal(host.dataset.categoryPending,undefined);
  assert.equal(row('restore'),previous);
  assert.equal(previous.children[1].textContent,'3');
  assert.equal(animations.length,0);
}));

test('View transition cancels a retained reorder animation instead of replaying its old hit region',()=>withDOM(value=>{
  value.api.view='boards';value.rail.draw(true);
  const entries=value.api.page.entries;
  value.api.page={...value.api.page,entries:[entries.at(-2),...entries.slice(0,-2),entries.at(-1)]};
  value.rail.draw(true);assert.ok(value.animations.some(animation=>animation.active));
  value.api.view='deleted';value.rail.draw(true);
  assert.ok(value.animations.every(animation=>!animation.active),'Old category transforms survived a view switch');
}));

test('Row reconciliation preserves both scroll axes and native category focus through anchoring',()=>withDOM(value=>{
  value.api.view='boards';value.rail.draw(true);value.host.scrollTop=123;value.host.scrollLeft=7;
  const selected=value.row('restore');value.root.activeElement=selected;value.host.anchorShift=true;
  reconcileCategoryRows(value.host,[...value.host.children].reverse(),{animate:false});
  assert.equal(value.root.activeElement,selected);assert.equal(value.host.scrollTop,123);assert.equal(value.host.scrollLeft,7);
}));

test('Async category completion focuses the retained category without scrolling its rail',()=>withDOM(value=>{
  value.api.view='boards';value.rail.draw(true);value.host.scrollTop=123;
  const owner={},library={open:true,querySelectorAll:()=>value.host.querySelectorAll()};
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{workOwner:owner,working:true,epoch:1,library,
    workspace:{isConnected:true},focusAfter:library,railFocus:'restore',buttons(){}});
  panel.finishWork(owner,1,[]);
  assert.equal(value.root.activeElement,value.row('restore'));assert.equal(value.host.scrollTop,123);
}));

test('Saved Board page completion can restore Library focus without pulling the category rail',()=>withDOM(value=>{
  value.api.view='saved';value.rail.draw(true);
  const retained=value.row('restore'),owner={};
  const library={open:true,contains:element=>value.host.contains(element)};
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{workOwner:owner,working:true,epoch:1,library,
    workspace:{isConnected:true},focusAfterElement:retained,buttons(){}});
  value.host.scrollTop=123;
  panel.finishWork(owner,1,[]);
  assert.equal(value.root.activeElement,retained);
  assert.equal(value.host.scrollTop,123);
}));

test('Obsolete category handlers cannot act between a view change and its new projection',()=>withDOM(value=>{
  value.rail.draw(true);const previous=value.row('restore').onclick;value.api.view='boards';previous({detail:1});
  assert.deepEqual(value.selected,[]);value.rail.draw(true);value.row('restore').onclick({detail:1});
  assert.deepEqual(value.selected,['restore']);
}));

test('Same-view category membership changes settle immediately while count-only updates retain the selected row',()=>withDOM(value=>{
  value.api.view='boards';value.rail.draw(true);const selected=value.row('restore');value.root.activeElement=selected;
  value.host.scrollTop=123;value.api.page={...value.api.page,entries:value.api.page.entries.map(row=>row.id==='restore'?{...row,active_count:'58'}:row)};
  value.rail.draw(true);assert.equal(value.row('restore'),selected);assert.equal(value.root.activeElement,selected);assert.equal(value.host.scrollTop,123);
  value.api.page={...value.api.page,entries:value.api.page.entries.filter(row=>row.id!=='1108a')};
  value.rail.draw(true);assert.equal(value.animations.length,0);assert.equal(value.row('restore'),selected);assert.equal(value.host.scrollTop,123);
}));

test('Saved retains verified counts while a same-view read is pending and clears them when its page retires',()=>withDOM(value=>{
  value.api.view='saved';value.rail.draw(true);const row=value.row('restore');
  assert.equal(row.children[1].textContent,'59');
  value.rail.draw(false,null,true);
  assert.equal(row.children[1].textContent,'59');assert.equal(row.getAttribute('aria-label'),'Restore Test Boards (59)');
  value.api.page=null;value.rail.draw(false);assert.equal(value.row('restore'),undefined);
}));

test('Confirmed reordering still animates and preserves selected category focus and scroll',()=>withDOM(value=>{
  value.api.view='boards';value.rail.draw(true);const selected=value.row('restore');value.root.activeElement=selected;
  value.host.scrollTop=123;const entries=value.api.page.entries;
  value.api.page={...value.api.page,entries:[entries.at(-2),...entries.slice(0,-2),entries.at(-1)]};
  value.rail.draw(true);assert.ok(value.animations.some(animation=>animation.active));
  assert.equal(value.root.activeElement,selected);assert.equal(value.row('restore'),selected);assert.equal(value.host.scrollTop,123);
}));
