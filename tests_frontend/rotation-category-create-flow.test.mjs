import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {LibraryClient} from '../custom_components/vestahome/frontend/library-client.js';
import {LibraryNames} from '../custom_components/vestahome/frontend/library-names.js';
import {RotationEditor} from '../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationDraftReview} from '../custom_components/vestahome/frontend/rotation-draft-review.js';
import {RotationCategories} from '../custom_components/vestahome/frontend/rotation-categories.js';
import {RotationNavigation} from '../custom_components/vestahome/frontend/rotation-navigation.js';
import {RotationBrowser} from '../custom_components/vestahome/frontend/rotation-browser.js';
import {rotationCategoryOrder} from '../custom_components/vestahome/frontend/rotation-category-order.js';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111',collection=id(99),root=id(1),folder=id(2),source=id(3);
const flush=async()=>{for(let i=0;i<100;i++)await Promise.resolve();};
async function fixture(action){return withRecordDom(async document=>{
  const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))},definition={version:1,frequency_minutes:5,duration_minutes:20,entries:[1,2].map(n=>({id:id(n+10),board:id(20),message,transition:null}))};
  const state={collection,generation:8,policyRevision:'4',categories:[{id:root,name:'Rotations',parent:null,revision:'1'},{id:folder,name:'Family',parent:root,revision:'2'}],source:{id:source,revision:'5',name:'Existing',category_id:folder,can_edit:true,trashed:false,private:false,tags:['preserved'],definition,ownership:{owner_group:null}},mode:null,hook:null},frames=[];let sequence=0;
  const client=new LibraryClient(new Set(['Blank'])),hass={connection:{connected:true},async callWS(frame){if(frame.action!=='request')return {state:'ready',error:null,catalog:true,connected:true};const request=JSON.parse(frame.payload);frames.push(request);await state.hook?.(request);let result;
    switch(request.op){
      case 'policy':result={collection:state.collection,generation:String(state.generation),policy_revision:state.policyRevision,group:null,role:null,aliases:{}};break;
      case 'rotation_categories':result={format:1,generation:String(state.generation),entries:[...state.categories].sort((a,b)=>a.id.localeCompare(b.id)),next:null};break;
      case 'rotation_items':result={format:1,generation:String(state.generation),entries:[state.source],next:null};break;
      case 'rotation_get':result=state.source;break;
      case 'prepare':result={token:{collection_id:state.collection,sequence:String(++sequence),nonce:id(100+sequence)},confirmation_required:state.mode==='role-cancel'};break;
      case 'execute':{
        const args=request.arguments;if(state.mode==='deny')throw Object.assign(Error('denied'),{code:'unauthorized'});
        if(request.command==='rotation_add_category')state.categories.push({id:args.identity,name:args.name,parent:args.parent,revision:'1'});
        else if(request.command==='rotation_save')state.source={...state.source,...args,id:args.identity,revision:String(Number(args.revision)+1)};
        else assert.fail('Unexpected write');state.generation++;
        if(state.mode==='unknown')throw Object.assign(Error('lost reply'),{code:'library_unavailable'});
        result={generation:String(state.generation),references:[[args.identity,request.command==='rotation_add_category'?'1':state.source.revision]],affected:null};break;
      }
      default:assert.fail('Unexpected op '+request.op);
    }
    return {payload:JSON.stringify({version:2,result})};}};client.connect(hass);await client.status();client.confirmOwnedChange=async()=>false;
  const shadowRoot=recordNode(),library=recordNode('dialog');library.open=true;shadowRoot.append(library);const workspace={shadowRoot,isConnected:true,ownerDocument:document,values:new Set(['Blank'])},host=recordNode(),rail=recordNode('nav'),savedSelect=recordNode('select'),target=recordNode('select');library.append(host,rail);
  for(const [name,value]of [['name','Draft title'],['rotation-category',folder],['frequency','5'],['duration','20']]){const node=recordNode(name==='rotation-category'?'select':'input');node.setAttribute('data-'+name,'');node.value=value;host.append(node);}const status=recordNode('p');status.dataset.rotationStatus='';host.append(status);
  const owner={client,workspace,library,librarySession:1,working:false,names:new LibraryNames({maximumUtf16Units:80,trimCodePoints:[32],ordinalUpperPairs:Array.from({length:26},(_,i)=>[97+i,65+i])}),
    board(){},async run(_dialog,operation){this.working=true;try{await operation(()=>{if(!library.open||!workspace.isConnected)throw Error('retired');});}finally{this.working=false;editor.categories?.sync();}}};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{owner,host,epoch:1,active:true,scope:id(90),entries:structuredClone(definition.entries),saved:null,savedSelect,target,rotationsNav:{open:true},boardsNav:{open:false},sync(){},async refreshSources(){this.refreshes=(this.refreshes||0)+1;}});
  editor.draftReview=new RotationDraftReview(editor);editor.navigation=new RotationNavigation(rail,savedSelect,()=>{}, {order:rotationCategoryOrder(workspace)});editor.navigation.update(state.categories,[state.source],{collection,generation:'8',policyRevision:'4'});editor.categories=new RotationCategories(editor,library);editor.browser=new RotationBrowser(editor,recordNode());editor.markDraftClean();
  const check=()=>{if(editor.epoch!==1||!editor.active||!workspace.isConnected||!library.open)throw Error('retired');};
  const openSave=async()=>{const pending=editor.draftReview.save(check);await flush();return {pending,dialog:editor.reviewDialog};};
  const fields=dialog=>({name:dialog.querySelector('input'),category:dialog.querySelector('select'),save:dialog.querySelector('footer').children[1],cancel:dialog.querySelector('footer').children[0]});
  const chooseAdd=async dialog=>{const select=fields(dialog).category;select.value='__add_category__';select.onchange();await flush();return editor.reviewDialog;};
  await action({editor,state,frames,check,openSave,fields,chooseAdd,client});
});}

