import {RotationDraftReview} from './rotation-draft-review.js';
import {validateMessage} from './editor.js';
import {measureLibraryWork} from './library-timing.js';
import {RotationHistoryTransfer} from './rotation-history-transfer.js';
import {validateOccurrencePresentation} from './rotation-preview-reader.js';
import {RotationBrowser} from './rotation-browser.js';
import {RotationCategories} from './rotation-categories.js';
import {RotationDraftRefresh} from './rotation-draft-refresh.js';
import {ROTATION_LABELS} from './board-labels.js';
import {UI_LABELS} from './board-labels.js';
import {libraryDragPreview} from './library-layout.js';
import {RotationNavigation} from './rotation-navigation.js';
import {publicationControls} from './publication-controls.js';
import {RotationCarousel,rotationTransition,rotationStepper,validateRotation} from './rotation-components.js';
import {scheduleId} from './schedule-panel.js';
import {dialogChrome} from './dialog-chrome.js';
import {readPresentedRotations,rotationMetadataPages,rotationCategoryOptions} from './rotation-metadata.js';
import {rotationCategoryOrder} from './rotation-category-order.js';
import {RotationTargetPreview} from './rotation-target-preview.js';
import {RotationComposerLayout} from './rotation-composer-layout.js';
import {libraryError} from './library-client.js';
import {MAX_LIBRARY_READ_RETRIES,waitForLibraryRetryDelay} from './library-navigation.js';
import {canEditLocalLibraryDraft,canReadLibraryPresentation,libraryReadFailure,libraryWriteBlocked,recordReadCurrent} from './record-read-scope.js';
import {onlyLibraryMovesSince} from './library-move-projection.js';
import {LIBRARY_EXPANDER_ICON} from './library-icons.js';
import {boardFeedback} from './board-feedback.js';
import {savedFeedback} from './dialog-chrome.js';
import {ROTATION_BLANK_ID,ROTATION_COLOR_FIELD_ID} from './rotation-blank-source.js';
const q=(root,selector)=>root.querySelector(selector);
const rotationControl=(editor,selector)=>editor.host.querySelector(selector)||editor.layout?.footer.querySelector(selector)||editor.notice?.querySelector(selector);
const uid=()=>scheduleId();

