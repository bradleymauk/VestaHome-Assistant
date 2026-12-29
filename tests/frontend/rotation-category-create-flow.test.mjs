import test from 'node:test';
import {browserUser} from './library-session.mjs';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {LibraryClient} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryBoardPresentation} from '../../custom_components/vestahome/frontend/library-board-presentation.js';
import {LibraryNames} from '../../custom_components/vestahome/frontend/library-names.js';
import {addCategoryOnEnter} from '../../custom_components/vestahome/frontend/category-name-feedback.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationDraftReview} from '../../custom_components/vestahome/frontend/rotation-draft-review.js';
import {RotationCategories} from '../../custom_components/vestahome/frontend/rotation-categories.js';
import {RotationNavigation} from '../../custom_components/vestahome/frontend/rotation-navigation.js';
import {RotationBrowser} from '../../custom_components/vestahome/frontend/rotation-browser.js';
import {rotationCategoryOrder} from '../../custom_components/vestahome/frontend/rotation-category-order.js';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111',collection=id(99),root=id(1),folder=id(2),source=id(3);
const flush=async()=>{for(let i=0;i<100;i++)await Promise.resolve();};
async function fixture(action){return withRecordDom(async document=>{
  const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))},definition={version:1,frequency_minutes:5,duration_minutes:20,entries:[1,2].map(n=>({id:id(n+10),board:id(20),message,transition:null}))};
  const state={collection,generation:8,policyRevision:'4',categories:[{id:root,name:'Rotations',parent:null,revision:'1'},{id:folder,name:'Family',parent:root,revision:'2'}],source:{id:source,revision:'5',name:'Existing',category_id:folder,can_edit:true,trashed:false,deleted_utc:null,private:false,tags:['preserved'],definition,ownership:{owner_group:null,private:false}},mode:null,hook:null},frames=[];let sequence=0;
  const client=new LibraryClient(new Set(['Blank'])),hass={user:browserUser(),connection:{connected:true},async callWS(frame){if(frame.action!=='request')return {state:'ready',error:null,catalog:true,connected:true};const request=JSON.parse(frame.payload);frames.push(request);await state.hook?.(request);let result;
    switch(request.op){
      case 'policy':result={collection:state.collection,generation:String(state.generation),policy_revision:state.policyRevision,group:null,role:null,aliases:{}};break;
      case 'rotation_categories':result={format:1,generation:String(state.generation),entries:[...state.categories].sort((a,b)=>a.id.localeCompare(b.id)),next:null};break;
      case 'rotation_items':result={format:1,generation:String(state.generation),entries:[state.source],next:null};break;
      case 'rotation_category_review':{
        assert.equal(request.generation,String(state.generation));assert.equal(request.policy_revision,state.policyRevision);
        if(!request.source){
          result={collection:state.collection,generation:request.generation,policy_revision:request.policy_revision,
            category:state.categories.find(row=>row.id===request.category_id),rotations:1,folders:0};
          break;
        }
        assert.equal(request.source,state.source.id);
        const {id,revision,category_id,can_edit,trashed}=state.source;
        result={collection:state.collection,generation:String(state.generation),policy_revision:state.policyRevision,
          category:state.categories.find(row=>row.id===request.category_id),source:{id,revision,category_id,can_edit,trashed}};break;
      }
      case 'rotation_find_name':{
        assert.equal(request.generation,String(state.generation));assert.equal(request.policy_revision,state.policyRevision);
        const {definition:_,...row}=state.source;
        result={generation:String(state.generation),policy_revision:state.policyRevision,blocked:false,
          entry:request.name.toLowerCase()===row.name.toLowerCase()&&request.editing!==row.id?{...row,kind:'rotation'}:null};break;
      }
      case 'rotation_metadata':result=state.source;break;
      case 'rotation_get':result=request.preview_revision!==undefined
        ?{policy_revision:state.policyRevision,entry:state.source}:state.source;break;
      case 'prepare':result={token:{collection_id:state.collection,sequence:String(++sequence),nonce:id(100+sequence)},confirmation_required:state.mode==='role-cancel'||request.command==='rotation_delete_category'};break;
      case 'direct':case 'execute':{
        const args=request.arguments;if(state.mode==='deny')throw Object.assign(Error('denied'),{code:'unauthorized'});
        if(request.command==='rotation_delete_category'){
          assert.equal(request.confirmed,true);
          result={generation:String(++state.generation),references:[],affected:1};
          break;
        }
        if(request.command==='rotation_add_category')state.categories.push({id:args.identity,name:args.name,parent:args.parent,revision:'1'});
        else if(request.command==='rotation_save')state.source={...state.source,...args,id:args.identity,revision:String(Number(args.revision)+1)};
        else if(request.command==='rotation_move')state.source={...state.source,category_id:args.category_id,revision:String(Number(args.revision)+1)};
        else assert.fail('Unexpected write');state.generation++;
        if(state.mode==='unknown')throw Object.assign(Error('lost reply'),{code:'library_unavailable'});
        result={generation:String(state.generation),references:[[args.identity,state.source.revision]],affected:null};
        if(request.command==='rotation_add_category'){
          result.references=[];result.affected=1;
          if(request.delta===1)result.delta={format:1,collection:state.collection,base_generation:state.mode==='invalid-delta'?'0':String(state.generation-1),generation:result.generation,policy_revision:state.policyRevision,entries:[],category_order:null,rotation_category:state.categories.at(-1)};
        }
        if(request.command==='rotation_save'&&request.delta===1){
          const {definition:_,...row}=state.source;
          result.delta={format:1,collection:state.collection,base_generation:state.mode==='invalid-delta'?'0':String(state.generation-1),
            generation:result.generation,policy_revision:state.policyRevision,entries:[],category_order:null,
            rotations:[{...row,kind:'rotation',available:true,ownership:{...row.ownership,private:row.private}}]};
          if(['archive','missing-archive','wrong-archive'].includes(state.mode)){
            const archived={...result.delta.rotations[0],name:'Existing',id:id(41),revision:'1',trashed:true,
              available:false,deleted_utc:'2026-11-02T09:00:00Z'};
            result.references.push([archived.id,archived.revision]);
            result.delta.rotations.push(state.mode==='missing-archive'?null:state.mode==='wrong-archive'?{...archived,kind:'board'}:archived);
          }
        }
        break;
      }
      default:assert.fail('Unexpected op '+request.op);
    }
    return {payload:JSON.stringify({version:2,result})};}};client.connect(hass);await client.status();client.confirmOwnedChange=async()=>false;
  const shadowRoot=recordNode(),library=recordNode('dialog');library.open=true;shadowRoot.append(library);const workspace={shadowRoot,isConnected:true,ownerDocument:document,values:new Set(['Blank'])},host=recordNode(),rail=recordNode('nav'),savedSelect=recordNode('select'),target=recordNode('select');library.append(host,rail);
  const targetLabel=recordNode('label');targetLabel.append(target);host.append(targetLabel);
  for(const [name,value]of [['rotation-name','Draft title'],['rotation-category',folder],['frequency','5'],['duration','20']]){const node=recordNode(name==='rotation-category'?'select':'input');node.setAttribute('data-'+name,'');node.value=value;host.append(node);}const status=recordNode('p');status.dataset.rotationStatus='';host.append(status);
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

