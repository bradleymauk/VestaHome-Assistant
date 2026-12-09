import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationDraftReview} from '../../custom_components/vestahome/frontend/rotation-draft-review.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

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
    const dialogs=[],calls=[],fields=new Map([['[data-rotation-name]',{value:'Draft title'}],['[data-rotation-category]',{value:id(1)}]]),editor={entries:[{},{}],saved,host:{querySelector:selector=>fields.get(selector)},
      owner:{names:{normalize(value){const name=value.trim();if(!name||name.length>80)throw Error('invalid');return name;},key:value=>value.trim().toUpperCase()},client:{async mutate(command,args){calls.push({command,args});return {status:'committed',references:[{id:args.identity,revision:'9'}]};}}},
      definition:()=>({entries:[{id:'captured'}]}),draftSnapshot:()=> 'captured-draft',markDraftClean(){this.cleaned=true;},
      async request(op){return {format:1,generation:'3',entries:op==='rotation_categories'?[{id:id(1),name:'Rotations',parent:null},{id:id(2),name:'Other',parent:id(1)}]:items,next:null};}};
    const review=new RotationDraftReview(editor);review.show=(dialog,focus)=>{dialogs.push(dialog);dialog.open=true;focus?.focus();};
    const form=()=>{const dialog=dialogs[0];return {dialog,name:dialog.children[1].children[0],category:dialog.children[2].children[0],error:dialog.children[3],cancel:dialog.children[4].children[0],save:dialog.children[4].children[1]};};
    await action({review,editor,calls,dialogs,fields,form});
  }finally{if(previousDocument===undefined)delete globalThis.document;else globalThis.document=previousDocument;if(previousOption===undefined)delete globalThis.Option;else globalThis.Option=previousOption;}
}

test('Every fresh save form starts blank, uses themed actions and discards cancelled input',()=>fixture(async({review,form,fields,calls})=>{
  let pending=review.save(()=>{});await flush();let controls=form();assert.equal(controls.name.value,'');assert.equal(controls.name.focused,true);assert.equal(controls.save.dataset.buttonFamily,'Primary');assert.equal(controls.cancel.dataset.buttonFamily,'Secondary');controls.name.value='Uncommitted';controls.cancel.onclick();assert.equal(await pending,false);assert.equal(controls.name.value,'');assert.equal(fields.get('[data-rotation-name]').value,'Draft title');assert.deepEqual(calls,[]);
  pending=review.save(()=>{});await flush();controls=review.editor.reviewDialog;assert.equal(controls.children[1].children[0].value,'');controls.oncancel({preventDefault(){}});assert.equal(await pending,false);
}));

test('Draft review uses secondary cancel/save, a default primary overwrite, and disables save below two boards',()=>fixture(async({review,editor,dialogs})=>{
  editor.entries=[{}];const pending=review.draft(),dialog=dialogs[0],buttons=dialog.children[2].children;
  assert.deepEqual(buttons.map(button=>button.dataset.buttonFamily),['Secondary','Secondary','Primary']);assert.equal(buttons[1].disabled,true);assert.equal(buttons[2].focused,true);assert.equal(dialog.children[1].className,'rotation-review-help text-primary');buttons[1].onclick();assert.equal(dialog.open,true);buttons[0].onclick();assert.equal(await pending,'cancel');
}));

test('Invalid names stay in the form; a committed save uses the captured definition and selected category',()=>fixture(async({review,form,calls,editor,fields})=>{
  const pending=review.save(()=>{});await flush();const controls=form();controls.name.value=' ';await controls.save.onclick();assert.ok(controls.error.textContent);assert.deepEqual(calls,[]);assert.equal(controls.dialog.open,true);
  controls.name.value=' New rotation ';controls.category.value=id(2);await controls.save.onclick();assert.equal(await pending,true);assert.equal(calls[0].command,'rotation_save');assert.equal(calls[0].args.name,'New rotation');assert.equal(calls[0].args.category_id,id(2));assert.deepEqual(calls[0].args.definition,{entries:[{id:'captured'}]});assert.equal(editor.cleaned,true);assert.equal(fields.get('[data-rotation-name]').value,'New rotation');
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
  editor.owner.client.mutate=async()=>{calls.push('write');throw Error('uncertain');};const pending=review.save(()=>{}),rejected=assert.rejects(pending,/uncertain/);await flush();const controls=form();controls.name.value='Attempt';await controls.save.onclick();await rejected;assert.deepEqual(calls,['write']);assert.equal(editor.cleaned,undefined);assert.equal(fields.get('[data-rotation-name]').value,'Draft title');assert.equal(editor.saved,null);
}));

test('A verified rotation save still completes when the optional projection read fails',()=>fixture(async({review,form,calls,editor})=>{
  editor.applySavedRotationDelta=async()=>{throw Error('synthetic projection failure');};
  const pending=review.save(()=>{},{refresh:true});await flush();
  const controls=form();controls.name.value='Committed';await controls.save.onclick();
  assert.deepEqual(await pending,{projected:false});
  assert.equal(calls.length,1);assert.equal(editor.saved.id,calls[0].args.identity);
  assert.equal(editor.cleaned,true);assert.equal(controls.dialog.removed,true);
}));

