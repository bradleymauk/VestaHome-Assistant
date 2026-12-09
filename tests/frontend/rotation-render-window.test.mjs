import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {RotationCarousel} from '../../custom_components/vestahome/frontend/rotation-components.js';
import {renderBoard} from '../../custom_components/vestahome/frontend/board-renderer.js';
import {deletedFixture} from './deleted-rotation-fixture.mjs';
import {RotationBrowser} from '../../custom_components/vestahome/frontend/rotation-browser.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationNavigation} from '../../custom_components/vestahome/frontend/rotation-navigation.js';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
const entries=(count=120)=>Array.from({length:count},(_,i)=>({id:id(i+1),board:i%2?'b34fa6e0-4d76-4fcb-9f82-51dad74b0002':id(500),name:'Entry '+i,transition:null,
  message:{version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill(i%2?'White':'Blank'))}}));
const extendDefinitions=state=>{for(const row of state.entries){const source=row.definition.entries;row.definition={...row.definition,entries:Array.from({length:6},(_,i)=>({...source[i%source.length],id:id(i+1000)}))};}};

async function fixture(action){return withRecordDom(async document=>{
  const frames=new Map(),observers=[],create=document.createElement;let frameId=0,paints=0;
  document.defaultView.requestAnimationFrame=callback=>{frames.set(++frameId,callback);return frameId;};document.defaultView.cancelAnimationFrame=id=>frames.delete(id);
  document.defaultView.ResizeObserver=class{constructor(callback){this.callback=callback;observers.push(this);}observe(node){this.node=node;this.active=true;}disconnect(){this.active=false;}};
  document.createElement=tag=>{
    const node=create(tag);node.ownerDocument=document;node.getRootNode=()=>document;
    Object.defineProperty(node,'offsetLeft',{get:()=>node.dataset.occurrence?9+node.parentElement.children.indexOf(node)*238:0});
    node.getBoundingClientRect=()=>{const left=node.offsetLeft-(node.dataset.occurrence?node.parentElement.scrollLeft||0:0),width=node.dataset.occurrence?230:node.clientWidth||0;return {left,right:left+width,width,height:140,top:0,bottom:140};};
    node.focus=options=>{document.activeElement=node;if(!options?.preventScroll&&node.dataset.occurrence)node.parentElement.scrollLeft=node.offsetLeft;};return node;
  };
  const host=document.createElement('div'),selected=[],carousel=new RotationCarousel(host,(node,message)=>{paints++;renderBoard(node,message.bits.flat(),{},-1,[],'Rotation preview',node.dataset.specialBit||'Heart');},value=>selected.push(value),{deferOffscreen:true});
  carousel.items.clientWidth=500;carousel.items.scrollLeft=0;carousel.items.scrollTop=17;carousel.items.scrollWidth=120*238+10;
  const f={carousel,host,document,selected,observers,frames,paints:()=>paints,flush(){for(const [id,callback]of [...frames]){frames.delete(id);callback();}}};
  try{await action(f);}finally{carousel.dispose();}
});}

test('A 120-entry preview retains all accessible options but paints only its viewport and overscan',()=>fixture(({carousel,paints,host,flush})=>{
  carousel.render(entries());flush();assert.equal(carousel.items.children.length,120);assert.equal(paints(),4);assert.equal(host.querySelectorAll('.cell').length,528);
  const last=carousel.items.children[119];assert.equal(last.getAttribute('role'),'option');assert.match(last.getAttribute('aria-label'),/^120 ·/);assert.equal(last.querySelectorAll('.cell').length,0);
}));

test('Scroll paints the new window and releases offscreen bit DOM without changing occurrence geometry or scroll',()=>fixture(({carousel,host})=>{
  carousel.render(entries());const first=carousel.items.children[0],last=carousel.items.children[119];carousel.items.scrollLeft=117*238;carousel.items.onscroll();
  assert.equal(carousel.items.children[0],first);assert.equal(carousel.items.children[119],last);assert.equal(first.querySelectorAll('.cell').length,0);assert.equal(last.querySelectorAll('.cell').length,132);
  assert.equal(carousel.items.scrollLeft,117*238);assert.equal(carousel.items.scrollTop,17);assert.ok(host.querySelectorAll('.cell').length<=5*132);
  assert.equal(carousel.items.children[119].offsetLeft,9+119*238);
}));

test('A distant selected/focused option paints before scrolling and retains native keyboard/click semantics',()=>fixture(({carousel,document,selected})=>{
  const data=entries();carousel.render(data,data[100].id);const choice=carousel.items.children[100];assert.equal(choice.getAttribute('aria-selected'),'true');assert.equal(choice.querySelectorAll('.cell').length,132);
  const focus=carousel.items.children[110];document.activeElement=focus;carousel.host.onfocusin({target:focus});assert.equal(focus.querySelectorAll('.cell').length,132);
  focus.onclick();assert.deepEqual(selected,[data[110].id]);assert.equal(document.activeElement,focus);assert.equal(carousel.items.scrollLeft,0);
  carousel.setDisabled(true);assert.equal(focus.disabled,true);assert.equal(carousel.next.disabled,true);carousel.setDisabled(false);assert.equal(focus.disabled,false);
}));

