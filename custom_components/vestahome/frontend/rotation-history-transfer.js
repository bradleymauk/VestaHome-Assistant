import {validateRotation} from './rotation-definition.js';
import {ROTATION_LABELS} from './board-labels.js';

// History and Saved borrow the existing Library editor/review. A failed read
// keeps the old draft. Saved links an editable record only with fresh authority.
export class RotationHistoryTransfer{
  constructor(editor){this.editor=editor;}
  async load(read,current,{preserveSavedIdentity=false,copySaved=false,product=null,openLibrary=null}={}){
    const editor=this.editor,owner=editor.owner;
    current();
    const opened=!owner.library.open,wasActive=editor.active;
    const available=()=>(!product||editor.product===product)&&!(editor.client??owner.client).unresolved&&!editor.pending;
    if(owner.working||((!opened||!openLibrary)&&!available()))return false;
    let adopted=false,session=null;
    try{
      if(opened){
        const opening=openLibrary?openLibrary():owner.openLibrary();
        session=owner.librarySession;
        await opening;
      }else session=owner.librarySession;
      current();
      if(!owner.library.open||!(editor.client??owner.client).owned||!available()||owner.working)return false;
      if(!editor.active)await editor.open();current();
      if(!editor.active||owner.working||(editor.client??owner.client).unresolved)return false;
      let failure;
      await editor.run(async valid=>{
        const check=()=>{valid();current();if(session!==owner.librarySession||!available())throw new Error('Rotation draft is unavailable.');};
        try{
          let snapshot=editor.draftSnapshot();check();
          if(snapshot!==editor.cleanDraft){
            const decision=await editor.draftReview.draft();check();
            if(decision==='cancel')return;
            if(decision==='save'&&!await editor.draftReview.save(check))return;
            check();snapshot=editor.draftSnapshot();
          }
          const policy=await (editor.client??owner.client).ownedPolicy();check();
          const captured=await read(check,policy);check();validateRotation(captured.definition,owner.workspace.values,editor.product);
          // A Saved copy is detached from its source revision, but still inherits its privacy and tags.
          const copying=copySaved||preserveSavedIdentity&&captured.can_edit!==true;
          if(copying&&(typeof captured.private!=='boolean'||!Array.isArray(captured.tags)))throw new Error('Rotation Library changed.');
          await (editor.client??owner.client).validateRotationSources(captured.definition.entries.map(entry=>entry.board),policy,check);check();
          const after=await (editor.client??owner.client).ownedPolicy();check();
          if(policy.collection!==after.collection||policy.policy_revision!==after.policy_revision||policy.generation!==after.generation||snapshot!==editor.draftSnapshot())throw new Error('Rotation Library changed.');
          const field=selector=>editor.host.querySelector(selector)||editor.layout?.footer.querySelector(selector),name=field('[data-rotation-name]'),frequency=field('[data-frequency]'),duration=field('[data-duration]');
          if(!name||!frequency||!duration)throw new Error('Rotation editor is unavailable.');
          await editor.showNavigation('boards',check);check();
          if(snapshot!==editor.draftSnapshot())throw new Error('Rotation draft changed.');
          const entries=editor.draftEntries(captured);
          const linked=preserveSavedIdentity&&captured.can_edit===true;
          editor.copyMetadata=copying?{private:captured.private,tags:[...captured.tags]}:null;
          editor.saved=linked?{id:captured.id,revision:captured.revision,category_id:captured.category_id,private:captured.private}:null;
          editor.entries=entries;editor.selected=entries[0]?.id;
          editor.layout?.restoreDraftTiming?.();name.value=captured.name;frequency.value=captured.definition.frequency_minutes;duration.value=captured.definition.duration_minutes;
          if(linked){const category=field('[data-rotation-category]');if(category)category.value=captured.category_id;editor.markDraftClean();}
          else editor.cleanDraft=null;
          const notice=(editor.notice??editor.host).querySelector('[data-rotation-status]');
          if(notice?.textContent===ROTATION_LABELS.RotationDraftRecordChanged)notice.textContent='';
          editor.savedSelect.value=linked?captured.id:'';
          editor.render();adopted=true;
        }catch(error){failure=error;throw error;}
      });
      if(failure)throw failure;
      return adopted;
    }finally{
      if(!adopted&&session===owner.librarySession){if(opened&&owner.library.open)owner.library.close();else if(!wasActive&&editor.active)editor.close();}
    }
  }
}
