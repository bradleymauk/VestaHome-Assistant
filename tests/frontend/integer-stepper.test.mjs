import test from 'node:test';
import assert from 'node:assert/strict';
import {integerStepper} from '../../custom_components/vestahome/frontend/integer-stepper.js';

function fixture(work){
  const old=globalThis.document;
  const node=()=>({children:[],attributes:{},append(...children){this.children.push(...children);},setAttribute(key,value){this.attributes[key]=value;},getAttribute(key){return this.attributes[key];}});
  globalThis.document={createElement:node};
  try{return work(node);}finally{globalThis.document=old;}
}
function input(){return {value:'2',min:'2',max:'60',step:'5',events:[],getAttribute(){return 'frequency';},before(wrapper){this.parent=wrapper;},stepUp(direction){this.value=String(Math.max(Number(this.min),Math.min(Number(this.max),Number(this.value)+direction*Number(this.step))));},dispatchEvent(event){this.events.push(event);}};}

test('Discrete stepper captures choices and uses approved neighbors, boundaries and typed commits',()=>fixture(()=>{
  const field=input(),choices=[2,5,10,15,60];integerStepper(field,{values:choices,eventType:'change'});choices[1]=7;
  const [up,down]=field.parent.children[1].children;
  up.onclick();assert.equal(field.value,'5');up.onclick();assert.equal(field.value,'10');down.onclick();assert.equal(field.value,'5');
  field.onkeydown({key:'ArrowDown',preventDefault(){}});assert.equal(field.value,'2');down.onclick();assert.equal(field.value,'2');
  field.value='8';field.onblur();assert.equal(field.value,'10');field.value='1000';field.onblur();assert.equal(field.value,'60');up.onclick();assert.equal(field.value,'60');
  assert.ok(field.events.every(event=>event.type==='change'&&event.bubbles));
}));

test('Shared numeric stepper preserves caller button labels, emits input and blocks disabled changes',()=>fixture(node=>{
  const field=input(),buttons=[node(),node()];buttons[0].setAttribute('aria-label','Increase animation speed');
  integerStepper(field,{buttons});buttons[0].onclick();assert.equal(field.value,'7');assert.equal(field.events.at(-1).type,'input');
  assert.equal(buttons[0].attributes['aria-label'],'Increase animation speed');field.disabled=true;buttons[0].onclick();assert.equal(field.value,'7');
  let prevented=0;field.onpaste({clipboardData:{getData:()=>'-2'},preventDefault(){prevented++;}});field.onbeforeinput({data:'e',preventDefault(){prevented++;}});field.onkeydown({key:'.',preventDefault(){prevented++;}});assert.equal(prevented,3);
}));