test('Retired authority and changed drafts cannot submit a save',async()=>{
  for(const mode of ['retired','changed'])await fixture(async({review,form,calls,editor})=>{
    let retired=false;const pending=review.save(()=>{if(retired)throw Error('retired');}),rejected=assert.rejects(pending,mode==='retired'?/retired/:/draft changed/);await flush();const controls=form();controls.name.value='Attempt';if(mode==='retired')retired=true;else editor.draftSnapshot=()=> 'changed';await controls.save.onclick();await rejected;assert.deepEqual(calls,[]);
  });
});

test('Save reuses complete navigation metadata only under matching live authority and generation',()=>fixture(async({review,editor,form,calls})=>{
  const owned={collection:id(8),policy_revision:'2',generation:'3'};
  const category={id:id(1),name:'Rotations',parent:null};
  const existing={id:id(3),revision:'4',name:'Existing',category_id:category.id};
  editor.navigation={loaded:true,collection:owned.collection,policyRevision:'2',generation:'3',
    categories:[category],items:[existing]};
  let policy={...owned};
  editor.owner.client.ownedPolicy=async()=>{calls.push('policy');return policy;};
  const request=editor.request;
  editor.request=(op,args)=>{calls.push(op);return request.call(editor,op,args);};
  for(const generation of ['3','4']){
    calls.length=0;
    policy={...owned,generation};
    const pending=review.save(()=>{});await flush();
    const controls=editor.reviewDialog;
    assert.ok(controls.open);
    controls.oncancel({preventDefault(){}});
    assert.equal(await pending,false);
    assert.deepEqual(calls,generation==='3'?['policy']:['policy','rotation_categories','rotation_items']);
  }
  policy={...owned,policy_revision:'3'};
  calls.length=0;
  await assert.rejects(review.save(()=>{}),/Library changed/);
  assert.deepEqual(calls,['policy']);
}));

test('A commit notification before the overwrite receipt cannot release Library ownership early',()=>fixture(async({review,form,editor})=>{
  let settle,projected=false,ownsLibrary=true;
  editor.owner.rotation=editor;
  editor.owner.client.mutate=(_command,args)=>new Promise(resolve=>{
    settle=()=>resolve({status:'committed',references:[{id:args.identity,revision:'5'}]});
  });
  editor.applySavedRotationDelta=async()=>{assert.equal(ownsLibrary,true);projected=true;return true;};
  review.overwrite=async()=>'overwrite';
  const pending=review.save(()=>{assert.equal(ownsLibrary,true);},{refresh:true});
  void pending.then(()=>{ownsLibrary=false;});
  await flush();
  const controls=form();controls.name.value='Existing';
  const saving=controls.save.onclick();
  await flush();
  assert.equal(typeof settle,'function');
  const unrelated=node('dialog');unrelated.open=true;editor.reviewDialogs=new Set([controls.dialog,unrelated]);
  LibraryPanel.prototype.retireLibraryReviews.call(editor.owner);
  await flush();
  const stayedOpen=controls.dialog.open;
  settle();
  await saving;
  assert.equal(unrelated.open,false);
  assert.equal(stayedOpen,true);
  assert.deepEqual(await pending,{projected:true});
  assert.equal(projected,true);
  assert.equal(editor.committingSaveDialog,null);
},{items:[{id:id(3),revision:'4',name:'Existing',category_id:id(1),ownership:{owner_group:null}}]}));

test('An overwrite with a verified archive advances the retained board page without refreshing it',async()=>{
  const collection=id(1),identity=id(2),archive=id(3),category=id(4),policy_revision='4';
  const authority={collection,policy_revision},scope={category_id:null,generation:'5',authority};
  const active={id:identity,revision:'2',name:'Rotation',category_id:category,kind:'rotation',trashed:false,
    private:false,ownership:{private:false},can_edit:true,available:true};
  const deleted={...active,id:archive,revision:'1',trashed:true};
  const result={generation:'6',references:[{id:identity,revision:'2'},{id:archive,revision:'1'}],
    delta:{format:1,collection,policy_revision,base_generation:'5',generation:'6',entries:[],category_order:null,rotations:[active,deleted]}};
  const context={categories:{entries:[]},items:{generation:'5',entries:[{...active,revision:'1'}]},
    categoryScope:{expectedCollection:collection,expectedPolicyRevision:policy_revision},
    args:{identity,name:active.name,category_id:category}};
  for(const mismatch of [false,true]){
    const anchor={collection_id:collection,generation:'5',scope:['catalog-items',null,false],identity:id(7)};
    const boardRows=[{id:id(8)}];
    const owner={view:'boards',pageScope:scope,categoryPage:{generation:'5'},pageEntries:boardRows,
      itemPageAnchor:anchor,rotationBlank:{generation:'5'},
      client:{catalog:true,async ownedPolicy(){return {collection,policy_revision,generation:mismatch?'7':'6'};}}};
    let rows;const editor={owner,saved:{revision:'2'},rotationsNav:{open:false},navigation:{update(_categories,value){rows=value;}},
      applyCategoryOrder(){},markDraftClean(){},render(){}};
    assert.equal(await RotationEditor.prototype.applySavedRotationDelta.call(editor,result,context,()=>{}),!mismatch);
    assert.equal(owner.pageEntries,boardRows);
    assert.equal(owner.itemPageAnchor.generation,mismatch?'5':'6');
    assert.equal(owner.categoryPage.generation,mismatch?'5':'6');
    assert.equal(owner.rotationBlank.generation,mismatch?'5':'6');
    assert.deepEqual(rows,mismatch?undefined:[active]);
  }
});
