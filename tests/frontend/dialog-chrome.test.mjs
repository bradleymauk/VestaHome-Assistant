import test from 'node:test';
import assert from 'node:assert/strict';
import {dialogChrome,syncDialogChrome,savedFeedback,dismissRowEditOnOutsidePointer,restoreActionFocus,confirmDialogOnEnter} from '../../custom_components/vestahome/frontend/dialog-chrome.js';

test('Enter confirms only the active enabled review once, preserving editors and nested dialogs',()=>{
  const previous=globalThis.HTMLDialogElement;globalThis.HTMLDialogElement=class {};
  try{
    for(const mode of ['confirm','repeat','disabled','hidden','closed','nested','editing','cancel-focused','composing','modified','handled']){
      let handler,calls=0,prevented=0,installed=0;
      const button={disabled:mode==='disabled',hidden:mode==='hidden',click(){calls++;}},dialog=new HTMLDialogElement();
      Object.assign(dialog,{open:mode!=='closed',querySelector:()=>button,addEventListener(type,callback){installed++;handler=callback;}});
      confirmDialogOnEnter(dialog);confirmDialogOnEnter(dialog);assert.equal(installed,1);
      handler({key:'Enter',repeat:mode==='repeat',isComposing:mode==='composing',ctrlKey:mode==='modified',defaultPrevented:mode==='handled',target:{closest:selector=>mode==='editing'||(mode==='cancel-focused'&&selector.split(',').includes('button'))?{}:null},composedPath:()=>mode==='nested'?[new HTMLDialogElement(),dialog]:[dialog],preventDefault(){prevented++;},stopPropagation(){}});
      assert.equal(calls,mode==='confirm'?1:0,mode);assert.equal(prevented,['confirm','repeat','disabled'].includes(mode)?1:0,mode);
    }
  }finally{if(previous===undefined)delete globalThis.HTMLDialogElement;else globalThis.HTMLDialogElement=previous;}
});

test('Completed reads restore only their own vacated focus and never steal a newer choice',()=>{
  for(const mode of ['vacated','host','editor','outside','detached','disabled','unfocused']){
    const document={body:{}},root={host:{},activeElement:null};let focused=0;
    const button={ownerDocument:document,isConnected:mode!=='detached',disabled:mode==='disabled',focus(){focused++;}};
    document.activeElement=mode==='outside'?{}:mode==='host'?root.host:document.body;
    if(mode==='editor')root.activeElement={};
    restoreActionFocus(root,button,mode!=='unfocused');
    assert.equal(focused,['vacated','host'].includes(mode)?1:0,mode);
  }
});

function node(text=''){return {textContent:text,dataset:{},children:[],attributes:{},append(...children){this.children.push(...children);},setAttribute(key,value){this.attributes[key]=value;},before(header){this.header=header;},click(){this.clicked=(this.clicked||0)+1;}};}
function fixture(label){const original=node(label),title=node('Title'),dialog={addEventListener(){},querySelectorAll:()=>[original],querySelector(selector){if(selector.endsWith('h2'))return title;if(selector==='[data-close]')return original;return title.header?.children.find(child=>Object.hasOwn(child.dataset,'dialogDismiss'))||null;}};original.closest=()=>dialog;return {dialog,original,title};}

test('Outside pointer cancels only an idle row draft and leaves the destination click intact',()=>{
  let handler,cancelled=0,blocked=false,current;const inside={},outside={};
  const scope={addEventListener(type,call,capture){assert.equal(type,'pointerdown');assert.equal(capture,true);handler=call;},removeEventListener(type,call,capture){assert.equal(call,handler);assert.equal(capture,true);handler=null;}};
  current={contains:target=>target===inside};
  const dispose=dismissRowEditOnOutsidePointer(scope,{row:()=>current,blocked:()=>blocked,cancel:()=>{cancelled++;current=null;}});
  handler({target:inside});assert.equal(cancelled,0);
  blocked=true;handler({target:outside});assert.equal(cancelled,0);
  blocked=false;handler({target:outside});assert.equal(cancelled,1);
  handler({target:outside});assert.equal(cancelled,1);dispose();assert.equal(handler,null);
});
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

test('Confirmed Save overlays a bounded check without changing its label, dimensions or disablement',async()=>{
  const previousSet=globalThis.setTimeout,previousClear=globalThis.clearTimeout,timers=new Map(),listeners=new Map();let serial=0;
  globalThis.setTimeout=callback=>{timers.set(++serial,callback);return serial;};globalThis.clearTimeout=id=>timers.delete(id);
  try{const dialog={addEventListener:(name,call)=>listeners.set(name,call),removeEventListener:(name,call)=>{if(listeners.get(name)===call)listeners.delete(name);}},button={isConnected:true,textContent:'save board',disabled:true,style:{width:'90px'},dataset:{},attributes:{'aria-label':'Save board'},closest:()=>dialog,getAttribute(name){return this.attributes[name]??null;},setAttribute(name,value){this.attributes[name]=value;},removeAttribute(name){delete this.attributes[name];}};
    const first=savedFeedback(button),obsolete=timers.get(serial);assert.equal(button.dataset.savedFeedback,'');assert.equal(button.textContent,'save board');assert.equal(button.style.width,'90px');assert.equal(button.disabled,true);assert.equal(button.attributes['aria-label'],'Saved');
    const second=savedFeedback(button);await first;obsolete();assert.equal(button.dataset.savedFeedback,'');listeners.get('close')();await second;assert.equal(button.dataset.savedFeedback,undefined);assert.equal(button.attributes['aria-label'],'Save board');assert.equal(timers.size,0);assert.equal(listeners.size,0);
  }finally{globalThis.setTimeout=previousSet;globalThis.clearTimeout=previousClear;}
});