// A presentation draft borrowing Library's authenticated writer, source controls and lifecycle.
// Playback belongs to the server. No draft/permit/message is persisted or replayed.
export class RotationEditor{
  constructor(owner){
    this.owner=owner;this.entries=[];this.epoch=0;this.active=false;this.saved=null;this.pending=null;this.scope=uid();
    const root=owner.library;this.tab=document.createElement('button');this.tab.textContent=ROTATION_LABELS.RotationTab;this.tab.type='button';q(root,'.library-tabs').insertBefore(this.tab,q(root,'[data-view="graphics"]').nextSibling);
    this.tab.setAttribute('role','tab');
    this.tab.dataset.rotationTab='';
    this.host=document.createElement('section');this.host.hidden=true;this.host.dataset.rotationEditor='';
    this.host.innerHTML='<div data-rotation-items></div><div class="rotation-actions"><button data-add>add selected board</button><button data-left>move left</button><button data-right>move right</button><button data-remove>remove</button></div><div data-transition></div><div class="rotation-actions"><label>Frequency (minutes)<select data-frequency></select></label><label>Duration (minutes)<input data-duration type="number" min="10" max="240" step="5" value="20"></label><label>Name<input data-name aria-label="Rotation name" maxlength="80"></label><label>Category<select data-rotation-category aria-label="Rotation category"></select></label><button data-save>save rotation</button><button data-new>new rotation</button><button data-rotation-delete>delete rotation</button></div><div class="rotation-publication" data-publication></div><div class="rotation-actions"><button data-original hidden>check original</button><button data-acknowledge hidden>acknowledge uncertainty</button></div><p data-rotation-status role="status"></p>';
    q(root,'.library-content').append(this.host);
    rotationControl(this,'[data-publication]').innerHTML=publicationControls({now:'data-mode-now',schedule:'data-schedule',send:'data-now',help:'data-publish-help'});
    rotationControl(this,'[data-mode-now]').onclick=()=>this.setPublicationMode(false);
    rotationControl(this,'[data-name]').oninput=()=>this.sync();
    this.target=document.createElement('select');this.target.setAttribute('aria-label','Publish to board');const targetLabel=document.createElement('label');targetLabel.textContent='Board';targetLabel.append(this.target);rotationControl(this,'[data-now]').before(targetLabel);
    this.target.onchange=()=>this.selectNativeTarget();
    this.carousel=new RotationCarousel(rotationControl(this,'[data-rotation-items]'),(element,message)=>owner.board(element,message),id=>{this.selected=id;this.transition.show(this.entries.find(entry=>entry.id===id)?.transition);this.render();});
    this.transition=rotationTransition(rotationControl(this,'[data-transition]'),value=>{const entry=this.entries.find(row=>row.id===this.selected);if(entry)entry.transition=value;},choice=>owner.workspace.transitionContent(choice));
    rotationControl(this,'[data-frequency]').replaceChildren(...[2,...Array.from({length:12},(_,i)=>(i+1)*5)].map(value=>new Option(String(value),String(value))));rotationControl(this,'[data-frequency]').value='5';
    const frequency=document.createElement('input');frequency.type='number';frequency.min='2';frequency.max='60';frequency.step='5';frequency.value='5';frequency.dataset.frequency='';frequency.setAttribute('aria-label','rotation frequency');rotationControl(this,'[data-frequency]').replaceWith(frequency);rotationStepper(frequency,[2,...Array.from({length:12},(_,i)=>(i+1)*5)]);rotationStepper(rotationControl(this,'[data-duration]'));
    this.tab.onclick=()=>{if(!this.owner.queueSavedMoveTab?.(this.tab,valid=>this.open(valid)))return this.open();};rotationControl(this,'[data-add]').onclick=()=>this.add();
    for(const [selector,action] of [['left',()=>this.move(-1)],['right',()=>this.move(1)],['remove',()=>this.remove()],['new',()=>this.resetDraft()],['save',()=>this.save()],['delete',()=>this.delete()],['now',()=>this.publishFromFooter()],['schedule',()=>this.setPublicationMode(true)],['original',()=>this.original()],['acknowledge',()=>this.acknowledge()]])rotationControl(this,selector==='delete'?'[data-rotation-delete]':'[data-'+selector+']').onclick=action;
    root.addEventListener('dragstart',event=>this.startSourceDrag(event),true);
    root.addEventListener('close',()=>this.libraryClosed());
    this.savedSelect=document.createElement('select');this.savedSelect.setAttribute('aria-label','Saved rotations');this.savedSelect.size=5;this.savedSelect.onchange=()=>this.selectSaved();this.savedSelect.ondblclick=()=>this.load();
    q(root,'[data-category-rail]').after(this.savedSelect);this.savedSelect.hidden=true;
    const rail=q(root,'.category-sidebar'),boards=document.createElement('details'),rotations=document.createElement('details'),boardsTitle=document.createElement('summary'),rotationsTitle=document.createElement('summary');
    for(const [header,text] of [[boardsTitle,'Boards'],[rotationsTitle,'Rotations']]){header.innerHTML=LIBRARY_EXPANDER_ICON;const label=document.createElement('span');label.textContent=text;header.append(label);}boards.append(boardsTitle,...[...rail.children].filter(child=>child!==this.savedSelect));rotations.append(rotationsTitle,this.savedSelect);const divider=document.createElement('hr');divider.className='rotation-navigation-divider';rail.append(boards,divider,rotations);boards.open=true;this.boardsNav=boards;this.rotationsNav=rotations;this.navigationDivider=divider;
    const folders=document.createElement('nav');rotationsTitle.after(folders);this.navigation=new RotationNavigation(folders,this.savedSelect,()=>this.categorySelected(),{order:rotationCategoryOrder(owner.workspace)});
    const browser=document.createElement('section');q(root,'.library-content').append(browser);this.browser=new RotationBrowser(this,browser);
    boardsTitle.onclick=event=>{event.preventDefault();this.chooseNavigation(boards.open?'rotations':'boards');};rotationsTitle.onclick=event=>{event.preventDefault();this.chooseNavigation(rotations.open?'boards':'rotations');};
    this.draftReview=new RotationDraftReview(this);this.targetPreview=new RotationTargetPreview(this);this.layout=new RotationComposerLayout(this);this.markDraftClean();
    this.categories=new RotationCategories(this,rotations);
    const notice=document.createElement('div'),status=rotationControl(this,'[data-rotation-status]');
    this.notice=notice;notice.className='rotation-notice';notice.hidden=true;
    status.setAttribute('aria-atomic','true');
    const original=rotationControl(this,'[data-original]'),acknowledge=rotationControl(this,'[data-acknowledge]');
    original.textContent=ROTATION_LABELS.CheckOriginal;
    acknowledge.textContent=ROTATION_LABELS.AcknowledgeUncertainty;
    notice.append(status,original.parentElement);
    (owner.recoverySurface?.host||q(root,'.library-content')).append(notice);
    this.draftRefresh=new RotationDraftRefresh(this);this.refreshNotice=document.createElement('p');this.refreshNotice.className='text-secondary rotation-refresh-notice';this.refreshNotice.textContent=ROTATION_LABELS.RefreshingLibrary;this.refreshNotice.setAttribute('role','status');this.refreshNotice.hidden=true;q(root,'.library-content').append(this.refreshNotice);
  }
  async selectNativeTarget(){
    const owner=this.owner;
    if(!canReadLibraryPresentation(owner))return;
    const epoch=this.epoch,selection=this.target.value;
    const current=recordReadCurrent(owner,owner.library,()=>this.active&&this.epoch===epoch&&this.target.value===selection);
    const selectionIntent={};
    this.targetPreview.selecting=selectionIntent;
    try{
      if(libraryWriteBlocked(owner)){
        const check=()=>{if(!current())throw libraryError('owned_cancelled');};
        await this.targetPreview.select(check);
        check();
        this.sync();
      }else await this.run(async check=>{
        await this.targetPreview.select(check);
        check();
        await this.discoverPending(check);
        this.sync();
      });
    }catch(error){
      if(current())owner.reportLibraryReadFailure?.(error,'rotation-target');
    }finally{
      if(this.targetPreview.selecting===selectionIntent){
        this.targetPreview.selecting=false;
        this.targetPreview.update();
      }
    }
  }
  canDragSource(row){
    const owner=this.owner,id=row?.dataset.item;
    return Boolean(id&&id!==ROTATION_COLOR_FIELD_ID
      &&this.active&&this.boardsNav.open&&!this.host.hidden&&!this.opening
      &&owner.library.open&&owner.workspace.isConnected&&owner.galleryReady&&!row.disabled
      &&!owner.working&&!owner.client.unresolved&&!owner.isCarouselMutationPending?.(id)
      &&owner.pageEntries.some(entry=>entry.id===id));
  }
  startSourceDrag(event){
    const row=event.target.closest('[data-item]');
    if(!event.dataTransfer||!this.canDragSource(row))return false;
    // The Library's move gesture clears its transfer. A rotation instead owns a
    // copy gesture; stop propagation before that sibling owner can consume it.
    event.stopPropagation();event.dataTransfer.clearData();event.dataTransfer.setData('text/vestahome-board',row.dataset.item);event.dataTransfer.effectAllowed='copy';
    this.layout?.clearDrag();this.dragSource=row.dataset.item;this.dragPreview?.();this.dragPreview=libraryDragPreview(row,event);return true;
  }
  chooseNavigation(section){
    if(!this.active||!['boards','rotations'].includes(section))return;
    if(this.owner.working){
      if(this.owner.canBrowseSavedMove){
        const opened=this.showNavigation(section);
        if(section==='boards')this.owner.scheduleSavedMovePresentation?.(this.owner.savedMoveBrowsing);
        return opened;
      }
      const epoch=this.epoch,header=(section==='rotations'?this.rotationsNav:this.boardsNav).querySelector?.('summary');
      this.owner.queueSavedMoveTab?.(header,async check=>{
        if(!this.active||this.epoch!==epoch)return;
        check?.();
        return this.showNavigation(section,check);
      });
      return;
    }
    if(this.owner.client.unresolved)return;
    return this.showNavigation(section);
  }
  showNavigation(section,check){
    const refreshCatalog=section==='rotations'&&this.owner.pageScope?.generation!==undefined
      &&(!this.navigation.loaded||this.navigation.generation!==this.owner.pageScope.generation);
    if(this.boardsNav.open!==(section==='boards')){
      this.owner.clearSelection();
      this.savedSelect.value='';
    }
    this.boardsNav.open=section==='boards';this.rotationsNav.open=section==='rotations';this.categories?.cancel(false);
    if(section==='boards'){this.rotationBrowseRead?.abort();this.browser.clear();}
    // The shared Board rail also depends on which expander is visible.
    this.owner.syncBoardCategoryNavigation?.();
    this.owner.paintPeerBoardCounts?.();
    this.sync();
    if(section==='boards'&&this.boardPickerRefreshPending&&!this.owner.working){
      return this.run(valid=>this.owner.navigateLibraryItems(valid),{readOnly:true});
    }
    if(section==='rotations'){
      if(check){void this.refreshRotationBrowse();return;}
      if(refreshCatalog)return this.refreshRotationBrowse();
      return this.browse({metadataFirst:true});
    }
  }
  retryRotationBrowse(){
    const prior=this.rotationBrowseRead?.task;
    const epoch=this.epoch;
    if(prior)void prior.then(()=>{if(this.epoch===epoch)this.refreshRotationBrowse(true);});
    else this.refreshRotationBrowse(true);
  }
  async retainBrowseAfterBoardMoves(policy,check){
    const nav=this.navigation,prior=this.browser.verified;
    if(!this.active||!this.rotationsNav.open||!this.browser.authorized()
      ||this.browser.displayed?.generation!==nav.generation||this.browser.previewRead
      ||prior.collection!==policy.collection||prior.policyRevision!==policy.policy_revision)return false;
    const epoch=this.epoch,category=nav.selected;
    let items;
    try{
      if(onlyLibraryMovesSince(policy,'boards',prior.generation))
        items={generation:policy.generation,moveFloors:policy.move_floors};
      else [,items]=await readPresentedRotations(this.owner.client,check,policy);
    }
    catch(error){
      check();
      if(['stale_page','stale_generation','library_busy'].includes(error.code))return false;
      throw error;
    }
    check();
    if(!this.active||!this.rotationsNav.open||epoch!==this.epoch||category!==nav.selected
      ||this.browser.verified!==prior||this.browser.previewRead)throw libraryError('owned_cancelled');
    if(BigInt(items.generation)<BigInt(policy.generation))throw libraryError('stale_page');
    if(items.generation===prior.generation)return Boolean(this.boardPickerRefreshPending);
    if(!onlyLibraryMovesSince({generation:items.generation,move_floors:items.moveFloors},'boards',prior.generation))return false;
    // The server proved that every intervening commit only moved a Board.
    // Advance the admitted catalog without retiring its previews or controls.
    const next={...prior,generation:items.generation};
    nav.generation=items.generation;
    this.browser.verified=this.browser.displayed=next;
    this.boardPickerRefreshPending=true;
    return true;
  }
  refreshRotationBrowse(delayed=false){
    const owner=this.owner,authority=owner.pageScope?.authority,epoch=this.epoch,session=owner.librarySession;
    if(!authority||!this.active||!this.rotationsNav.open)return;
    if(this.rotationBrowseRead&&!this.rotationBrowseRead.signal.aborted)return this.rotationBrowseRead.task;
    const read=new AbortController();this.rotationBrowseRead=read;
    const current=recordReadCurrent(owner,owner.library,()=>!read.signal.aborted&&this.active
      &&this.rotationsNav.open&&this.epoch===epoch&&session===owner.librarySession);
    const check=()=>{if(!current())throw libraryError('owned_cancelled');};
    read.task=(async()=>{
      for(let attempt=0;current();attempt++){
        if(attempt||delayed){await waitForLibraryRetryDelay(attempt||1,read.signal);if(!current())return;}
        try{
          const policy=await owner.client.ownedPolicy(false,check);check();
          if(policy.collection!==authority.collection||policy.policy_revision!==authority.policy_revision)
            throw libraryError('connected_unauthorized');
          if(await this.retainBrowseAfterBoardMoves(policy,check))return;
          await this.refreshRotations(check,policy,{browseOnly:true});
          check();
          this.browser.stageObservedRows();
          return this.browse({reset:false,retainVerified:true,metadataFirst:true});
        }catch(error){
          if(!current()||error.code==='owned_cancelled')return;
          if(libraryReadFailure(error.code)!=='retry'||attempt>=MAX_LIBRARY_READ_RETRIES){
            owner.reportLibraryReadFailure?.(error,'rotation-browse');
            return;
          }
        }
      }
    })().finally(()=>{if(this.rotationBrowseRead===read)this.rotationBrowseRead=null;});
    return read.task;
  }
  async run(action,options){const epoch=this.epoch;return this.owner.run(this.owner.library,async valid=>{const check=()=>{valid();if(epoch!==this.epoch||!this.active)throw Object.assign(new Error('Rotation view changed.'),{code:'owned_cancelled'});};check();await action(check);},options);}
  browse(options){return this.browser.browse(options);}
  async request(op,args={},policy=null,check=null){policy??=await this.owner.client.ownedPolicy(false,check);if(this.pending&&this.pending.collection!==policy.collection)throw new Error('The original publication belongs to another collection.');const request={version:2,op,collection:policy.collection,...args};return check?this.owner.client.readRequest(request,check):this.owner.client.transport('request',request);}
  async refreshSources(check,reason='mutation-fallback'){
    await this.owner.items(null,check,0,{reason});check();
  }
  async refreshRotations(check,policy,{browseOnly=false}={}){
    const clean=this.draftSnapshot()===this.cleanDraft;
    const selectedCategory=rotationControl(this,'[data-rotation-category]').value;
    const request=(op,args)=>this.request(op,args,policy);
    if(this.pending&&this.pending.collection!==policy.collection)throw libraryError('connected_unauthorized');
    const [categories,items]=browseOnly?await readPresentedRotations(this.owner.client,check,policy):await Promise.all([
      rotationMetadataPages(request,check,'rotation_categories'),
      rotationMetadataPages(request,check,'rotation_items',{tags:[],match_all:false,trashed:false})
    ]);check();
    if(!browseOnly&&(categories.generation!==policy.generation||items.generation!==policy.generation))
      throw libraryError('stale_page');
    if(browseOnly){
      const after=await this.owner.client.ownedPolicy(false,check);check();
      if(after.collection!==policy.collection||after.policy_revision!==policy.policy_revision)
        throw libraryError('connected_unauthorized');
    }
    const options=rotationCategoryOptions(categories.entries);
    const scope={collection:policy.collection,generation:items.generation,policyRevision:policy.policy_revision};
    const rows=browseOnly?this.owner.projectMovingRotations?.(items.entries,scope)??items.entries:items.entries;
    this.navigation.moveFloors=browseOnly?items.moveFloors:null;
    this.navigation.update(categories.entries,rows,scope);this.applyCategoryOrder(false);
    const category=options.some(row=>row.id===selectedCategory)?selectedCategory:this.saved?.category_id;if(options.some(row=>row.id===category))rotationControl(this,'[data-rotation-category]').value=category;
    if(clean)this.markDraftClean();
    this.sync();
    if(!browseOnly&&this.active&&this.rotationsNav.open)await this.browser.read(check,{reset:false});
    return items.generation;
  }
  applyCategoryOrder(refreshNavigation=true){
    if(refreshNavigation)this.navigation.applyOrder();
    const selector=rotationControl(this,'[data-rotation-category]'),selected=selector.value;
    const options=this.navigation.options;
    if(selector.options.length===options.length&&options.every((row,index)=>selector.options[index].value===row.id&&selector.options[index].text===row.label))return;
    selector.replaceChildren(...options.map(row=>new Option(row.label,row.id)));
    if(this.navigation.options.some(row=>row.id===selected))selector.value=selected;
  }
  async open(valid=null){
    if((!valid&&this.owner.working)||(this.owner.client.unresolved&&!this.owner.savedMoveExecuting)||!this.owner.client.owned)return;
    valid?.();
    const switching=this.owner.view!=='graphics'||Boolean(valid);
    this.boardPickerRefreshPending=false;
    this.opening=true;this.active=true;this.refreshPending=true;this.refreshRetained=false;this.epoch++;const epoch=this.epoch;this.boardsNav.open=true;this.rotationsNav.open=false;this.render();
    try{
    this.owner.advanced?.leave();
    if(switching){
      if(valid)await this.owner.loadLibraryView('graphics',valid,{keepRotation:true});
      else await this.owner.switchLibraryView('graphics',{keepRotation:true});
    }
    if(epoch!==this.epoch||!this.active)return;
    const load=async check=>{
      try{
      // Tab navigation reads native metadata only. Execution activation belongs
      // to the user's Publish/Schedule action, never opening a browse surface.
      if(!switching)await this.refreshSources(check,'navigation');
      }catch(error){if(epoch===this.epoch)this.close();throw error;}
    };
    if(valid)await load(valid);
    else await this.run(load);
    }finally{if(epoch===this.epoch){this.opening=false;this.render();}}
    if(epoch===this.epoch&&this.active){
      const current=recordReadCurrent(this.owner,this.owner.library,()=>epoch===this.epoch&&this.active);
      const check=()=>{if(!current())throw libraryError('owned_cancelled');};
      this.targetPreview.populate(this.target.value);
      this.targetRead=this.targetPreview.refreshTargets(check).then(()=>{
        if(current()){this.targetPreview.populate(this.target.value);this.sync();}
      }).catch(()=>{/* Optional target reads leave the Library available. */});
    }
  }
  close(){this.rotationBrowseRead?.abort();this.layout?.close?.();this.dragPreview?.();this.dragPreview=null;this.opening=false;this.active=false;this.refreshPending=false;this.refreshRetained=false;this.epoch++;const reviews=new Set([...(this.reviewDialogs||[]),this.reviewDialog]);this.reviewDialog=null;this.reviewDialogs?.clear();for(const review of reviews)review?.close();this.categories?.cancel(false);this.browser?.clear();this.savedSelect.replaceChildren();this.target.replaceChildren();this.sync();}
  libraryClosed(){if(this.owner.library.open)return;this.close();this.resetDraft(true);}
  sync(){return measureLibraryWork('rotation-controls',()=>this.syncControls());}
  syncControls(){
    const sections=this.active;
    if(!sections&&this.boardsNav){this.boardsNav.open=true;this.rotationsNav.open=false;}
    if(this.active&&this.boardsNav&&!this.boardsNav.open&&!this.rotationsNav.open)this.boardsNav.open=true;
    if(!this.active&&this.boardsNav)this.boardsNav.open=true;
    const summary=this.boardsNav?.querySelector?.('summary');if(summary)summary.hidden=!sections;
    const browsing=this.active&&this.rotationsNav.open;
    if(this.notice)this.notice.hidden=!this.active;
    this.owner.library.dataset.rotationActive=String(this.active);
    this.owner.library.dataset.rotationBrowsing=String(browsing);
    this.tab.hidden=!this.owner.client.owned;
    this.owner.library.dataset.rotationOpening=String(Boolean(this.opening));
    const hideRefreshing=!this.opening&&!!this.refreshPending&&!this.refreshRetained;
    const browseCatalog=this.canBrowseRetainedCatalog();
    this.host.inert=Boolean(this.opening);
    this.host.hidden=!this.active||browsing||hideRefreshing;this.savedSelect.hidden=true;if(this.browser)this.browser.host.hidden=!browsing||hideRefreshing&&!browseCatalog;if(this.refreshNotice)this.refreshNotice.hidden=!this.active||!this.refreshPending||!!this.refreshRetained||browsing&&browseCatalog;this.tab.setAttribute('aria-pressed',String(this.active));
    if(this.active&&this.owner.view==='graphics')
      for(const row of this.owner.library.querySelectorAll('[data-item]')){
        const draggable=this.canDragSource(row);
        if(row.draggable!==draggable)row.draggable=draggable;
      }
    this.tab.setAttribute('aria-selected',String(this.active));
    for(const button of this.owner.library.querySelectorAll('[data-view]'))button.setAttribute('aria-pressed',String(!this.active&&button.dataset.view===this.owner.view));
    this.owner.tabNavigation?.sync();
    if(this.owner.graphicColors)this.owner.graphicColors.hidden=this.active&&this.owner.graphicColors.style.visibility==='hidden';
    if(this.rotationsNav)this.rotationsNav.hidden=!sections;
    if(this.navigationDivider)this.navigationDivider.hidden=!sections;
    q(this.owner.library,'.library-detail').hidden=this.active;
    if(this.active)for(const button of this.owner.library.querySelectorAll('footer [data-load],footer [data-delete],footer [data-owned-copy]'))button.hidden=true;
    const refreshing=!!this.refreshPending;
    if(!browsing||!this.layout){
      const publishDisabled=libraryWriteBlocked(this.owner)||refreshing||!!this.pending||this.entries.length<2||!this.target.value;
      for(const selector of ['now','schedule']){
        const button=rotationControl(this,'[data-'+selector+']');
        if(button.disabled!==publishDisabled)button.disabled=publishDisabled;
      }
    }
    rotationControl(this,'[data-original]').hidden=rotationControl(this,'[data-acknowledge]').hidden=!this.pending;
    const blocked=libraryWriteBlocked(this.owner);
    const retainControls=refreshing&&this.refreshRetained&&!this.opening;
    for(const control of this.host.querySelectorAll('input,select,button:not([data-now]):not([data-schedule])')){
      // Layout, navigation and recovery own these controls and apply their rules below.
      if(control===this.target||control.matches?.('[data-save],[data-rotation-delete],[data-left],[data-right],[data-remove],[data-original],[data-acknowledge]'))continue;
      const disabled=blocked||refreshing;
      if(control.disabled!==disabled)control.disabled=disabled;
    }
    const targetDisabled=!canReadLibraryPresentation(this.owner)||refreshing&&!retainControls;
    if(!browsing&&this.target.disabled!==targetDisabled)this.target.disabled=targetDisabled;
    this.navigation?.sync(!canReadLibraryPresentation(this.owner)||refreshing&&!retainControls&&!browseCatalog);
    this.browser?.sync({layout:false});
    this.categories?.sync();
    this.layout?.sync();this.targetPreview?.update();
    rotationControl(this,'[data-save]').disabled=blocked||refreshing||this.entries.length<2;
    rotationControl(this,'[data-rotation-delete]').disabled=blocked||refreshing||!this.saved||!!this.showDeleted;
    const localBlocked=this.localDraftBlocked;
    for(const control of this.host.querySelectorAll('[data-left],[data-right],[data-remove]'))control.disabled=localBlocked||!this.selected;
    this.transition?.setDisabled(!this.active||localBlocked||!this.selected);
    this.carousel?.setDisabled(localBlocked);
    if(this.pending)for(const selector of ['original','acknowledge'])rotationControl(this,'[data-'+selector+']').disabled=this.owner.working;
    this.owner.recoverySurface?.sync();
  }
  definition(){return validateRotation({version:1,frequency_minutes:Number(this.layout?.draftTiming?.frequency??rotationControl(this,'[data-frequency]').value),duration_minutes:Number(this.layout?.draftTiming?.duration??rotationControl(this,'[data-duration]').value),entries:this.entries.map(({name,...entry})=>entry)},this.owner.workspace.values);}
  publishFromFooter(){
    const browsing=this.rotationsNav?.open,capture=browsing?this.browser.records.get(this.savedSelect.value):null;
    if(browsing&&(!capture||!this.browser.current(capture)||!capture.available))return;
    return this.scheduleMode?this.schedule(capture):this.publish(capture);
  }
  async add(identity=this.owner.selected?.id){
    if(!this.active||!identity||identity===ROTATION_COLOR_FIELD_ID)return;if(this.entries.length>=120){rotationControl(this,'[data-rotation-status]').textContent=ROTATION_LABELS.RotationLimit;return;}
    await this.run(async check=>{
      const selected=this.owner.selected?.id===identity?this.owner.selected:null;
      const source=selected||this.owner.pageEntries?.find(row=>row.id===identity);
      const item=identity===ROTATION_BLANK_ID?await this.owner.client.rotationBlankSource():await this.owner.client.get(identity,source?.is_original?'get_original':'get');check();
      const message=selected?.message??item.message;validateRotation({version:1,frequency_minutes:5,duration_minutes:20,entries:[{id:uid(),board:identity,message,transition:null}]},this.owner.workspace.values);
      const entry={id:uid(),board:identity,message:structuredClone(message),transition:null,name:item.name};validateRotation({...this.definition(),entries:[...this.entries.map(({name,...value})=>value),entry].map(({name,...value})=>value)},this.owner.workspace.values);this.entries.push(entry);const matched=JSON.stringify(message)===JSON.stringify(item.message);(this.occurrencePresentation??=new Map()).set(entry.id,{id:entry.id,board:identity,private:matched&&(item.ownership?.private===true||item.private===true),synced:true,last_saver:matched?item.last_saver??null:null});this.selected=entry.id;this.render();
      this.owner.focusAfterElement=[...this.carousel.host.querySelectorAll('[data-occurrence]')].find(row=>row.dataset.occurrence===entry.id);
    });
  }
  move(delta){this.moveOccurrence(this.selected,delta);}
  get localDraftBlocked(){
    return !canEditLocalLibraryDraft(this.owner,!this.pending&&!this.opening&&(!this.refreshPending||this.refreshRetained));
  }
  moveOccurrence(identity,delta){if(this.localDraftBlocked)return;const index=this.entries.findIndex(row=>row.id===identity),next=index+delta;if(index<0||next<0||next>=this.entries.length)return;[this.entries[index],this.entries[next]]=[this.entries[next],this.entries[index]];this.render();}
  remove(){this.removeOccurrence(this.selected);}
  removeOccurrence(identity){if(this.localDraftBlocked)return;this.entries=this.entries.filter(row=>row.id!==identity);this.occurrencePresentation?.delete(identity);if(this.selected===identity)this.selected=this.entries[0]?.id;this.render();}
  invalidate(){this.close();this.resetDraft(true);this.navigation?.clear();}
  resetDraft(force=false){if(this.localDraftBlocked&&!force)return;this.layout?.restoreDraftTiming();this.entries=[];this.occurrencePresentation=new Map();this.saved=null;this.selected=null;this.savedSelect.value='';rotationControl(this,'[data-name]').value='';rotationControl(this,'[data-frequency]').value='5';rotationControl(this,'[data-duration]').value='20';rotationControl(this,'[data-rotation-status]').textContent='';this.markDraftClean?.();this.render();}
  adoptOccurrencePresentation(value){validateOccurrencePresentation(value,()=>new Error('Rotation Library changed.'));this.occurrencePresentation=new Map((value.occurrences??value.definition.entries.map(entry=>({id:entry.id,board:entry.board,private:false,synced:true,last_saver:value.savers?.get(entry.id)??null}))).map(row=>[row.id,structuredClone(row)]));}
  render(){this.carousel.render(this.entries,this.selected,{synced:true,occurrences:this.entries.map(entry=>this.occurrencePresentation?.get(entry.id)??null)});this.transition.show(this.entries.find(row=>row.id===this.selected)?.transition);this.sync();}
  draftSnapshot(){return JSON.stringify({name:rotationControl(this,'[data-name]').value,category:rotationControl(this,'[data-rotation-category]').value,frequency:this.layout?.draftTiming?.frequency??rotationControl(this,'[data-frequency]').value,duration:this.layout?.draftTiming?.duration??rotationControl(this,'[data-duration]').value,entries:this.entries.map(({name,...entry})=>entry)});}
  selectSaved(){
    // Browse selection updates its rows and footer without reapplying the
    // editor's expander defaults or moving focus to the category rail.
    if(this.active&&this.rotationsNav.open)this.browser.sync();
  }
  canBrowseRetainedCatalog(){
    const authority=this.owner.pageScope?.authority,nav=this.navigation;
    return Boolean(this.owner.canBrowseSavedMove&&this.active&&this.rotationsNav.open&&nav?.loaded&&authority
      &&nav.collection===authority.collection&&nav.policyRevision===authority.policy_revision);
  }
  categorySelected(){if(this.browser&&this.active&&this.rotationsNav.open&&canReadLibraryPresentation(this.owner))return this.browse({metadataFirst:true});}
  markDraftClean(){this.cleanDraft=this.draftSnapshot();}
  async save(){
    if(this.owner.working||this.owner.client.unresolved||this.entries.length<2)return;
    await this.run(async check=>{
      const saved=await this.draftReview.save(check,{refresh:true});
      if(!saved||saved.projected)return;
      check();
      try{await this.refreshSources(check);}
      catch{
        check();
        q(this.owner.library,'[data-error]').textContent='Rotation saved, but the Library could not refresh. Refresh Library to see it.';
      }
    });
  }
  async applySavedRotationDelta(result,{categories,items,categoryScope,args},check){
    const owner=this.owner,delta=result.delta,scope=owner.pageScope,rail=owner.categoryPage;
    const savedState=this.saved, blank=owner.rotationBlank, navigation=this.navigation;
    const rotationRows=navigation.items, rotationCategories=navigation.categories;
    if(!delta||owner.view!=='graphics'||!scope?.authority||scope.trashed||scope.users_only||scope.recent
      ||scope.generation!==items.generation||rail?.generation!==items.generation
      ||blank&&blank.generation!==items.generation
      ||delta.format!==1||delta.category_order!==null||!Array.isArray(delta.entries)||delta.entries.length!==0
      ||Object.keys(delta).some(key=>!['format','collection','base_generation','generation','policy_revision','entries','category_order','rotations','definition_unchanged'].includes(key))
      ||delta.base_generation!==items.generation||delta.generation!==result.generation
      ||BigInt(result.generation)!==BigInt(items.generation)+1n
      ||delta.collection!==categoryScope.expectedCollection||delta.collection!==scope.authority.collection
      ||delta.policy_revision!==categoryScope.expectedPolicyRevision||delta.policy_revision!==scope.authority.policy_revision
      ||!Array.isArray(delta.rotations)||delta.rotations.length!==result.references.length)return false;
    const cursorKeys=['itemCursor','itemPrevious','itemNext','itemPageAnchor'];
    const cursorType=owner.client.catalog?'catalog-items':'items';
    const cursors=cursorKeys.map(key=>owner[key]);
    for(const cursor of cursors){
      if(cursor&&(cursor.collection_id!==delta.collection||cursor.generation!==delta.base_generation
        ||cursor.scope?.length!==3||cursor.scope[0]!==cursorType
        ||cursor.scope[1]!==scope.category_id||cursor.scope[2]!==false))return false;
    }
    const [saved,archived]=delta.rotations;
    if(!saved||saved.id!==args.identity||saved.revision!==savedState?.revision||saved.category_id!==args.category_id
      ||saved.name!==args.name||saved.kind!=='rotation'||saved.trashed!==false||typeof saved.can_edit!=='boolean'
      ||typeof saved.available!=='boolean'||typeof saved.private!=='boolean'||saved.ownership?.private!==saved.private
      ||result.references.length===2&&(!archived||archived.kind!=='rotation'||archived.id===saved.id
        ||archived.id!==result.references[1].id||archived.revision!==result.references[1].revision
        ||archived.trashed!==true||items.entries.some(row=>row.id===archived.id)))return false;
    const policy=await owner.client.ownedPolicy();check();
    if(owner.view!=='graphics'||owner.pageScope!==scope||owner.categoryPage!==rail||owner.rotationBlank!==blank
      ||this.saved!==savedState||this.navigation!==navigation||navigation.items!==rotationRows||navigation.categories!==rotationCategories
      ||cursorKeys.some((key,index)=>owner[key]!==cursors[index])
      ||policy.collection!==delta.collection||policy.policy_revision!==delta.policy_revision||policy.generation!==delta.generation)return false;
    const rows=[...items.entries.filter(row=>row.id!==saved.id),saved].sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
    owner.pageScope={...scope,generation:policy.generation};
    owner.categoryPage={...rail,generation:policy.generation};
    // A verified rotation-only commit preserves board membership and ordering.
    // Keep both page boundaries valid for the new Library generation.
    for(const [index,cursor] of cursors.entries()){
      if(cursor)owner[cursorKeys[index]]={...cursor,generation:policy.generation};
    }
    if(blank)owner.rotationBlank={...blank,generation:policy.generation};
    navigation.update(categories.entries,rows,{collection:policy.collection,generation:policy.generation,policyRevision:policy.policy_revision});
    this.applyCategoryOrder(false);
    this.markDraftClean();this.render();
    if(this.rotationsNav.open)await this.browser.read(check,{reset:false});
    return true;
  }
  async applyBrowseRotationDelta(result,prior,destination,check){
    const owner=this.owner,nav=this.navigation,delta=result.delta,scope=owner.pageScope,rail=owner.categoryPage;
    const items=nav.items,categories=nav.categories,blank=owner.rotationBlank,deleting=destination===null;
    if(!scope?.authority||owner.view!=='graphics'||scope.trashed||scope.users_only||scope.recent
      ||scope.generation!==nav.generation||rail?.generation!==nav.generation||blank&&blank.generation!==nav.generation
      ||scope.authority.collection!==nav.collection||scope.authority.policy_revision!==nav.policyRevision
      ||delta.format!==1||delta.category_order!==null||!Array.isArray(delta.entries)||delta.entries.length
      ||delta.collection!==nav.collection||delta.policy_revision!==nav.policyRevision||delta.base_generation!==nav.generation
      ||delta.generation!==result.generation||!/^[0-9]+$/.test(delta.generation)||BigInt(delta.generation)!==BigInt(nav.generation)+1n
      ||result.affected!==null||result.references?.length!==1||!Array.isArray(delta.rotations)||delta.rotations.length!==1
      ||Object.keys(delta).some(key=>!['format','collection','base_generation','generation','policy_revision','entries','category_order','rotations',...(!deleting?['definition_unchanged']:[])].includes(key)))return false;
    const [row]=delta.rotations,[reference]=result.references;
    if(!row||row.kind!=='rotation'||row.id!==prior.id||row.id!==reference.id||row.revision!==reference.revision||!/^[0-9]+$/.test(row.revision)
      ||BigInt(row.revision)!==BigInt(prior.revision)+1n||row.trashed!==deleting
      ||row.category_id!==(destination??prior.category_id)||row.name!==prior.name||row.private!==prior.private
      ||row.created_utc!==prior.created_utc||JSON.stringify(row.ownership)!==JSON.stringify(prior.ownership)
      ||JSON.stringify(row.tags)!==JSON.stringify(prior.tags)||typeof row.can_edit!=='boolean'||typeof row.available!=='boolean'
      ||(deleting?(row.available||typeof row.deleted_utc!=='string'||!Number.isFinite(Date.parse(row.deleted_utc))):
        (row.deleted_utc!==null||delta.definition_unchanged!==true)))return false;
    const keys=['itemCursor','itemPrevious','itemNext','itemPageAnchor'],cursors=keys.map(key=>owner[key]);
    if(cursors.some(cursor=>cursor&&(cursor.generation!==delta.base_generation||cursor.collection_id!==delta.collection
      ||cursor.scope?.length!==3||cursor.scope[0]!== (owner.client.catalog?'catalog-items':'items')
      ||cursor.scope[1]!==scope.category_id||cursor.scope[2]!==false)))return false;
    const policy=await owner.client.ownedPolicy();check();
    if(owner.view!=='graphics'||owner.pageScope!==scope||owner.categoryPage!==rail||owner.rotationBlank!==blank
      ||nav.items!==items||nav.categories!==categories||keys.some((key,index)=>owner[key]!==cursors[index])
      ||policy.collection!==delta.collection||policy.policy_revision!==delta.policy_revision||policy.generation!==delta.generation)return false;
    owner.pageScope={...scope,generation:delta.generation};owner.categoryPage={...rail,generation:delta.generation};
    for(const [index,cursor] of cursors.entries())if(cursor)owner[keys[index]]={...cursor,generation:delta.generation};
    if(blank)owner.rotationBlank={...blank,generation:delta.generation};
    const next=deleting?items.filter(item=>item.id!==row.id):items.map(item=>item.id===row.id?row:item);
    const selected=this.savedSelect.value;
    this.browser?.retainMoveDefinition?.(prior,row,deleting,delta);
    nav.update(categories,next,{collection:policy.collection,generation:delta.generation,policyRevision:policy.policy_revision});
    if(next.some(item=>item.id===selected))this.savedSelect.value=selected;
    if(this.rotationsNav.open)await this.browser.read(check,{reset:false,retainVerified:true,
      deferBackfill:!deleting&&owner.carouselMutations?.active?.type==='rotation'&&owner.carouselMutations.active.action==='move'&&owner.carouselMutations.pending.length>0});
    return true;
  }
  async load(){
    if(this.showDeleted||this.owner.working||this.owner.client.unresolved)return;
    const row=this.navigation.items?.find(row=>row.id===this.savedSelect.value);if(!row?.can_edit)return;
    // Capture metadata before awaiting review. A later selection cannot redirect
    // this Edit, and a changed/deleted destination cannot replace the draft.
    const target={id:row.id,revision:row.revision};
    await this.run(async check=>{
      if(this.draftSnapshot()!==this.cleanDraft){
        const decision=await this.draftReview.draft();check();
        if(decision==='cancel')return;
        if(decision==='save'&&!await this.draftReview.save(check))return;
        check();
      }
      const value=await this.request('rotation_get',{identity:target.id,presentation:true});check();
      if(value.id!==target.id||value.revision!==target.revision||value.trashed||!value.can_edit)throw new Error('Rotation Library changed.');
      validateRotation(value.definition,this.owner.workspace.values);
      this.adoptOccurrencePresentation(value);
      this.layout?.restoreDraftTiming();
      this.saved={id:value.id,revision:value.revision,category_id:value.category_id};this.entries=structuredClone(value.definition.entries).map((entry,index)=>({...entry,name:this.owner.pageEntries?.find(source=>source.id===entry.board)?.name||('Board '+(index+1))}));this.selected=this.entries[0]?.id;
      rotationControl(this,'[data-name]').value=value.name;rotationControl(this,'[data-frequency]').value=value.definition.frequency_minutes;rotationControl(this,'[data-duration]').value=value.definition.duration_minutes;rotationControl(this,'[data-rotation-category]').value=value.category_id;
      this.markDraftClean();this.boardsNav.open=true;this.rotationsNav.open=false;this.render();
    });
  }
  useHistory(read,current){return new RotationHistoryTransfer(this).load(read,current);}
  setPublicationMode(schedule){
    if(this.owner?.working)return;
    this.scheduleMode=schedule;
    const timing=this.layout?.scheduleTiming;
    if(timing){
      if(schedule&&!timing.local.value)timing.local.value=this.layout.suggestedDate();
      timing.calendar.sync();
      rotationControl(this,'[data-publication]').dataset.scheduleMode=String(schedule);
    }
    rotationControl(this,'[data-mode-now]').setAttribute('aria-pressed',String(!schedule));
    rotationControl(this,'[data-schedule]').setAttribute('aria-pressed',String(schedule));
    rotationControl(this,'[data-now]').textContent=schedule?UI_LABELS.ScheduleHeading:UI_LABELS.PublishNow;
  }
  useSaved(read,current){return new RotationHistoryTransfer(this).load(read,current,{preserveSavedIdentity:true});}
  async delete(){if(!this.saved)return;await this.run(async check=>{await this.owner.client.mutate('rotation_delete',{identity:this.saved.id,revision:this.saved.revision});check();this.resetDraft(true);await this.refreshSources(check);});}
  async schedule(capture=null){
    if(capture&&(!this.browser.current(capture)||!capture.available))return;
    const timing=this.layout?.scheduleTiming,panel=this.owner.workspace.schedulePanel;
    if(!timing||!panel||!this.scheduleMode||(capture?.definition.entries.length??this.entries.length)<2||this.pending||!this.target.value||!timing.local.reportValidity())return;
    const definition=structuredClone(capture?.definition??this.definition()),signature=JSON.stringify(definition),local=timing.local.value,repeat=timing.repeat.value;
    return this.run(async check=>{
      const target=await this.activateTarget(check);check();
      const valid=()=>{check();if(panel!==this.owner.workspace.schedulePanel||!this.scheduleMode||this.pending
        ||target!==this.target.value||local!==timing.local.value||repeat!==timing.repeat.value
        ||(capture? !this.active||!this.rotationsNav.open||this.savedSelect.value!==capture.id||this.browser.records.get(capture.id)!==capture||!this.browser.authorized()||signature!==JSON.stringify(capture.definition):signature!==JSON.stringify(this.definition())))throw libraryError('library_session_changed');};
      valid();
      await panel.createRotationInline({target_id:target,message:{version:1,kind:'rotation',definition},options:{},local,repeat},valid,rotationControl(this,'[data-now]'));
    });
  }
  async review(prepared,entries=this.entries){
    const dialog=document.createElement('dialog'),help=document.createElement('p'),cards=document.createElement('div'),footer=document.createElement('footer'),cancel=document.createElement('button'),approve=document.createElement('button');
    help.textContent=prepared.acknowledge?'Review the current board before acknowledging the uncertain publication. This sends nothing.':
      (prepared.active_run?'Another user has a rotation running. ':'')+(prepared.quiet_blocked?'Quiet Hours are active. ':'')+'Approve this captured rotation and target: '+prepared.name;
    cancel.textContent='cancel';cancel.dataset.close='';approve.textContent=prepared.acknowledge?'acknowledge uncertainty':prepared.active_run?'override':'publish rotation';approve.className='primary';footer.append(cancel,approve);dialog.append(help,cards,footer);this.owner.workspace.shadowRoot.append(dialog);
    if(prepared.acknowledge)this.owner.board(cards,prepared.current);
    else new RotationCarousel(cards,(host,message)=>this.owner.board(host,message)).render(entries);
    dialogChrome(dialog);dialog.showModal();
    return new Promise(resolve=>{let done=false;const finish=value=>{if(done)return;done=true;dialog.close();dialog.remove();if(this.reviewDialog===dialog)this.reviewDialog=null;resolve(value);};this.reviewDialog=dialog;cancel.onclick=()=>finish(false);approve.onclick=()=>finish(true);dialog.oncancel=event=>{event.preventDefault();finish(false);};dialog.onclose=()=>finish(false);});
  }
  async publish(capture=null){
    if((capture?.definition.entries.length??this.entries.length)<2)return;
    if(capture&&(!this.browser.current(capture)||!capture.available))return;
    const captured=capture?{definition:structuredClone(capture.definition),name:capture.name}:null;
    await this.run(async check=>{
    if(this.pending){this.sync();return;}
    await this.activateTarget(check);check();
    await this.discoverPending(check);if(this.pending){this.sync();return;}
    const definition=captured?.definition??this.definition(),page=await this.request('schedules');check();
    const target=page.targets?.find(row=>row.id===this.target.value);if(!target)throw new Error('Choose a board.');
    const operation=uid(),prepared=await this.request('rotation_publish_prepare',{operation,target:target.id,name:captured?.name??(rotationControl(this,'[data-name]').value.trim()||'Rotation'),definition});check();
    const confirmed=prepared.quiet_blocked||prepared.active_run?await this.review(prepared,definition.entries):false;check();if((prepared.quiet_blocked||prepared.active_run)&&!confirmed)return;
    this.pending={collection:page.collection,operation,target:target.id};this.sync();
    const result=await this.request('rotation_publish_execute',{operation,permit:prepared.permit,confirmed});check();
    if(!['uncertain','publishing'].includes(result.state))this.pending=null;
    boardFeedback(rotationControl(this,'[data-rotation-status]'),result.state==='running'?'':'Publication is not confirmed. Check the original result.',result.state==='running'?'idle':'error');if(result.state==='running')savedFeedback(rotationControl(this,'[data-now]'));this.sync();
  });}
  async original(){if(!this.pending)return;await this.run(async check=>{const result=await this.request('rotation_publish_original',{operation:this.pending.operation});check();if(result&&result.state!=='uncertain')this.pending=null;rotationControl(this,'[data-rotation-status]').textContent=this.pending?'An original rotation remains uncertain. Check or acknowledge it before publishing.':'';this.sync();});}
  async activateTarget(check){
    const selected=this.target.value,native=this.targetPreview.native();
    if(!selected||!native)throw libraryError('library_session_changed');
    const catalog=await this.request('targets_activate');check();
    if(catalog?.format!==1||catalog.collection!==this.owner.pageScope?.authority?.collection||!Array.isArray(catalog.targets)||catalog.targets.length>256)throw libraryError('invalid_library_response');
    await this.targetPreview.refreshTargets(check);check();
    if(this.target.value!==selected)throw libraryError('library_session_changed');
    const matches=this.owner.workspace.capabilities.boards.filter(row=>row.entry_id===native.entry_id);
    if(matches.length!==1||!matches[0].shared_board||!catalog.targets.some(row=>row.id===matches[0].shared_board))throw libraryError('library_session_changed');
    this.targetPreview.populate(matches[0].shared_board);
    return this.target.value;
  }
  async discoverPending(check){
    if(this.pending||!this.target.value)return;
    // A fresh native target has no portable execution identity until an explicit
    // action activates it. Selecting it still permits a read-only live preview.
    const native=this.targetPreview?.native();if(native&&!native.shared_board)return;
    const target=this.target.value,result=await this.request('rotation_publish_pending',{target});check();
    if(target!==this.target.value)throw new Error('Board changed.');
    if(result!==null){if(result?.target!==target||result.state!=='uncertain'||typeof result.operation!=='string'||result.archived!==false||Object.hasOwn(result,'definition')||Object.hasOwn(result,'permit'))throw new Error('Original unavailable.');this.pending={collection:result.collection,operation:result.operation,target};rotationControl(this,'[data-rotation-status]').textContent='An original rotation remains uncertain. Check or acknowledge it before publishing.';}
  }
  async acknowledge(){
    if(!this.pending)return;
    await this.run(async check=>{
      const pending=this.pending;
      const capture=async()=>{
        const original=await this.request('rotation_publish_original',{operation:pending.operation});check();
        if(this.pending!==pending||original&&(original.target!==pending.target||original.operation!==pending.operation))
          throw libraryError('library_session_changed');
        const observed=await this.request('target_observed',{target:pending.target});check();
        if(this.pending!==pending||observed?.format!==1||observed.collection!==pending.collection||observed.target!==pending.target)
          throw libraryError('library_session_changed');
        validateMessage(observed.message,this.owner.workspace.values);
        return {original,current:observed.message};
      };
      const reviewed=await capture();
      if(!await this.review({current:reviewed.current,acknowledge:true}))return;
      check();
      const fresh=await capture();
      if(JSON.stringify(fresh)!==JSON.stringify(reviewed)){
        boardFeedback(rotationControl(this,'[data-rotation-status]'),'The current board or original outcome changed. Review it again before acknowledging.','error');
        return;
      }
      if(reviewed.original?.state==='uncertain')await this.request('rotation_publish_acknowledge',{operation:pending.operation,revision:reviewed.original.revision,confirmed:true});
      check();this.pending=null;boardFeedback(rotationControl(this,'[data-rotation-status]'));this.sync();
    });
  }
}
