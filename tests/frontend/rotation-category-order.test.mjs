import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationCategoryOrder,reorderedRotationCategories,rotationCategoryOrder} from '../../custom_components/vestahome/frontend/rotation-category-order.js';
import {RotationCategorySorting} from '../../custom_components/vestahome/frontend/rotation-category-sorting.js';
import {RotationNavigation} from '../../custom_components/vestahome/frontend/rotation-navigation.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {withRecordDom,recordNode} from './record-test-dom.mjs';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111',collection=id(100),other=id(101);
const categories=()=>[{id:id(1),parent:null,name:'Rotations',revision:'1'},{id:id(2),parent:id(1),name:'Alpha',revision:'2'},{id:id(3),parent:id(2),name:'Bravo',revision:'3'},{id:id(4),parent:id(1),name:'Charlie',revision:'4'}];
function memory(){const values=new Map();return {values,getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)};}

test('Local order persists only identities and reloads by collection without changing shared parentage',()=>{
  const storage=memory(),order=new RotationCategoryOrder(()=>storage),rows=categories(),before=structuredClone(rows);
  assert.equal(order.write(collection,[id(4),id(2),id(3)],0),true);
  assert.deepEqual(order.project(collection,rows,id(1)).map(row=>row.id),[id(1),id(4),id(2),id(3)]);
  const raw=[...storage.values.values()][0];assert.doesNotMatch(raw,/Alpha|Bravo|Charlie|parent|revision/);
  assert.deepEqual(new RotationCategoryOrder(()=>storage).project(collection,rows,id(1)).map(row=>row.id),[id(1),id(4),id(2),id(3)]);
  assert.deepEqual(order.project(other,rows,id(1)),rows);assert.deepEqual(rows,before);
});

test('Deleted identities are ignored, new categories append and the protected root stays first',()=>{
  const order=new RotationCategoryOrder(()=>memory());order.write(collection,[id(3),id(1),id(2)],0);
  const rows=[categories()[0],categories()[1],{id:id(9),name:'New',parent:id(1)}];assert.deepEqual(order.project(collection,rows,id(1)).map(row=>row.id),[id(1),id(2),id(9)]);
});

test('Invalid or denied storage cannot block browsing and denied writes remain session-only',()=>{
  const rows=categories();for(const raw of ['{','x'.repeat(800101),JSON.stringify({version:1,identities:[id(2),id(2)]}),JSON.stringify({version:1,identities:['private category name']}),JSON.stringify({version:1,identities:[],payload:'not admitted'})]){
    const order=new RotationCategoryOrder(()=>({getItem:()=>raw}));assert.deepEqual(order.project(collection,rows,id(1)),rows);
  }
  const order=new RotationCategoryOrder(()=>{throw Error('storage denied');});assert.equal(order.write(collection,[id(4),id(2),id(3)],0),false);assert.equal(order.project(collection,rows,id(1))[1].id,id(4));
});

test('Stale local writers, invalid identities and oversized preferences never replace the current order',()=>{
  const storage=memory(),order=new RotationCategoryOrder(()=>storage);order.write(collection,[id(3),id(2)],0);const before=[...storage.values];
  assert.throws(()=>order.write(collection,[id(2)],0));assert.throws(()=>order.write(collection,[id(2),id(2)],1));assert.throws(()=>order.write(collection,Array.from({length:20001},(_,i)=>id(i+1)),1));assert.deepEqual([...storage.values],before);
});

test('Display permutation supports keyboard and insertion moves while All/default and no-ops remain fixed',()=>{
  const rows=categories();assert.deepEqual(reorderedRotationCategories(rows,id(2),{direction:1}),[id(3),id(2),id(4)]);
  assert.deepEqual(reorderedRotationCategories(rows,id(4),{target:id(2)}),[id(4),id(2),id(3)]);
  assert.deepEqual(reorderedRotationCategories(rows,id(2),{target:id(4),after:true}),[id(3),id(4),id(2)]);
  for(const [source,move]of [[id(1),{direction:1}],['',{direction:1}],[id(2),{target:id(1)}],[id(2),{direction:-1}],[id(2),{target:id(3)}]])assert.equal(reorderedRotationCategories(rows,source,move),null);
});