for(const product of ['Flagship','Note'])for(const mode of ['stale','retired'])
  test(product+' paged category rename stops before dispatch when '+mode,()=>fixture(async({editor,state,frames,client})=>{
    client.product=product;
    editor.navigation.window={};
    const category=editor.navigation.categories.find(row=>row.id===folder);
    if(mode==='stale')state.generation++;
    else state.hook=request=>{if(request.op==='prepare')editor.epoch++;};
    await assert.rejects(editor.categories.changeCategory({
      command:'rotation_update_category',args:{identity:category.id,name:'Changed',revision:category.revision,parent:root},
    },()=>{if(editor.epoch!==1)throw Error('retired');}),mode==='stale'?{code:'stale_generation'}:/retired/);
    assert.deepEqual(frames.filter(row=>row.command).map(row=>row.op),mode==='stale'?[]:['prepare']);
    assert.equal(client.unresolved,false);
  }));

for(const product of ['Flagship','Note'])for(const choice of ['cancel','stale','remove'])
  test(product+' category removal when only the other product has a member: '+choice,()=>fixture(async({editor,state,frames,client})=>{
    client.product=product;
    editor.navigation.update(state.categories,[],{collection,generation:'8',policyRevision:'4'});
    editor.navigation.selected=folder;
    const draft=editor.draftSnapshot();
    const deleting=editor.categories.remove(editor.navigation.categories.find(row=>row.id===folder));await flush();
    const dialog=editor.reviewDialog;
    assert.match(dialog.querySelector('p').textContent,/1 rotation.*both products.*Deleted/);
    assert.equal(frames.some(frame=>frame.command),false);
    if(choice==='stale')state.generation++;
    await dialog.querySelector('footer').children[choice==='cancel'?0:1].click();
    if(choice==='stale')await assert.rejects(deleting,{code:'stale_generation'});
    else await deleting;
    assert.equal(editor.draftSnapshot(),draft);
    if(choice!=='remove')assert.equal(editor.navigation.selected,folder);
    const operations=frames.filter(frame=>frame.op!=='policy');
    assert.deepEqual(operations.map(frame=>frame.op),choice==='remove'
      ?['rotation_category_review','prepare','execute']:['rotation_category_review']);
    for(const frame of operations){
      assert.equal(frame.generation,'8');assert.equal(frame.collection,collection);
      assert.equal(frame.product,product==='Note'?'Note':undefined);
      if(frame.op!=='execute')assert.equal(frame.policy_revision,'4');
      if(frame.command)assert.deepEqual(frame.arguments,{identity:folder,revision:'2'});
    }
    assert.equal(editor.refreshes??0,choice==='remove'?1:0);
  }));

