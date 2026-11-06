import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationDraftReview} from '../custom_components/vestahome/frontend/rotation-draft-review.js';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
const flush=async()=>{for(let i=0;i<12;i++)await Promise.resolve();};
function node(tag){
  return {tag,dataset:{},children:[],value:'',textContent:'',isConnected:false,attributes:{},classList:{add(){}},
    append(...children){for(const child of children){child.parent=this;this.children.push(child);}},replaceChildren(...children){this.children=[];this.append(...children);},
    addEventListener(type,listener){this.listeners??=new Map();this.listeners.set(type,listener);},click(){if(!this.disabled)return this.onclick?.();},setAttribute(key,value){this.attributes[key]=value;},focus(){this.focused=true;},close(){this.open=false;this.onclose?.();},remove(){this.removed=true;},
    closest(selector){return selector==='dialog'?(this.tag==='dialog'?this:this.parent?.closest(selector)):null;},
    querySelectorAll(selector){return this.children.flatMap(child=>[...(selector==='[data-close]'&&Object.hasOwn(child.dataset||{},'close')?[child]:[]),...(child.querySelectorAll?.(selector)||[])]);},
    querySelector(selector){if(selector==='.primary')return this.children.find(child=>child.dataset?.buttonFamily==='Primary');return null;}};
}
async function fixture(action,{items=[],saved=null}={}){
  const previousDocument=globalThis.document,previousOption=globalThis.Option;globalThis.document={createElement:node};globalThis.Option=class{constructor(text,value){this.text=text;this.value=value;this.dataset={};}};
  try{
    const dialogs=[],calls=[],fields=new Map([['[data-name]',{value:'Draft title'}],['[data-rotation-category]',{value:id(1)}]]),editor={entries:[{},{}],saved,host:{querySelector:selector=>fields.get(selector)},
      owner:{names:{normalize(value){const name=value.trim();if(!name||name.length>80)throw Error('invalid');return name;},key:value=>value.trim().toUpperCase()},client:{async mutate(command,args){calls.push({command,args});return {status:'committed',references:[{id:args.identity,revision:'9'}]};}}},
      definition:()=>({entries:[{id:'captured'}]}),draftSnapshot:()=> 'captured-draft',markDraftClean(){this.cleaned=true;},
      async request(op){return {format:1,generation:'3',entries:op==='rotation_categories'?[{id:id(1),name:'Rotations',parent:null},{id:id(2),name:'Other',parent:id(1)}]:items,next:null};}};
    const review=new RotationDraftReview(editor);review.show=(dialog,focus)=>{dialogs.push(dialog);dialog.open=true;focus?.focus();};
    const form=()=>{const dialog=dialogs[0];return {dialog,name:dialog.children[1].children[0],category:dialog.children[2].children[0],error:dialog.children[3],cancel:dialog.children[4].children[0],save:dialog.children[4].children[1]};};
    await action({review,editor,calls,dialogs,fields,form});
  }finally{if(previousDocument===undefined)delete globalThis.document;else globalThis.document=previousDocument;if(previousOption===undefined)delete globalThis.Option;else globalThis.Option=previousOption;}
}

test('Every fresh save form starts blank, uses themed actions and discards cancelled input',()=>fixture(async({review,form,fields,calls})=>{
  let pending=review.save(()=>{});await flush();let controls=form();assert.equal(controls.name.value,'');assert.equal(controls.name.focused,true);assert.equal(controls.save.dataset.buttonFamily,'Primary');assert.equal(controls.cancel.dataset.buttonFamily,'Secondary');controls.name.value='Uncommitted';controls.cancel.onclick();assert.equal(await pending,false);assert.equal(controls.name.value,'');assert.equal(fields.get('[data-name]').value,'Draft title');assert.deepEqual(calls,[]);
  pending=review.save(()=>{});await flush();controls=review.editor.reviewDialog;assert.equal(controls.children[1].children[0].value,'');controls.oncancel({preventDefault(){}});assert.equal(await pending,false);
}));

test('Draft review uses secondary cancel/save, a default primary overwrite, and disables save below two boards',()=>fixture(async({review,editor,dialogs})=>{
  editor.entries=[{}];const pending=review.draft(),dialog=dialogs[0],buttons=dialog.children[2].children;
  assert.deepEqual(buttons.map(button=>button.dataset.buttonFamily),['Secondary','Secondary','Primary']);assert.equal(buttons[1].disabled,true);assert.equal(buttons[2].focused,true);assert.equal(dialog.children[1].className,'rotation-review-help text-primary');buttons[1].onclick();assert.equal(dialog.open,true);buttons[0].onclick();assert.equal(await pending,'cancel');
}));

test('Invalid names stay in the form; a committed save uses the captured definition and selected category',()=>fixture(async({review,form,calls,editor,fields})=>{
  const pending=review.save(()=>{});await flush();const controls=form();controls.name.value=' ';await controls.save.onclick();assert.ok(controls.error.textContent);assert.deepEqual(calls,[]);assert.equal(controls.dialog.open,true);
  controls.name.value=' New rotation ';controls.category.value=id(2);await controls.save.onclick();assert.equal(await pending,true);assert.equal(calls[0].command,'rotation_save');assert.equal(calls[0].args.name,'New rotation');assert.equal(calls[0].args.category_id,id(2));assert.deepEqual(calls[0].args.definition,{entries:[{id:'captured'}]});assert.equal(editor.cleaned,true);assert.equal(fields.get('[data-name]').value,'New rotation');
}));

