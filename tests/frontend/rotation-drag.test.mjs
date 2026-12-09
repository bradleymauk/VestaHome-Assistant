import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {LibraryBoardPresentation} from '../../custom_components/vestahome/frontend/library-board-presentation.js';

test('Rotation source dragging owns a copy before the Library move gesture can clear it',()=>{
  const data=new Map([['application/x-vestahome-library','old']]),row={dataset:{item:'source-board'}};
  const owner={working:false,client:{unresolved:false},library:{open:true},workspace:{isConnected:true},galleryReady:true,pageEntries:[{id:row.dataset.item,can_move:false}]};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{active:true,boardsNav:{open:true},host:{hidden:false},owner});let stopped=false;
  const event={target:{closest:()=>row},stopPropagation(){stopped=true;},dataTransfer:{clearData(){data.clear();},setData(key,value){data.set(key,value);}}};
  assert.equal(RotationEditor.prototype.startSourceDrag.call(editor,event),true);
  assert.equal(stopped,true);assert.equal(event.dataTransfer.effectAllowed,'copy');assert.deepEqual([...data],[['text/vestahome-board','source-board']]);
  editor.owner.working=true;stopped=false;assert.equal(RotationEditor.prototype.startSourceDrag.call(editor,event),false);assert.equal(stopped,false);
  owner.working=false;owner.isCarouselMutationPending=()=>true;
  assert.equal(editor.canDragSource(row),false);
  owner.isCarouselMutationPending=()=>false;owner.pageEntries=[];
  assert.equal(editor.canDragSource(row),false);
});

test('Note Rotation source remains selectable but cannot start a draft action until its exact preview arrives',async()=>{
  const id='00000000-0000-4000-8000-000000000001';
  const board={id,revision:'2',category_id:null};
  const binding={record:board};
  const note=Object.assign(Object.create(LibraryBoardPresentation.prototype),{
    view:'boards',client:{generation:1,unresolved:false},host:{hidden:false},reviewPage:{connection:1},
    rowBindings:new Map([[id,binding]]),
  });
  note.visibleEntries=()=>[board];
  const owner={working:false,noteLibraryOpener:true,boardPresentation:note,library:{open:true},workspace:{isConnected:true}};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{active:true,boardsNav:{open:true},host:{hidden:false},owner,entries:[]});
  const row={dataset:{item:id}};
  let adds=0;
  editor.run=()=>{adds++;};
  assert.equal(editor.canDragSource(row),false);
  await editor.add(id);
  assert.equal(adds,0);

  binding.item={...board,revision:'1',device_type:'Note',trashed:false};
  assert.equal(editor.canDragSource(row),false);
  binding.item.revision='2';
  assert.equal(editor.canDragSource(row),true);
  await editor.add(id);
  assert.equal(adds,1);

  note.client.generation++;
  assert.equal(editor.canDragSource(row),false);
  await editor.add(id);
  assert.equal(adds,1);
});