for(const product of ['Note','Flagship'])
for(const mode of ['verified','invalid-delta','replaced-navigation','archive','missing-archive','wrong-archive',
  ...(product==='Flagship'?['paginated','stale-cursor','replaced-cursor','replaced-rail']:[])])
test(product+' Rotation Save '+mode+' adopts the receipt or rereads without replay',()=>fixture(async({editor,state,frames,fields,client})=>{
  state.mode=mode;editor.rotationsNav.open=false;editor.boardsNav.open=true;
  const archives=['archive','missing-archive','wrong-archive'].includes(mode);
  if(product==='Note'){
    client.product=product;
    editor.owner.noteLibraryOpener=editor.host;
    editor.owner.boardPresentation=editor.owner.boardNavigation=Object.assign(Object.create(LibraryBoardPresentation.prototype),{
      view:'boards',client,reviewPage:{collection,generation:'8',revision:'4',connection:client.generation},
      categoryProjection:{generation:'8'},cursorStack:[],pageGeneration:'8'});
    const message={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('Blank'))};
    const definition=state.source.definition;
    Object.assign(definition,{version:2,product,entries:definition.entries.map(entry=>({...entry,message}))});
    editor.entries=structuredClone(definition.entries);
    editor.markDraftClean();
  }
  if(archives){
    editor.saved={id:state.source.id,revision:state.source.revision,category_id:folder};
    editor.host.querySelector('[data-frequency]').value='10';
  }
  editor.carousel={render(){}};editor.transition={show(){}};
  Object.assign(editor.owner,{view:'boards',pageScope:{generation:'8',category_id:null,authority:{collection,policy_revision:'4'}},categoryPage:{generation:'8'}});
  const surface=editor.owner.boardNavigation??editor.owner;
  const previous={collection_id:collection,generation:'8',position:'10',identity:id(20),scope:['catalog-items',null,false]};
  const next={...previous,generation:mode==='stale-cursor'?'7':'8',position:'12',identity:id(21)};
  if(mode==='paginated'||mode==='stale-cursor'){
    Object.assign(editor.owner,{itemCursor:previous,itemPrevious:previous,itemNext:next,itemPageAnchor:previous,galleryOffset:2});
  }
  state.hook=request=>{
    if(request.op!=='policy'||state.generation!==9)return;
    if(mode==='replaced-cursor')editor.owner.itemPageAnchor={...previous};
    if(mode==='replaced-rail')editor.owner.categoryPage={...editor.owner.categoryPage};
    if(mode==='replaced-navigation')editor.navigation.items=[...editor.navigation.items];
  };
  const saving=editor.save();await flush();
  const controls=fields(editor.reviewDialog);controls.name.value='New rotation';controls.save.isConnected=false;
  await controls.save.click();await saving;
  const execute=frames.findIndex(row=>row.op==='execute');
  assert.equal(frames[execute].delta,1);assert.equal(editor.saved.id,state.source.id);
  assert.equal(editor.cleanDraft,editor.draftSnapshot());
  assert.equal(frames.filter(row=>row.op==='execute').length,1);
  if(['verified','paginated','archive'].includes(mode)){
    assert.equal(editor.refreshes,undefined);
    assert.equal(surface.pageScope.generation,'9');
    assert.equal(editor.navigation.generation,'9');
    assert.ok(editor.navigation.items.some(row=>row.id===state.source.id&&row.revision===(archives?'6':'1')));
    assert.ok(editor.navigation.items.every(row=>row.id!==id(41)));
    assert.deepEqual(frames.slice(execute+1).map(row=>row.op),['policy']);
    if(mode==='paginated'){
      assert.deepEqual(editor.owner.itemCursor,{...previous,generation:'9'});
      assert.deepEqual(editor.owner.itemPrevious,{...previous,generation:'9'});
      assert.deepEqual(editor.owner.itemNext,{...next,generation:'9'});
      assert.deepEqual(editor.owner.itemPageAnchor,{...previous,generation:'9'});
      assert.equal(previous.generation,'8');
      assert.equal(editor.owner.galleryOffset,2);
    }
  }else{
    assert.equal(editor.refreshes,1);
    assert.equal(surface.pageScope.generation,'8');
    if(mode==='stale-cursor')assert.equal(editor.owner.itemNext,next);
  }
}));