test('Bundled badges, captions and current pixels survive unpaint/repaint and same-ID message updates',()=>fixture(({carousel})=>{
  const data=entries();carousel.render(data);const mark=carousel.items.children[119];assert.equal(mark.querySelectorAll('.bundled-badge').length,1);
  carousel.items.scrollLeft=117*238;carousel.sync();assert.equal(mark.querySelectorAll('.bundled-badge').length,1);
  data[119].message.bits[0][0]='Heart';data[119].transition={strategy:'column',step_size:2,step_interval_ms:75};carousel.render(data,null,{offset:20});
  assert.match(mark.title,/140 · Wave · step 2 · 75 ms/);assert.equal(mark.querySelectorAll('.bundled-badge').length,1);assert.equal(mark.querySelector('.cell').dataset.color,'Heart');
  carousel.items.scrollLeft=0;carousel.sync();assert.equal(mark.querySelectorAll('.cell').length,0);assert.equal(mark.querySelectorAll('.bundled-badge').length,1);
  carousel.items.scrollLeft=117*238;carousel.sync();assert.equal(mark.querySelector('.cell').dataset.color,'Heart');
}));

test('Resize and fractional scroll geometry fill newly visible cards while preserving focus and both scroll axes',()=>fixture(({carousel,document,observers})=>{
  carousel.render(entries());const choice=carousel.items.children[1];document.activeElement=choice;carousel.items.clientWidth=1000.25;carousel.items.scrollLeft=238.375;
  observers[0].callback();assert.equal(carousel.items.children[5].querySelectorAll('.cell').length,132);assert.equal(document.activeElement,choice);
  assert.equal(carousel.items.scrollLeft,238.375);assert.equal(carousel.items.scrollTop,17);
}));

test('Detached initial geometry paints a conservative prefix and coalesces layout callbacks',()=>fixture(({carousel,paints,frames,observers,flush})=>{
  carousel.items.clientWidth=0;carousel.render(entries());assert.equal(paints(),2);carousel.render(entries());assert.equal(frames.size,1);assert.equal(observers.length,1);
  carousel.items.clientWidth=500;flush();assert.equal(carousel.items.children[3].querySelectorAll('.cell').length,132);assert.equal(frames.size,0);
}));

test('Empty/disposed previews disconnect observers and ignore stale callbacks before rendering again',()=>fixture(({carousel,paints,observers,frames})=>{
  carousel.render(entries());const observer=observers[0],late=[...frames.values()][0];carousel.render([]);const count=paints();
  assert.equal(observer.active,false);assert.equal(frames.size,0);observer.callback();late();assert.equal(paints(),count);assert.equal(carousel.host.children.length,0);
  carousel.render(entries(12));assert.equal(observers.length,2);carousel.render(entries(2));assert.equal(observers[1].active,false);assert.equal(carousel.items.children.length,2);carousel.dispose();const latest=paints();observers[1].callback();assert.equal(paints(),latest);assert.equal(carousel.records.size,0);assert.equal(carousel.entries.length,0);
}));

test('Short two-entry rotations keep eager paint without adding a resize observer',()=>fixture(({carousel,observers,host,paints})=>{
  carousel.render(entries(2));assert.equal(paints(),2);assert.equal(host.querySelectorAll('.cell').length,264);assert.equal(observers.length,0);
}));

test('Browse reuses unchanged carousel observers and disposes replaced pages and cleared rows',()=>fixture(async({document,observers,frames})=>{
  const {owner,state}=await deletedFixture(document,45);extendDefinitions(state);for(const row of state.entries)Object.assign(row,{trashed:false,deleted_utc:null});owner.view='boards';
  const editor=Object.assign(Object.create(RotationEditor.prototype),{owner,active:true,epoch:1,savedSelect:recordNode('select'),rotationsNav:{open:true},entries:[]});
  editor.navigation=new RotationNavigation(recordNode('nav'),editor.savedSelect,()=>{});editor.navigation.update(state.categories,state.entries,{collection:state.collection,generation:String(state.generation),policyRevision:state.revision});
  const browser=editor.browser=new RotationBrowser(editor,recordNode());
  try{
    await browser.read(()=>{});assert.equal(observers.length,20);assert.equal(observers.filter(value=>value.active).length,20);
    await browser.read(()=>{},{reset:false});assert.equal(observers.length,20);assert.equal(observers[0].active,true);
    browser.offset=20;await browser.read(()=>{},{reset:false});assert.equal(observers.length,40);assert.equal(observers.slice(0,20).some(value=>value.active),false);assert.equal(observers.filter(value=>value.active).length,20);
    browser.clear();assert.equal(observers.some(value=>value.active),false);assert.equal(frames.size,0);
  }finally{browser.clear();}
}));

test('Saved/Deleted preview windows release observer/frame ownership on replacement, authority failure and clear',async()=>{
  for(const saved of [false,true])await fixture(async({document,observers,frames})=>{
    const {view,owner,state,initialize}=await deletedFixture(document,60);
    extendDefinitions(state);
    if(saved){owner.view='saved';for(const row of state.entries)Object.assign(row,{trashed:false,deleted_utc:null});}
    try{
      await initialize();await view.selectSection('rotations');assert.equal(observers.filter(value=>value.active).length,20);
      await view.loadWindow(24);assert.equal(observers.filter(value=>value.active).length,24);assert.equal(observers.slice(0,20).some(value=>value.active),false);
      state.revision='5';await view.loadWindow(0);assert.equal(view.scope,null);assert.equal(observers.some(value=>value.active),false);assert.equal(frames.size,0);
      view.clear();assert.equal(observers.some(value=>value.active),false);
    }finally{view.clear();}
  });
});
