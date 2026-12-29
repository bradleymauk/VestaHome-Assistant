import test from 'node:test';
import {LibraryBoardPresentation} from '../../custom_components/vestahome/frontend/library-board-presentation.js';
import './library-session.mjs';
import assert from 'node:assert/strict';
import {RotationDraftReview} from '../../custom_components/vestahome/frontend/rotation-draft-review.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationBrowser} from '../../custom_components/vestahome/frontend/rotation-browser.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
const flush=async()=>{for(let i=0;i<24;i++)await Promise.resolve();};
const authority={collection:id(8),generation:'3',policy_revision:'2'};
const existing={id:id(3),revision:'4',name:'Existing',category_id:id(1),kind:'rotation',trashed:false,can_edit:true,private:false};
const frame={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
const draft={version:1,frequency_minutes:5,duration_minutes:20,
  entries:[{id:id(6),board:id(7),message:frame,transition:null}]};
function node(tag){
  return {tag,dataset:{},children:[],value:'',textContent:'',isConnected:false,attributes:{},classList:{add(){}},
    append(...children){for(const child of children){child.parent=this;this.children.push(child);}},replaceChildren(...children){this.children=[];this.append(...children);},
    addEventListener(type,listener){this.listeners??=new Map();this.listeners.set(type,listener);},click(){if(!this.disabled)return this.onclick?.();},setAttribute(key,value){this.attributes[key]=value;},focus(){this.focused=true;},close(){this.open=false;this.onclose?.();},remove(){this.removed=true;},
    closest(selector){return selector==='dialog'?(this.tag==='dialog'?this:this.parent?.closest(selector)):null;},
    querySelectorAll(selector){return this.children.flatMap(child=>[...(selector==='[data-close]'&&Object.hasOwn(child.dataset||{},'close')?[child]:[]),...(child.querySelectorAll?.(selector)||[])]);},
    querySelector(selector){if(selector==='.primary')return this.children.find(child=>child.dataset?.buttonFamily==='Primary');return null;}};
}
async function fixture(action,{match=null,original=null}={}){
  const previousDocument=globalThis.document,previousOption=globalThis.Option;globalThis.document={createElement:node};globalThis.Option=class{constructor(text,value){this.text=text;this.value=value;this.dataset={};}};
  try{
    const dialogs=[],calls=[],requests=[],fields=new Map([['[data-rotation-name]',{value:'Draft title'}],['[data-rotation-category]',{value:id(1)}]]),editor={entries:[{},{}],saved:original,host:{querySelector:selector=>fields.get(selector)},
      owner:{workspace:{values:new Set(['Blank'])},names:{normalize(value){const name=value.trim();if(!name||name.length>80)throw Error('invalid');return name;},key:value=>value.trim().toUpperCase()},client:{async ownedPolicy(){return authority;},async mutate(command,args){calls.push({command,args});return {status:'committed',references:[{id:args.identity,revision:'9'}]};}}},
      definition:()=>draft,draftSnapshot:()=> 'captured-draft',markDraftClean(){this.cleaned=true;},
      async request(op,args,policy){requests.push({op,args,policy});
        if(op==='rotation_categories')return {format:1,generation:'3',entries:[{id:id(1),name:'Rotations',parent:null},{id:id(2),name:'Other',parent:id(1)}],next:null};
        if(op==='rotation_metadata')return original;
        if(op==='rotation_get')return {policy_revision:authority.policy_revision,entry:{...original,definition:draft}};
        if(op==='rotation_find_name')return {generation:'3',policy_revision:'2',blocked:false,entry:match};
        assert.fail('Unexpected Save read '+op);}};
    const review=new RotationDraftReview(editor);review.show=(dialog,focus)=>{dialogs.push(dialog);dialog.open=true;focus?.focus();};
    const form=()=>{const dialog=dialogs[0];return {dialog,name:dialog.children[1].children[0],category:dialog.children[2].children[0],error:dialog.children[3],cancel:dialog.children[4].children[0],save:dialog.children[4].children[1]};};
    await action({review,editor,calls,requests,dialogs,fields,form});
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

for(const product of ['Note','Flagship'])test(product+' Saved Copy retains its private floor and independent tags through a fresh Save',()=>fixture(async({review,form,calls,editor,fields})=>{
  const message=product==='Flagship'?frame:{version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
  const tags=['Office','Straße','Café','Music','Blue'];
  const definition={...draft,...(product==='Note'?{product,version:2}:{}),
    entries:[6,10].map(n=>({id:id(n),board:id(n+1),message,transition:null}))};
  const row={...existing,private:true,tags,definition};
  editor.owner.library={open:true};editor.owner.librarySession=1;editor.owner.client.owned=true;
  editor.owner.client.validateRotationSources=async()=>{};
  for(const key of ['[data-frequency]','[data-duration]','[data-rotation-status]'])fields.set(key,{value:''});
  const request=editor.request;
  Object.assign(editor,{savedSelect:{},product,active:true,cleanDraft:editor.draftSnapshot(),epoch:1,rotationsNav:{open:true},render(){},
    useHistory:RotationEditor.prototype.useHistory,showNavigation:async()=>{},run:async cb=>cb(()=>{}),
    request:async (op,...args)=>op==='rotation_get'?row:request(op,...args),
    draftEntries:value=>structuredClone(value.definition.entries),definition:()=>({...definition,entries:editor.entries})});
  const browser={editor,records:new Map([[row.id,row]]),canCopy:()=>true,epoch:1};
  assert.equal(await RotationBrowser.prototype.copy.call(browser,row),true);
  assert.equal(editor.saved,null);
  const pending=review.save(()=>{});await flush();
  const controls=form();controls.name.value='Separate name';controls.category.value=row.category_id;
  await controls.save.onclick();assert.equal(await pending,true);
  assert.equal(calls.length,1);
  const {args}=calls[0];assert.notEqual(args.identity,row.id);assert.equal(args.revision,'0');
  assert.equal(args.private,true);assert.deepEqual(args.tags,tags);assert.equal(editor.copyMetadata,null);
  editor.copyMetadata={private:true,tags};
  RotationEditor.prototype.resetDraft.call(editor,true);assert.equal(editor.copyMetadata,null);
}));

test('Invalid names stay in the form; a committed save uses the captured definition and selected category',()=>fixture(async({review,form,calls,editor,fields})=>{
  const pending=review.save(()=>{});await flush();const controls=form();controls.name.value=' ';await controls.save.onclick();assert.ok(controls.error.textContent);assert.deepEqual(calls,[]);assert.equal(controls.dialog.open,true);
  controls.name.value=' New rotation ';controls.category.value=id(2);await controls.save.onclick();assert.equal(await pending,true);assert.equal(calls[0].command,'rotation_save');assert.equal(calls[0].args.name,'New rotation');assert.equal(calls[0].args.category_id,id(2));assert.deepEqual(calls[0].args.definition,draft);assert.equal(editor.cleaned,true);assert.equal(fields.get('[data-rotation-name]').value,'New rotation');
}));

test('Enter in the name field submits once while composition and key repeat do not submit',()=>fixture(async({review,form,calls})=>{
  const pending=review.save(()=>{});await flush();const controls=form();controls.name.value='Keyboard rotation';const key=controls.dialog.listeners.get('keydown');
  key({key:'Enter',target:controls.name,isComposing:true});key({key:'Enter',target:controls.name,repeat:true});assert.deepEqual(calls,[]);
  let prevented=false;key({key:'Enter',target:controls.name,preventDefault(){prevented=true;}});assert.equal(await pending,true);assert.equal(prevented,true);assert.equal(calls.length,1);
}));

test('A collision keeps the save form input on cancel and overwrites the captured identity/category only on approval',()=>fixture(async({review,form,calls,requests})=>{
  const pending=review.save(()=>{});await flush();const controls=form();controls.name.value=' existing ';controls.category.value=id(2);let approve=false;
  review.readReviewedDefinition=async()=>({entries:[]});review.decision=async()=>approve?'overwrite':'cancel';
  await controls.save.onclick();assert.deepEqual(calls,[]);assert.equal(controls.dialog.open,true);assert.equal(controls.name.value,' existing ');assert.equal(controls.category.value,id(2));approve=true;await controls.save.onclick();assert.equal(await pending,true);assert.equal(calls[0].args.identity,id(3));assert.equal(calls[0].args.revision,'4');assert.equal(calls[0].args.category_id,id(1));assert.equal(calls[0].args.name,'Existing');
  assert.deepEqual(requests.map(row=>row.op),['rotation_categories','rotation_find_name','rotation_find_name','rotation_find_name']);
},{match:existing}));

test('A same-name record in another ownership namespace is not an overwrite candidate',()=>fixture(async({review,form,calls})=>{
  review.decision=()=>assert.fail('Foreign namespace opened overwrite');const pending=review.save(()=>{});await flush();const controls=form();controls.name.value='Existing';await controls.save.onclick();assert.equal(await pending,true);assert.notEqual(calls[0].args.identity,id(3));assert.equal(calls[0].args.revision,'0');
}));

test('An unavailable name stays in the dialog without revealing a record or sending a write',()=>fixture(async({review,editor,form,calls})=>{
  const request=editor.request;
  editor.request=(op,...args)=>op==='rotation_find_name'
    ?{generation:'3',policy_revision:'2',blocked:true,entry:null}:request.call(editor,op,...args);
  review.readReviewedDefinition=()=>assert.fail('A blocked name cannot read a preview');
  const pending=review.save(()=>{});await flush();const controls=form();controls.name.value='Unavailable';
  await controls.save.onclick();
  assert.match(controls.error.textContent,/name is unavailable/i);assert.equal(controls.name.value,'Unavailable');
  assert.equal(controls.name.focused,true);assert.equal(controls.dialog.open,true);assert.deepEqual(calls,[]);
  controls.cancel.onclick();assert.equal(await pending,false);
}));

for(const [field,value] of [['revision','5'],['private',true]])test('A replacement whose '+field+' changes during confirmation cannot dispatch a save',()=>fixture(async({review,editor,form,calls,requests})=>{
  const request=editor.request;let confirmed=false;
  editor.request=async(op,...args)=>{
    const reply=await request.call(editor,op,...args);
    return op==='rotation_find_name'&&confirmed?{...reply,entry:{...reply.entry,[field]:value}}:reply;
  };
  review.readReviewedDefinition=async()=>({entries:[]});
  review.decision=async()=>{confirmed=true;return 'overwrite';};
  const pending=review.save(()=>{}),rejection=assert.rejects(pending,/Library changed/);
  await flush();const controls=form();controls.name.value='Existing';await controls.save.onclick();await rejection;
  assert.equal(requests.filter(row=>row.op==='rotation_find_name').length,2);
  assert.deepEqual(calls,[]);assert.equal(editor.cleaned,undefined);
},{match:existing}));

for(const product of ['Flagship','Note'])test(`${product} overwrite uses one exact preview for confirmation and archive verification`,()=>fixture(async({review,editor,form})=>{
  editor.note=product==='Note';editor.product=product;let previews=0,writes=0;
  const definition={frequency_minutes:5,duration_minutes:20,entries:[{id:id(4),board:id(7),message:{bits:[[1]]},transition:null}]};
  editor.definition=()=>definition;
  review.readReviewedDefinition=async(row)=>{assert.equal(row.revision,'4');previews++;return {...definition,duration_minutes:10};};
  review.decision=async()=> 'overwrite';
  editor.owner.client.mutate=async(_command,args,proof)=>{
    writes++;assert.equal(args.id,undefined);assert.equal(args.identity,existing.id);assert.equal(args.private,true);
    assert.equal(proof.expectedArchive,true);assert.equal(proof.expectedGeneration,'3');
    return {status:'committed',references:[{id:args.identity,revision:'5'}]};
  };
  const pending=review.save(()=>{});await flush();const controls=form();controls.name.value='Existing';await controls.save.onclick();
  assert.equal(await pending,true);assert.equal(previews,1);assert.equal(writes,1);
},{match:{...existing,private:true}}));

test('Collision preview is a current authorized point read and stale replacements never open approval',async()=>{
  const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))},definition={version:1,frequency_minutes:5,duration_minutes:20,entries:[1,2].map(index=>({id:id(index),board:id(3),message,transition:null}))};
  for(const change of [null,{revision:'5'},{trashed:true},{can_edit:false},{id:id(9)}]){
    const editor={owner:{workspace:{values:new Set(['Blank'])}},async request(op,args){assert.equal(op,'rotation_get');assert.deepEqual(args,{identity:id(3),preview_revision:'4',policy_revision:'2'});return {policy_revision:'2',entry:{id:id(3),revision:'4',can_edit:true,trashed:false,definition,...change}};}},review=new RotationDraftReview(editor);
    const pending=review.readReviewedDefinition(existing,{collection:authority.collection,policyRevision:'2'},()=>{});
    if(change)await assert.rejects(pending,/changed/);else assert.equal(await pending,definition);
  }
});

for(const product of ['Flagship','Note'])for(const [command,name,category] of [
  ['rotation_rename','Renamed',id(1)],['rotation_move','Existing',id(2)],['rotation_rename','Renamed',id(2)],
])test(product+' linked draft saves '+name+' in '+category+' without reading or sending a definition',()=>fixture(async({review,form,editor,calls,requests})=>{
  editor.product=product;editor.note=product==='Note';editor.cleanDraft=editor.draftSnapshot();
  editor.definition=()=>assert.fail('A clean linked rename cannot request the draft definition');
  editor.owner.client.mutate=async(action,args,proof)=>{
    calls.push({action,args});
    assert.equal(Object.hasOwn(proof,'expectedArchive'),false);
    return {status:'committed',references:[{id:args.identity,revision:'5'}]};
  };
  const pending=review.save(()=>{});await flush();
  const controls=form();controls.name.value=name;controls.category.value=category;
  await controls.save.onclick();assert.equal(await pending,true);
  assert.deepEqual(calls,[{action:command,args:{identity:existing.id,revision:existing.revision,
    ...(name===existing.name?{}:{name}),...(category===existing.category_id?{}:{category_id:category})}}]);
  assert.deepEqual(requests.map(row=>row.op),['rotation_categories','rotation_metadata','rotation_find_name']);
  assert.deepEqual(editor.saved,{id:existing.id,revision:'5',category_id:category,private:true});
  assert.equal(editor.cleaned,true);
},{original:{...existing,private:true}}));

test('A linked draft with a timing change keeps the full save and archive review',()=>fixture(async({review,form,editor,calls})=>{
  editor.definition=()=>({...draft,duration_minutes:40});
  editor.owner.client.mutate=async(action,args,proof)=>{
    calls.push({action,args});
    assert.equal(proof.expectedArchive,true);
    return {status:'committed',references:[{id:args.identity,revision:'5'},{id:id(7),revision:'1'}]};
  };
  const pending=review.save(()=>{});await flush();const controls=form();
  controls.name.value='New name and timing';controls.category.value=id(2);await controls.save.onclick();
  assert.equal(await pending,true);assert.equal(calls[0].action,'rotation_save');
  assert.equal(calls[0].args.definition.duration_minutes,40);assert.equal(calls[0].args.private,true);
},{original:{...existing,private:true}}));

test('A noncommitted result cannot mark the draft clean or complete save-before-navigation',()=>fixture(async({review,form,editor})=>{
  editor.owner.client.mutate=async()=>({status:'review_required'});const pending=review.save(()=>{});await flush();const controls=form();controls.name.value='Attempt';await controls.save.onclick();assert.equal(await pending,false);assert.equal(editor.cleaned,undefined);assert.equal(editor.saved,null);
}));

test('Uncertain writes reject the save, preserve the draft and never report it clean',()=>fixture(async({review,form,calls,editor,fields})=>{
  editor.owner.client.mutate=async()=>{calls.push('write');throw Error('uncertain');};const pending=review.save(()=>{}),rejected=assert.rejects(pending,/uncertain/);await flush();const controls=form();controls.name.value='Attempt';await controls.save.onclick();await rejected;assert.deepEqual(calls,['write']);assert.equal(editor.cleaned,undefined);assert.equal(fields.get('[data-rotation-name]').value,'Draft title');assert.equal(editor.saved,null);
}));

test('A verified rotation save still completes when the optional projection read fails',()=>fixture(async({review,form,calls,editor})=>{
  editor.applyRotationSaveReceipt=async()=>{throw Error('synthetic projection failure');};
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

test('Save reuses current category rail and reads only categories when its generation changes',()=>fixture(async({review,editor,form,calls})=>{
  const owned={collection:id(8),policy_revision:'2',generation:'3'};
  const category={id:id(1),name:'Rotations',parent:null};
  const existing={id:id(3),revision:'4',name:'Existing',category_id:category.id};
  editor.navigation={loaded:true,collection:owned.collection,policyRevision:'2',generation:'3',
    categories:[category],items:[existing]};
  let policy={...owned};
  editor.owner.client.ownedPolicy=async()=>{calls.push('policy');return policy;};
  const request=editor.request;
  editor.request=async(op,args,scope)=>{calls.push(op);return {...await request.call(editor,op,args,scope),generation:policy.generation};};
  for(const generation of ['3','4']){
    calls.length=0;
    policy={...owned,generation};
    const pending=review.save(()=>{});await flush();
    const controls=editor.reviewDialog;
    assert.ok(controls.open);
    controls.oncancel({preventDefault(){}});
    assert.equal(await pending,false);
    assert.deepEqual(calls,generation==='3'?['policy']:['policy','rotation_categories','policy']);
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
  editor.applyRotationSaveReceipt=async()=>{assert.equal(ownsLibrary,true);projected=true;return true;};
  review.readReviewedDefinition=async()=>({entries:[]});review.decision=async()=>'overwrite';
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
},{match:existing}));

for(const product of ['Flagship','Note'])for(const archive of [false,true])
test(product+' '+(archive?'overwrite':'create')+' advances both Library windows only for a closed, exact receipt',async()=>{
  const collection=id(1),identity=id(2),category=id(4),policy_revision='4';
  const authority={collection,policy_revision},revision=archive?'2':'1';
  const active={id:identity,revision,name:'Rotation',category_id:category,kind:'rotation',trashed:false,deleted_utc:null,
    private:true,ownership:{private:true,owner_group:id(9)},can_edit:true,available:true,tags:[],created_utc:'2026-11-01T09:00:00Z'};
  const previous={...active,revision:'1',name:'Before'};
  const deleted={...previous,id:id(3),trashed:true,available:false,deleted_utc:'2026-11-02T09:00:00Z'};
  const args={identity,revision:archive?'1':'0',name:active.name,category_id:category};
  const context={categories:{entries:[{id:category}],generation:'5',collection,policyRevision:policy_revision},args,archive};
  for(const mode of ['valid','generation','policy','navigation','cursor','window','selection','reference','revision',
    'privacy','ownership','category','definition','capability','extra','cancel',...(archive?['missing','archive-owner','archive-id','lifecycle']:[])]){
    const note=product==='Note',rotations=structuredClone(archive?[active,deleted]:[active]);
    const result={generation:'6',affected:null,references:rotations.map(({id,revision})=>({id,revision})),
      delta:{format:1,collection,policy_revision,base_generation:'5',generation:'6',entries:[],category_order:null,rotations}};
    const scope={category_id:null,generation:'5',authority,trashed:false};
    const anchor={collection_id:collection,generation:'5',scope:note?['items',null,false,product]:['catalog-items',null,false],identity:id(7)};
    const boardRows=[{id:id(8)}],rail={generation:'5'};
    let cancelled=false,reads=0;
    const client={product,generation:1,catalog:true,async ownedPolicy(){
      reads++;
      if(mode==='navigation')editor.sourceNavigationRevision++;
      if(mode==='cursor'){if(note)owner.boardNavigation.cursor={...anchor};else owner.itemPageAnchor={...anchor};}
      if(mode==='selection')editor.savedSelect.value='new';
      if(mode==='cancel')cancelled=true;
      return {collection,policy_revision:mode==='policy'?'5':'4',generation:mode==='generation'?'7':'6'};
    }};
    const owner={view:'boards',pageScope:scope,categoryPage:rail,pageEntries:boardRows,itemPageAnchor:anchor,rotationBlank:{generation:'5'},client};
    if(note)owner.boardNavigation=Object.assign(Object.create(LibraryBoardPresentation.prototype),{
      view:'boards',client,reviewPage:{collection,generation:'5',revision:'4',connection:1},categoryProjection:rail,cursor:anchor,
      cursorStack:[anchor],pageGeneration:'5'});
    const surface=owner.boardNavigation??owner;
    let rows,renders=0;
    const editor={owner,client,saved:{id:identity,revision,category_id:category,private:true},sourceNavigationRevision:0,
      savedSelect:{value:''},rotationsNav:{open:false},navigation:{loaded:true,generation:'5',collection,policyRevision:policy_revision,
        categories:context.categories.entries,items:archive?[previous]:[],update(_categories,value){rows=value;}},
      applyCategoryOrder(){},render(){renders++;}};
    if(mode==='window')editor.navigation.window={next:{generation:'5'}};
    if(mode==='reference')result.references[0].id=id(33);
    if(mode==='revision')result.references[0].revision='12';
    if(mode==='privacy'){rotations[0].private=false;rotations[0].ownership.private=false;}
    if(mode==='ownership')rotations[0].ownership.private=false;
    if(mode==='category')rotations[0].category_id=id(7);
    if(mode==='definition')rotations[0].definition={};
    if(mode==='capability')delete rotations[0].available;
    if(mode==='extra')result.delta.moves={};
    if(mode==='missing')rotations.pop();
    if(mode==='archive-owner')rotations[1].ownership={private:true,owner_group:id(17)};
    if(mode==='archive-id')rotations[1].id=identity;
    if(mode==='lifecycle')rotations[1].trashed=false;
    const run=()=>RotationEditor.prototype.applyRotationSaveReceipt.call(editor,result,context,()=>{if(cancelled)throw Error('retired');});
    const valid=mode==='valid',generation=valid?'6':'5';
    if(mode==='cancel')await assert.rejects(run,/retired/);
    else assert.equal(await run(),valid,mode);
    assert.equal(reads,['valid','generation','policy','navigation','cursor','selection','cancel'].includes(mode)?1:0,mode);
    assert.equal(owner.pageEntries,boardRows);
    assert.equal(surface.pageScope.generation,generation,mode);
    assert.equal(surface.categoryPage.generation,generation,mode);
    assert.equal((note?surface.cursor:surface.itemPageAnchor).generation,generation,mode);
    if(note)assert.equal(surface.cursorStack[0].generation,generation);
    else assert.equal(owner.rotationBlank.generation,generation);
    assert.deepEqual(rows,valid?[active]:undefined,mode);
    assert.equal(renders,valid?1:0);
  }
});
