import test from 'node:test';
import assert from 'node:assert/strict';
import {dialogChrome,syncDialogChrome} from '../custom_components/vestahome/frontend/dialog-chrome.js';

function node(text=''){return {textContent:text,dataset:{},children:[],attributes:{},append(...children){this.children.push(...children);},setAttribute(key,value){this.attributes[key]=value;},before(header){this.header=header;},click(){this.clicked=(this.clicked||0)+1;}};}
function fixture(label){const original=node(label),title=node('Title'),dialog={querySelectorAll:()=>[original],querySelector(selector){if(selector.endsWith('h2'))return title;if(selector==='[data-close]')return original;return title.header?.children.find(child=>Object.hasOwn(child.dataset,'dialogDismiss'))||null;}};original.closest=()=>dialog;return {dialog,original,title};}
async function dom(action){const previous=globalThis.document;globalThis.document={createElement:()=>node()};try{await action();}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}}
test('Read-only Close becomes one accessible upper-right X without losing its original action',()=>dom(()=>{
  const {dialog,original,title}=fixture('Close');original.hidden=true;let closed=0;original.onclick=()=>closed++;dialogChrome(dialog);assert.equal(original.hidden,false);assert.equal(title.header.children[1],original);assert.equal(original.attributes['aria-label'],'Close');assert.match(original.innerHTML,/svg/);original.onclick();assert.equal(closed,1);dialogChrome(dialog);assert.equal(title.header.children.length,2);
}));
test('Draft/confirmation Cancel remains explicit; X delegates Cancel and never submits or bypasses disablement',()=>dom(()=>{
  const {dialog,original,title}=fixture('cancel');dialogChrome(dialog);const close=title.header.children[1];assert.notEqual(close,original);close.onclick();assert.equal(original.clicked,1);original.disabled=true;syncDialogChrome(dialog);assert.equal(close.disabled,true);close.onclick();assert.equal(original.clicked,1);original.disabled=false;syncDialogChrome(dialog);assert.equal(close.disabled,false);
}));

test('Dialog cancel wording comes from the authenticated WPF master, including uppercase legacy controls',()=>dom(()=>{
  const {dialog,original}=fixture('Cancel');dialogChrome(dialog);assert.equal(original.textContent,'cancel');
}));

test('Nested panel dismiss controls never replace the outer window Close owner',()=>dom(()=>{
  const {dialog,original,title}=fixture('Close'),inner=node('Close');inner.closest=()=>({inner:true});dialog.querySelectorAll=()=>[inner,original];dialogChrome(dialog);assert.equal(title.header.children[1],original);assert.equal(inner.dataset.dialogDismiss,undefined);
}));
