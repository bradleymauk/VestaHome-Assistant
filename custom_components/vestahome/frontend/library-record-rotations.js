import {libraryEmptyText} from './library-board-rows.js';
import {UI_LABELS,ROTATION_LABELS} from './board-labels.js';
import {recordRow,appendLibraryRecordPreviewBadges} from './record-row.js';
import {beginWorkflowTiming} from './workflow-timing.js';
import {RotationCarousel,rotationTimingCaption} from './rotation-components.js';
import {advanceRotationWindow,appendRotationPage,rotationCategoryOptions} from './rotation-metadata.js';
import {rotationCategoryOrder} from './rotation-category-order.js';
import {friendlyDateTime,friendlyDate} from './date-display.js';
import {trashButton,LIBRARY_EXPANDER_ICON,LIBRARY_EDIT_ICON} from './library-icons.js';
import {buttonFamily} from './button-families.js';
import {categoryDeleteReview} from './category-delete-review.js';
import {libraryError} from './library-client.js';
import {libraryMoveFloor,onlyLibraryMovesSince,retainedRotationMovePreview,verifiedMoveRows} from './library-move-projection.js';
import {LIBRARY_SELECTION_LIMIT,selectLibraryCategory,selectionBudget} from './library-bulk-actions.js';
import {captureLibraryListScroll,installCategoryAddOption,matchesProjectionValue,paintProjectionCount,reconcileCategoryRows,retainedProjectionRow,revealLibraryRecord} from './library-layout.js';
import {rotationCategoryCreation} from './rotation-category-creation.js';
import {recordNavigationIndex,recordSelectAllKey,recordSelection} from './record-navigation.js';
import {libraryTypeAhead} from './library-list-keyboard.js';
import {LibraryReadSlot} from './library-navigation.js';
import {savedRotationDeleteDelta,savedDeleteRevises} from './saved-delete-delta.js';
import {rotationLifecycleBatches,rotationRemovalReview,verifyRotationSelection} from './rotation-lifecycle.js';
import {LibrarySavedDrag} from './library-saved-drag.js';
import {canChangeRotation,rotationMetadataChange,writeRotation} from './rotation-commands.js';
import {canReadLibraryPresentation,libraryReadFailure,recordReadCurrent,retainRecordPreview,retainRecordSelection} from './record-read-scope.js';
import {LIBRARY_RECORD_INITIAL_PREVIEW_COUNT,LIBRARY_RECORD_ROTATION_WINDOW,rotationRecordScope,libraryRecordRotationPolicy,libraryRecordRotationMetadata,readLibraryRecordRotations,readLibraryRecordRotationPayloads,readObservedRecordPreviews,sortLibraryRotationRecords} from './library-record-rotation-reader.js';

