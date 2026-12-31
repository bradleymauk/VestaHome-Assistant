import test from 'node:test';
import assert from 'node:assert/strict';
import {EditorDrafts,retainReconnectDraft,restoreReconnectDraft,discardReconnectDraft,reconcileEditorDrafts}
  from '../../custom_components/vestahome/frontend/reconnect-draft.js';
import {noteBoardIdentity} from '../../custom_components/vestahome/frontend/note-board-settings.js';

function remounts(){
  const ownerDocument={defaultView:{location:{pathname:'/vestahome',search:''}}};
  const connection={connected:true};
  return ()=>{
    const panel={ownerDocument,hass:{connection,user:{id:'admin',is_admin:true}},
      session:{reconnecting:true},values:new Set(['Blank','Q','Heart'])};
    panel.editorDrafts=new EditorDrafts(()=>panel.hass);
    panel.select=target=>{
      panel.draft=panel.editorDrafts.select(target,{});
      restoreReconnectDraft(panel,target,panel.values);
      return panel.draft;
    };
    return panel;
  };
}

const targets=[noteBoardIdentity(),{entry_id:'virtual',virtual:true,product:'Flagship'},
  ...['Flagship','Note'].map(product=>({entry_id:'physical-'+product,product,shared_board:'bound'}))];

test('Reconnect waits for verified selections, restoring every matching edit once with its exact Saved source and undo',()=>{
  const mount=remounts(),before=mount(),after=mount();
  for(const target of targets){
    const draft=before.select(target);
    const frame=draft.message();frame.bits[0][0]=target.product==='Note'?'Heart':'Q';
    draft.load(frame,before.values,{id:target.entry_id});
  }
  retainReconnectDraft(before);
  restoreReconnectDraft(after,null,after.values);
  for(const target of [...targets].reverse()){
    const draft=after.select({...target,name:'Renamed'});
    assert.equal(draft.cells[0],target.product==='Note'?'Heart':'Q');
    assert.deepEqual(draft.savedBoardSource,{id:target.entry_id});
    draft.history(false);
    assert.equal(draft.cells[0],'Blank');
    assert.equal(draft.savedBoardSource,null);
    draft.history(true);
    assert.equal(draft.cells[0],target.product==='Note'?'Heart':'Q');
    assert.equal(draft.savedBoardSource,null);
    assert.equal(mount().select(target).cells[0],'Blank');
  }
});

test('Remount rejects replacement owners, expired or rebound targets and new work',()=>{
  for(const target of targets)for(const change of ['detach','tab','user','role','logout','connection','route',
    'product','delivery','binding','mode','removed','other board','edited','source','expired','alphabet']){
    const mount=remounts(),before=mount(),after=mount(),selected={...target};
    before.select(target).fill('Q');
    before.session.reconnecting=change!=='detach';
    retainReconnectDraft(before);
    const now=Date.now;
    try{
      if(change==='tab')after.ownerDocument={...before.ownerDocument};
      if(change==='user')after.hass.user.id='other';
      if(change==='role')after.hass.user.is_admin=false;
      if(change==='logout')after.hass.user=null;
      if(change==='connection')after.hass.connection={connected:true};
      if(change==='route')after.ownerDocument.defaultView.location.search='?entry_id=different';
      if(change==='product')selected.product=target.product==='Flagship'?'Note':'Flagship';
      if(change==='delivery')selected.virtual=!target.virtual;
      if(change==='binding')selected.shared_board='new binding';
      if(change==='mode')selected.publication_mode='direct';
      if(change==='removed')reconcileEditorDrafts(after,[]);
      if(change==='other board')selected.entry_id='other';
      if(change==='edited')after.editorDrafts.select(target,{}).fill('Heart');
      if(change==='source'){
        const blank=after.editorDrafts.select(target,{});
        blank.load(blank.message(),after.values,{id:'new'});
      }
      if(change==='expired')Date.now=()=>now()+300001;
      if(change==='alphabet')after.values.delete('Q');
      const draft=after.select(selected);
      assert.equal(draft.cells[0],change==='edited'?'Heart':'Blank',change);
      if(change==='source')assert.equal(draft.savedBoardSource.id,'new');
      if(['binding','mode','delivery','product'].includes(change))
        assert.equal(after.select(target).cells[0],'Blank','A rebound entry retires the earlier handoff');
    }finally{Date.now=now;discardReconnectDraft(before);}
  }
});
