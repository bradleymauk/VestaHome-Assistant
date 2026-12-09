import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationNavigation} from '../../custom_components/vestahome/frontend/rotation-navigation.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';

test('Folder counts and selection index metadata once rather than rescanning every item per folder',()=>{
  const oldDocument=globalThis.document,oldOption=globalThis.Option;
  const node=()=>({children:[],style:{},classList:{add(){}},setAttribute(){},replaceChildren(...values){this.children=values;},querySelectorAll(){return this.children;}});
  globalThis.document={createElement:node};globalThis.Option=class{constructor(text,value){this.text=text;this.value=value;}};
  try{
    let reads=0;const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
    const categories=Array.from({length:80},(_,i)=>({id:id(i+1),name:'Folder '+i,parent:i?id(1):null}));
    const items=Array.from({length:2500},(_,i)=>({id:id(i+100),name:'Rotation '+i,get category_id(){reads++;return id(i%80+1);}}));
    const navigation=new RotationNavigation(node(),Object.assign(node(),{value:''}),()=>{});
    navigation.update(categories,items);const afterIndex=reads;assert.ok(afterIndex<=5000);
    for(const row of categories)navigation.select(row.id);
    assert.ok(reads-afterIndex<=80,'Folder selection must not rescan all metadata rows.');
  }finally{globalThis.document=oldDocument;globalThis.Option=oldOption;}
});

test('All Rotations includes every folder; empty folders remain visible with separate secondary counts',()=>{
  const oldDocument=globalThis.document,oldOption=globalThis.Option;
  const node=()=>({children:[],style:{},attributes:{},classList:{add(){}},setAttribute(key,value){this.attributes[key]=value;},replaceChildren(...values){this.children=values;}});
  globalThis.document={createElement:node};globalThis.Option=class{constructor(text,value){this.text=text;this.value=value;}};
  try{
    const host=node(),selector=Object.assign(node(),{value:''}),selected=[],navigation=new RotationNavigation(host,selector,id=>selected.push(id));
    navigation.update([{id:'root',name:'Rotations',parent:null},{id:'empty',name:'Empty',parent:'root'}],[{id:'one',name:'First',category_id:'root'}]);
    assert.equal(navigation.selected,'');assert.equal(host.children[0].children[0].textContent,'All Rotations');assert.equal(host.children[0].children[1].textContent,1);assert.equal(selector.children.length,2);
    const empty=host.children.find(row=>row.children[0].textContent==='Empty');assert.equal(empty.children[1].textContent,0);assert.equal(empty.children[1].className,'category-count text-secondary');empty.onclick();assert.equal(navigation.selected,'empty');assert.equal(selector.children.length,1);navigation.select('');assert.equal(selector.children.length,2);assert.deepEqual(selected,['empty','']);
  }finally{globalThis.document=oldDocument;globalThis.Option=oldOption;}
});

test('Authority invalidation discards navigation names and count indexes and detached choices',()=>{
  const host={replaceChildren(){this.cleared=true;}},selector={replaceChildren(){this.cleared=true;}};
  const navigation={categories:[{name:'Folder'}],items:[{name:'Private rotation'}],options:[{label:'Folder'}],byCategory:new Map([['folder',['private']]]),selected:'folder',host,selector};
  RotationNavigation.prototype.clear.call(navigation);
  assert.deepEqual(navigation.items,[]);assert.deepEqual(navigation.categories,[]);assert.equal(navigation.byCategory.size,0);assert.deepEqual(navigation.options,[]);assert.equal(navigation.selected,null);assert.equal(host.cleared,true);assert.equal(selector.cleared,true);
});

// Lifecycle/retirement tests now exercise LibraryRecordRotations instead of the
// removed editor Trash checkbox.
test('Trashed records cannot enter the active editor through retained callers',async()=>{
  let read=false;await RotationEditor.prototype.load.call({showDeleted:true,request(){read=true;}});assert.equal(read,false);
});