test('Save-picker Add retains form input and draft, creates at the root, selects the confirmed new category and saves once',()=>fixture(async({editor,state,frames,openSave,fields,chooseAdd})=>{
  const {pending,dialog}=await openSave(),controls=fields(dialog),before=editor.draftSnapshot(),requestCount=frames.length;controls.name.value='New rotation';const child=await chooseAdd(dialog);assert.equal(frames.length,requestCount);assert.notEqual(child,dialog);const {name,save}=fields(child);assert.equal(name.value,'');assert.equal(save.disabled,true);assert.equal(controls.save.disabled,true);name.value='  Weather  ';name.oninput();save.click();await flush();
  const created=state.categories.find(row=>row.name==='Weather');assert.equal(created.parent,root);assert.equal(controls.category.value,created.id);assert.equal(controls.name.value,'New rotation');assert.equal(editor.draftSnapshot(),before);assert.equal(editor.reviewDialog,dialog);assert.equal(controls.save.disabled,false);
  const execute=frames.findIndex(row=>row.op==='execute'&&row.command==='rotation_add_category');
  assert.equal(frames[execute].delta,1);assert.deepEqual(frames.slice(execute+1).map(row=>row.op),['policy']);
  controls.save.isConnected=false;await controls.save.click();assert.equal(await pending,true);assert.equal(state.source.category_id,created.id);assert.equal(frames.filter(row=>row.op==='execute'&&row.command==='rotation_add_category').length,1);assert.equal(frames.filter(row=>row.op==='execute'&&row.command==='rotation_save').length,1);
}));

