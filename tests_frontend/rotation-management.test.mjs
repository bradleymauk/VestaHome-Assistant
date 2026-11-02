import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationManagement} from '../custom_components/vestahome/frontend/rotation-management.js';
import {RotationNavigation} from '../custom_components/vestahome/frontend/rotation-navigation.js';
import {RotationEditor} from '../custom_components/vestahome/frontend/rotation-editor.js';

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

test('Authority invalidation clears retained lifecycle and category metadata',()=>{
  const fields=new Map([['[data-rotation-folder-name]',{value:'Private folder'}],['[data-rotation-folder-parent]',{replaceChildren(){this.cleared=true;}}]]);
  const management={categories:[{name:'Private folder'}],items:[{name:'Private rotation'}],q:selector=>fields.get(selector)};
  RotationManagement.prototype.clear.call(management);assert.deepEqual(management.categories,[]);assert.deepEqual(management.items,[]);assert.equal(fields.get('[data-rotation-folder-name]').value,'');assert.equal(fields.get('[data-rotation-folder-parent]').cleared,true);
});

test('Authority invalidation discards navigation names and count indexes and detached choices',()=>{
  const host={replaceChildren(){this.cleared=true;}},selector={replaceChildren(){this.cleared=true;}};
  const navigation={categories:[{name:'Folder'}],items:[{name:'Private rotation'}],options:[{label:'Folder'}],byCategory:new Map([['folder',['private']]]),selected:'folder',host,selector};
  RotationNavigation.prototype.clear.call(navigation);
  assert.deepEqual(navigation.items,[]);assert.deepEqual(navigation.categories,[]);assert.equal(navigation.byCategory.size,0);assert.deepEqual(navigation.options,[]);assert.equal(navigation.selected,null);assert.equal(host.cleared,true);assert.equal(selector.cleared,true);
});

function fixture(){
  const calls=[],row={id:'selected-trash',revision:'9',name:'Captured name'},editor={showDeleted:true,savedSelect:{value:row.id},owner:{working:false,client:{unresolved:false,async mutate(...args){calls.push(args);return {status:'committed'};}}},async run(action){await action(()=>{});},async refreshSources(){calls.push('refresh');},resetDraft(){calls.push('reset');}};
  const management={editor,items:[row],confirmPurge:async()=>false};return {calls,row,editor,management};
}
test('Rotation purge requires confirmation and captures the selected trashed revision',async()=>{
  const {calls,row,editor,management}=fixture();
  await RotationManagement.prototype.lifecycle.call(management,'purge');assert.deepEqual(calls,[]);
  management.confirmPurge=async()=>{editor.savedSelect.value='another';return true;};
  await RotationManagement.prototype.lifecycle.call(management,'purge');
  assert.deepEqual(calls,[['rotation_purge',{identity:row.id,revision:'9'}],'refresh']);
});
test('Private authority retirement during purge review cannot submit a mutation',async()=>{
  const {calls,editor,management}=fixture();management.confirmPurge=async()=>true;
  editor.run=action=>action(()=>{throw new Error('retired');});
  await assert.rejects(RotationManagement.prototype.lifecycle.call(management,'purge'),/retired/);assert.deepEqual(calls,[]);
});
test('Restore uses selected Trash metadata without hydrating a definition or replacing another draft',async()=>{
  const {calls,editor,management}=fixture();editor.saved={id:'another-draft'};
  await RotationManagement.prototype.lifecycle.call(management,'restore');
  assert.deepEqual(calls,[['rotation_restore',{identity:'selected-trash',revision:'9'}],'refresh']);
  let read=false;await RotationEditor.prototype.load.call({showDeleted:true,request(){read=true;}});assert.equal(read,false);
});
test('Folder rename and reparent use captured metadata revision; root removal does nothing',async()=>{
  const {calls,editor,management}=fixture();
  editor.navigation={selected:'folder'};management.categories=[{id:'folder',parent:'root',revision:'4'},{id:'root',parent:null,revision:'1'}];
  management.q=selector=>({value:selector.includes('name')?'Renamed':'destination'});
  await RotationManagement.prototype.folder.call(management,false);
  assert.deepEqual(calls,[['rotation_update_category',{identity:'folder',revision:'4',name:'Renamed',parent:'destination'}],'refresh']);
  calls.length=0;editor.navigation.selected='root';await RotationManagement.prototype.folder.call(management,true);assert.deepEqual(calls,[]);
});
