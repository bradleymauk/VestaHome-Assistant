import {libraryError} from './library-client.js';
import {UI_LABELS as SHARED_UI_LABELS,BOARD_LABELS,permanentBoardDeletePrompt,savedBoardDeletePrompt} from './board-labels.js';
const UI_LABELS=Object.freeze({...SHARED_UI_LABELS,...BOARD_LABELS});
const q=(root,selector)=>root.querySelector(selector);
// Commands borrow the retained client. Closing UI captures never abandons or replays its original.
export class LibraryRecovery {
  constructor(api){this.api=api;}
  retire(){this.bulkCapture=this.purgeMode=this.purgeTarget=this.confirmGeneration=this.deletedActionCapture=null;}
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
      const entries=this.api.pageEntries.filter(entry=>this.api.savedSelection?.has(entry.id)),generation=this.api.pageScope?.generation;
      if(!entries.length||entries.length!==this.api.savedSelection.size||entries.length>this.api.recoveryLimit||entries.some(entry=>entry.is_original===true)||new Set(entries.map(entry=>entry.id)).size!==entries.length)throw libraryError('invalid_saved_selection');
      const page=await this.api.client.page('page_items',{category_id:this.api.pageScope.category_id,trashed:false,...(this.api.client.catalog?{users_only:true}:{}),limit:1});valid();if(page.generation!==generation)throw libraryError('stale_generation');
      this.bulkCapture=Object.freeze({command:'delete_selected',generation,entries:Object.freeze(entries.map(entry=>Object.freeze({id:entry.id,name:entry.name,is_original:false})))});
      this.purgeMode='delete-selected';this.api.purge.setAttribute('aria-label',BOARD_LABELS.DeleteSavedMessagesConfirmationTitle);q(this.api.purge,'h2').textContent=BOARD_LABELS.DeleteSavedMessagesConfirmationTitle;q(this.api.purge,'[data-submit]').textContent=BOARD_LABELS.DeleteTitleCase;
      q(this.api.purge,'p').textContent=savedBoardDeletePrompt(entries.length);
      q(this.api.purge,'[data-recovery-items]').replaceChildren(...entries.map(entry=>{const row=document.createElement('li');row.textContent=entry.name;return row;}));this.api.show(this.api.purge);q(this.api.purge,'[data-close]').focus();
    });
  }
  deleteBulkSelection() {
    if(this.bulkCapture?.command!=='delete_selected'||this.api.client.unresolved)return;
    const capture=this.bulkCapture;
    return this.api.run(this.api.purge,async valid=>{const result=await this.api.mutation('delete_selected',{identities:capture.entries.map(entry=>entry.id),generation:capture.generation},valid);this.bulkCapture=null;await this.api.finishBulkDeletion(result,valid);this.api.purge.close();});
  }
  async finishBulkDeletion(result,valid) {
    q(this.api.library,'[data-status]').textContent=`Moved ${result.affected} saved boards to Deleted. Recover them there; nothing was published.`;
    this.api.clearSelection();
    try{await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid);const list=q(this.api.library,'[data-items]');list.tabIndex=-1;this.api.focusAfterElement=list;}
    catch{valid();q(this.api.library,'[data-error]').textContent='Deletion committed, but the display refresh could not finish. Refresh Library; do not repeat the deletion.';}
  }
  openBulkDeleted(bundled,permanent) {
    if(this.api.working||this.api.client.unresolved||this.api.view!=='deleted')return;
    if(permanent&&this.api.client.owned&&this.api.pageEntries.some(entry=>entry.is_original===true&&this.api.deletedSelection?.has(entry.id)))return;
    return this.api.run(this.api.library,async valid=>{
      let entries,generation;const invalid=permanent?'invalid_deleted_selection':'invalid_recovery_selection';
      if(bundled){const snapshot=await this.api.client.deletedOriginals();valid();entries=snapshot.entries;generation=snapshot.generation;}
      else{entries=this.api.pageEntries.filter(entry=>this.api.deletedSelection?.has(entry.id));if(entries.length!==(this.api.deletedSelection?.size||0))throw libraryError(invalid);generation=this.api.pageScope.generation;const page=await this.api.client.page('page_items',{category_id:this.api.pageScope.category_id,trashed:true,limit:1});valid();if(page.generation!==generation)throw libraryError('stale_generation');}
      if(!entries.length){if(!bundled)throw libraryError(invalid);q(this.api.library,'[data-status]').textContent='No deleted bundled boards to restore.';return;}
      if(entries.length>this.api.recoveryLimit||new Set(entries.map(entry=>entry.id)).size!==entries.length)throw libraryError(invalid);
      this.bulkCapture=Object.freeze({command:permanent?'purge_selected':'restore_selected',generation,entries:Object.freeze(entries.map(entry=>Object.freeze({id:entry.id,name:entry.name,is_original:entry.is_original===true})))});
      if(!permanent&&!await this.api.hasRestoreConflict(entries,generation,valid)){const capture=this.bulkCapture,result=await this.api.mutation('restore_selected',{identities:capture.entries.map(entry=>entry.id),generation},valid);this.bulkCapture=null;await this.api.finishBulkRecovery(result,valid,capture);return;}
      this.purgeMode='restore-selected';this.api.purge.setAttribute('aria-label',BOARD_LABELS.RestoreSelectedBoardsHeading);q(this.api.purge,'h2').textContent=BOARD_LABELS.RestoreSelectedBoardsHeading;q(this.api.purge,'[data-submit]').textContent=UI_LABELS.RestoreSelectedDeletedItems;
      q(this.api.purge,'p').textContent=BOARD_LABELS.RestoreSelectedBoardsHelp;
      if(permanent){this.purgeMode='purge-selected';this.api.purge.setAttribute('aria-label',BOARD_LABELS.DeleteManageItemsConfirmationTitle);q(this.api.purge,'h2').textContent=BOARD_LABELS.DeleteManageItemsConfirmationTitle;q(this.api.purge,'[data-submit]').textContent=BOARD_LABELS.DeleteTitleCase;
        q(this.api.purge,'p').textContent=permanentBoardDeletePrompt(entries.length);}
      q(this.api.purge,'[data-recovery-items]').replaceChildren(...entries.map(entry=>{const row=document.createElement('li');row.textContent=entry.name+(permanent?'':entry.is_original?' · bundled original':' · saved board');return row;}));
      this.api.show(this.api.purge);q(this.api.purge,'[data-close]').focus();
    });
  }
  restoreBulkSelection() {
    if(!this.bulkCapture||this.bulkCapture.command==='purge_selected'||this.api.client.unresolved)return;
    const capture=this.bulkCapture;
    return this.api.run(this.api.purge,async valid=>{
      const result=await this.api.mutation('restore_selected',{identities:capture.entries.map(entry=>entry.id),generation:capture.generation},valid);
      this.bulkCapture=null;
      await this.api.finishBulkRecovery(result,valid,capture);this.api.purge.close();
    });
  }
  async finishBulkRecovery(result,valid,capture=null) {
    q(this.api.library,'[data-status]').textContent='';
    try{await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid);}
    catch{valid();q(this.api.library,'[data-error]').textContent='Restore committed, but the display refresh could not finish. Refresh Library; do not repeat the restore.';}
  }
  purgeBulkSelection() {
    if(this.bulkCapture?.command!=='purge_selected'||this.api.client.unresolved)return;
    const capture=this.bulkCapture;
    return this.api.run(this.api.purge,async valid=>{
      const result=await this.api.mutation('purge_selected',{identities:capture.entries.map(entry=>entry.id),generation:capture.generation},valid);
      this.bulkCapture=null;await this.api.finishBulkPurge(result,valid,capture);this.api.purge.close();
    });
  }
  async finishBulkPurge(result,valid,capture=null) {
    if(capture){const purged=new Set(capture.entries.map(entry=>entry.id));this.api.undo=(this.api.undo||[]).filter(entry=>!purged.has(entry.id));}
    q(this.api.library,'[data-status]').textContent=`Permanently deleted ${result.affected} boards. Nothing was published.`;
    try{await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid);}
    catch{valid();q(this.api.library,'[data-error]').textContent='Deletion committed, but the display refresh could not finish. Refresh Library; do not repeat the deletion.';}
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
    this.bulkCapture=null;this.purgeMode=command;this.purgeTarget=item;this.confirmGeneration=generation;
    const restore=command==='restore',title=restore?BOARD_LABELS.RestoreOriginalHeading:BOARD_LABELS.DeleteManageItemsConfirmationTitle;this.api.purge.setAttribute('aria-label',title);q(this.api.purge,'h2').textContent=title;const submit=q(this.api.purge,'[data-submit]');submit.textContent=restore?BOARD_LABELS.RestoreOriginalAction:BOARD_LABELS.DeleteTitleCase;submit.classList.toggle('primary',restore);q(this.api.purge,'p').textContent=restore?BOARD_LABELS.RestoreOriginalHelp:permanentBoardDeletePrompt(1);
    const row=document.createElement('li');row.textContent=item.name;q(this.api.purge,'[data-recovery-items]').replaceChildren(row);
    this.api.show(this.api.purge);q(this.api.purge,'[data-close]').focus();
  }
  confirmItemAction() {
    if(this.api.working||this.api.client.unresolved||!this.purgeTarget||!['restore','purge'].includes(this.purgeMode))return;
    const item=this.purgeTarget,action=this.api.libraryItemCommand(this.purgeMode,item,this.confirmGeneration),capture=Object.freeze({id:item.id,name:item.name,is_original:item.is_original===true,command:action.command});
    return this.api.run(this.api.purge,async valid=>{this.deletedActionCapture=capture;const result=await this.api.mutation(action.command,action.args,valid);await this.api.finishDeletedAction(capture,result,valid);this.deletedActionCapture=null;this.api.purge.close();});
  }
  async finishDeletedAction(capture,result,valid) {
    const restore=['restore','restore_original'].includes(capture.command);
    if(!restore)this.api.undo=(this.api.undo||[]).filter(entry=>entry.id!==capture.id);
    q(this.api.library,'[data-status]').textContent=restore?'':'Permanently deleted: '+capture.name+'. Nothing was published.';this.api.clearSelection();
    try{
      await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid);const list=q(this.api.library,'[data-items]');list.tabIndex=-1;this.api.focusAfterElement=list;
    }catch{valid();q(this.api.library,'[data-error]').textContent=(restore?'Restore':'Deletion')+' committed, but the display refresh could not finish. Refresh Library; do not repeat the action.';}
  }
  async confirmRecovered(dialog,result,valid) {
    const deleted=this.deletedActionCapture,descriptor=this.api.client.pending.descriptor;
    if(deleted&&deleted.command===descriptor.command&&deleted.id===descriptor.arguments?.identity&&this.api.library.open){this.api.recordResult(descriptor.command,result);await this.api.finishDeletedAction(deleted,result,valid);this.deletedActionCapture=null;if(this.api.purge.open)this.api.purge.close();return;}
    if(this.api.client.pending.descriptor.command==='delete_selected'&&this.api.library.open){this.api.recordResult('delete_selected',result);this.bulkCapture=null;await this.api.finishBulkDeletion(result,valid);if(this.api.purge.open)this.api.purge.close();return;}
    if(this.api.client.pending.descriptor.command==='edit'&&this.api.library.open){this.api.recordResult('edit',result);this.api.closeInlineSaved(false);await this.api.finishSavedEdit(result,valid);return;}
    const command=this.api.client.pending.descriptor.command;this.api.recordResult(command,result);if(command==='add_category'&&this.api.categoryCreate?.open){await this.api.finishCategoryCreation(result,valid);return;}q(dialog,'[data-status]').textContent=['restore','restore_original','restore_selected'].includes(command)?'':'Original operation committed.';if(['create','copy','overwrite','replace_original'].includes(command)&&this.api.save.open){this.api.saved();return;}if(this.api.library.open){if(command==='purge_selected'){const capture=this.bulkCapture?.command==='purge_selected'?this.bulkCapture:{entries:this.api.client.pending.descriptor.arguments.identities.map(id=>({id}))};this.bulkCapture=null;await this.api.finishBulkPurge(result,valid,capture);if(this.api.purge.open)this.api.purge.close();return;}if(command==='restore_selected'){const capture=this.bulkCapture;this.bulkCapture=null;await this.api.finishBulkRecovery(result,valid,capture);if(this.api.purge.open)this.api.purge.close();return;}if(['rename_category','delete_category'].includes(command))await this.api.refreshCategory(valid);else{if(['add_category','reorder_categories','move_to_new_category','move_graphic_to_new_category','restore_original'].includes(command))await this.api.categories(this.api.library,null,valid);await this.api.items(null,valid);}if([this.api.edit,this.api.purge,this.api.categoryCreate,this.api.categoryEdit,this.api.categoryDelete].includes(dialog))dialog.close();}}}