// The permanent Library owns connection, admission, receipts and authority.
// Saved and Deleted share navigation, selection and a bounded preview window.
export class LibraryRecordRotations{
  constructor(owner){
    this.owner=owner;this.workspace=owner.workspace;this.epoch=0;this.navigationRevision=0;this.section='boards';this.category='';this.selection=new Set();this.payloads=new Map();this.rows=new Map();this.order=rotationCategoryOrder(this.workspace);
    const q=selector=>owner.library.querySelector(selector),sidebar=q('[data-library-sidebar]'),content=q('[data-library-content]');
    this.boardRail=q('[data-category-rail]');this.boardHome=this.boardRail.parentElement;this.boardAnchor=this.boardRail.nextSibling;
    this.nav=document.createElement('nav');this.nav.className='library-record-category-sections';this.nav.dataset.deletedCategories='';this.boardHeader=this.header(UI_LABELS.Boards,'boards');this.boardPanel=document.createElement('div');this.rotationHeader=this.header(ROTATION_LABELS.Rotations,'rotations');this.categories=document.createElement('div');this.categories.className='library-record-rotation-categories';this.nav.append(this.boardHeader,this.boardPanel,this.rotationHeader,this.categories);sidebar.append(this.nav);
    this.host=document.createElement('section');this.host.dataset.recordRotations='';this.list=document.createElement('div');this.list.className='library-record-rotation-list';this.list.setAttribute('role','listbox');this.list.setAttribute('aria-multiselectable','true');this.list.setAttribute('aria-label',ROTATION_LABELS.DeletedRotationsHeading);this.host.append(this.list);content.append(this.host);
    this.footer=document.createElement('div');this.footer.className='library-record-rotation-actions';this.purge=this.button(ROTATION_LABELS.PurgeRotation,'Destructive');trashButton(this.purge,ROTATION_LABELS.PurgeRotation);this.restore=this.button(ROTATION_LABELS.RestoreRotation,'Primary');this.restore.classList.add('primary');this.restore.textContent=UI_LABELS.RestoreMessage;this.footer.append(this.purge,this.restore);(q('[data-library-footer-actions]')||q('footer')).append(this.footer);this.restore.onclick=()=>this.lifecycle('restore');
    this.purge.onclick=()=>this.lifecycle(this.saved?'delete':'purge');
    this.list.tabIndex=-1;this.list.addEventListener('scroll',()=>this.scroll());this.list.addEventListener('keydown',event=>this.key(event));this.sync();
    this.categories.addEventListener('keydown',event=>this.categoryKey(event));
    this.boardAdd=q('[data-add-category]');this.boardAddHome=this.boardAdd.parentElement;this.boardAddAnchor=this.boardAdd.nextSibling;
    this.rotationPanel=document.createElement('div');this.rotationPanel.className='library-record-rotation-section';this.categories.before(this.rotationPanel);this.rotationPanel.append(this.categories);
    this.rotationAdd=this.button(UI_LABELS.AddLibraryCategory);this.rotationAdd.dataset.addRecordRotationCategory='';this.rotationAdd.title=ROTATION_LABELS.NewCategoryDropHelp;this.rotationPanel.append(this.rotationAdd);
    this.savedDrag=new LibrarySavedDrag(this);this.savedDrag.install();this.rotationAdd.onclick=()=>this.savedDrag.createCategory('rotations');
  }
  button(text,family='Secondary'){const button=buttonFamily(document.createElement('button'),family);button.type='button';button.textContent=text;return button;}
  header(text,section){const button=this.button('','Link'),label=document.createElement('span');button.innerHTML=LIBRARY_EXPANDER_ICON;label.textContent=text;button.append(label);button.className='deleted-section-header';button.setAttribute('aria-expanded','false');button.onclick=()=>this.selectSection(this.section===section?(section==='boards'?'rotations':'boards'):section,{waitForPreview:false});return button;}
  get boardProjection(){return this.owner.boardNavigation;}
  get boards(){return this.boardProjection??this.owner;}
  get client(){return this.boards.client;}
  get view(){return this.owner.view;}
  get pageScope(){return this.boards.pageScope;}
  get saved(){return (this.view??this.owner.view)==='saved';}
  active(){return (this.client??this.owner.client).owned&&(this.saved||(this.view??this.owner.view)==='deleted')&&this.owner.library.open&&this.workspace.isConnected;}
  resetNavigation(){const resetScroll=captureLibraryListScroll(this.list,false);this.navigationRevision++;this.section='boards';this.category='';this.pendingCategory=null;this.clear();resetScroll();}
  canAct(entry,command){return Boolean(entry&&this.saved&&command==='restore')||canChangeRotation(entry,command);}
  selectedFor(command){return [...this.selection].filter(id=>this.canAct(this.rows.get(id)?.entry,command));}
  readPayloads(scope,entries,check){return readLibraryRecordRotationPayloads((this.client??this.owner.client),scope,entries,this.workspace.values,check,!this.saved);}
  blocked(){return !this.active()||!this.scope||this.refreshing||this.visibilityPending||this.owner.working||(this.client??this.owner.client).unresolved||Boolean(this.owner.inlineSaved);}
  navigationBlocked(){return !this.active()||Boolean(this.owner.inlineSaved)
    ||((this.refreshing||this.visibilityPending||this.owner.working||(this.client??this.owner.client).unresolved)&&!this.owner.canNavigateRecordsDuringSavedMove);}
  clear(){this.nameSearch=null;if(this.owner.inlineSaved?.kind==='rotation')this.owner.closeInlineSaved(false);this.retireBrowsing();this.epoch++;this.refreshing=false;this.visibilityPending=false;this.review?.close();this.scope=null;this.catalog=null;this.payloads.clear();for(const value of this.rows.values())value.carousel?.dispose();this.rows.clear();this.selection.clear();this.anchor=null;this.list.replaceChildren();this.categories.replaceChildren();this.sync();}
  deferVisibility(){if(this.active()&&this.scope){this.retireWindow();this.visibilityPending=true;this.review?.close();this.sync();}}
  begin({retainPixels=false}={}){if(!retainPixels||!this.scope){this.clear();return;}this.retireBrowsing();this.epoch++;this.refreshing=true;this.review?.close();this.sync();}
  filtered(catalog=this.catalog,category=this.category){return (catalog?.entries||[]).filter(row=>!category||row.category_id===category);}
  emptyDeletedSaved(catalog,category,entries=catalog.entries){
    return !this.saved&&Boolean(category)&&catalog.categories.some(row=>row.id===category&&row.parent===null)
      &&!entries.some(row=>row.category_id===category);
  }
  async prepare(policy,check,{visibleOnly=false,observed=false,refill=false}={}){
    if(!this.active())return null;const epoch=this.epoch,scope=rotationRecordScope(policy),current=()=>{check();if(epoch!==this.epoch||!this.active())throw libraryError('owned_cancelled');};
    if(this.refreshing&&(scope.collection!==this.scope.collection||scope.policyRevision!==this.scope.policyRevision))throw libraryError('connected_unauthorized');
    if(visibleOnly&&this.section==='boards'){current();return {epoch,deferred:true,scope};}
    const requested=this.pendingCategory??this.category,window=this.catalog?.window;
    const read=(category,extent,force)=>readLibraryRecordRotations((this.client??this.owner.client),scope,current,!this.saved,observed,{category,extent,refill:force});
    let catalog;
    try{catalog=await read(window?requested:'',window&&window.category===requested?this.catalog.entries.length:0,refill);}
    catch(error){
      current();
      if(!window||!requested||error.code!=='category_missing')throw error;
      // The other product can delete a shared folder while this view is open.
      // Refill All under the same authority before replacing the visible rail.
      catalog=await read('',0,true);
    }
    if(observed&&this.saved){
      const projected=this.owner.projectMovingRotations?.(catalog.entries,catalog.scope);
      if(projected&&projected!==catalog.entries){
        catalog.countEntries=catalog.entries;
        catalog.entries=projected;
      }
    }
    const category=catalog.categories.some(row=>row.id===requested)&&(catalog.window||!this.emptyDeletedSaved(catalog,requested))?requested:'';
    const entries=this.filtered(catalog,category),retained=category===this.category&&this.payloads.size?entries.findIndex(row=>this.payloads.has(row.id)):-1,start=Math.max(0,retained),count=retained>=0?LIBRARY_RECORD_ROTATION_WINDOW:LIBRARY_RECORD_INITIAL_PREVIEW_COUNT;
    const deferredPreview=this.section==='rotations'&&entries.length?{start,count}:null;
    const payloads=new Map();
    if(deferredPreview&&this.scope?.collection===scope.collection&&this.scope.policyRevision===scope.policyRevision){
      const changes={generation:catalog.scope.generation,move_floors:catalog.moveFloors};
      const onlyRotationMoves=onlyLibraryMovesSince(changes,libraryMoveFloor(this.client?.product,'rotations'),this.scope.generation);
      const onlyBoardMoves=onlyLibraryMovesSince(changes,libraryMoveFloor(this.client?.product,'boards'),this.scope.generation);
      const previous=new Map(this.catalog?.entries.map(row=>[row.id,row]));
      for(const entry of entries.slice(start,start+count)){
        const prior=previous.get(entry.id);
        if(onlyRotationMoves&&prior){
          const moved=retainedRotationMovePreview(this.payloads.get(entry.id),entry);
          if(moved){payloads.set(entry.id,moved);continue;}
        }
        const payload=retainRecordPreview(this.payloads.get(entry.id),prior?.revision===entry.revision&&matchesProjectionValue(prior,entry),
          value=>observed||!value.occurrences||this.scope.generation===catalog.scope.generation);
        if(payload)payloads.set(entry.id,!onlyBoardMoves&&payload.occurrences&&this.scope.generation!==catalog.scope.generation
          ?{...payload,occurrences:null}:payload);
      }
    }
    current();return {epoch,catalog,category,payloads,deferredPreview};
  }
  commit(stage,check){
    if(!stage)return;check();if(stage.epoch!==this.epoch||!this.active())throw libraryError('owned_cancelled');
    if(stage.deferred){this.clear();return;}
    this.observedBehind=Boolean(stage.observedBehind);
    this.scope=stage.catalog.scope;this.catalog=stage.catalog;this.category=stage.category;this.pendingCategory=null;this.refreshing=false;this.visibilityPending=false;this.payloads=stage.payloads;const entries=this.filtered();this.selection=retainRecordSelection(entries,this.selection,true);if(!entries.some(row=>row.id===this.anchor))this.anchor=null;this.renderCategories();this.render();
    if(stage.deferredPreview){this.pendingWindow=stage.deferredPreview.start;this.pendingWindowCount=stage.deferredPreview.count;this.pendingWindowCategory=this.category;}
    else if(this.catalog.window?.next&&entries.length<LIBRARY_RECORD_INITIAL_PREVIEW_COUNT){
      this.pendingWindow=0;this.pendingWindowCount=LIBRARY_RECORD_ROTATION_WINDOW;this.pendingWindowCategory=this.category;
    }
    this.sync();
  }
  selectSection(section,{waitForPreview=true}={}){
    if(this.navigationBlocked()||section===this.section||!['boards','rotations'].includes(section))return;
    const owner=this.owner,view=owner.view,header=section==='boards'?this.boardHeader:this.rotationHeader;
    const navigate=valid=>{
      valid?.();
      this.retireBrowsing();
      owner.getBoardPresentation().retirePage();
      owner.recordSelectionReads?.retire();
      owner.cancelLibraryHover?.();
      this.navigationRevision++;
      (this.boardProjection??owner).clearSelection();
      this.selection.clear();this.anchor=null;this.section=section;this.sync();
      if(valid)return section==='boards'?this.refreshRecordBoards(valid):this.openCatalog({waitForPreview:false});
      const boards=this.pageScope,rotations=this.scope;
      const differentScope=boards?.authority&&rotations&&(boards.generation!==rotations.generation
        ||boards.authority.collection!==rotations.collection||boards.authority.policy_revision!==rotations.policyRevision);
      if(section==='rotations'&&(!rotations||differentScope))
        return this.openCatalog({waitForPreview});
      if(section==='boards'&&(this.boardProjection||differentScope))
        return this.boardProjection?this.refreshRecordBoards()
          :owner.run(owner.library,check=>this.refreshRecordBoards(check),{readOnly:true});
      if(section==='rotations'){if(!this.payloads.size)return this.loadWindow(0,LIBRARY_RECORD_INITIAL_PREVIEW_COUNT);this.scroll();}
    };
    if(owner.working){
      owner.queueSavedMoveTab(header,async valid=>{
        if(owner.view!==view||this.section===section)return;
        if(!valid)return this.selectSection(section,{waitForPreview});
        await navigate(valid);
      });
      return;
    }
    return navigate();
  }
  refreshRecordBoards(valid){
    const projection=this.boardProjection;
    return projection?projection.refresh(this.view,projection.category):this.owner.navigateLibraryItems(valid);
  }
  refreshRecordProjection(valid,recovered){
    if(this.section==='rotations'&&this.pageScope?.authority)
      return this.openCatalog({waitForPreview:false});
    if(!this.boardProjection)
      return this.owner.items(null,valid,0,{reason:recovered?'receipt-recovery':'mutation-fallback'});
    return this.refreshRecordBoards(valid);
  }
  openCatalog({waitForPreview=true,refill=false}={}){
    const owner=this.owner,epoch=this.epoch,view=this.view??owner.view,client=this.client??owner.client,generation=client.generation;
    if(this.catalogRead?.current())return this.catalogRead.task;
    this.retireCatalogRead();
    const reads=this.catalogReads??=new LibraryReadSlot();
    const read=reads.start(active=>recordReadCurrent(owner,owner.library,()=>active()
      &&epoch===this.epoch&&view===(this.view??owner.view)&&client===(this.client??owner.client)&&generation===client.generation&&this.active()&&this.section==='rotations'));
    this.catalogRead=read;
    const {current,check}=read;
    read.task=(async()=>{
      try{
        return await read.read(async()=>{
          check();
          const policy=await client.ownedPolicy(false,check);check();
          // A cold Rotation list can establish its own read authority while a Board page drains.
          const displayed=this.scope;
          const authority=displayed?{collection:displayed.collection,policy_revision:displayed.policyRevision}
            :this.pageScope?.authority;
          if(authority&&(authority.collection!==policy.collection||authority.policy_revision!==policy.policy_revision))
            throw libraryError('connected_unauthorized');
          // The hidden Board generation cannot invalidate an authorized Rotation read.
          const stage=await this.prepare(policy,check,{observed:true,refill});
          const after=await client.ownedPolicy(false,check);check();
          if(after.collection!==policy.collection||after.policy_revision!==policy.policy_revision)
            throw libraryError('connected_unauthorized');
          stage.observedBehind=after.generation!==stage.catalog.scope.generation;
          this.commit(stage,check);
          return !stage.observedBehind;
        },{retryBusy:true,delayFirstRetry:true});
      }catch(error){
        if(current()){
          owner.reportLibraryReadFailure?.(error,'rotation-browse');
          if(error.code==='category_missing'){this.category='';this.clear();}
        }
        return false;
      }
    })().finally(()=>{reads.finish(read);if(this.catalogRead===read){this.catalogRead=null;this.sync();}})
      .then(async confirmed=>{
        if(read.signal.aborted||!this.active()||this.section!=='rotations')return false;
        this.sync();
        if(waitForPreview)await this.windowTask;
        return confirmed;
      });
    return read.task;
  }
  retireCatalogRead(){
    this.catalogReads?.retire();
    this.catalogRead=null;
  }
  retireBrowsing(){
    this.retireCatalogRead();
    this.retireWindow();
  }
  async refreshVisibleCatalog({moveOnly=false}={}){
    // Let the bounded visible window paint before another receipt replaces
    // its scope. Closing/switching the view still retires it immediately.
    const epoch=this.epoch,view=this.view??this.owner.view;
    const finish=beginWorkflowTiming('peerRefresh',this.client?.product??'Flagship','rotations');
    try{
      if(this.windowRead&&!this.windowRead.retired){
        if(moveOnly)this.retireWindow();
        else await this.windowTask;
      }
      if(epoch!==this.epoch||view!==(this.view??this.owner.view)||!this.active()||this.section!=='rotations'){
        finish('superseded');return false;
      }
      const adopted=await this.openCatalog({waitForPreview:false});
      finish(adopted?'ready':'failed');
      return adopted;
    }finally{finish('failed');}
  }
  renderCategories(){
    const catalog=this.catalog;if(!catalog){this.categories.replaceChildren();return;}
    const countEntries=catalog.countEntries??catalog.entries,base=new Map(catalog.categories.map(row=>[row.id,catalog.window?.counts.get(row.id)??0]));
    if(!catalog.window)for(const row of countEntries)base.set(row.category_id,(base.get(row.category_id)||0)+1);
    const totalCount=catalog.window?[...base.values()].reduce((sum,n)=>sum+n,0):countEntries.length;
    const counts=this.saved?this.owner.savedMoveCategoryCounts?.('rotations',this.scope.generation,base)??base:base;
    const root=catalog.categories.find(row=>row.parent===null);
    const options=this.order.project(this.scope.collection,rotationCategoryOptions(catalog.categories),root.id).filter(option=>this.saved||Number(counts.get(option.id))>0||(catalog.window||option.id!==root.id)&&option.id===this.category);
    const ordered=[...options.filter(option=>option.id!==root.id),...options.filter(option=>option.id===root.id)];
    const byId=new Map(catalog.categories.map(row=>[row.id,row]));
    const retained=new Map([...this.categories.querySelectorAll('button')].map(button=>[button.dataset.deletedRotationCategory,button]));
    const focused=this.workspace.shadowRoot.activeElement;
    const rows=[{id:'',label:ROTATION_LABELS.AllRotations},...ordered].map(({id,label})=>{
      let button=retained.get(id);
      if(!button){
        button=this.button('');
        const count=document.createElement('span');count.className='category-count text-secondary';
        button.append(document.createElement('span'),count);
        button.dataset.deletedRotationCategory=id;button.onclick=()=>this.selectCategory(id);
      }
      const [name,count]=button.children,caption=byId.get(id)?.name??label,total=String(id?counts.get(id)??0:totalCount);
      if(name.textContent!==caption)name.textContent=caption;
      paintProjectionCount(button,count,label,total);
      const pressed=String(id===this.category);
      if(button.getAttribute('aria-pressed')!==pressed)button.setAttribute('aria-pressed',pressed);
      return button;
    });
    reconcileCategoryRows(this.categories,rows,{animate:false});
    if(rows.includes(focused)&&this.workspace.shadowRoot.activeElement!==focused)focused.focus({preventScroll:true});
  }
  render(){
    const retained=new Map(this.rows),names=new Map((this.catalog?.categories??[]).map(category=>[category.id,category.name]));
    this.rows.clear();const entries=this.filtered(),nodes=entries.map((entry,index)=>{
      const previous=retainedProjectionRow(retained,entry.id,this.list,true),categoryName=names.get(entry.category_id)||'';
      const displayKey=JSON.stringify([entry,categoryName]);
      if(previous?.displayKey===displayKey){previous.entry=entry;this.rows.set(entry.id,previous);return previous.row;}
      const removeLabel=this.saved?ROTATION_LABELS.DeleteRotation:ROTATION_LABELS.PurgeRotation;
      const purge=this.button(removeLabel,'Destructive'),restore=this.button(this.saved?ROTATION_LABELS.UseInEditor:UI_LABELS.RestoreMessage,'Primary'),edit=this.saved?this.button(UI_LABELS.LibraryCategoryEdit,'Icon'):null;restore.dataset.recordUse='';trashButton(purge,removeLabel);
      if(edit){edit.innerHTML=LIBRARY_EDIT_ICON;edit.title=UI_LABELS.LibraryCategoryEdit;edit.setAttribute('aria-label',UI_LABELS.LibraryCategoryEdit+' — '+entry.name);edit.dataset.recordEdit='';}
      restore.setAttribute('aria-label',this.saved?ROTATION_LABELS.UseInEditor:ROTATION_LABELS.RestoreRotation);
      const date=this.saved?entry.created_utc:entry.deleted_utc,displayDate=date?friendlyDateTime(date):friendlyDate(null);
      const dateText=this.saved?displayDate:UI_LABELS.DeletedDatePrefix+displayDate;
      const record={id:entry.id,name:entry.name,created_utc:date,ownership:entry.ownership,
        category_name:categoryName,author:entry.author,author_accent:entry.author_accent};
      const {row,choice}=recordRow(record,{dateText,select:event=>{if(current())this.select(this.rows.get(entry.id).entry,event);},actions:edit?[purge,edit,restore]:[purge,restore]});
      const current=()=>this.active()&&this.rows.get(entry.id)?.row===row;
      row.classList.add('library-record-rotation-row');row.setAttribute('role','option');choice.tabIndex=index===0?0:-1;choice.setAttribute('aria-label',entry.name+' · '+(entry.author||ROTATION_LABELS.UnknownDeletedAuthor));
      purge.onclick=event=>{event.stopPropagation();if(current())return this.lifecycle(this.saved?'delete':'purge',[entry.id]);};restore.onclick=event=>{event.stopPropagation();if(current())return this.saved?this.useSaved(this.rows.get(entry.id).entry):this.lifecycle('restore',[entry.id]);};
      if(edit)edit.onclick=event=>{event.stopPropagation();if(current())return this.beginMetadataEdit(this.rows.get(entry.id).entry);};
      row.ondblclick=event=>{const control=event.target.closest('button,input,select,textarea,a,[contenteditable="true"]');if(control&&control!==choice||event.target.closest('[data-record-action]'))return;event.stopPropagation();if(current()&&this.saved)return this.useSaved(this.rows.get(entry.id).entry);};
      const preview=document.createElement('div');preview.className='library-record-rotation-preview rotation-preview-attribution';row.append(preview);this.rows.set(entry.id,{row,choice,preview,purge,edit,restore,entry,displayKey});return row;
    });for(const [id,value]of retained)if(this.rows.get(id)!==value)value.carousel?.dispose();reconcileCategoryRows(this.list,nodes);
    if(!entries.length){const empty=document.createElement('p');empty.className='rotation-browser-empty text-secondary';empty.textContent=libraryEmptyText(this.saved?'saved':'deleted',{product:this.client?.product??'Flagship',category:this.category,rotations:true});this.list.append(empty);}
    this.paint();
  }
  paint(){
    for(const id of this.rows.keys())this.paintPreview(id);
  }
  paintPreview(id){
    const value=this.rows.get(id);
    if(!value)return;
    let payload=this.payloads.get(id);
    if(payload&&matchesProjectionValue(value.painted,payload)){
      payload=value.painted;
      this.payloads.set(id,payload);
    }
    if(value.initialized&&value.painted===payload)return;
    if(value.painted){const height=value.preview.getBoundingClientRect().height;if(height>120)value.preview.style.minHeight=height+'px';}
    value.carousel?.dispose();value.preview.replaceChildren();value.painted=payload;value.initialized=true;value.carousel=null;
    if(payload){
      value.preview.removeAttribute('aria-label');const carousel=document.createElement('div'),caption=document.createElement('p');
      caption.className='rotation-record-timing';caption.textContent=rotationTimingCaption(payload.definition);value.preview.append(carousel,caption);
      value.carousel=new RotationCarousel(carousel,(host,message)=>this.owner.board(host,message),(_id,event)=>this.select(value.entry,event),{deferOffscreen:true});value.carousel.render(payload.definition.entries,null,{occurrences:payload.occurrences,synced:true,showEmpty:true});
      appendLibraryRecordPreviewBadges(value.preview,value.entry,{synced:this.saved});
    }else{value.preview.setAttribute('aria-label',ROTATION_LABELS.DeletedPreviewDeferred);value.preview.style.minHeight||='120px';}
  }
  select(entry,event={}){
    this.nameSearch=null;
    if(this.saved&&this.owner.inlineSaved?.kind==='rotation'&&!this.owner.working&&!(this.client??this.owner.client).busy&&!(this.client??this.owner.client).unresolved
      &&this.section==='rotations'&&this.scope&&this.rows.get(entry.id)?.entry===entry
      &&(this.owner.inlineSaved.identity!==entry.id||event.ctrlKey||event.metaKey||event.shiftKey))this.owner.closeInlineSaved(false);
    if(this.blocked()&&!this.canNavigateDuringSavedMove()||this.section!=='rotations'||!this.scope||this.rows.get(entry.id)?.entry!==entry)return;
    const entries=this.visibleEntries(),next=recordSelection(entries,this.selection,entry.id,{toggle:event.ctrlKey||event.metaKey,range:event.shiftKey,anchor:this.anchor});
    if(!next)return;
    this.anchor=next.anchor;
    this.selection=new Set(next.identities);
    if(this.selection.size>1)for(const id of this.selection){
      const row=this.rows.get(id)?.entry;
      if(!(this.saved?this.canAct(row,'delete'):this.canAct(row,'restore')||this.canAct(row,'purge')))this.selection.delete(id);
    }
    this.focusRecord(entry.id);this.sync();
  }
  focusRecord(identity){
    // Keep one row in the Tab order without rewriting every retained button on
    // each held arrow. A pointer click may already have focused this choice.
    for(const [id,value]of this.rows){const index=id===identity?0:-1;if(value.choice.tabIndex!==index)value.choice.tabIndex=index;}
    const choice=this.rows.get(identity)?.choice;if(choice&&this.workspace.shadowRoot.activeElement!==choice)choice.focus({preventScroll:true});
  }
  selectAll(entries,anchor){
    const permitted=entry=>this.saved?this.canAct(entry,'delete'):this.canAct(entry,'restore')||this.canAct(entry,'purge');
    const catalog=this.catalog;
    if(!catalog.window?.next){
      this.selection=new Set(entries.filter(permitted).map(entry=>entry.id));this.anchor??=anchor;this.sync();return;
    }
    const client=this.client,scope=this.scope,category=this.category,selection=this.selection;
    const visible=recordReadCurrent(this.owner,this.owner.library,()=>this.windowEligible()&&this.client===client
      &&scope===this.scope&&category===this.category&&this.pendingCategory==null&&!this.blocked());
    let page=catalog;
    return selectLibraryCategory({
      list:this.list,root:this.workspace.shadowRoot,surface:this.host,permitted,
      current:()=>visible()&&selection===this.selection&&this.catalog===catalog,stillVisible:visible,
      read:async check=>{
        const charge=selectionBudget(),counts=catalog.window.counts;
        const total=category?counts.get(category):[...counts.values()].reduce((sum,n)=>sum+n,0);
        if(total>LIBRARY_SELECTION_LIMIT)throw libraryError('bulk_selection_limit');
        charge(catalog.entries);
        await libraryRecordRotationPolicy(client,scope,check);
        while(page.window?.next){
          const start=page.entries.length;
          page=await appendRotationPage(client,check,scope,page);
          const more=page.entries.slice(start);charge(more);
          for(const row of more)libraryRecordRotationMetadata(row,!this.saved);
        }
        await libraryRecordRotationPolicy(client,scope,check);charge([]);
        return page.entries;
      },
      publish:(entries,selected)=>{
        this.catalog={...catalog,entries,window:page.window};
        this.selection=selected;this.anchor??=anchor;
        this.render();this.sync();
      },
      failed:(_,error)=>this.owner.reportLibraryReadFailure?.(error,'rotation-selection')
    });
  }
  key(event){
    const blocked=this.blocked();
    if(blocked&&!this.canQueueRecovery()&&!(this.canNavigateDuringSavedMove()&&['ArrowUp','ArrowDown'].includes(event.key))||this.section!=='rotations'||!this.list.contains(event.target)||event.defaultPrevented||event.isComposing||event.keyCode===229||event.altKey||event.target.matches?.('input,textarea,select')||event.target.closest('[contenteditable]:not([contenteditable="false"])'))return;const entries=this.visibleEntries(),row=event.target.closest('[data-record]'),index=entries.findIndex(entry=>entry.id===row?.dataset.record);if(index<0)return;
    if(recordSelectAllKey(event)){event.preventDefault();event.stopPropagation();return this.selectAll(entries,entries[index].id);}
    if(event.key==='Delete'){if(event.repeat||event.ctrlKey||event.metaKey||event.shiftKey)return;event.preventDefault();event.stopPropagation();if(!this.selection.has(entries[index].id))this.selection=new Set([entries[index].id]);return this.lifecycle(this.saved?'delete':'purge');}
    if(!event.ctrlKey&&!event.metaKey&&[...event.key].length===1&&event.key!==' '&&this.owner.names?.key){
      const previous=this.nameSearch?.catalog===this.catalog&&this.nameSearch.category===this.category?this.nameSearch.state:null;
      const match=libraryTypeAhead(entries,entries[index].id,event.key,previous,event.timeStamp??performance.now(),text=>this.owner.names.key(text));
      this.nameSearch=null;if(!match)return;
      event.preventDefault();event.stopPropagation();const next=entries.findIndex(entry=>entry.id===match.identity);
      this.select(entries[next]);this.nameSearch={catalog:this.catalog,category:this.category,state:match.state};
      revealLibraryRecord(this.list,this.rows.get(match.identity)?.row);this.queueWindow(Math.max(0,next-(LIBRARY_RECORD_ROTATION_WINDOW-LIBRARY_RECORD_INITIAL_PREVIEW_COUNT)));return;
    }
    this.nameSearch=null;
    if(!['ArrowUp','ArrowDown','Home','End','PageUp','PageDown',' '].includes(event.key)||event.repeat&&event.key===' ')return;
    event.preventDefault();event.stopPropagation();
    const page=Math.max(1,Math.floor(this.list.clientHeight/(this.rows.get(entries[index].id)?.row.getBoundingClientRect().height||180))||1),delta=event.key==='PageDown'?page:event.key==='PageUp'?-page:event.key==='ArrowDown'?1:event.key==='ArrowUp'?-1:0,next=event.key==='Home'?0:event.key==='End'?entries.length-1:Math.max(0,Math.min(entries.length-1,index+delta));
    if(event.shiftKey&&!this.anchor)this.anchor=entries[index].id;
    if(!(event.ctrlKey||event.metaKey)||event.shiftKey||event.key===' ')this.select(entries[next],event);else this.focusRecord(entries[next].id);
    revealLibraryRecord(this.list,this.rows.get(entries[next].id)?.row);this.queueWindow(Math.max(0,next-(LIBRARY_RECORD_ROTATION_WINDOW-LIBRARY_RECORD_INITIAL_PREVIEW_COUNT)));
  }
  async selectCategory(category,focus=false){
    if(this.blocked()&&!this.canNavigateDuringSavedMove()||this.section!=='rotations'||!this.catalog||category&&!this.catalog.categories.some(row=>row.id===category))return;
    const focusCategory=()=>{if(focus&&this.active()&&this.section==='rotations'&&this.category===category){
      const target=[...this.categories.querySelectorAll('[data-deleted-rotation-category]')].find(button=>button.dataset.deletedRotationCategory===category);
      if(target&&!target.disabled){target.focus({preventScroll:true});revealLibraryRecord(this.categories,target);}
    }};
    if(this.pendingCategory!=null){this.retireCatalogRead();this.pendingCategory=null;}
    if(category===this.category){if(this.windowRead?.category!==undefined&&this.windowRead.category!==category||this.pendingWindow!=null&&this.pendingWindowCategory!==category)this.retireWindow();return;}
    // The verified catalog owns the category and rows. Preview reads only fill
    // the selected window after the new category has painted.
    const resetScroll=captureLibraryListScroll(this.list,false);
    this.retireWindow();
    if(this.catalog.window){
      this.retireCatalogRead();
      this.pendingCategory=category;
      this.selection.clear();this.anchor=null;
      await this.openCatalog();
      if(this.category===category){resetScroll();focusCategory();}
      return;
    }
    this.category=category;this.selection.clear();this.anchor=null;
    const visible=new Set(this.filtered().map(entry=>entry.id));
    this.payloads=new Map([...this.payloads].filter(([id])=>visible.has(id)));
    this.renderCategories();this.render();resetScroll();this.sync();
    focusCategory();
    await this.loadWindow(0,LIBRARY_RECORD_INITIAL_PREVIEW_COUNT,category);
  }
  async categoryKey(event){
    if(this.blocked()&&!this.canNavigateDuringSavedMove()||event.defaultPrevented||event.isComposing||event.altKey)return;
    const row=event.target.closest('[data-deleted-rotation-category]'),rows=[...this.categories.querySelectorAll('[data-deleted-rotation-category]')],index=rows.indexOf(row),next=recordNavigationIndex(event.key,index,rows.length);
    if(index<0||next===null)return;event.preventDefault();event.stopPropagation();
    await this.selectCategory(rows[next].dataset.deletedRotationCategory,true);
  }
  scroll(){
    if(!this.scope||this.section!=='rotations')return;const rows=[...this.rows.values()],top=this.list.getBoundingClientRect().top;let low=0,high=rows.length;
    while(low<high){const middle=(low+high)>>1;if(rows[middle].row.getBoundingClientRect().bottom<top)low=middle+1;else high=middle;}
    // Keep four rows behind the viewport, not twenty: a 24-row window must
    // cover the visible rows below its top as well as the previous overscan.
    if(this.catalog.window?.next&&this.list.clientHeight&&this.list.scrollHeight-this.list.scrollTop-this.list.clientHeight<160)
      low=Math.max(low,rows.length-LIBRARY_RECORD_INITIAL_PREVIEW_COUNT+1);
    this.queueWindow(Math.max(0,low-(LIBRARY_RECORD_ROTATION_WINDOW-LIBRARY_RECORD_INITIAL_PREVIEW_COUNT)));
  }
  queueWindow(start){
    if(this.windowRead&&!this.windowRead.retired&&this.windowRead.start===start&&this.windowRead.count===LIBRARY_RECORD_ROTATION_WINDOW&&this.windowRead.category===this.category)return;
    this.pendingWindow=start;this.pendingWindowCount=LIBRARY_RECORD_ROTATION_WINDOW;this.pendingWindowCategory=this.category;if(this.windowRead)this.windowRead.retired=true;
    return this.scheduleWindow();
  }
  scheduleWindow(){
    if(this.scheduled||this.windowDrain||!this.windowEligible())return;
    const epoch=this.epoch,ticket={epoch};this.scheduled=ticket;this.windowTask=Promise.resolve().then(()=>{if(this.scheduled!==ticket)return;this.scheduled=null;if(epoch!==this.epoch||!this.windowEligible())return;return this.loadWindow(this.pendingWindow,this.pendingWindowCount,this.pendingWindowCategory);});
  }
  windowEligible(){return this.active()&&Boolean(this.scope)&&!this.refreshing&&!this.visibilityPending&&!this.owner.inlineSaved
    &&canReadLibraryPresentation(this.owner)&&this.section==='rotations'&&!this.owner.drag
    &&!this.owner.carouselMutations?.active&&!this.owner.carouselMutations?.pending?.length;}
  retireWindow(resume=false){
    const read=this.windowRead;
    if(read){if(resume&&!read.retired&&read.scope===this.scope&&this.pendingWindow==null){this.pendingWindow=read.start;this.pendingWindowCount=read.count;this.pendingWindowCategory=read.category;}read.retired=true;}
    this.scheduled=null;if(!resume)this.pendingWindow=null;
  }
  loadWindow(start=0,count=LIBRARY_RECORD_ROTATION_WINDOW,category=this.category){
    if(!this.windowEligible()||!Number.isInteger(start)||start<0||!Number.isInteger(count)||count<1||count>LIBRARY_RECORD_ROTATION_WINDOW||category&&!this.catalog.categories.some(row=>row.id===category))return;
    if(this.windowRead&&!this.windowRead.retired&&this.windowRead.start===start&&this.windowRead.count===count&&this.windowRead.category===category)return this.windowTask;
    this.pendingWindow=start;this.pendingWindowCount=count;this.pendingWindowCategory=category;this.scheduled=null;
    if(this.windowRead)this.windowRead.retired=true;
    if(this.windowDrain)return this.windowTask;
    if(!this.windowEligible())return;
    const task=this.drainWindows();this.windowTask=task;return task;
  }
  async drainWindows(){
    this.windowDrain=true;
    try{while(this.pendingWindow!=null&&this.windowEligible()){
      let start=this.pendingWindow,category=this.pendingWindowCategory;const count=this.pendingWindowCount;this.pendingWindow=null;
      if(category&&!this.catalog.categories.some(row=>row.id===category)){category='';start=0;}
      await this.readWindow(start,count,category);
    }}
    finally{this.windowDrain=false;this.sync();}
  }
  async readWindow(start,count,category){
    const catalog=this.catalog,append=catalog.window?.next&&count===LIBRARY_RECORD_ROTATION_WINDOW&&start+count>catalog.entries.length;
    let finishPreview,entries=this.filtered(catalog,category).slice(start,start+count);
    if(!append&&category===this.category&&entries.every(row=>this.payloads.has(row.id)))return;
    const scope=this.scope,epoch=this.epoch,session=this.owner.librarySession,visibleCategory=this.category,view=this.view??this.owner.view;
    const read={scope,start,count,category,retired:false};this.windowRead=read;
    const current=recordReadCurrent(this.owner,this.owner.library,()=>this.windowRead===read&&!read.retired&&epoch===this.epoch&&scope===this.scope&&visibleCategory===this.category&&view===(this.view??this.owner.view)&&session===this.owner.librarySession&&this.active());
    const check=()=>{if(!current()||!this.windowEligible())throw libraryError('owned_cancelled');};
    try{
      if(append){
        const client=this.client??this.owner.client;
        const more=await appendRotationPage(client,check,scope,catalog);
        for(const row of more.entries.slice(catalog.entries.length))libraryRecordRotationMetadata(row,!this.saved);
        await libraryRecordRotationPolicy(client,scope,check);check();
        if(this.catalog!==catalog||category!==visibleCategory)return;
        const top=this.list.scrollTop,left=this.list.scrollLeft;
        this.catalog={...catalog,entries:more.entries,window:more.window};
        this.render();this.list.scrollTop=top;this.list.scrollLeft=left;
        entries=more.entries.slice(start,start+count);
      }
      const next=new Map(entries.filter(row=>this.payloads.has(row.id)).map(row=>[row.id,this.payloads.get(row.id)])),missing=entries.filter(row=>!next.has(row.id));
      if(missing.length)finishPreview=beginWorkflowTiming('preview',this.client?.product??'Flagship','rotations');
      if(this.owner.canBrowseSavedMove)this.observedBehind=true;
      if(!this.observedBehind){
        try{
          for(const [id,value]of await this.readPayloads(scope,missing,check))next.set(id,value);
          await libraryRecordRotationPolicy((this.client??this.owner.client),scope,check);check();
        }catch(error){
          if(error.code!=='stale_page')throw error;
          for(const row of missing)next.delete(row.id);
          this.observedBehind=true;
        }
      }
      if(this.observedBehind){
        let windowPainted=false;
        const changed=await readObservedRecordPreviews((this.client??this.owner.client),scope,missing,this.workspace.values,check,!this.saved,(row,value)=>{
          if(value)next.set(row.id,value);else next.delete(row.id);
          if(category!==this.category)return;
          if(!windowPainted){
            this.payloads=new Map(next);
            this.paint();
            windowPainted=true;
          }else{
            if(value)this.payloads.set(row.id,value);else this.payloads.delete(row.id);
            this.paintPreview(row.id);
          }
        });
        if(changed)throw libraryError('stale_page');
      }
      const top=this.list.scrollTop,left=this.list.scrollLeft,focused=this.workspace.shadowRoot.activeElement,record=focused?.closest?.('[data-record]')?.dataset.record;
      const changed=category!==this.category,focusedRow=record&&this.list.contains(focused)?this.rows.get(record)?.row:null;
      const frame=focusedRow?.getBoundingClientRect&&this.list.getBoundingClientRect(),before=focusedRow?.getBoundingClientRect();
      const keepVisible=!changed&&frame&&before&&before.bottom>frame.top&&before.top<frame.bottom;
      this.payloads=next;
      if(changed){this.category=category;this.selection.clear();this.anchor=null;this.renderCategories();this.render();}else this.paint();
      if(record&&!this.list.contains(focused))(this.rows.get(record)?.choice??this.list).focus({preventScroll:true});this.list.scrollTop=changed?0:top;this.list.scrollLeft=changed?0:left;
      // Deferred pixels can grow rows above the caret. Retain an already-visible
      // focused row, but never pull a manually scrolled-away caret back on screen.
      if(keepVisible&&this.rows.get(record)?.row===focusedRow)revealLibraryRecord(this.list,focusedRow);
      finishPreview?.(entries.every(row=>next.has(row.id))?'ready':'failed');
    }catch(error){
      finishPreview?.(error.code==='owned_cancelled'?'cancelled':error.code==='stale_page'?'superseded':'failed');
      if(!current()||!this.windowEligible()){if(current())this.retireWindow(true);return;}
      this.retireWindow();
      if(error.code==='stale_page'||error.code==='invalid_page_cursor'||append&&error.code==='invalid_library_response'){
        this.pendingCategory=category;
        // The retired preview owns the current window drain. Refresh the
        // metadata now and let that drain pick up the replacement window.
        await this.openCatalog({waitForPreview:false,refill:true});
      }
      else{
        const outcome=libraryReadFailure(error.code);
        if(outcome==='failed'){
          // A malformed preview response cannot keep the affected window's pixels.
          this.payloads.clear();
          this.paint();
        }
        if(outcome!=='retired')this.owner.reportLibraryReadFailure?.(error,'rotation-preview');
      }
    }finally{finishPreview?.('failed');if(this.windowRead===read)this.windowRead=null;}
  }
  async reviewMetadata(entry,scope,check){
    const client=this.client??this.owner.client;
    await libraryRecordRotationPolicy(client,scope,check);
    const current=await client.readRequest({version:2,op:'rotation_metadata',collection:scope.collection,identity:entry.id},check);
    check();libraryRecordRotationMetadata(current,false);
    if(current.id!==entry.id||current.revision!==entry.revision||current.category_id!==entry.category_id
      ||current.name!==entry.name||current.private!==entry.private)throw libraryError('stale_revision');
    if(!current.can_edit)throw libraryError('connected_unauthorized');
    await libraryRecordRotationPolicy(client,scope,check);
  }
  beginMetadataEdit(entry){
    const owner=this.owner;
    if(!this.saved||this.blocked()||this.section!=='rotations'||this.selection.size>1||!entry.can_edit||this.rows.get(entry.id)?.entry!==entry)return;
    this.select(entry);
    const scope=this.scope,epoch=this.epoch,session=owner.librarySession;
    return owner.run(owner.library,async valid=>{
      const check=()=>{valid();if(epoch!==this.epoch||scope!==this.scope||session!==owner.librarySession||!this.active()||this.section!=='rotations'||this.rows.get(entry.id)?.entry!==entry)throw libraryError('owned_cancelled');};
      await this.reviewMetadata(entry,scope,check);check();
      owner.closeInlineSaved(false);owner.closeInlineCategory(false);
      const {row,choice}=this.rows.get(entry.id);
      const editing=owner.getInlineEditors().createSaved(entry,row,'rotation');
      Object.assign(editing,{scope,recordEpoch:epoch,entry,restoreFocus:choice});
      this.populateMetadataCategories(editing,entry.category_id);
      owner.inlineSaved=editing;owner.getInlineEditors().attachSaved(editing);
    },{readOnly:true});
  }
  populateMetadataCategories(editing,destination){
    const names=new Map(this.catalog.categories.map(row=>[row.id,row.parent===null?ROTATION_LABELS.DefaultCategory:row.name]));
    editing.select.replaceChildren(...rotationCategoryOptions(this.catalog.categories).map(row=>new Option(names.get(row.id),row.id)));
    editing.select.value=destination;
    installCategoryAddOption(editing.select,()=>this.addMetadataCategory(editing));
  }
  addMetadataCategory(editing){
    const owner=this.owner,scope=editing.scope;
    if(owner.working||(this.client??owner.client).unresolved)return;
    return owner.run(owner.library,async valid=>{
      const check=()=>{valid();owner.assertInlineSaved(editing);if(this.scope!==scope||editing.recordEpoch!==this.epoch||this.section!=='rotations')throw libraryError('owned_cancelled');};
      try{
        check();await libraryRecordRotationPolicy((this.client??owner.client),scope,check);
        const created=await rotationCategoryCreation(owner.rotation).create(check,{expectedGeneration:scope.generation});
        check();if(!created)return;
        const next={...scope,generation:created.generation};
        if(created.collection!==scope.collection||created.policyRevision!==scope.policyRevision
          ||next.generation!==String(BigInt(scope.generation)+1n))throw libraryError('stale_generation');
        await this.reviewMetadata(editing.entry,next,check);check();
        this.scope=editing.scope=next;
        const window=advanceRotationWindow(this.catalog.window,next.generation);
        window?.counts.set(created.category.id,0);
        this.catalog={...this.catalog,scope:next,categories:created.entries,window};
        this.populateMetadataCategories(editing,created.category.id);
        this.renderCategories();
      }catch(error){
        if(error.code!=='duplicate_category'||(this.client??owner.client).unresolved)owner.closeInlineSaved(false);
        throw error;
      }
    });
  }
  saveMetadata(){
    const owner=this.owner,editing=owner.inlineSaved;
    if(!this.saved||!editing||editing.kind!=='rotation'||owner.working||(this.client??owner.client).unresolved)return;
    return owner.run(owner.library,async valid=>{
      const check=()=>{valid();owner.assertInlineSaved(editing);if(editing.scope!==this.scope||editing.recordEpoch!==this.epoch||this.section!=='rotations'||this.rows.get(editing.identity)?.entry!==editing.entry)throw libraryError('owned_cancelled');};
      check();const name=owner.names.normalize(editing.input.value),category=editing.select.value,scope=editing.scope;
      const change=rotationMetadataChange(editing.entry,name,category);
      if(!change)return;
      if(!this.catalog.categories.some(row=>row.id===category))throw libraryError('stale_generation');
      const client=this.client??owner.client;
      await this.reviewMetadata(editing.entry,scope,check);check();
      let result;
      try{
        result=await writeRotation(client,scope,check,change,{requestDelta:true});valid();
        if(result.status!=='committed'||result.references.length!==1||result.references[0].id!==editing.identity
          ||result.references[0].revision!==String(BigInt(editing.revision)+1n))throw libraryError('library_action_pending');
      }catch(error){
        // A known name rejection permits correction. Uncertain replies belong
        // to the original recovery owner and retire the submitted draft.
        if((error.code!=='duplicate_name'||(this.client??owner.client).unresolved)&&owner.inlineSaved===editing)owner.closeInlineSaved(false);
        throw error;
      }
      if(owner.inlineSaved===editing)owner.closeInlineSaved(false);
      if(this.applyCommittedMetadata(editing.entry,category,scope,result,name))return;
      await this.refreshRecordProjection(valid);
    });
  }
  async useSaved(entry){
    const owner=this.owner,editor=owner.rotation;
    if(this.canQueueDraftLoad(entry)){
      const category=this.category,scope=this.scope,epoch=owner.epoch,session=owner.librarySession;
      return owner.queueSavedMoveDraftLoad(async()=>{
        if(owner.epoch!==epoch||owner.librarySession!==session||!this.active()||this.section!=='rotations'||this.category!==category||this.scope?.collection!==scope.collection
          ||this.scope?.policyRevision!==scope.policyRevision)return false;
        const row=this.rows.get(entry.id)?.entry;
        if(!row||row.revision!==entry.revision||row.category_id!==entry.category_id)return false;
        return this.useSaved(row);
      });
    }
    if(!this.saved||!editor||this.blocked()||this.section!=='rotations'||this.selection.size>1||this.rows.get(entry.id)?.entry!==entry)return;
    const scope=this.scope,session=owner.librarySession;
    const current=()=>{if(session!==owner.librarySession||!owner.library.open||!this.workspace.isConnected||(this.client??owner.client).unresolved)throw libraryError('owned_cancelled');};
    try{
      return await editor.useSaved(async (check,policy)=>{
        const live=rotationRecordScope(policy);
        if(live.collection!==scope.collection||live.policyRevision!==scope.policyRevision)throw libraryError('connected_unauthorized');
        const values=await readLibraryRecordRotationPayloads((this.client??owner.client),live,[entry],this.workspace.values,check,false);
        return values.get(entry.id);
      },current);
    }catch(error){if(session===owner.librarySession&&owner.library.open)return owner.run(owner.library,()=>{throw error;},{readOnly:true});}
  }
  async lifecycle(command,identities=this.selectedFor(command)){
    const allowed=this.saved?command==='delete':['restore','purge'].includes(command);
    if(this.section!=='rotations'||!this.scope||!allowed||!identities.length||new Set(identities).size!==identities.length)return;
    if(identities.length>LIBRARY_SELECTION_LIMIT)return;
    const rows=identities.map(id=>this.rows.get(id)?.entry);
    if(rows.some(row=>!this.canAct(row,command)))return;
    const captured=rows.map(row=>Object.freeze({...row})),scope=this.scope;
    if(this.blocked()){
      if(this.canQueueRecovery()){
        const review=rotationRemovalReview(command,captured);
        this.owner.queueSavedMoveRecovery(()=>this.lifecycleBatches(command,captured,scope,{queued:true}),review);
      }
      return;
    }
    return this.lifecycleBatches(command,captured,scope);
  }

