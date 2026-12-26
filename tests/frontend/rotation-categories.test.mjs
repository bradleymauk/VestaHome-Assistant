import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationCategories} from '../../custom_components/vestahome/frontend/rotation-categories.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';

test('A category drop outline clears when the next target loses eligibility or its scope is rejected',()=>withRecordDom(document=>{
  const {controls,editor,row}=fixture(document);editor.scope='scope';
  editor.browser={drag:{id:id(10),revision:'5',epoch:1,scope:'scope'}};
  const event={target:row,dataTransfer:{types:['text/vestahome-rotation'],getData:()=> 'scope:'+id(10)},preventDefault(){},stopPropagation(){}};
  editor.navigation.host.listeners.get('dragover')(event);assert.equal(row.dataset.rotationDrop,'');
  editor.browser.drag=null;editor.navigation.host.listeners.get('dragover')(event);assert.equal(row.dataset.rotationDrop,undefined);
  row.dataset.rotationDrop='';editor.navigation.host.listeners.get('drop')(event);assert.equal(row.dataset.rotationDrop,undefined);
}));
function fixture(document){
  const root={id:id(1),name:'Rotations',parent:null,revision:'1'},category={id:id(2),name:'Family',parent:root.id,revision:'4'},nested={id:id(3),name:'Nested',parent:category.id,revision:'2'},categories=[root,category,nested],calls=[],library=recordNode('dialog'),rail=recordNode('nav'),host=recordNode(),row=recordNode('button');library.open=true;row.dataset.rotationCategoryId=category.id;rail.append(row);host.append(rail);library.append(host);
  const editor={active:true,epoch:1,rotationsNav:{open:true},navigation:{host:rail,categories,selected:nested.id},owner:{library,librarySession:2,working:false,names:{normalize(value){if(!value.trim())throw Error('invalid name');return value.trim();}},workspace:{isConnected:true,ownerDocument:document,shadowRoot:recordNode()},client:{unresolved:false,async mutate(command,args){calls.push({command,args});return {status:'committed'};}}},draftReview:{async decision(){calls.push('confirmation');return 'remove';}},
    async run(action){this.owner.working=true;try{await action(()=>{if(this.retired)throw Error('retired');});}finally{this.owner.working=false;}},async refreshSources(){calls.push('refresh');},
    async request(op){return {format:1,generation:'1',entries:op==='rotation_categories'?categories:[],next:null};}};
  Object.assign(editor.navigation,{collection:id(99),generation:'1',policyRevision:'1'});
  editor.owner.client.ownedPolicy=async()=>({collection:id(99),generation:editor.policyGeneration??'1',policy_revision:'1'});
  editor.owner.client.transport=(_type,args)=>editor.request(args.op,args);
  const mutate=editor.owner.client.mutate;editor.owner.client.mutate=async(command,args)=>{const result=await mutate(command,args);if(command==='rotation_add_category'){categories.push({id:args.identity,name:args.name,parent:args.parent,revision:'1'});return {...result,references:[],affected:'1'};}return result;};
  const controls=new RotationCategories(editor,host);return {controls,editor,root,category,nested,row,calls,categories};
}

function review(op,args,policy,categories,{count=0,source=null}={}){
  assert.equal(op,'rotation_category_review');
  assert.equal(args.generation,policy.generation);assert.equal(args.policy_revision,policy.policy_revision);
  assert.equal(args.source,source?.id);
  return {...policy,category:categories.find(row=>row.id===args.category_id),...(source?{source}:{rotations:count,folders:categories.filter(row=>row.parent===args.category_id).length})};
}

test('Rotation category rename reuses the Boards inline editor with cancel/save themes and exact parent/revision',()=>withRecordDom(async document=>{
  const {controls,category,row,calls}=fixture(document);controls.edit(category,row);const editing=controls.inline.category;editing.save.isConnected=false;assert.equal(row.hidden,true);assert.equal(editing.element.children[1].dataset.buttonFamily,'Secondary');assert.equal(editing.save.dataset.buttonFamily,'Primary');editing.input.value=' Renamed ';await controls.save();assert.deepEqual(calls,[{command:'rotation_update_category',args:{identity:category.id,revision:'4',name:'Renamed',parent:category.parent}},'refresh']);assert.equal(row.hidden,false);assert.equal(controls.inline.category,null);
}));