test('Save-picker Add retains form input and draft, creates at the root, selects the confirmed new category and saves once',()=>fixture(async({editor,state,frames,openSave,fields,chooseAdd})=>{
  const {pending,dialog}=await openSave(),controls=fields(dialog),before=editor.draftSnapshot();controls.name.value='New rotation';const child=await chooseAdd(dialog);assert.notEqual(child,dialog);assert.equal(child.querySelector('input').value,'');assert.equal(controls.save.disabled,true);child.querySelector('input').value='  Weather  ';child.querySelector('footer').children[1].click();await flush();
  const created=state.categories.find(row=>row.name==='Weather');assert.equal(created.parent,root);assert.equal(controls.category.value,created.id);assert.equal(controls.name.value,'New rotation');assert.equal(editor.draftSnapshot(),before);assert.equal(editor.reviewDialog,dialog);assert.equal(controls.save.disabled,false);
  controls.save.isConnected=false;await controls.save.click();assert.equal(await pending,true);assert.equal(state.source.category_id,created.id);assert.equal(frames.filter(row=>row.op==='execute'&&row.command==='rotation_add_category').length,1);assert.equal(frames.filter(row=>row.op==='execute'&&row.command==='rotation_save').length,1);
}));

test('Cancelling nested Add retains Save form name/category; cancelling Save does not delete a committed empty category',()=>fixture(async({state,frames,openSave,fields,chooseAdd})=>{
  const {pending,dialog}=await openSave(),controls=fields(dialog);controls.name.value='Uncommitted';controls.category.value=folder;const child=await chooseAdd(dialog);child.querySelector('footer').children[0].click();await flush();assert.equal(controls.name.value,'Uncommitted');assert.equal(controls.category.value,folder);assert.equal(frames.some(row=>row.op==='execute'),false);
  const second=await chooseAdd(dialog);second.querySelector('input').value='Kept empty';second.querySelector('footer').children[1].click();await flush();controls.cancel.click();assert.equal(await pending,false);assert.ok(state.categories.some(row=>row.name==='Kept empty'));assert.equal(state.source.name,'Existing');
}));

test('Closing the editor retires both nested dialogs and cannot create or save after a delayed naming callback',()=>fixture(async({editor,frames,openSave,fields,chooseAdd})=>{
  const {pending,dialog}=await openSave();const child=await chooseAdd(dialog);editor.close();await flush();assert.equal(await pending,false);assert.equal(dialog.open,false);assert.equal(child.open,false);assert.equal(editor.reviewDialogs.size,0);child.querySelector('input').value='Late';child.querySelector('footer').children[1].click();await flush();assert.equal(frames.some(row=>row.op==='prepare'),false);assert.equal(fields(dialog).name.value,'');
}));

