import test from 'node:test';
import assert from 'node:assert/strict';
import {Draft} from '../../custom_components/vestahome/frontend/editor.js';
import {retainReconnectDraft,restoreReconnectDraft} from '../../custom_components/vestahome/frontend/reconnect-draft.js';

function workspace(ownerDocument,user='admin'){
  return {ownerDocument,draft:new Draft({}),hass:{user:{id:user,is_admin:true}},
    session:{reconnecting:true},capabilities:{boards:[{}]},values:new Set(['Blank','Q'])};
}

test('Remounting the same HA panel during reconnect restores the edit once, including undo',()=>{
  const document={defaultView:{location:{pathname:'/vestahome',search:''}}};
  const before=workspace(document);
  before.draft.fill('Q');
  retainReconnectDraft(before);
  const after=workspace(document);after.capabilities.boards=[];
  restoreReconnectDraft(after);assert.equal(after.draft.cells[0],'Blank');
  after.capabilities.boards=[{}];
  restoreReconnectDraft(after);assert.deepEqual(after.draft.snapshot(),before.draft.snapshot());
  assert.deepEqual(after.draft.undoStack,before.draft.undoStack);
  const next=workspace(document);restoreReconnectDraft(next);assert.equal(next.draft.cells[0],'Blank');
});

test('A normal detach, different HA administrator, or separate document cannot adopt the edit',()=>{
  const document={defaultView:{location:{pathname:'/vestahome',search:''}}};
  const before=workspace(document);
  before.draft.fill('Q');
  before.session.reconnecting=false;
  retainReconnectDraft(before);
  const after=workspace(document);restoreReconnectDraft(after);assert.equal(after.draft.cells[0],'Blank');
  before.session.reconnecting=true;
  retainReconnectDraft(before);
  const otherTab=workspace({...document});restoreReconnectDraft(otherTab);assert.equal(otherTab.draft.cells[0],'Blank');
  const otherUser=workspace(document,'other');restoreReconnectDraft(otherUser);assert.equal(otherUser.draft.cells[0],'Blank');
});