test('Enter in the name field submits once while composition and key repeat do not submit',()=>fixture(async({review,form,calls})=>{
  const pending=review.save(()=>{});await flush();const controls=form();controls.name.value='Keyboard rotation';const key=controls.dialog.listeners.get('keydown');
  key({key:'Enter',target:controls.name,isComposing:true});key({key:'Enter',target:controls.name,repeat:true});assert.deepEqual(calls,[]);
  let prevented=false;key({key:'Enter',target:controls.name,preventDefault(){prevented=true;}});assert.equal(await pending,true);assert.equal(prevented,true);assert.equal(calls.length,1);
}));

test('A collision keeps the save form input on cancel and overwrites the captured identity/category only on approval',()=>fixture(async({review,form,calls})=>{
  const pending=review.save(()=>{});await flush();const controls=form();controls.name.value=' existing ';controls.category.value=id(2);let approve=false;review.overwrite=async()=>approve?'overwrite':'cancel';
  await controls.save.onclick();assert.deepEqual(calls,[]);assert.equal(controls.dialog.open,true);assert.equal(controls.name.value,' existing ');assert.equal(controls.category.value,id(2));approve=true;await controls.save.onclick();assert.equal(await pending,true);assert.equal(calls[0].args.identity,id(3));assert.equal(calls[0].args.revision,'4');assert.equal(calls[0].args.category_id,id(1));assert.equal(calls[0].args.name,'Existing');
},{items:[{id:id(3),revision:'4',name:'Existing',category_id:id(1),ownership:{owner_group:null}}]}));

test('A same-name record in another ownership namespace is not an overwrite candidate',()=>fixture(async({review,form,calls})=>{
  review.overwrite=()=>assert.fail('Foreign namespace opened overwrite');const pending=review.save(()=>{});await flush();const controls=form();controls.name.value='Existing';await controls.save.onclick();assert.equal(await pending,true);assert.notEqual(calls[0].args.identity,id(3));assert.equal(calls[0].args.revision,'0');
},{items:[{id:id(3),revision:'4',name:'Existing',category_id:id(1),ownership:{owner_group:id(10)}}]}));

test('Collision preview is a current authorized point read and stale replacements never open approval',async()=>{
  const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))},definition={version:1,frequency_minutes:5,duration_minutes:20,entries:[1,2].map(index=>({id:id(index),board:id(3),message,transition:null}))};
  for(const change of [null,{revision:'5'},{trashed:true},{can_edit:false},{id:id(9)}]){
    let preview;const editor={owner:{workspace:{values:new Set(['Blank'])}},async request(op,args){assert.equal(op,'rotation_get');assert.deepEqual(args,{identity:id(3)});return {id:id(3),revision:'4',can_edit:true,trashed:false,definition,...change};}},review=new RotationDraftReview(editor);
    review.decision=async(title,help,choices,captured)=>{preview=captured;return 'overwrite';};const pending=review.overwrite({id:id(3),revision:'4',name:'Existing'},()=>{});
    if(change){await assert.rejects(pending,/changed/);assert.equal(preview,undefined);}else{assert.equal(await pending,'overwrite');assert.equal(preview,definition);}
  }
});

test('Renaming an edited record without a collision preserves its identity and exact revision',()=>fixture(async({review,form,calls})=>{
  const pending=review.save(()=>{});await flush();const controls=form();controls.name.value='Renamed';await controls.save.onclick();assert.equal(await pending,true);assert.equal(calls[0].args.identity,id(3));assert.equal(calls[0].args.revision,'4');assert.equal(calls[0].args.private,true);
},{saved:{id:id(3),revision:'4'},items:[{id:id(3),revision:'4',name:'Existing',category_id:id(1),private:true,ownership:{owner_group:id(10)}}]}));

test('A noncommitted result cannot mark the draft clean or complete save-before-navigation',()=>fixture(async({review,form,editor})=>{
  editor.owner.client.mutate=async()=>({status:'review_required'});const pending=review.save(()=>{});await flush();const controls=form();controls.name.value='Attempt';await controls.save.onclick();assert.equal(await pending,false);assert.equal(editor.cleaned,undefined);assert.equal(editor.saved,null);
}));

test('Uncertain writes reject the save, preserve the draft and never report it clean',()=>fixture(async({review,form,calls,editor,fields})=>{
  editor.owner.client.mutate=async()=>{calls.push('write');throw Error('uncertain');};const pending=review.save(()=>{}),rejected=assert.rejects(pending,/uncertain/);await flush();const controls=form();controls.name.value='Attempt';await controls.save.onclick();await rejected;assert.deepEqual(calls,['write']);assert.equal(editor.cleaned,undefined);assert.equal(fields.get('[data-name]').value,'Draft title');assert.equal(editor.saved,null);
}));

test('Retired authority and changed drafts cannot submit a save',async()=>{
  for(const mode of ['retired','changed'])await fixture(async({review,form,calls,editor})=>{
    let retired=false;const pending=review.save(()=>{if(retired)throw Error('retired');}),rejected=assert.rejects(pending,mode==='retired'?/retired/:/draft changed/);await flush();const controls=form();controls.name.value='Attempt';if(mode==='retired')retired=true;else editor.draftSnapshot=()=> 'changed';await controls.save.onclick();await rejected;assert.deepEqual(calls,[]);
  });
});