  applyPurgeDelta(scope,targets,result,live){
    const delta=result.delta, expected=new Map(targets.map(row=>[row.identity,row.revision]));
    if(!delta||Object.keys(delta).length!==8||delta.format!==1||delta.collection!==scope.collection
      ||live.collection!==scope.collection||delta.policy_revision!==scope.policyRevision||live.policyRevision!==scope.policyRevision
      ||delta.base_generation!==scope.generation||delta.generation!==result.generation||live.generation!==result.generation
      ||BigInt(result.generation)!==BigInt(scope.generation)+1n||delta.category_order!==null
      ||!Array.isArray(delta.entries)||delta.entries.length||!Array.isArray(delta.removed)||delta.removed.length!==expected.size)return false;
    const seen=new Set();
    for(const row of delta.removed){
      if(!Array.isArray(row)||row.length!==2||seen.has(row[0])||!expected.has(row[0])||expected.get(row[0])!==row[1])return false;
      seen.add(row[0]);
    }
    const payloads=new Map([...this.payloads].filter(([identity])=>!seen.has(identity)));
    const entries=this.catalog.entries.filter(row=>!seen.has(row.id));
    if(this.emptyDeletedSaved(this.catalog,this.category,entries))return false;
    const window=advanceRotationWindow(this.catalog.window,live.generation,this.catalog.entries.filter(row=>seen.has(row.id)));
    this.commit({epoch:this.epoch,category:this.category,payloads,catalog:{...this.catalog,scope:live,entries,window}},()=>{});
    this.owner.advanceUnchangedBoardPage(scope,live);
    return true;
  }
  async admitReviewedPurge(origin,captured,check,valid){
    const live=rotationRecordScope(await (this.client??this.owner.client).ownedPolicy(false,check));check();
    if(live.collection!==origin.collection||live.policyRevision!==origin.policyRevision)
      throw libraryError('connected_unauthorized');
    try{await verifyRotationSelection(this,live,captured,'purge',check,true);}
    catch(error){
      if(error.code!=='stale_revision')throw error;
      this.selection.clear();this.anchor=null;
      await this.owner.items(null,valid,0,{reason:'background'});valid();
      this.owner.library.querySelector('[data-status]').textContent='The reviewed rotations changed. Select the rotations again to confirm deletion.';
      return null;
    }
    check();
    return live;
  }
  lifecycleBatches(command,captured,initial,{queued=false}={}){
    const owner=this.owner,epoch=owner.epoch,session=owner.librarySession,view=this.view??owner.view,category=this.category;
    const trashed=command!=='delete';
    return owner.run(owner.library,async valid=>{
      const check=()=>{valid();if(epoch!==owner.epoch||session!==owner.librarySession||!queued&&(view!==(this.view??owner.view)||!this.active()||this.section!=='rotations'||category!==this.category))throw libraryError('owned_cancelled');};
      try{
        if(command!=='purge'&&!queued)await libraryRecordRotationPolicy((this.client??owner.client),initial,check);
        if(command!=='restore'&&!queued){
          const {help,names}=rotationRemovalReview(command,captured);
          const choice=await categoryDeleteReview(this,command==='delete'?ROTATION_LABELS.DeleteSavedRotations:UI_LABELS.DeleteManageItemsConfirmationTitle,help,[['confirm',command,'Destructive']],{purgeNames:names});
          check();if(choice!==command)return;
        }
        const admitted=queued?rotationRecordScope(await (this.client??owner.client).ownedPolicy(false,check))
          :command==='purge'?await this.admitReviewedPurge(initial,captured,check,valid):initial;
        if(!admitted)return;
        check();if(admitted.collection!==initial.collection||admitted.policyRevision!==initial.policyRevision)throw libraryError('connected_unauthorized');
        const sequence=rotationLifecycleBatches(this,command,check,{
          firstVerified:command==='purge'&&!queued,
          settle:async(batch,result,base,current,recovered=false)=>{
            const policy=await (this.client??owner.client).ownedPolicy(false,current,'settlement-policy');current();
            if(policy.collection!==base.collection||policy.policy_revision!==base.policyRevision)throw libraryError('connected_unauthorized');
            const top=this.list.scrollTop;
            if(this.active()&&this.section==='rotations'&&this.saved!==trashed&&this.scope?.generation===base.generation&&(command==='purge'?this.applyPurgeDelta(base,batch.map(row=>({identity:row.id,revision:row.revision})),result,rotationRecordScope(policy)):this.applySelectionDelta(base,batch,result,policy,command==='delete')))return;
            if(queued&&owner.view==='advanced')return;
            await this.refreshRecordProjection(current,recovered);
            this.list.scrollTop=top;
          },
        });
        owner.bulkSequence=sequence;
        try{
          await sequence.run(captured,admitted);
          if(owner.bulkSequence===sequence)owner.bulkSequence=null;
        }finally{
          this.boardProjection?.recoveryControls();
        }
      }catch(error){
        if(!queued&&epoch===owner.epoch&&session===owner.librarySession&&view===(this.view??owner.view)&&category===this.category&&this.active()&&error.code!=='owned_cancelled'){
          if(error.code==='connected_unauthorized'||error.code==='library_session_changed')owner.invalidateOwnedLibrary();
          else this.clear();
        }
        throw error;
      }
    });
  }
  applySelectionDelta(scope,captured,result,policy,deleting){
    const rows=savedRotationDeleteDelta(result,scope,policy,captured.length);
    if(!rows)return false;
    const expected=new Map(captured.map(row=>[row.id,row])),removed=new Set();
    for(const row of rows){
      const prior=expected.get(row?.id);
      if(!prior||row.trashed!==deleting||row.category_id!==prior.category_id||removed.has(row.id))return false;
      try{libraryRecordRotationMetadata(row,deleting);}catch{return false;}
      if(deleting?!savedDeleteRevises(row,prior):row.deleted_utc!==null||BigInt(row.revision)!==BigInt(prior.revision)+1n)return false;
      removed.add(row.id);
    }
    const scrollTop=this.list.scrollTop,entries=this.catalog.entries.filter(row=>!removed.has(row.id));
    if(this.emptyDeletedSaved(this.catalog,this.category,entries))return false;
    const payloads=new Map([...this.payloads].filter(([id])=>!removed.has(id)));
    const window=advanceRotationWindow(this.catalog.window,policy.generation,captured);
    this.commit({epoch:this.epoch,category:this.category,payloads,catalog:{...this.catalog,scope:rotationRecordScope(policy),entries,window}},()=>{});
    this.owner.advanceUnchangedBoardPage(scope,rotationRecordScope(policy));
    this.list.scrollTop=scrollTop;
    return true;
  }
  visibleEntries(){const entries=this.filtered();return this.saved&&this.owner.savedMoveBrowsing
    ?entries.filter(entry=>!this.owner.isSavedMoveRow?.('rotations',entry.id)):entries;}
  committedMetadata(prior,destination,base,result,name=prior.name){
    if(result.references?.length!==1||result.references[0]?.id!==prior.id
      ||this.scope?.collection!==base.collection||this.scope.policyRevision!==base.policyRevision
      ||!this.catalog.categories.some(row=>row.id===destination))return null;
    const moves=verifiedMoveRows(result.delta,'rotations',base.generation,{collection:base.collection,
      policy_revision:base.policyRevision,generation:result.generation});
    const moved=moves?.length===1?moves[0]:null;
    if(result.delta?.definition_unchanged!==true||moved?.id!==prior.id||moved.category_id!==destination
      ||moved.revision!==result.references?.[0]?.revision||moved.name!==name||moved.created_utc!==prior.created_utc
      ||moved.private!==prior.private||moved.kind!=='rotation'||moved.can_edit!==true||Object.hasOwn(moved,'definition'))return null;
    try{return libraryRecordRotationMetadata(moved,false);}catch{return null;}
  }
  applyCommittedMetadata(prior,destination,base,result,name=prior.name){
    if(this.scope?.generation!==base.generation)return false;
    const moved=this.committedMetadata(prior,destination,base,result,name);
    if(!moved)return false;
    const scope={...base,generation:result.generation};
    let window;
    try{window=advanceRotationWindow(this.catalog.window,scope.generation,[prior],destination);}
    catch(error){if(error.code==='stale_page')return false;throw error;}
    const entries=sortLibraryRotationRecords(this.catalog.entries.map(row=>row.id===prior.id?moved:row)
      .filter(row=>!window?.category||window.category===row.category_id),false);
    const previous=this.payloads.get(prior.id),payloads=new Map(this.payloads);
    const retained=previous?.revision===prior.revision&&previous.name===prior.name&&previous.category_id===prior.category_id
      &&retainedRotationMovePreview({...previous,name},moved);
    if(retained)payloads.set(prior.id,retained);else payloads.delete(prior.id);
    this.commit({epoch:this.epoch,catalog:{...this.catalog,scope,entries,countEntries:entries,window},
      category:this.category,payloads},()=>{});
    this.owner.advanceUnchangedBoardPage(base,scope);
    return true;
  }
  settleSavedMoveSourceRotation(entry,destination,authority,result,move){
    if(this.owner.savedMoveBrowsing!==move)return;
    // Release the pending flag before rendering the committed revision. A
    // replacement node is not part of the gesture's original cleanup list.
    move.movingIds.delete(entry.id);
    if(!this.active()||!this.saved||this.scope?.collection!==authority.collection
      ||this.scope.policyRevision!==authority.policyRevision)return;
    const prior=this.catalog.entries.find(row=>row.id===entry.id);
    if(prior?.revision!==entry.revision||prior.category_id!==entry.category_id)return;
    if(this.section==='rotations'&&!this.category&&!move.navigated&&!this.refreshing&&!this.visibilityPending
      &&this.rows.has(entry.id)&&this.applyCommittedMetadata(prior,destination,authority,result))return true;
    this.catalog={...this.catalog,countEntries:this.catalog.countEntries??this.catalog.entries,entries:this.catalog.entries.filter(row=>row!==prior)};
    this.selection.delete(entry.id);
    if(this.anchor===entry.id)this.anchor=null;
    if(this.section==='rotations'&&this.rows.has(entry.id)){this.render();this.sync();}
  }
  projectSettledSavedRotation(prior,destination,authority,result,move){
    if(!this.active()||!this.saved||this.section!=='rotations'||this.owner.savedMoveBrowsing!==move
      ||this.category&&this.category!==destination)return;
    const moved=this.committedMetadata(prior,destination,authority,result);
    if(!moved||BigInt(this.scope.generation)>BigInt(result.generation))return;
    const existing=this.catalog.entries.find(row=>row.id===moved.id);
    if(existing&&BigInt(existing.revision)>=BigInt(moved.revision))return;
    const payload=this.payloads.get(moved.id);
    const retained=payload?.revision===prior.revision&&retainedRotationMovePreview(payload,moved);
    if(retained)this.payloads.set(moved.id,retained);else this.payloads.delete(moved.id);
    this.catalog={...this.catalog,countEntries:this.catalog.countEntries??this.catalog.entries,entries:sortLibraryRotationRecords([...this.catalog.entries.filter(row=>row.id!==moved.id),moved],false)};
    this.render();this.sync();
  }
  canNavigateDuringSavedMove(){return this.active()&&this.scope&&!this.refreshing&&!this.visibilityPending&&this.owner.canNavigateRecordsDuringSavedMove;}
  canQueueDraftLoad(entry){
    return this.saved&&this.section==='rotations'&&this.canNavigateDuringSavedMove()&&this.selection.size<=1
      &&!this.owner.inlineSaved&&this.rows.get(entry.id)?.entry===entry
      &&!this.owner.isSavedMoveRow?.('rotations',entry.id);
  }
  canQueueRecovery(){return this.canNavigateDuringSavedMove()&&this.owner.canQueueSavedMoveRecovery;}
  sync(){
    // A visibility hold retires payload pixels, not the user's section. Keeping
    // the context also prevents the hidden Boards list from flashing into view.
    const active=this.active(),rotations=active&&this.section==='rotations',busy=this.blocked(),actionBusy=busy&&!this.canQueueRecovery(),multiple=this.selection.size>1;this.nav.hidden=!active;this.host.hidden=!rotations||!this.scope||this.visibilityPending;
    if(active){if(this.boardRail.parentElement!==this.boardPanel)this.boardPanel.append(this.boardRail);if(this.saved&&this.boardAdd&&this.boardAdd.parentElement!==this.boardPanel)this.boardPanel.append(this.boardAdd);if(this.owner.rotation?.boardsNav)this.owner.rotation.boardsNav.hidden=true;this.owner.library.dataset.deletedCategories='true';this.owner.library.dataset.deletedKind=this.section;}
    else{if(this.boardRail.parentElement===this.boardPanel)this.boardHome.insertBefore(this.boardRail,this.boardAnchor?.parentElement===this.boardHome?this.boardAnchor:null);if(this.owner.rotation?.boardsNav)this.owner.rotation.boardsNav.hidden=false;delete this.owner.library.dataset.deletedCategories;delete this.owner.library.dataset.deletedKind;}
    if(!active&&this.boardAdd?.parentElement===this.boardPanel)this.boardAddHome.insertBefore(this.boardAdd,this.boardAddAnchor?.parentElement===this.boardAddHome?this.boardAddAnchor:null);
    this.boardPanel.hidden=rotations;this.categories.hidden=!rotations;if(this.rotationPanel)this.rotationPanel.hidden=!rotations;if(this.boardAdd)this.boardAdd.hidden=active&&!this.saved;
    if(this.rotationAdd){this.rotationAdd.hidden=!this.saved;this.rotationAdd.disabled=!this.savedDrag?.ready()||!this.scope;}
    this.boardHeader.setAttribute('aria-expanded',String(active&&!rotations));this.rotationHeader.setAttribute('aria-expanded',String(rotations));this.boardHeader.disabled=this.rotationHeader.disabled=this.navigationBlocked();
    for(const button of this.categories.querySelectorAll('button')){button.disabled=busy&&!this.canNavigateDuringSavedMove();button.title=button.getAttribute('aria-label');}
    if(this.savedDrag){
      const ready=this.savedDrag.ready(),root=this.catalog?.categories.find(row=>row.parent===null)?.id;
      for(const value of this.rows.values()){const allowed=ready&&Boolean(value.entry.can_edit);if(value.row.draggable!==allowed)value.row.draggable=allowed;}
      for(const button of this.categories.querySelectorAll('[data-deleted-rotation-category]')){
        const allowed=ready&&Boolean(button.dataset.deletedRotationCategory)&&button.dataset.deletedRotationCategory!==root;
        if(button.draggable!==allowed)button.draggable=allowed;
      }
    }
    const remove=this.saved?'delete':'purge',removeLabel=this.saved?ROTATION_LABELS.DeleteRotation:ROTATION_LABELS.PurgeRotation;
    this.list.setAttribute('aria-label',this.saved?ROTATION_LABELS.Rotations:ROTATION_LABELS.DeletedRotationsHeading);
    const paintAction=(button,disabled)=>{
      if(button.hidden!==multiple)button.hidden=multiple;
      if(button.disabled!==disabled)button.disabled=disabled;
    };
    const selectionBlocked=busy&&!this.canNavigateDuringSavedMove();
    for(const [id,value]of this.rows){
      if(this.saved&&this.owner.isSavedMoveRow?.('rotations',id)){
        value.row.inert=true;value.row.dataset.savedMovePending='';
      }
      const selected=String(this.selection.has(id));
      if(value.row.dataset.selected!==selected){
        value.row.dataset.selected=selected;value.row.setAttribute('aria-selected',selected);value.choice.setAttribute('aria-pressed',selected);
      }
      if(value.choice.disabled!==selectionBlocked)value.choice.disabled=selectionBlocked;
      value.carousel?.setDisabled(selectionBlocked);
      paintAction(value.purge,actionBusy||!this.canAct(value.entry,remove));
      paintAction(value.restore,actionBusy&&!this.canQueueDraftLoad(value.entry)||!this.canAct(value.entry,'restore'));
      if(value.edit)paintAction(value.edit,busy||!value.entry.can_edit);
    }
    this.footer.hidden=!rotations||!multiple;this.restore.hidden=this.saved;this.purge.title=removeLabel;this.purge.setAttribute('aria-label',removeLabel);
    for(const [command,button]of [[remove,this.purge],['restore',this.restore]]){const count=this.selectedFor(command).length;button.disabled=actionBusy||!count||count>LIBRARY_SELECTION_LIMIT;}
    if(rotations){const bundled=this.owner.library.querySelector('[data-restore-bundled]');if(bundled)bundled.hidden=true;}
    const view=this.view??this.owner.view,layout=active?view+':'+this.section:view;
    if(this.layoutMode!==layout){this.layoutMode=layout;this.owner.libraryLayout?.view(view,{showCategories:Boolean(this.boardProjection)||undefined});}
    if(this.pendingWindow!=null)this.scheduleWindow();
  }
}
