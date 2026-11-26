import {validateRotation} from './rotation-components.js';
import {ROTATION_LABELS} from './board-labels.js';

// History and Saved borrow the existing Library editor/review. A failed read
// keeps the old draft. Saved links an editable record only with fresh authority.
export class RotationHistoryTransfer{
  constructor(editor){this.editor=editor;}
  async load(read,current,{preserveSavedIdentity=false}={}){
    const editor=this.editor,owner=editor.owner;
    current();if(owner.working||owner.client.unresolved||editor.pending)return false;
    const opened=!owner.library.open,wasActive=editor.active;let adopted=false,session=null;
    try{
      if(opened)await owner.openLibrary();current();session=owner.librarySession;
      if(!owner.library.open||!owner.client.owned||owner.client.unresolved||owner.working)return false;
      if(!editor.active)await editor.open();current();
      if(!editor.active||owner.working||owner.client.unresolved)return false;
      let failure;
      await editor.run(async valid=>{
        const check=()=>{valid();current();if(editor.pending||owner.client.unresolved)throw new Error('Rotation draft is unavailable.');};
        try{
          let snapshot=editor.draftSnapshot();check();
          if(snapshot!==editor.cleanDraft){
            const decision=await editor.draftReview.draft();check();
            if(decision==='cancel')return;
            if(decision==='save'&&!await editor.draftReview.save(check))return;
            check();snapshot=editor.draftSnapshot();
          }
          const policy=await owner.client.ownedPolicy();check();
          const captured=await read(check,policy);check();validateRotation(captured.definition,owner.workspace.values);
          for(const identity of new Set(captured.definition.entries.map(entry=>entry.board))){await owner.client.validateRotationSource(identity);check();}
          const after=await owner.client.ownedPolicy();check();
          if(policy.collection!==after.collection||policy.policy_revision!==after.policy_revision||policy.generation!==after.generation||snapshot!==editor.draftSnapshot())throw new Error('Rotation Library changed.');
          const field=selector=>editor.host.querySelector(selector)||editor.layout?.footer.querySelector(selector),name=field('[data-name]'),frequency=field('[data-frequency]'),duration=field('[data-duration]');
          if(!name||!frequency||!duration)throw new Error('Rotation editor is unavailable.');
          const entries=structuredClone(captured.definition.entries).map((entry,index)=>({...entry,name:owner.pageEntries?.find(source=>source.id===entry.board)?.name||('Board '+(index+1))}));
          const linked=preserveSavedIdentity&&captured.can_edit===true;
          editor.saved=linked?{id:captured.id,revision:captured.revision,category_id:captured.category_id}:null;
          editor.savedSelect.value=linked?captured.id:'';editor.entries=entries;editor.selected=entries[0]?.id;editor.adoptOccurrencePresentation?.(captured);
          editor.layout?.restoreDraftTiming?.();name.value=captured.name;frequency.value=captured.definition.frequency_minutes;duration.value=captured.definition.duration_minutes;
          if(linked){const category=field('[data-rotation-category]');if(category)category.value=captured.category_id;editor.markDraftClean();}
          else editor.cleanDraft=null;
          const notice=(editor.notice??editor.host).querySelector('[data-rotation-status]');
          if(notice?.textContent===ROTATION_LABELS.RotationDraftRecordChanged)notice.textContent='';
          editor.boardsNav.open=true;editor.rotationsNav.open=false;editor.render();adopted=true;
        }catch(error){failure=error;throw error;}
      });
      if(failure)throw failure;
      return adopted;
    }finally{
      if(!adopted&&session===owner.librarySession){if(opened&&owner.library.open)owner.library.close();else if(!wasActive&&editor.active)editor.close();}
    }
  }
}