test('Outside pointer and collapsing the section discard category input without a mutation',()=>withRecordDom(document=>{
  const {controls,editor,category,row,calls}=fixture(document);controls.edit(category,row);let editing=controls.inline.category;editing.input.value='Discard';editor.owner.library.listeners.get('pointerdown')({target:recordNode()});assert.equal(controls.inline.category,null);assert.equal(editing.input.value,'');controls.edit(category,row);editing=controls.inline.category;editor.rotationsNav.open=false;controls.cancel(false);assert.equal(editing.input.value,'');assert.deepEqual(calls,[]);
}));

test('Retired inline callbacks cannot save a replacement editor and busy Cancel cannot interrupt an admitted save',()=>withRecordDom(async document=>{
  const {controls,editor,category,row,calls}=fixture(document);controls.edit(category,row);const old=controls.inline.category;controls.cancel(false);controls.edit(category,row);const current=controls.inline.category;current.input.value='Retained';await old.save.onclick();assert.equal(controls.inline.category,current);assert.deepEqual(calls,[]);editor.owner.working=true;current.element.children[1].onclick();assert.equal(controls.inline.category,current);editor.owner.working=false;current.element.children[1].onclick();assert.equal(controls.inline.category,null);
}));

test('Fresh categories are added to the top level regardless of the selected nested folder; Cancel adds nothing',()=>withRecordDom(async document=>{
  for(const name of [null,'New category']){const {controls,calls,root}=fixture(document);controls.name=async()=>name;await controls.create();const write=calls.find(call=>call.command);if(name===null)assert.deepEqual(calls,[]);else{assert.equal(write.command,'rotation_add_category');assert.equal(write.args.parent,root.id);assert.equal(write.args.name,name);assert.equal(calls.at(-1),'refresh');}}
}));

test('Only empty categories skip review. Hidden-by-filter members and children move to the exact parent',()=>withRecordDom(async document=>{
  for(const count of [0,1,2])for(const child of [false,true]){
    const {controls,editor,nested,calls,categories}=fixture(document);
    if(child)categories.push({id:id(4),name:'Child',parent:nested.id,revision:'1'});
    editor.request=async(op,args,policy)=>review(op,args,policy,categories,{count});
    const prompts=[];
    editor.draftReview.decision=async(title,help)=>{prompts.push({title,help});return 'remove';};
    await controls.remove(nested);
    assert.equal(prompts.length,count||child?1:0);
    if(count||child){
      assert.match(prompts[0].title,/Nested/);
      assert.match(prompts[0].help,/to Family\?/);
      if(child)assert.match(prompts[0].help,/1 subcategory/);
      if(count)assert.match(prompts[0].help,new RegExp(count+' rotation.*both products.*Deleted'));
    }
    assert.deepEqual(calls.find(call=>call.command),{command:'rotation_delete_category',args:{identity:nested.id,revision:'2'}});
  }
}));

test('Wrong parent, incomplete counts, or retired collection cannot authorize a category removal',()=>withRecordDom(async document=>{
  for(const mode of ['parent','missing','invalid','collection']){
    const {controls,editor,category,calls,categories}=fixture(document);
    if(mode==='collection')editor.navigation.collection=id(88);
    editor.request=async(op,args,policy)=>{
      const value=review(op,args,policy,categories);
      if(mode==='parent')value.category={...category,parent:id(5)};
      if(mode==='missing')delete value.folders;
      if(mode==='invalid')value.rotations=-1;
      return value;
    };
    await assert.rejects(controls.remove(category));assert.deepEqual(calls,[]);
  }
}));

test('Cancelled removal, stale category revisions and retired authority cannot delete a category',()=>withRecordDom(async document=>{
  for(const mode of ['cancel','stale','retired']){const {controls,editor,category,calls,categories}=fixture(document);editor.request=async(op,args,policy)=>review(op,args,policy,categories.map(row=>mode==='stale'&&row.id===category.id?{...row,revision:'5'}:row),{count:1});editor.draftReview.decision=async()=>{if(mode==='retired')editor.retired=true;return mode==='cancel'?'cancel':'remove';};if(mode==='cancel')await controls.remove(category);else await assert.rejects(controls.remove(category),/changed|retired/);assert.equal(calls.some(call=>call.command),false);}
}));

