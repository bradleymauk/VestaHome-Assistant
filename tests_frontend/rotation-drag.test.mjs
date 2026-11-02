import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationEditor} from '../custom_components/vestahome/frontend/rotation-editor.js';

test('Rotation source dragging owns a copy before the Library move gesture can clear it',()=>{
  const data=new Map([['application/x-vestahome-library','old']]),row={dataset:{item:'source-board'}},editor={active:true,owner:{working:false,client:{unresolved:false}}};let stopped=false;
  const event={target:{closest:()=>row},stopPropagation(){stopped=true;},dataTransfer:{clearData(){data.clear();},setData(key,value){data.set(key,value);}}};
  assert.equal(RotationEditor.prototype.startSourceDrag.call(editor,event),true);
  assert.equal(stopped,true);assert.equal(event.dataTransfer.effectAllowed,'copy');assert.deepEqual([...data],[['text/vestahome-board','source-board']]);
  editor.owner.working=true;stopped=false;assert.equal(RotationEditor.prototype.startSourceDrag.call(editor,event),false);assert.equal(stopped,false);
});