test('An unverifiable category delta rereads only categories without resending',()=>fixture(async({state,frames,openSave,fields,chooseAdd})=>{
  state.mode='invalid-delta';const {pending,dialog}=await openSave(),child=await chooseAdd(dialog);
  const name=child.querySelector('input');name.value='Fallback category';name.oninput();child.querySelector('footer').children[1].click();await flush();
  const created=state.categories.find(row=>row.name==='Fallback category'),execute=frames.findIndex(row=>row.op==='execute');
  assert.equal(fields(dialog).category.value,created.id);assert.equal(fields(dialog).save.disabled,false);
  assert.deepEqual(frames.slice(execute+1).map(row=>row.op),['policy','rotation_categories','policy']);
  fields(dialog).cancel.click();assert.equal(await pending,false);
}));

test('Cancelling nested Add retains Save form name/category; cancelling Save does not delete a committed empty category',()=>fixture(async({state,frames,openSave,fields,chooseAdd})=>{
  const {pending,dialog}=await openSave(),controls=fields(dialog);controls.name.value='Uncommitted';controls.category.value=folder;const child=await chooseAdd(dialog);child.querySelector('footer').children[0].click();await flush();assert.equal(controls.name.value,'Uncommitted');assert.equal(controls.category.value,folder);assert.equal(frames.some(row=>row.op==='execute'),false);
  const second=await chooseAdd(dialog),name=second.querySelector('input');name.value='Kept empty';name.oninput();second.querySelector('footer').children[1].click();await flush();controls.cancel.click();assert.equal(await pending,false);assert.ok(state.categories.some(row=>row.name==='Kept empty'));assert.equal(state.source.name,'Existing');
}));

test('Closing the editor retires both nested dialogs and cannot create or save after a delayed naming callback',()=>fixture(async({editor,frames,openSave,fields,chooseAdd})=>{
  const {pending,dialog}=await openSave();const child=await chooseAdd(dialog);editor.close();await flush();assert.equal(await pending,false);assert.equal(dialog.open,false);assert.equal(child.open,false);assert.equal(editor.reviewDialogs.size,0);const name=child.querySelector('input');name.value='Late';name.oninput();child.querySelector('footer').children[1].click();await flush();assert.equal(frames.some(row=>row.op==='prepare'),false);assert.equal(fields(dialog).name.value,'');
}));

for(const mode of ['unknown','role-cancel'])test(mode+' category creation cannot dispatch the dependent rotation save',()=>fixture(async({state,client,frames,openSave,chooseAdd})=>{
  state.mode=mode;const {pending,dialog}=await openSave(),child=await chooseAdd(dialog),name=child.querySelector('input');name.value='Name '+mode;name.oninput();const rejected=pending.catch(()=>false);child.querySelector('footer').children[1].click();await flush();assert.equal(await rejected,false);assert.equal(frames.some(row=>row.op==='execute'&&row.command==='rotation_save'),false);if(mode==='unknown')assert.equal(client.pending.phase,'unknown');else assert.equal(client.pending,null);
}));

async function gesture(editor){await editor.browser.read(()=>{});const row=editor.browser.host.querySelector('[data-record]'),data={types:[],clearData(){this.types=[];},setData(type,value){this.types.push(type);this.payload=value;},getData(){return this.payload;}};const value=editor.browser.records.get(source);editor.browser.startDrag(value,row,{target:row,dataTransfer:data,preventDefault(){assert.fail('Drag rejected');},stopPropagation(){}});return data;}

test('Drop onto Add checks scoped payload only on drop, creates then moves once and preserves the draft',()=>fixture(async({editor,state,frames})=>{
  const before=editor.draftSnapshot(),data=await gesture(editor);editor.categories.name=async()=> 'New destination';let hoverReads=0;const get=data.getData;data.getData=()=>{hoverReads++;return get.call(data);};const event={target:editor.categories.add,dataTransfer:data,preventDefault(){},stopPropagation(){}};editor.categories.add.ondragover(event);assert.equal(hoverReads,0);assert.equal(editor.categories.add.dataset.rotationDrop,'');await editor.categories.add.ondrop(event);
  const created=state.categories.find(row=>row.name==='New destination');assert.equal(state.source.category_id,created.id);assert.equal(editor.navigation.selected,'');assert.equal(editor.draftSnapshot(),before);assert.equal(editor.refreshes,1);assert.deepEqual(frames.filter(row=>['execute','direct'].includes(row.op)).map(row=>[row.op,row.command]),[['execute','rotation_add_category'],['direct','rotation_move']]);assert.deepEqual(state.source.tags,['preserved']);assert.equal(editor.browser.drag,null);assert.equal(editor.categories.add.dataset.rotationDrop,undefined);
  assert.equal(frames.filter(row=>row.op==='rotation_category_review').length,1);
  assert.equal(frames.some(row=>row.op==='rotation_items'),false);
}));

