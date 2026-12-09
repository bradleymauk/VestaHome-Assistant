import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';

test('A queued New callback cannot clear an admitted draft; authority invalidation must clear private captures',()=>{
  const fields=new Map(['rotation-name','frequency','duration','rotation-category','rotation-status'].map(name=>['[data-'+name+']',{value:'old',textContent:'old'}]));
  const editor=Object.assign(Object.create(RotationEditor.prototype),{owner:{working:true},entries:[{id:'private-capture'}],saved:{id:'saved'},selected:'private-capture',savedSelect:{value:'saved'},host:{querySelector:selector=>fields.get(selector)},render(){this.rendered=true;}});
  RotationEditor.prototype.resetDraft.call(editor);assert.equal(editor.entries.length,1);assert.equal(editor.rendered,undefined);
  RotationEditor.prototype.resetDraft.call(editor,true);assert.deepEqual(editor.entries,[]);assert.equal(editor.saved,null);assert.equal(editor.savedSelect.value,'');assert.equal(fields.get('[data-frequency]').value,'5');assert.equal(fields.get('[data-duration]').value,'20');
  let closed=false,forced=false;
  RotationEditor.prototype.invalidate.call({close(){closed=true;},resetDraft(force){forced=force;}});assert.equal(closed,true);assert.equal(forced,true);
});
