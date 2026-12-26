import test from 'node:test';
import assert from 'node:assert/strict';
import {Draft} from '../../custom_components/vestahome/frontend/editor.js';
import {retainReconnectDraft,restoreReconnectDraft} from '../../custom_components/vestahome/frontend/reconnect-draft.js';

function workspace(ownerDocument,user='admin'){
  return {ownerDocument,draft:new Draft({}),hass:{user:{id:user,is_admin:true}},
    session:{reconnecting:true},capabilities:{boards:[{}]},values:new Set(['Blank','Q'])};
}

test('Reconnect restores both product drafts independently including the exact Saved source and undo',()=>{
  const document={defaultView:{location:{pathname:'/vestahome',search:''}}};
  const editor=()=>{
    const panel=workspace(document);
    panel.notePlayground={available:true,virtualDraft:new Draft({},'Note'),values:new Set(['Blank','Heart'])};
    return panel;
  };
  const before=editor(),after=editor();
  before.flagshipDraft=before.draft;
  before.draft=before.notePlayground.virtualDraft;
  for(const [draft,bit] of [[before.flagshipDraft,'Q'],[before.draft,'Heart']]){
    const frame=draft.message();frame.bits[0][0]=bit;
    draft.load(frame,new Set(['Blank',bit]),draft.product);
  }
  retainReconnectDraft(before);
  restoreReconnectDraft(after);
  for(const [draft,bit] of [[after.draft,'Q'],[after.notePlayground.virtualDraft,'Heart']]){
    assert.equal(draft.cells[0],bit);
    assert.equal(draft.savedBoardSource,draft.product);
    draft.history(false);
    assert.equal(draft.cells[0],'Blank');
    assert.equal(draft.savedBoardSource,null);
  }
});

test('A Note-only reconnect never adopts physical edits, overwrites new work or crosses administrators',()=>{
  for(const change of ['same','other user','physical','edited']){
    const document={defaultView:{location:{pathname:'/vestahome',search:''}}};
    const before=workspace(document),after=workspace(document,change==='other user'?'other':'admin');
    after.capabilities.boards=[];
    for(const panel of [before,after])panel.notePlayground={available:true,virtualDraft:new Draft({},'Note'),values:new Set(['Blank','Heart'])};
    before.flagshipDraft=before.draft;
    before.draft=change==='physical'?new Draft({},'Note'):before.notePlayground.virtualDraft;
    before.draft.fill('Heart');
    if(change==='edited')after.notePlayground.virtualDraft.fill('Q');
    retainReconnectDraft(before);restoreReconnectDraft(after);
    assert.equal(after.notePlayground.virtualDraft.cells[0],change==='same'?'Heart':change==='edited'?'Q':'Blank');
  }
});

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