test('Cancelled drop naming and foreign payloads create nothing',()=>fixture(async({editor,frames})=>{
  let data=await gesture(editor);editor.categories.name=async()=>null;await editor.categories.add.ondrop({target:editor.categories.add,dataTransfer:data,preventDefault(){},stopPropagation(){}});assert.equal(frames.some(row=>row.op==='execute'),false);
  data=await gesture(editor);data.payload='foreign';await editor.categories.add.ondrop({target:editor.categories.add,dataTransfer:data,preventDefault(){assert.fail('Foreign drop accepted');},stopPropagation(){}});assert.equal(frames.some(row=>row.op==='execute'),false);
}));

test('Drop naming keeps the dialog open and sends no write for a case or whitespace duplicate',()=>fixture(async({editor,frames,fields})=>{
  const data=await gesture(editor),pending=editor.categories.add.ondrop({target:editor.categories.add,dataTransfer:data,preventDefault(){},stopPropagation(){}});
  await flush();const dialog=editor.reviewDialog,{name,save,cancel}=fields(dialog);
  name.value='  fAmIlY  ';name.oninput();assert.equal(save.disabled,true);assert.equal(name.getAttribute('aria-invalid'),'true');
  name.onkeydown({key:'Enter',preventDefault(){},stopPropagation(){}});assert.equal(editor.reviewDialog,dialog);assert.equal(frames.some(row=>row.op==='prepare'||row.op==='execute'),false);
  cancel.click();await pending;assert.equal(frames.some(row=>row.op==='prepare'||row.op==='execute'),false);
}));

test('Category Enter activates only the enabled Add action once',()=>{
  let clicks=0;
  const add={disabled:true,click(){clicks++;}};
  const press=options=>{
    const event={key:'Enter',defaultPrevented:false,stopped:false,
      preventDefault(){this.defaultPrevented=true;},stopPropagation(){this.stopped=true;},...options};
    addCategoryOnEnter(event,add);
    return event;
  };
  assert.equal(press().defaultPrevented,true);
  assert.equal(clicks,0);
  add.disabled=false;
  assert.equal(press().stopped,true);
  assert.equal(clicks,1);
  assert.equal(press({repeat:true}).defaultPrevented,true);
  for(const options of [{isComposing:true},{keyCode:229},{ctrlKey:true},{shiftKey:true},{key:'Escape'}])
    assert.equal(press(options).defaultPrevented,false);
  assert.equal(clicks,1);
});

test('Source changes after category creation leave the new empty category and never issue a move/retry',()=>fixture(async({editor,state,frames})=>{
  const data=await gesture(editor);editor.categories.name=async()=> 'Empty after conflict';let creates=0;state.hook=request=>{if(request.op==='rotation_category_review'&&creates)state.source={...state.source,revision:'6'};if(request.op==='execute'&&request.command==='rotation_add_category')creates++;};
  await assert.rejects(editor.categories.add.ondrop({target:editor.categories.add,dataTransfer:data,preventDefault(){},stopPropagation(){}}),/changed/);assert.ok(state.categories.some(row=>row.name==='Empty after conflict'));assert.deepEqual(frames.filter(row=>row.op==='execute').map(row=>row.command),['rotation_add_category']);assert.equal(state.source.category_id,folder);assert.equal(editor.refreshes,undefined);
}));

test('Collection or policy change while naming cannot prepare category creation',()=>fixture(async({editor,state,frames})=>{
  editor.categories.name=async()=>{state.collection=id(88);return 'Wrong collection';};await assert.rejects(editor.categories.create(),/changed/);assert.equal(frames.some(row=>row.op==='prepare'),false);
}));
