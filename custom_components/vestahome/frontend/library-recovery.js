import {libraryError} from './library-client.js';
import {detachDeletedRotationDraft} from './rotation-draft-refresh.js';
import {VerifiedLibraryBatches,LIBRARY_SELECTION_LIMIT,bulkScope,readBulkBoardSelection,verifyBulkBoardTargets,verifiedBulkBoardProjection,bulkFailureText} from './library-bulk-actions.js';
import {UI_LABELS as SHARED_UI_LABELS,BOARD_LABELS,permanentBoardDeletePrompt,savedBoardDeletePrompt} from './board-labels.js';
const UI_LABELS=Object.freeze({...SHARED_UI_LABELS,...BOARD_LABELS});
const q=(root,selector)=>root.querySelector(selector);
function setPurgePresentation(dialog, permanent) {
  if (permanent) dialog.dataset.permanentDelete = '';
  else if (dialog.dataset) delete dialog.dataset.permanentDelete;
}
// Commands borrow the retained client. Closing UI captures never abandons or replays its original.
export class LibraryRecovery {
  constructor(api){this.api=api;}
  retire(){this.api.bulkSequence=null;this.bulkCapture=this.purgeMode=this.purgeTarget=this.confirmGeneration=this.confirmAuthority=this.deletedActionCapture=null;}
  async ownedCapture(entries,generation,command,valid){
    const filters={category_id:this.api.pageScope?.category_id??null,trashed:command!=='delete_selected',recent:true,...(command==='delete_selected'?{users_only:true}:{})};
    const admitted=this.api.pageScope?.authority;
    if(admitted&&command!=='delete_selected'&&entries.every(row=>!row.is_original)){
      const scope=await this.currentBoardRecoveryScope({collection:admitted.collection,policyRevision:admitted.policy_revision},valid);
      const action=command.split('_')[0];
      const rows=await verifiedBulkBoardProjection(this.api,scope,filters,entries,null,valid,scope)
        ??await readBulkBoardSelection(this.api.client,scope,filters,valid,scope);
      verifyBulkBoardTargets(rows,entries,null);
      const byId=new Map(rows.map(row=>[row.id,row])),permitted=entries.filter(row=>byId.get(row.id)['can_'+action]);
      if(!permitted.length)throw libraryError('connected_unauthorized');
      return {scope,filters,entries:permitted};
    }
    if(admitted){
      const scope={collection:admitted.collection,policyRevision:admitted.policy_revision,generation};
      const rows=await verifiedBulkBoardProjection(this.api,scope,filters,entries,null,valid);
      if(rows){const byId=new Map(rows.map(row=>[row.id,row])),permitted=entries.filter(row=>byId.get(row.id)['can_'+command.split('_')[0]]);if(!permitted.length)throw libraryError('connected_unauthorized');return {scope,filters,entries:permitted};}
    }
    const policy=await this.api.client.ownedPolicy(false,valid);valid();
    const scope={collection:policy.collection,policyRevision:policy.policy_revision,generation},authority=this.api.pageScope?.authority;
    if(policy.generation!==generation)throw libraryError('stale_generation');
    if(authority&&(scope.collection!==authority.collection||scope.policyRevision!==authority.policy_revision))throw libraryError('connected_unauthorized');
    const rows=await readBulkBoardSelection(this.api.client,scope,filters,valid),action=command.split('_')[0],byId=new Map(rows.map(row=>[row.id,row]));
    for(const entry of entries){const row=byId.get(entry.id);if(!row||row.revision!==entry.revision)throw libraryError('stale_revision');}
    const permitted=entries.filter(row=>byId.get(row.id)['can_'+action]);
    if(!permitted.length)throw libraryError('connected_unauthorized');
    return {scope,filters,entries:permitted};
  }
  async executeOwnedBulk(capture,valid,reviewed=capture.command!=='restore_selected'){
    const api=this.api,command=capture.command,action=command.split('_')[0];
    if(!capture.scope)throw libraryError('invalid_library_request');
    const rebase=command!=='delete_selected'&&capture.entries.every(row=>!row.is_original);
    const sequence=new VerifiedLibraryBatches(api.client,{
      check:valid,command,reviewed,
      validate:async(current,remaining,check,first)=>{
        // The normal validation fence also establishes the latest generation for
        // the captured ordinary boards. Subsequent chunks retain their receipt chain.
        const policy=first&&rebase?await this.currentBoardRecoveryScope(current,check):undefined;
        const admitted=policy??current;
        if(!await verifiedBulkBoardProjection(api,admitted,capture.filters,remaining,action,check,policy))
          verifyBulkBoardTargets(await readBulkBoardSelection(api.client,admitted,capture.filters,check,policy),remaining,action);
        return admitted;
      },
      write:(batch,current)=>api.mutation(command,{identities:batch.map(row=>row.id),generation:current.generation},valid,{expectedGeneration:current.generation,expectedCollection:current.collection,expectedPolicyRevision:current.policyRevision,...(command==='purge_selected'?{removalDelta:true}:{requestDelta:batch.every(row=>!row.is_original)})}),
      settle:async(batch,result,current,check,recovered=false)=>{
        const part={...capture,generation:current.generation,entries:batch};
        if(capture.queued&&api.view!=='deleted'){
          if(command==='purge_selected'){const removed=new Set(batch.map(row=>row.id));api.undo=api.undo.filter(row=>!removed.has(row.id));}
          if(api.view!=='advanced'){await api.categories(api.library,null,check);await api.items(null,check,0,{reason:recovered?'receipt-recovery':'mutation-fallback'});}
          return;
        }
        const settled=command==='delete_selected'?await api.finishBulkDeletion(result,check,part,recovered):command==='restore_selected'?await api.finishBulkRecovery(result,check,part,recovered):await api.finishBulkPurge(result,check,part,recovered);
        if(settled===false)throw libraryError('library_unavailable');
        api.retainBulkSelection?.(capture.entries.slice(sequence.completed));
      },
    });
    api.bulkSequence=sequence;
    try{await sequence.run(capture.entries,capture.scope);api.bulkSequence=null;}
    finally{this.bulkCapture=null;}
  }
  async currentBoardRecoveryScope(origin,valid){
    const policy=bulkScope(await this.api.client.ownedPolicy(false,valid,'validation-policy'));valid();
    if(policy.collection!==origin.collection||policy.policyRevision!==origin.policyRevision)throw libraryError('connected_unauthorized');
    return policy;
  }
  async readOrdinaryDeletedBoard(item,valid){
    const latest=await this.api.client.get(item.id,'get',valid);valid();
    if(latest.id!==item.id||latest.revision!==item.revision||latest.category_id!==item.category_id||!latest.trashed||latest.is_original)
      throw libraryError('stale_revision');
    return latest;
  }
  async hasRestoreConflict(entries,generation,valid) {
    for(const entry of entries){
      if(entry.is_original!==true)continue;
      if(this.api.client.owned){
        const original=await this.api.client.get(entry.id,'get_original');valid();
        if(original.id!==entry.id||entry.revision!==undefined&&original.revision!==entry.revision)throw libraryError('stale_generation');
        // A hidden original without a replacement permits Restore, not
        // Overwrite. Its admitted detail needs no overwrite review request.
        if(original.replacement_id===null)continue;
        const linked=await this.api.client.get(original.replacement_id);valid();
        if(linked.id!==original.replacement_id)throw libraryError('stale_generation');
        if(linked.trashed)continue;
      }
      const review=await this.api.client.originalReview(entry.id);valid();if(review.generation!==generation||(entry.revision!==undefined&&review.overlay_revision!==entry.revision))throw libraryError('stale_generation');if(review.target_id!==null)return true;
    }return false;
  }
  openSavedDeletion() {
    if(this.api.working||this.api.client.unresolved||this.api.view!=='saved'||this.api.inlineSaved)return;
    return this.api.run(this.api.library,async valid=>{
      let entries=this.api.pageEntries.filter(entry=>this.api.savedSelection?.has(entry.id));const generation=this.api.pageScope?.generation;
      if(!entries.length||entries.length!==this.api.savedSelection.size||entries.length>(this.api.client.owned?LIBRARY_SELECTION_LIMIT:this.api.recoveryLimit)||entries.some(entry=>entry.is_original===true)||new Set(entries.map(entry=>entry.id)).size!==entries.length)throw libraryError('invalid_saved_selection');
      if(!this.api.client.owned){const page=await this.api.client.page('page_items',{category_id:this.api.pageScope.category_id,trashed:false,...(this.api.client.catalog?{users_only:true}:{}),limit:1});valid();if(page.generation!==generation)throw libraryError('stale_generation');}
      const owned=this.api.client.owned?await this.ownedCapture(entries,generation,'delete_selected',valid):{};entries=owned.entries??entries;
      this.bulkCapture=Object.freeze({...owned,command:'delete_selected',generation,entries:Object.freeze(entries.map(entry=>Object.freeze({id:entry.id,name:entry.name,revision:entry.revision,is_original:false,...(entry.category_id===undefined?{}:{category_id:entry.category_id})})))});
      this.purgeMode='delete-selected';setPurgePresentation(this.api.purge, false);this.api.purge.setAttribute('aria-label',BOARD_LABELS.DeleteSavedMessagesConfirmationTitle);q(this.api.purge,'h2').textContent=BOARD_LABELS.DeleteSavedMessagesConfirmationTitle;q(this.api.purge,'[data-submit]').textContent=BOARD_LABELS.DeleteTitleCase;
      q(this.api.purge,'p').textContent=savedBoardDeletePrompt(entries.length);
      q(this.api.purge,'[data-recovery-items]').replaceChildren(...entries.map(entry=>{const row=document.createElement('li');row.textContent=entry.name;return row;}));this.api.show(this.api.purge);q(this.api.purge,'[data-close]').focus();
    });
  }
  deleteBulkSelection() {
    if(this.bulkCapture?.command!=='delete_selected'||this.api.client.unresolved)return;
    const capture=this.bulkCapture;
    if(this.api.client.owned)return this.api.run(this.api.purge,async valid=>{await this.executeOwnedBulk(capture,valid);this.api.purge.close();});
    return this.api.run(this.api.purge,async valid=>{const result=await this.api.mutation('delete_selected',{identities:capture.entries.map(entry=>entry.id),generation:capture.generation},valid,
      this.api.client.owned?{expectedGeneration:capture.generation,requestDelta:true}:undefined);this.bulkCapture=null;await this.api.finishBulkDeletion(result,valid,capture);this.api.purge.close();});
  }
  async finishBulkDeletion(result,valid,capture,recovered=false) {
    const list=q(this.api.library,'[data-items]'),scrollTop=list.scrollTop;
    const progress=this.api.bulkSequence?.progress();
    const committedDelete=progress
      ?progress.completed===progress.total
        ?'Deletion committed for all '+progress.total+' selected boards. Refresh Library to update the list.'
        :progress.completed+' of '+progress.total+' selected boards were moved to Deleted. The remaining batches were stopped. Refresh Library to review the remaining boards before making another change.'
      :'Deletion committed, but the display refresh could not finish. Refresh Library; do not repeat the deletion.';
    this.api.clearSelection();
    try{
      if(!capture||!await this.api.applySavedBoardDeleteDelta?.(capture,result,valid)){
        const deleteContinuation=!recovered&&capture?.scope&&progress?.completed<progress?.total
          ?{scope:{...capture.scope,generation:result.generation},filters:capture.filters}
          :null;
        await this.api.items(null,valid,0,{reason:recovered?'receipt-recovery':'mutation-fallback',committedDelete,deleteContinuation});
      }
      list.scrollTop=scrollTop;list.tabIndex=-1;this.api.focusAfterElement=list;
    }
    catch{valid();q(this.api.library,'[data-error]').textContent=committedDelete;return false;}
  }
  openBulkDeleted(bundled,permanent) {
    if(this.api.working||this.api.client.unresolved||this.api.view!=='deleted')return;
    return this.api.run(this.api.library,async valid=>{
      let entries,generation;const invalid=permanent?'invalid_deleted_selection':'invalid_recovery_selection';
      if(bundled){const snapshot=await this.api.client.deletedOriginals();valid();entries=snapshot.entries;generation=snapshot.generation;}
      else{entries=this.api.pageEntries.filter(entry=>this.api.deletedSelection?.has(entry.id));if(entries.length!==(this.api.deletedSelection?.size||0))throw libraryError(invalid);if(permanent&&this.api.client.owned)entries=entries.filter(entry=>entry.is_original!==true);generation=this.api.pageScope.generation;if(!this.api.client.owned){const page=await this.api.client.page('page_items',{category_id:this.api.pageScope.category_id,trashed:true,limit:1});valid();if(page.generation!==generation)throw libraryError('stale_generation');}}
      if(!entries.length){if(!bundled)throw libraryError(invalid);q(this.api.library,'[data-status]').textContent='No deleted bundled boards to restore.';return;}
      if(entries.length>(this.api.client.owned?LIBRARY_SELECTION_LIMIT:this.api.recoveryLimit)||new Set(entries.map(entry=>entry.id)).size!==entries.length)throw libraryError(invalid);
      const command=permanent?'purge_selected':'restore_selected',owned=this.api.client.owned?await this.ownedCapture(entries,generation,command,valid):{};entries=owned.entries??entries;
      generation=owned.scope?.generation??generation;
      this.bulkCapture=Object.freeze({...owned,command,generation,entries:Object.freeze(entries.map(entry=>Object.freeze({id:entry.id,name:entry.name,revision:entry.revision,category_id:entry.category_id,is_original:entry.is_original===true})))});
      if(!permanent&&!await this.api.hasRestoreConflict(entries,generation,valid)){const capture=this.bulkCapture;if(this.api.client.owned)return this.executeOwnedBulk(capture,valid);const result=await this.api.mutation('restore_selected',{identities:capture.entries.map(entry=>entry.id),generation},valid,this.restoreDeltaOptions(capture));this.bulkCapture=null;await this.api.finishBulkRecovery(result,valid,capture);return;}
      this.purgeMode='restore-selected';setPurgePresentation(this.api.purge, permanent);this.api.purge.setAttribute('aria-label',BOARD_LABELS.RestoreSelectedBoardsHeading);q(this.api.purge,'h2').textContent=BOARD_LABELS.RestoreSelectedBoardsHeading;q(this.api.purge,'[data-submit]').textContent=UI_LABELS.RestoreMessage;
      q(this.api.purge,'p').textContent=BOARD_LABELS.RestoreSelectedBoardsHelp;
      if(permanent){this.purgeMode='purge-selected';this.api.purge.setAttribute('aria-label',BOARD_LABELS.DeleteManageItemsConfirmationTitle);q(this.api.purge,'h2').textContent=BOARD_LABELS.DeleteManageItemsConfirmationTitle;q(this.api.purge,'[data-submit]').textContent='confirm';
        q(this.api.purge,'p').textContent=permanentBoardDeletePrompt(entries.length);}
      q(this.api.purge,'[data-recovery-items]').replaceChildren(...entries.map(entry=>{const row=document.createElement('li');row.textContent=entry.name+(permanent?'':entry.is_original?' · bundled original':' · saved board');return row;}));
      this.api.show(this.api.purge);q(this.api.purge,'[data-close]').focus();
    });
  }
  restoreBulkSelection() {
    if(!this.bulkCapture||this.bulkCapture.command==='purge_selected'||this.api.client.unresolved)return;
    const capture=this.bulkCapture;
    if(this.api.client.owned)return this.api.run(this.api.purge,async valid=>{await this.executeOwnedBulk(capture,valid,true);this.api.purge.close();});
    return this.api.run(this.api.purge,async valid=>{
      const result=await this.api.mutation('restore_selected',{identities:capture.entries.map(entry=>entry.id),generation:capture.generation},valid,this.restoreDeltaOptions(capture));
      this.bulkCapture=null;
      await this.api.finishBulkRecovery(result,valid,capture);this.api.purge.close();
    });
  }
  restoreDeltaOptions(capture){return this.api.client.owned&&capture.entries.every(row=>!row.is_original)?{requestDelta:true,expectedGeneration:capture.generation}:undefined;}
  async finishBulkRecovery(result,valid,capture=null,recovered=false) {
    q(this.api.library,'[data-status]').textContent='';
    try{if(!capture||!await this.api.applyBoardLifecycleDelta?.(capture.entries,'restore_selected',result,valid)){await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid,0,{reason:recovered?'receipt-recovery':'mutation-fallback'});}}
    catch{valid();q(this.api.library,'[data-error]').textContent='Restore committed, but the display refresh could not finish. Refresh Library; do not repeat the restore.';return false;}
  }
  purgeBulkSelection() {
    if(this.bulkCapture?.command!=='purge_selected'||this.api.client.unresolved)return;
    const capture=this.bulkCapture;
    if(this.api.client.owned)return this.api.run(this.api.purge,async valid=>{await this.executeOwnedBulk(capture,valid);this.api.purge.close();});
    return this.api.run(this.api.purge,async valid=>{
      const result=await this.api.mutation('purge_selected',{identities:capture.entries.map(entry=>entry.id),generation:capture.generation},valid,
        this.api.client.owned?{removalDelta:true,expectedGeneration:capture.generation}:undefined);
      this.bulkCapture=null;await this.api.finishBulkPurge(result,valid,capture);this.api.purge.close();
    });
  }
  async finishBulkPurge(result,valid,capture=null,recovered=false) {
    if(capture){const purged=new Set(capture.entries.map(entry=>entry.id));this.api.undo=(this.api.undo||[]).filter(entry=>!purged.has(entry.id));}
    q(this.api.library,'[data-status]').textContent='';
    try{
      if(result.delta&&capture&&await this.api.applyBoardPurgeDelta?.(capture,result,valid))return;
      await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid,0,{reason:recovered?'receipt-recovery':'mutation-fallback'});
    }
    catch{valid();q(this.api.library,'[data-error]').textContent='Deletion committed, but the display refresh could not finish. Refresh Library; do not repeat the deletion.';return false;}
  }
  undoDelete() {return this.api.run(this.api.library,async valid=>{
    const deleted=this.api.undo.at(-1);if(!deleted)return;
    // Re-read before undo. A hidden original linked to a saved replacement needs
    // explicit recovery review, never an undo that silently archives that save.
    const item=await this.api.libraryDetail(this.api.client,deleted);valid();if(item.revision!==deleted.revision||!this.api.libraryTrashed(item))throw libraryError('stale_revision');
    if(item.is_original&&item.replacement_id)throw libraryError('stale_catalog_review');
    const page=item.is_original?await this.api.client.page('page_items',{trashed:true,limit:1}):null;valid();
    const action=this.api.libraryItemCommand('restore',item,page?.generation);await this.api.mutation(action.command,action.args,valid);this.api.undo.pop();
    const restored=await this.api.libraryDetail(this.api.client,item);valid();q(this.api.library,'[data-status]').textContent='';await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid);
    // The restored item may be outside the first four-card window on this page.
    await this.api.revealRestored(restored.id,valid);
    const gallery=q(this.api.library,'[data-items]');gallery.tabIndex=-1;this.api.focusAfterElement=[...this.api.library.querySelectorAll('[data-item]')].find(row=>row.dataset.item===restored.id)||gallery;
  });}
  openItemConfirmation(command) {
    if(this.api.working||!this.api.selected)return;this.api.showItemConfirmation(command,this.api.selected,this.api.pageScope.generation);
  }
  showItemConfirmation(command,item,generation) {
    const authority=this.api.pageScope?.authority;
    this.bulkCapture=null;this.purgeMode=command;this.purgeTarget=item;this.confirmGeneration=generation;
    this.confirmAuthority=authority&&{collection:authority.collection,policyRevision:authority.policy_revision,generation};
    const restore=command==='restore',title=restore?BOARD_LABELS.RestoreOriginalHeading:BOARD_LABELS.DeleteManageItemsConfirmationTitle;setPurgePresentation(this.api.purge, !restore);this.api.purge.setAttribute('aria-label',title);q(this.api.purge,'h2').textContent=title;const submit=q(this.api.purge,'[data-submit]');submit.textContent=restore?UI_LABELS.RestoreMessage:'confirm';submit.classList.toggle('primary',restore);q(this.api.purge,'p').textContent=restore?BOARD_LABELS.RestoreOriginalHelp:permanentBoardDeletePrompt(1);
    const row=document.createElement('li');row.textContent=item.name;q(this.api.purge,'[data-recovery-items]').replaceChildren(row);
    this.api.show(this.api.purge);q(this.api.purge,'[data-close]').focus();
  }
  confirmItemAction() {
    if(this.api.working||this.api.client.unresolved||!this.purgeTarget||!['restore','purge'].includes(this.purgeMode))return;
    const item=this.purgeTarget,mode=this.purgeMode,generation=this.confirmGeneration,authority=this.confirmAuthority;
    return this.api.run(this.api.purge,async valid=>{
      const scope=this.api.client.owned&&authority&&!item.is_original?await this.currentBoardRecoveryScope(authority,valid):null;
      if(scope&&scope.generation!==generation)await this.readOrdinaryDeletedBoard(item,valid);
      const expected=scope?.generation??generation,action=this.api.libraryItemCommand(mode,item,expected);
      const options=this.api.client.owned?{...(action.command==='restore'?{requestDelta:true}:{}),expectedGeneration:expected,
        ...(scope?{expectedCollection:scope.collection,expectedPolicyRevision:scope.policyRevision}:{})}:undefined;
      const capture=Object.freeze({id:item.id,name:item.name,is_original:item.is_original===true,command:action.command,prior:item});
      this.deletedActionCapture=capture;const result=await this.api.mutation(action.command,action.args,valid,options);await this.api.finishDeletedAction(capture,result,valid);this.deletedActionCapture=null;this.api.purge.close();
    });
  }
  async finishDeletedAction(capture,result,valid,recovered=false,queued=false) {
    const restore=['restore','restore_original'].includes(capture.command);
    if(!restore)this.api.undo=(this.api.undo||[]).filter(entry=>entry.id!==capture.id);
    const reveal=!queued||this.api.view==='deleted'&&this.api.recordRotations?.section!=='rotations';
    q(this.api.library,'[data-status]').textContent='';if(reveal)this.api.clearSelection();
    try{
      if(!reveal||capture.command!=='restore'||!capture.prior||!await this.api.applyBoardLifecycleDelta?.([capture.prior],'restore',result,valid)){
        if(this.api.view==='advanced')return;
        await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid,0,{reason:recovered?'receipt-recovery':'mutation-fallback'});
      }
      if(reveal){const list=q(this.api.library,'[data-items]');list.tabIndex=-1;this.api.focusAfterElement=list;}
    }catch{valid();q(this.api.library,'[data-error]').textContent=(restore?'Restore':'Deletion')+' committed, but the display refresh could not finish. Refresh Library; do not repeat the action.';}
  }
  async confirmRecovered(dialog,result,valid) {
    const sequence=this.api.bulkSequence;
    if(sequence&&sequence.client===this.api.client&&await sequence.recover(result,valid)){
      const progress=sequence.progress();if(this.api.bulkSequence===sequence)this.api.bulkSequence=null;this.bulkCapture=null;
      if(this.api.purge.open)this.api.purge.close();
      if(progress.completed<progress.total)q(this.api.library,'[data-error]').textContent=bulkFailureText(progress);
      return;
    }
    const original=this.api.client.pending?.descriptor;
    if(result.status==='committed'&&['rotation_delete','rotation_delete_selected'].includes(original?.command)){
      valid();const args=original.arguments;
      detachDeletedRotationDraft(this.api.rotation,(original.command==='rotation_delete'?[args]:args.targets).map(row=>({id:row.identity,revision:row.revision})));
    }
    const deleted=this.deletedActionCapture,descriptor=this.api.client.pending.descriptor;
    if(deleted&&deleted.command===descriptor.command&&deleted.id===descriptor.arguments?.identity&&this.api.library.open){this.api.recordResult(descriptor.command,result);await this.api.finishDeletedAction(deleted,result,valid,true);this.deletedActionCapture=null;if(this.api.purge.open)this.api.purge.close();return;}
    if(this.api.client.pending.descriptor.command==='delete_selected'&&this.api.library.open){this.api.recordResult('delete_selected',result);this.bulkCapture=null;await this.api.finishBulkDeletion(result,valid,null,true);if(this.api.purge.open)this.api.purge.close();return;}
    if(this.api.client.pending.descriptor.command==='edit'&&this.api.library.open){this.api.recordResult('edit',result);this.api.closeInlineSaved(false);await this.api.finishSavedEdit(result,valid);return;}
    const command=this.api.client.pending.descriptor.command;this.api.recordResult(command,result);if(command==='add_category'&&this.api.categoryCreate?.open){await this.api.finishCategoryCreation(result,valid);return;}q(dialog,'[data-status]').textContent='';if(['create','copy','overwrite','replace_original'].includes(command)&&this.api.save.open){this.api.saved();return;}if(this.api.library.open){if(command==='purge_selected'){const capture=this.bulkCapture?.command==='purge_selected'?this.bulkCapture:{entries:this.api.client.pending.descriptor.arguments.identities.map(id=>({id}))};this.bulkCapture=null;await this.api.finishBulkPurge(result,valid,capture,true);if(this.api.purge.open)this.api.purge.close();return;}if(command==='restore_selected'){const capture=this.bulkCapture;this.bulkCapture=null;await this.api.finishBulkRecovery(result,valid,capture,true);if(this.api.purge.open)this.api.purge.close();return;}if(['rename_category','delete_category'].includes(command))await this.api.refreshCategory(valid);else{if(['add_category','reorder_categories','move_to_new_category','move_graphic_to_new_category','restore_original'].includes(command))await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid,0,{reason:'receipt-recovery'});}if([this.api.edit,this.api.purge,this.api.categoryCreate,this.api.categoryEdit,this.api.categoryDelete].includes(dialog))dialog.close();}}}
