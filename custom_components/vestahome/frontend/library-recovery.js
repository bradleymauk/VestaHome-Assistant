import {libraryError} from './library-client.js';
import {settleRecoveredRotationDeletion} from './rotation-lifecycle.js';
import {selectedBoardRows,boardLifecycleBatches,bulkScope,verifyBoardSelection,bulkFailureText} from './library-bulk-actions.js';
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
  retire(){this.api.bulkSequence=null;this.retireReview();}
  // Closing the review can notify after dispatch. Only the session retires a pending batch.
  retireReview(){this.bulkCapture=this.purgeMode=this.purgeTarget=this.confirmGeneration=this.confirmAuthority=this.deletedActionCapture=null;}
  async ownedCapture(entries,generation,command,valid,surface=this.api){
    const filters=surface.boardQuery?.()??{category_id:surface.pageScope?.category_id??null,trashed:command!=='delete_selected',recent:true,...(command==='delete_selected'?{users_only:true}:{})};
    const admitted=surface.pageScope?.authority;
    const rebase=admitted&&command!=='delete_selected'&&entries.every(row=>!row.is_original);
    const live=bulkScope(await surface.client.ownedPolicy(false,valid,'validation-policy'));valid();
    if(admitted&&(live.collection!==admitted.collection||live.policyRevision!==admitted.policy_revision))
      throw libraryError('connected_unauthorized');
    if(!rebase&&live.generation!==generation)throw libraryError('stale_generation');
    await verifyBoardSelection(surface.client,surface,live,filters,entries,command.split('_')[0],valid,live);
    return {scope:live,filters};
  }
  async executeOwnedBulk(capture,valid,reviewed=capture.command!=='restore_selected',surface=this.api){
    const api=this.api,command=capture.command;
    if(!capture.scope)throw libraryError('invalid_library_request');
    const rebase=command!=='delete_selected'&&capture.entries.every(row=>!row.is_original);
    const sequence=boardLifecycleBatches(surface.client,{
      check:valid,command,reviewed,filters:capture.filters,projection:()=>surface,
      refreshScope:rebase?(scope,check)=>this.currentBoardRecoveryScope(scope,check,surface.client):null,
      write:(action,args,options)=>surface.mutation(action,args,valid,options),
      settle:async(batch,result,current,check,recovered=false)=>{
        const part={...capture,generation:current.generation,entries:batch};
        if(surface.settleBoardBatch)return surface.settleBoardBatch(part,result,check,recovered);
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
    try{await sequence.run(capture.entries,capture.scope);}
    finally{
      if(api.bulkSequence===sequence){
        // Only a lost reply still owns a recoverable batch. The remaining
        // selection must never become a second execution plan.
        if(!sequence.inFlight?.pending||!surface.client.unresolved)api.bulkSequence=null;
        this.bulkCapture=null;
      }
    }
  }
  async currentBoardRecoveryScope(origin,valid,client=this.api.client){
    const policy=bulkScope(await client.ownedPolicy(false,valid,'validation-policy'));valid();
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
  async reviewBoardSelection(command,surface,valid,context={}){
    const deleting=command==='delete_selected',permanent=command==='purge_selected';
    const selected=deleting?surface.savedSelection:surface.deletedSelection;
    const page=surface.pageScope,client=surface.client,connection=client.generation,view=surface.view;
    const rows=selectedBoardRows(surface.pageEntries,selected,command);
    if(!rows||!page)throw libraryError(deleting?'invalid_saved_selection':permanent?'invalid_deleted_selection':'invalid_recovery_selection');
    const entries=Object.freeze(rows.map(entry=>Object.freeze({
      id:entry.id,name:entry.name,revision:entry.revision,is_original:entry.is_original===true,
      ...(entry.category_id===undefined?{}:{category_id:entry.category_id}),
    })));
    const owned=await this.ownedCapture(entries,page.generation,command,valid,surface);
    valid();
    if(client!==surface.client||client.generation!==connection||page!==surface.pageScope||view!==surface.view)
      throw libraryError('library_session_changed');
    const generation=owned.scope.generation;
    const capture=Object.freeze({...context,command,generation,entries,view,connection,
      scope:Object.freeze(owned.scope),filters:Object.freeze(owned.filters),client,surface});
    if(!permanent&&!deleting&&!await this.api.hasRestoreConflict(entries,generation,valid)){
      valid();
      return this.executeOwnedBulk(capture,valid,false,surface);
    }
    valid();
    const dialog=this.api.purge;
    this.bulkCapture=capture;
    this.purgeMode=command.replace('_','-');
    setPurgePresentation(dialog,permanent);
    const title=deleting?BOARD_LABELS.DeleteSavedMessagesConfirmationTitle:
      permanent?BOARD_LABELS.DeleteManageItemsConfirmationTitle:BOARD_LABELS.RestoreSelectedBoardsHeading;
    dialog.setAttribute('aria-label',title);
    q(dialog,'h2').textContent=title;
    q(dialog,'[data-submit]').textContent=deleting?BOARD_LABELS.DeleteTitleCase:permanent?'confirm':UI_LABELS.RestoreMessage;
    q(dialog,'p').textContent=deleting?savedBoardDeletePrompt(entries.length):
      permanent?permanentBoardDeletePrompt(entries.length):BOARD_LABELS.RestoreSelectedBoardsHelp;
    q(dialog,'[data-recovery-items]').replaceChildren(...entries.map(entry=>{
      const row=document.createElement('li');
      row.textContent=entry.name+(permanent||deleting?'':entry.is_original?' · bundled original':' · saved board');
      return row;
    }));
    this.api.show(dialog);q(dialog,'[data-close]').focus();
  }
  openSavedDeletion() {
    if(!this.api.client.owned||this.api.working||this.api.client.unresolved||this.api.view!=='saved'||this.api.inlineSaved)return;
    return this.api.run(this.api.library,valid=>this.reviewBoardSelection('delete_selected',this.api,valid));
  }
  deleteBulkSelection() {
    return this.submitBulkSelection('delete_selected');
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
  openBulkDeleted(permanent) {
    if(!this.api.client.owned||this.api.working||this.api.client.unresolved||this.api.view!=='deleted')return;
    return this.api.run(this.api.library,valid=>this.reviewBoardSelection(permanent?'purge_selected':'restore_selected',this.api,valid));
  }
  restoreBulkSelection() {
    return this.submitBulkSelection('restore_selected');
  }
  async finishBulkRecovery(result,valid,capture=null,recovered=false) {
    q(this.api.library,'[data-status]').textContent='';
    try{if(!capture||!await this.api.applyBoardLifecycleDelta?.(capture.entries,'restore_selected',result,valid)){await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid,0,{reason:recovered?'receipt-recovery':'mutation-fallback'});}}
    catch{valid();q(this.api.library,'[data-error]').textContent='Restore committed, but the display refresh could not finish. Refresh Library; do not repeat the restore.';return false;}
  }
  purgeBulkSelection() {
    return this.submitBulkSelection('purge_selected');
  }
  submitBulkSelection(command) {
    const capture=this.bulkCapture;
    if(capture?.command!==command||!this.api.purge.open)return;
    const {client,surface}=capture;
    if(!client?.owned||client.unresolved||client!==surface.client||capture.connection!==client.generation
      ||capture.view!==surface.view||capture.filters.category_id!==(surface.pageScope?.category_id??null)){
      this.api.purge.close();
      return;
    }
    if(surface!==this.api){
      this.bulkCapture=null;
      this.api.purge.close();
      return surface.changeSelection(command,capture);
    }
    return this.api.run(this.api.purge,async valid=>{
      await this.executeOwnedBulk(capture,valid,true);
      this.api.purge.close();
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
      const options=this.api.client.owned?{requestDelta:['restore','purge'].includes(action.command),expectedGeneration:expected,
        ...(scope?{expectedCollection:scope.collection,expectedPolicyRevision:scope.policyRevision}:{})}:undefined;
      if(scope&&action.command==='purge'){
        // The named dialog already collected consent. Bind it to this exact
        // prepared board and keep checking the live review through dispatch.
        options.checkCurrent=()=>{
          valid();
          if(!this.api.purge.open||this.purgeTarget!==item||this.purgeMode!==mode||this.confirmAuthority!==authority)
            throw libraryError('library_session_changed');
        };
        options.review=({command,arguments:args})=>{
          options.checkCurrent();
          return command==='purge'&&args.identity===item.id&&args.revision===item.revision&&Object.keys(args).length===2;
        };
      }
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
      if(!reveal||!['restore','purge'].includes(capture.command)||!capture.prior||!await this.api.applyBoardLifecycleDelta?.([capture.prior],capture.command,result,valid)){
        if(this.api.view==='advanced')return;
        await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid,0,{reason:recovered?'receipt-recovery':'mutation-fallback'});
      }
      if(reveal){const list=q(this.api.library,'[data-items]');list.tabIndex=-1;this.api.focusAfterElement=list;}
    }catch{valid();q(this.api.library,'[data-error]').textContent=(restore?'Restore':'Deletion')+' committed, but the display refresh could not finish. Refresh Library; do not repeat the action.';}
  }
  // Reconcile only the retained operation. A stopped sequence can settle its
  // in-flight batch once, and never re-enters the dispatch loop.
  async recoverOriginal(client,result,valid){
    const sequence=this.api.bulkSequence;
    if(sequence?.client===client&&await sequence.recover(result,valid)){
      const progress=sequence.progress();
      if(this.api.bulkSequence===sequence)this.api.bulkSequence=null;
      this.bulkCapture=null;
      return progress;
    }
    settleRecoveredRotationDeletion(this.api.rotation,client,result,valid);
    return null;
  }
  async confirmRecovered(dialog,result,valid,surface=null) {
    const client=surface?.client??this.api.client;
    const command=client.pending?.descriptor?.command;
    if(!surface&&(this.api.showingRecords||['add_category','rename_category','delete_category','reorder_categories'].includes(command))){
      this.api.recordResult(command,result);
      if(command==='add_category'&&this.api.categoryCreate?.open)return this.api.finishCategoryCreation(result,valid);
      if(this.api.library.open)await this.api.refreshCategory(valid,command==='delete_category'?'':this.api.categoryFilter);
      if([this.api.categoryEdit,this.api.categoryDelete].includes(dialog))dialog.close();
      return;
    }
    const progress=result?.status==='committed'||!surface?await this.recoverOriginal(client,result,valid):null;
    valid();
    const records=this.api.records;
    const visible=records?.active()&&records.section==='rotations'&&records.client===client;
    if(progress){
      if(this.api.purge?.open)this.api.purge.close();
      q(this.api.library,'[data-error]').textContent=progress.completed===progress.total?'':bulkFailureText(progress);
    }
    // A recovered batch can settle only its retained projection. A retired
    // sequence needs one bounded read of the visible records, never a replay.
    if(visible&&(surface||progress||command?.startsWith('rotation_'))){
      if(!progress||!records.scope)await records.openCatalog({waitForPreview:false});
      valid();
      return;
    }
    if(surface)return surface.refillBoardWindow(valid);
    if(progress)return;
    const deleted=this.deletedActionCapture,descriptor=this.api.client.pending.descriptor;
    if(deleted&&deleted.command===descriptor.command&&deleted.id===descriptor.arguments?.identity&&this.api.library.open){this.api.recordResult(descriptor.command,result);await this.api.finishDeletedAction(deleted,result,valid,true);this.deletedActionCapture=null;if(this.api.purge.open)this.api.purge.close();return;}
    if(this.api.client.pending.descriptor.command==='delete_selected'&&this.api.library.open){this.api.recordResult('delete_selected',result);this.bulkCapture=null;await this.api.finishBulkDeletion(result,valid,null,true);if(this.api.purge.open)this.api.purge.close();return;}
    if(this.api.library.open&&(command==='edit'||this.api.view==='saved'&&['rename','move'].includes(command))){
      this.api.recordResult(command,result);this.api.closeInlineSaved(false);await this.api.finishSavedEdit(result,valid);return;
    }
    this.api.recordResult(command,result);q(dialog,'[data-status]').textContent='';if(['create','copy','overwrite','replace_original'].includes(command)&&this.api.save.open){this.api.saved();return;}if(this.api.library.open){if(command==='purge_selected'){const capture=this.bulkCapture?.command==='purge_selected'?this.bulkCapture:{entries:this.api.client.pending.descriptor.arguments.identities.map(id=>({id}))};this.bulkCapture=null;await this.api.finishBulkPurge(result,valid,capture,true);if(this.api.purge.open)this.api.purge.close();return;}if(command==='restore_selected'){const capture=this.bulkCapture;this.bulkCapture=null;await this.api.finishBulkRecovery(result,valid,capture,true);if(this.api.purge.open)this.api.purge.close();return;}if(['move_to_new_category','move_graphic_to_new_category','restore_original'].includes(command))await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid,0,{reason:'receipt-recovery'});if([this.api.edit,this.api.purge,this.api.categoryCreate,this.api.categoryEdit,this.api.categoryDelete].includes(dialog))dialog.close();}}}
