import test from 'node:test';
import assert from 'node:assert/strict';
import {GuideBitHover} from '../../custom_components/vestahome/frontend/guide-bit-hover.js';

function fixture(action){
  const previous=globalThis.document;
  const node=()=>({children:[],dataset:{},style:{},events:new Map(),isConnected:true,append(...children){this.children.push(...children);},replaceChildren(...children){this.children=children;},setAttribute(key,value){this[key]=value;},addEventListener(key,call){this.events.set(key,call);},getBoundingClientRect(){return {left:10,top:90,bottom:130,width:300,height:92};}});
  globalThis.document={createElement:node};
  const view={innerWidth:400,innerHeight:250,events:new Map(),addEventListener(key,call){this.events.set(key,call);},removeEventListener(key,call){assert.equal(this.events.get(key),call);this.events.delete(key);}};
  const dialog=node(),row=node();dialog.open=true;row.ownerDocument={defaultView:view};
  const hover=new GuideBitHover(dialog,{capabilities:{display:{A:'A',Z:'Z'}}});
  try{action({hover,dialog,row,view});}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
}

test('Guide range preview keeps logical samples and shortcut together, and Escape dismisses only the tooltip',()=>fixture(({hover,dialog,row,view})=>{
  hover.bind(row,{key:'A – Z',values:['A','Z']});assert.equal(row.tabIndex,0);
  hover.show(row,{key:'A – Z',values:['A','Z']});
  assert.equal(hover.host.hidden,false);assert.equal(hover.host.role,'tooltip');
  assert.deepEqual(hover.host.children[0].children.filter(node=>node.dataset.color).map(node=>[node.dataset.color,node.textContent]),[['A','A'],['Z','Z']]);
  assert.equal(hover.host.children[1].textContent,'A – Z');assert.equal(hover.host.style.left,'10px');
  let prevented=false,stopped=false;
  dialog.events.get('keydown')({key:'Escape',preventDefault(){prevented=true;},stopPropagation(){stopped=true;}});
  assert.equal(prevented,true);assert.equal(stopped,true);assert.equal(dialog.open,true);assert.equal(hover.host.hidden,true);assert.equal(view.events.size,0);
}));

test('Guide pending previews cancel on close and visible previews cancel on scroll or viewport change',()=>fixture(({hover,dialog,row,view})=>{
  const originalSet=globalThis.setTimeout,originalClear=globalThis.clearTimeout,timers=new Map();let serial=0;
  globalThis.setTimeout=(callback,delay)=>{assert.equal(delay,400);timers.set(++serial,callback);return serial;};globalThis.clearTimeout=id=>timers.delete(id);
  try{
    const entry={key:'A',values:['A']};hover.bind(row,entry);
    row.events.get('pointerenter')({pointerType:'touch'});assert.equal(timers.size,0);
    row.events.get('focus')({});assert.equal(timers.size,1);row.events.get('blur')();assert.equal(timers.size,0);
    row.events.get('focus')({});assert.equal(timers.size,1);dialog.events.get('close')();assert.equal(timers.size,0);assert.equal(hover.host.hidden,true);
    hover.show(row,entry);dialog.events.get('scroll')();assert.equal(hover.host.hidden,true);assert.equal(view.events.size,0);
    hover.show(row,entry);view.events.get('resize')();assert.equal(hover.host.hidden,true);assert.equal(view.events.size,0);
    dialog.open=false;hover.show(row,entry);assert.equal(hover.host.hidden,true);
  }finally{globalThis.setTimeout=originalSet;globalThis.clearTimeout=originalClear;}
}));