function fixture(document){
  const storage=memory(),workspace={isConnected:true,ownerDocument:{defaultView:{localStorage:storage}}},order=rotationCategoryOrder(workspace),rail=recordNode('nav'),saved=recordNode('select'),host=recordNode('div'),picker=recordNode('select'),status=recordNode('p');picker.dataset.rotationCategory='';status.dataset.rotationStatus='';host.append(picker,status);
  const state={collection,generation:'8',policyRevision:'4',entries:categories()},calls=[],library=recordNode('dialog');library.open=true;let sorting;
  const navigation=new RotationNavigation(rail,saved,()=>assert.fail('Sorting must not select a category or load a rotation'),{order});
  const owner={workspace,library,working:false,client:{unresolved:false,ownedPolicy:async()=>{calls.push('policy');return {collection:state.collection,generation:state.generation,policy_revision:state.policyRevision};},transport:async(type,args)=>{calls.push(args.op);return {format:1,generation:state.generation,entries:state.entries,next:null};},mutate:()=>assert.fail('Display sorting must never mutate the Library')},
    async run(_dialog,action){this.working=true;try{await action(()=>{if(!library.open)throw Error('closed');});}finally{this.working=false;sorting?.sync();}}};
  const editor={owner,navigation,host,scope:id(200),epoch:1,active:true,rotationsNav:{open:true},run:RotationEditor.prototype.run,applyCategoryOrder:RotationEditor.prototype.applyCategoryOrder,entries:[{id:'draft-occurrence',message:['White'],transition:{kind:'Wave'}}],saved:{id:id(500),revision:'2'}};
  sorting=new RotationCategorySorting(editor);navigation.beforeRender=()=>sorting.clear();navigation.afterRender=()=>sorting.bind();navigation.update(state.entries,[{id:id(500),category_id:id(2),name:'Saved'}],{collection,generation:'8',policyRevision:'4'});picker.replaceChildren(...navigation.options.map(row=>new Option(row.label,row.id)));picker.value=id(2);navigation.selected=id(2);navigation.render();saved.value=id(500);
  return {editor,sorting,navigation,order,state,calls,storage,picker,saved,workspace};
}
const event=(row,transfer,clientY=1)=>({target:row,dataTransfer:transfer,clientY,clientX:1,preventDefault(){this.prevented=true;},stopPropagation(){this.stopped=true;}});
function transfer(){return {types:[],reads:0,setData(type,payload){this.types=[type];this.payload=payload;},getData(){this.reads++;return this.payload;}};}

test('Library rail drag uses shared insertion semantics, persists locally and retains selection/draft/pending state',()=>withRecordDom(async document=>{
  const {editor,navigation,sorting,order,calls,picker,saved}=fixture(document),before=structuredClone({entries:editor.entries,saved:editor.saved});editor.pending={operation:'original-operation'};
  const rows=navigation.host.children,source=rows.find(row=>row.dataset.rotationCategoryId===id(4)),target=rows.find(row=>row.dataset.rotationCategoryId===id(2)),data=transfer();
  assert.equal(rows[0].draggable,false);assert.equal(rows.at(-1).draggable,false);assert.deepEqual(rows.map(row=>row.dataset.rotationCategoryId),['',id(2),id(3),id(4),id(1)]);source.ondragstart(event(source,data));const hover=event(target,data);target.ondragover(hover);assert.equal(data.reads,0);assert.equal(target.dataset.categoryDrop,'before');await target.ondrop(event(target,data));
  assert.deepEqual(navigation.options.map(row=>row.id),[id(1),id(4),id(2),id(3)]);assert.deepEqual(navigation.host.children.map(row=>row.dataset.rotationCategoryId),['',id(4),id(2),id(3),id(1)]);assert.equal(order.revision(collection),1);assert.equal(navigation.selected,id(4));assert.equal(saved.value,id(500));assert.equal(picker.value,id(2));assert.deepEqual({entries:editor.entries,saved:editor.saved},before);assert.deepEqual(editor.pending,{operation:'original-operation'});assert.deepEqual(calls,['policy','rotation_categories','policy']);assert.equal(sorting.drag,null);assert.equal(editor.host.querySelector('[data-rotation-status]').textContent,'');
}));

test('Library Alt+arrows sort without a drag, while modifier/composition/repeated and boundary moves do nothing',()=>withRecordDom(async document=>{
  const {navigation,order,calls}=fixture(document),source=navigation.host.children.find(row=>row.dataset.rotationCategoryId===id(2));
  for(const flags of [{repeat:true},{isComposing:true},{ctrlKey:true},{metaKey:true},{shiftKey:true}])await source.onkeydown({...event(source),key:'ArrowDown',altKey:true,...flags});assert.equal(calls.length,0);
  await source.onkeydown({...event(source),key:'ArrowDown',altKey:true});assert.equal(order.revision(collection),1);assert.deepEqual(navigation.options.map(row=>row.id),[id(1),id(3),id(2),id(4)]);
}));