test('Protected root and inaccessible/busy category surfaces cannot enter editing or mutate',()=>withRecordDom(async document=>{
  const {controls,editor,root,category,row,calls}=fixture(document);controls.edit(root,row);await controls.remove(root);assert.equal(controls.inline.category,undefined);editor.owner.client.unresolved=true;controls.edit(category,row);await controls.create();await controls.remove(category);assert.equal(controls.inline.category,undefined);assert.deepEqual(calls,[]);
}));

test('Category hover uses local gesture/type evidence without reading the protected drag payload; Drop verifies the exact scope',()=>withRecordDom(document=>{
  const {controls,editor,row,category}=fixture(document);editor.scope='scope';const event={target:row,dataTransfer:{types:['text/vestahome-rotation'],getData(){assert.fail('Hover read a protected payload');}}};assert.equal(controls.dropTarget(event),null);editor.browser={drag:{id:id(10),revision:'5',epoch:1,scope:'scope'}};assert.equal(controls.dropTarget(event).category,category);event.dataTransfer.getData=()=> 'foreign';assert.equal(controls.dropTarget(event,true),null);event.dataTransfer.getData=()=> 'scope:'+id(10);assert.equal(controls.dropTarget(event,true).category,category);
}));

test('Category moves preserve captured content/privacy/tags and retain the selected category',()=>withRecordDom(async document=>{
  for(const mode of ['committed','uncertain','stale','denied']){
    const {controls,editor,root,category,categories,calls}=fixture(document),draft=[{draft:'preserved'}];
    editor.entries=draft;editor.scope='scope';editor.savedSelect={value:''};
    const value={id:id(10),revision:mode==='stale'?'6':'5',category_id:category.id,can_edit:mode!=='denied',trashed:false};
    editor.policyGeneration='2';
    editor.request=async(op,args,policy)=>review(op,args,policy,categories,{source:value});
    editor.owner.client.mutate=async(command,args,fence)=>{calls.push({command,args,fence});return {status:mode};};
    const pending=controls.move({id:value.id,revision:'5',epoch:1,scope:'scope'},root);
    const rejected=mode==='stale'||mode==='denied';
    if(rejected)await assert.rejects(pending,/changed/);else await pending;
    assert.equal(editor.entries,draft);
    const writes=calls.filter(call=>call.command).map(({fence:{checkCurrent,...fence},...change})=>{
      assert.equal(typeof checkCurrent,'function');return {...change,fence};
    });
    assert.deepEqual(writes,rejected?[]:[{
      command:'rotation_move',args:{identity:value.id,revision:'5',category_id:root.id},
      fence:{expectedGeneration:'2',expectedCollection:id(99),expectedPolicyRevision:'1',requestDelta:true},
    }]);
    assert.notEqual(editor.navigation.selected,root.id);
    assert.equal(calls.includes('refresh'),mode==='committed');
  }
}));

test('Rotation category hover rejects its captured source category without reading drag payload or mutating',()=>withRecordDom(document=>{
  const {controls,editor,row,root,category,calls}=fixture(document);editor.scope='scope';
  editor.browser={drag:{id:id(10),revision:'5',category_id:category.id,epoch:1,scope:'scope'}};
  const event={target:row,dataTransfer:{types:['text/vestahome-rotation'],dropEffect:'move',getData(){assert.fail('Hover must not read protected payload');}},preventDefault(){this.accepted=true;},stopPropagation(){}};
  row.dataset.rotationDrop='';editor.navigation.host.listeners.get('dragover')(event);
  assert.equal(row.dataset.rotationDrop,undefined);assert.equal(event.dataTransfer.dropEffect,'none');assert.notEqual(event.accepted,true);
  editor.browser.drag.category_id=root.id;editor.navigation.host.listeners.get('dragover')(event);
  assert.equal(row.dataset.rotationDrop,'');assert.equal(event.dataTransfer.dropEffect,'move');assert.equal(event.accepted,true);assert.deepEqual(calls,[]);
}));