for(const mode of ['unknown','role-cancel'])test(mode+' category creation cannot dispatch the dependent rotation save',()=>fixture(async({state,client,frames,openSave,chooseAdd})=>{
  state.mode=mode;const {pending,dialog}=await openSave(),child=await chooseAdd(dialog);child.querySelector('input').value='Name '+mode;const rejected=pending.catch(()=>false);child.querySelector('footer').children[1].click();await flush();assert.equal(await rejected,false);assert.equal(frames.some(row=>row.op==='execute'&&row.command==='rotation_save'),false);if(mode==='unknown')assert.equal(client.pending.phase,'unknown');else assert.equal(client.pending,null);
}));

function gesture(editor){const row=recordNode('div'),data={types:[],clearData(){this.types=[];},setData(type,value){this.types.push(type);this.payload=value;},getData(){return this.payload;}};editor.browser.records.set(source,editor.owner.client?{...editor.navigation.items[0]}:{});const value=editor.browser.records.get(source);editor.browser.startDrag(value,row,{target:row,dataTransfer:data,preventDefault(){assert.fail('Drag rejected');},stopPropagation(){}});return data;}

test('Drop onto Add checks scoped payload only on drop, creates then moves once and preserves the draft',()=>fixture(async({editor,state,frames})=>{
  const before=editor.draftSnapshot(),data=gesture(editor);editor.categories.name=async()=> 'New destination';let hoverReads=0;const get=data.getData;data.getData=()=>{hoverReads++;return get.call(data);};const event={target:editor.categories.add,dataTransfer:data,preventDefault(){},stopPropagation(){}};editor.categories.add.ondragover(event);assert.equal(hoverReads,0);assert.equal(editor.categories.add.dataset.rotationDrop,'');await editor.categories.add.ondrop(event);
  const created=state.categories.find(row=>row.name==='New destination');assert.equal(state.source.category_id,created.id);assert.equal(editor.navigation.selected,created.id);assert.equal(editor.draftSnapshot(),before);assert.equal(editor.refreshes,1);assert.deepEqual(frames.filter(row=>row.op==='execute').map(row=>row.command),['rotation_add_category','rotation_save']);assert.deepEqual(state.source.tags,['preserved']);assert.equal(editor.browser.drag,null);assert.equal(editor.categories.add.dataset.rotationDrop,undefined);
}));

test('Cancelled drop naming and foreign payloads create nothing',()=>fixture(async({editor,frames})=>{
  let data=gesture(editor);editor.categories.name=async()=>null;await editor.categories.add.ondrop({target:editor.categories.add,dataTransfer:data,preventDefault(){},stopPropagation(){}});assert.equal(frames.some(row=>row.op==='execute'),false);
  data=gesture(editor);data.payload='foreign';await editor.categories.add.ondrop({target:editor.categories.add,dataTransfer:data,preventDefault(){assert.fail('Foreign drop accepted');},stopPropagation(){}});assert.equal(frames.some(row=>row.op==='execute'),false);
}));

test('Source changes after category creation leave the new empty category and never issue a move/retry',()=>fixture(async({editor,state,frames})=>{
  const data=gesture(editor);editor.categories.name=async()=> 'Empty after conflict';let creates=0;state.hook=request=>{if(request.op==='rotation_items'&&creates)state.source={...state.source,revision:'6'};if(request.op==='execute'&&request.command==='rotation_add_category')creates++;};
  await assert.rejects(editor.categories.add.ondrop({target:editor.categories.add,dataTransfer:data,preventDefault(){},stopPropagation(){}}),/changed/);assert.ok(state.categories.some(row=>row.name==='Empty after conflict'));assert.deepEqual(frames.filter(row=>row.op==='execute').map(row=>row.command),['rotation_add_category']);assert.equal(state.source.category_id,folder);assert.equal(editor.refreshes,undefined);
}));

test('Collection or policy change while naming cannot prepare category creation',()=>fixture(async({editor,state,frames})=>{
  editor.categories.name=async()=>{state.collection=id(88);return 'Wrong collection';};await assert.rejects(editor.categories.create(),/changed/);assert.equal(frames.some(row=>row.op==='prepare'),false);
}));