test('Sorting the selected category preserves Browse rows and scroll, while changing category reads once',()=>withRecordDom(async document=>{
  const {editor,navigation,sorting}=fixture(document),rows=recordNode();
  rows.scrollTop=120;
  const before=recordNode();rows.append(before);
  const reads=[];
  editor.browser={read:async()=>{reads.push(navigation.selected);rows.replaceChildren(recordNode());rows.scrollTop=0;}};
  await sorting.reorder(id(2),{direction:1});
  assert.deepEqual(reads,[]);
  assert.equal(rows.children[0],before);
  assert.equal(rows.scrollTop,120);
  assert.equal(navigation.selected,id(2));
  await sorting.reorder(id(4),{target:id(2)});
  assert.deepEqual(reads,[id(4)]);
  assert.equal(navigation.selected,id(4));
}));

test('Stale generation, authority, collection, local order and source revision reject Library sorting without a write',()=>withRecordDom(async document=>{
  for(const mode of ['generation','policy','collection','revision','order']){
    const {sorting,order,state,storage}=fixture(document);
    if(mode==='generation')state.generation='9';if(mode==='policy')state.policyRevision='5';if(mode==='collection')state.collection=other;if(mode==='revision')state.entries=state.entries.map(row=>row.id===id(2)?{...row,revision:'99'}:row);
    const gesture={epoch:1,collection,generation:'8',policyRevision:'4',orderRevision:0};if(mode==='order')order.write(collection,[id(4),id(2),id(3)],0);const before=[...storage.values];
    await assert.rejects(sorting.reorder(id(2),{direction:1},gesture));assert.deepEqual([...storage.values],before);
  }
}));

test('Escape, metadata retirement and collapse clear gestures; foreign payloads and detached rows cannot reorder',()=>withRecordDom(async document=>{
  const {editor,navigation,sorting,order}=fixture(document);let rows=navigation.host.children,source=rows.find(row=>row.dataset.rotationCategoryId===id(4)),target=rows.find(row=>row.dataset.rotationCategoryId===id(2)),data=transfer();source.ondragstart(event(source,data));
  navigation.host.listeners.get('keydown')({key:'Escape',preventDefault(){},stopPropagation(){}});assert.equal(sorting.drag,null);
  source.ondragstart(event(source,data));data.payload='another-editor:'+id(4);await target.ondrop(event(target,data));assert.equal(order.revision(collection),0);
  source.ondragstart(event(source,data));editor.rotationsNav.open=false;await target.ondrop(event(target,data));assert.equal(order.revision(collection),0);editor.rotationsNav.open=true;
  navigation.clear();const stale=event(source,data);source.ondragstart(stale);assert.equal(stale.prevented,true);assert.equal(sorting.drag,null);
}));

test('Lost storage retains Library order for the session without routine status copy',()=>withRecordDom(async document=>{
  const {editor,sorting,order,navigation}=fixture(document);order.storage=()=>{throw Error('denied');};await sorting.reorder(id(4),{target:id(2)});
  assert.equal(navigation.options[1].id,id(4));assert.equal(editor.host.querySelector('[data-rotation-status]').textContent,'');
}));

test('Closing, replacing the editor epoch, collapsing or denied policy during validation cannot persist order',()=>withRecordDom(async document=>{
  for(const mode of ['close','epoch','collapse','denied']){
    const {editor,sorting,storage}=fixture(document);let resolve,reject;editor.owner.client.ownedPolicy=()=>new Promise((done,fail)=>{resolve=done;reject=fail;});
    const pending=sorting.reorder(id(2),{direction:1});
    if(mode==='close')editor.owner.library.open=false;if(mode==='epoch')editor.epoch++;if(mode==='collapse')editor.rotationsNav.open=false;
    if(mode==='denied')reject(Error('denied'));else{editor.owner.client.ownedPolicy=async()=>({collection,generation:'8',policy_revision:'4'});resolve({collection,generation:'8',policy_revision:'4'});}
    await assert.rejects(pending);assert.equal(storage.values.size,0);
  }
}));
