import {readFileSync} from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {quietTimePicker} from '../../custom_components/vestahome/frontend/quiet-time-picker.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

test('Quiet time fields preserve arbitrary saved minutes, defer choices, and follow admission locks',()=>withRecordDom(()=>{
  const input=recordNode('input');input.value='23:17';input.setAttribute('aria-label','Monday Start');
  const field=quietTimePicker(input,()=>({language:'en-US',time_format:'12'})),trigger=field.querySelector('button');
  assert.equal(input.hidden,true);assert.match(trigger.getAttribute('aria-label'),/Monday Start: 11:17 PM/);
  assert.equal(field.querySelectorAll('select').length,0);assert.equal(input.value,'23:17');
  input.disabled=true;input.syncQuietTimePicker();assert.equal(trigger.disabled,true);trigger.onclick();assert.equal(field.querySelectorAll('select').length,0);
  input.disabled=false;input.syncQuietTimePicker();assert.equal(trigger.disabled,false);
  input.disposeQuietTimePicker();assert.equal(trigger.onclick,null);assert.equal(input.disposeQuietTimePicker,undefined);
}));

test('Fourteen quiet time fields share only their locale formatter, retaining independent values',()=>withRecordDom(()=>{
  const original=Intl.DateTimeFormat;let count=0;
  Intl.DateTimeFormat=class extends original{constructor(...args){super(...args);count++;}};
  try{
    const inputs=Array.from({length:14},(_,i)=>{const input=recordNode('input');input.value=i%2?'06:00':'23:00';quietTimePicker(input,()=>({language:'en-CA',time_format:'24'}));return input;});
    for(const input of inputs)input.syncQuietTimePicker();assert.equal(count,1);
    assert.equal(inputs[0].value,'23:00');assert.equal(inputs[1].value,'06:00');
    for(const input of inputs)input.disposeQuietTimePicker();
  }finally{Intl.DateTimeFormat=original;}
}));

test('Escape dismisses time choices before the owning settings dialog and retains the draft',()=>withRecordDom(doc=>{
  const create=doc.createElement;doc.createTextNode=text=>({textContent:text});
  doc.createElement=tag=>{const node=create(tag);node.matches=selector=>selector===':popover-open'&&node.popoverOpen===true;node.showPopover=()=>{node.popoverOpen=true;};node.hidePopover=()=>{node.popoverOpen=false;};return node;};
  const input=recordNode('input');input.value='23:17';
  const field=quietTimePicker(input),trigger=field.querySelector('button');trigger.onclick();
  const popup=field.querySelector('.quiet-time-popup');assert.equal(popup.popoverOpen,true);
  let prevented=false,stopped=false;field.onkeydown({key:'Escape',preventDefault(){prevented=true;},stopPropagation(){stopped=true;}});
  assert.equal(prevented,true);assert.equal(stopped,true);assert.equal(popup.popoverOpen,false);assert.equal(input.value,'23:17');assert.equal(trigger.focused,true);
  input.disposeQuietTimePicker();assert.equal(field.onkeydown,null);
}));
test('Themed Quiet Hours clock has no legacy cell pseudo-icon underneath it',()=>{
  const styles=readFileSync(new URL('../../custom_components/vestahome/frontend/styles.js',import.meta.url),'utf8');
  assert.doesNotMatch(styles,/\.shared-quiet-row td:has\(input\[type="time"\]\)::after/);
});
