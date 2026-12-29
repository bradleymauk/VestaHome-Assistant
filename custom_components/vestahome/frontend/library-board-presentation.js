import {captureLibrarySurfaceControls} from './library-surface-actions.js';
import {checkpointFailure,createLibraryBoardFrameReader,libraryError,matchesLibraryBoardRecord,openLibraryPresentation,readLibraryBoardEnvelope,readLibraryBoardPage,readLibraryBoardProjection,readLibraryBoardWindow,submitLibraryBoard,readVerifiedLibraryBoard,verifyLibraryPresentation} from './library-client.js';
import {renderStoredBoardPreview} from './board-renderer.js';
import {createColorPattern,PATTERN_COLORS} from './color-pattern.js';
import {catalogBoardName} from './catalog-display-text.js';
import {captureLibraryBoardViewport,revealLibraryRecord} from './library-layout.js';
import {LibraryInlineEditors} from './library-inline-editors.js';
import {LIBRARY_THUMBNAILS,LibraryReadSlot} from './library-navigation.js';
import {ContinuousBoardList} from './library-continuous-boards.js';
import {LibraryListKeyboard,libraryKeyboardTarget} from './library-list-keyboard.js';
import {appendLibraryRecordPreviewBadges} from './record-row.js';
import {friendlyDateTime} from './date-display.js';
import {libraryEmptyText,adoptLibraryBoardRecords,libraryBoardRecordRow,reconcileBoardRecord,reconcileInlineBoardPreview} from './library-board-rows.js';
import {boardPreviewNeedsMetadata,planLibraryBoardSelection,readLibraryBoardPresentationPreview,retainLibraryBoardSelection,LibraryBoardPreviewOwner} from './library-record-selection-reads.js';
import {watchLibraryWindow,reconcileBoardWindow} from './library-policy-watch.js';
import {canReadLibraryBoardSelection,canReadLibraryPresentation,libraryReadCurrent,libraryReadFailure,libraryWriteBlocked,publishLibraryBoardFrame,retainRecordPreview} from './record-read-scope.js';
import {projectBoardPeerWindow,rebaseBoardCursors,verifiedSavedBoardEdit} from './library-move-projection.js';
import {unknownLibraryOriginal} from './owned-library-ui.js';
import {beginWorkflowTiming} from './workflow-timing.js';
import {boardBatchArguments,bulkFailureText,isBoardRemovalBatch,projectBoardRemovalWindow,
  selectLibraryBoardCategory} from './library-bulk-actions.js';

const LIBRARY_BOARD_RECORD_PAGE_SIZE=32;

// The dialog shares page retirement, projection reads, and selected-preview
// admission. Catalog and typed records supply their own row rendering policies.
export class LibraryBoardPresentation {
  constructor(captureView=()=>()=>true){
    this.captureView=captureView;
    this.pageReads=new LibraryReadSlot();
    this.previews=new LibraryBoardPreviewOwner();
  }
  bindTypedRecords(host,client,display,savedId,categoryRail,names,hover,thumbnail,categoryEdit){
    this.names=names;
    this.host=host;this.display=display;this.savedId=savedId;this.epoch=0;
    this.categoryNames=new Map();
    this.client=client;
    this.categoryRail=categoryRail.host;
    this.railSource={
      host:this.categoryRail,savedId,
      select:(row,button,event)=>{
        if(event?.detail>1||this.category===row.id)return;
        this.categorySelectionRead=this.refresh(this.view,row.id);
        return this.categorySelectionRead;
      },
      closeEditor:()=>categoryEdit?.close(),syncInsets:()=>{},
      doubleClick:async button=>{
        const epoch=this.epoch;
        await this.categorySelectionRead;
        if(this.epoch===epoch&&this.category===button.dataset.categoryId&&button.isConnected)
          return categoryEdit?.open(button);
      },
    };
    this.rail=categoryRail;
    const library=this;
    this.detail=this.find('[data-detail]');
    this.previewHost=null;
    this.selectedPreviews=this.previews.forSurface(()=>canReadLibraryPresentation(this));
    this.hover=hover;this.thumbnail=thumbnail;
    this.hoverRows=new WeakMap();
    this.rowBindings=new Map();
    this.editors=new LibraryInlineEditors({
      state:()=>({connected:this.client.hass?.connection?.connected!==false,open:this.host.open!==false,
        view:this.view,epoch:this.epoch,generation:this.pageGeneration,working:this.changing}),
      changed:()=>{this.syncRename();this.watcher?.poke();},
      focus:input=>{input.focus();input.select?.();},
      saveSaved:()=>this.saveRename(),
    });
    this.keyboard=new LibraryListKeyboard({
      library:host,
      get inlineSaved(){return library.rename;},
      get view(){return library.view;},
      get pageEntries(){return library.visibleEntries();},
      get savedSelection(){return library.selected;},
      get deletedSelection(){return library.selected;},
      get savedAnchor(){return library.selectionAnchor;},
      get deletedAnchor(){return library.selectionAnchor;},
      get itemNext(){return library.cursor;},
      get itemPrevious(){return library.pageCursor;},
      get list(){return library.find('[data-items]');},
      get continuous(){return library.continuousBoards.api.enabled;},
      appendBoards:options=>library.continuousBoards.load(options),
      observeBoards:()=>library.continuousBoards.observe(),
      endBoards:()=>library.continuousBoards.end(),
      client:this.client,
      names,
      jumpLibraryList:key=>this.focusRecord(libraryKeyboardTarget(this.visibleEntries(),null,key)),
      selectAllRecordBoards:()=>this.selectAllRecordBoards(),
      selectLibraryItem:(row,_choice,modifiers)=>this.focusRecord(row.id,modifiers),
      selectDeletedItem:(row,modifiers)=>this.focusRecord(row.id,modifiers),
      navigateLibraryPage:(direction,options)=>this.navigate(direction,options),
    });
    this.continuousBoards=new ContinuousBoardList({
      get enabled(){return library.client.owned&&library.host.open!==false&&library.host.dataset.deletedKind!=='rotations'
        &&['saved','deleted'].includes(library.view);},
      get blocked(){return library.loading||library.appending||library.changing||library.drag||library.rename||library.client.unresolved;},
      get host(){return library.find('[data-items]');},
      get focused(){return this.host.getRootNode?.().activeElement;},
      get selection(){return library.selected;},
      get scope(){return library.boardListScope;},
      get entries(){return library.visibleEntries();},
      get next(){return library.cursor;},
      get view(){return library.view;},
      get session(){return library.client.generation;},
      get epoch(){return library.epoch;},
      get client(){return library.client;},
      commit:(entries,next)=>library.appendBoardRows(entries,next),
      draw:()=>library.updateSelectionActions(),
      settled:()=>library.updatePaging(),
      restoreFocus:()=>{}, // Appending keeps the existing focused node in place.
      restoreWindow:()=>library.refresh(library.view,library.category,null,true,true),
      reportFailure:error=>library.reportBoardPageFailure(error),
      select:(entry,modifiers)=>library.focusRecord(entry.id,modifiers),
    });
  }
  startPage(capture){
    return this.pageReads.start(capture);
  }
  finishPage(ticket){
    this.pageReads.finish(ticket);
  }
  async loadWindow(capture,begin,ticket=null){
    const read=ticket??this.startPage(capture);
    let stage;
    try{
      read.check();
      stage=begin(read);
      const projection=await stage.prepare();
      read.check();
      if(projection.admission){
        const {client,policy,pages,closing,check}=projection.admission;
        await verifyLibraryPresentation(client,policy,pages,check,{closing});
      }
      read.check();
      stage.adopt(projection);
      read.check();
      return await stage.paint(projection);
    }catch(error){
      if(!stage?.failed)throw error;
      return await stage.failed(error);
    }finally{
      try{stage?.settled?.();}
      finally{if(!ticket)this.finishPage(read);}
    }
  }
  retirePage(){
    this.pageReads.retire();
  }
  async readBoardObservation(client,category,authority,options,minimumGeneration,check){
    check();
    const page=await client.boardObservationPage(category,authority,options,check);
    check();
    if(minimumGeneration!=null&&BigInt(page.generation)<BigInt(minimumGeneration))
      throw libraryError('stale_page');
    return page;
  }
  readBoardPage(client,args,check){
    return readLibraryBoardPage(client,args,check);
  }
  readPageProjection(client,policy,check,{
    position,query,extent=()=>0,allowEmptyAnchor=false,readCategories,overlaps,readCatalog,
  }){
    return readLibraryBoardProjection(client,policy,check,{
      position,overlaps,readCategories,readCatalog,
      readPage:window=>readLibraryBoardWindow(client,query(window),check,policy,extent(window),{allowEmptyAnchor}),
    });
  }
  get boardListScope(){
    const page=this.reviewPage;
    if(!page||page.connection!==this.client.generation)return null;
    if(this.recordPageScope?.page!==page)this.recordPageScope={page,generation:page.generation,
      authority:{collection:page.collection,policy_revision:page.revision},...this.boardQuery()};
    return this.recordPageScope;
  }
  boardQuery(trashed=this.view==='deleted',category=this.category){
    return {category_id:category||null,trashed,recent:this.view!=='boards',
      ...(this.view==='boards'&&this.includeOriginals?.()?{include_originals:true}:{})};
  }
  appendBoardRows(entries,next){
    const previous=this.visibleEntries();
    this.cursor=next;
    this.completePage=!next&&!this.pageCursor;
    this.publishBoardRows(previous,entries);
  }
  reportBoardPageFailure(error){
    if(libraryReadFailure(error.code)==='authority'){
      this.retireReadProjection();
      this.status('Library access changed. Refresh to review current content.',true);
    }else this.status('Could not load more boards. Try Refresh.',true);
  }
  get rename(){return this.editors.saved;}
  refreshVisibleBoards(view=this.view){
    return this.refresh(view,this.category,null,true,view===this.view);
  }
  canNavigate(direction){
    return Boolean(this.reviewPage&&!this.loading&&!this.rename&&!this.drag&&(direction<0?this.pageCursor:this.cursor));
  }
  navigationWindow(){
    return {view:this.view,continuous:this.continuousBoards.api.enabled,scrollWindow:true,
      blocked:!this.reviewPage||this.loading||this.rename||this.drag||!canReadLibraryPresentation(this),
      entries:this.visibleEntries(),jump:key=>this.focusRecord((key==='Home'?this.visibleEntries()[0]:this.visibleEntries().at(-1))?.id),
      focus:id=>this.focusRecord(id),
      canPage:direction=>this.canNavigate(direction),navigate:(direction,options)=>this.navigate(direction,options),
      observe:()=>this.continuousBoards.observe()};
  }
  async navigate(direction,{selectionOffset=null,modifiers={}}={}){
    if(this.continuousBoards.api.enabled){
      if(direction>0)return this.continuousBoards.load({selectionOffset,modifiers});
      return;
    }
    if(!this.canNavigate(direction))return;
    const cursor=direction>0?this.cursor:this.previousCursor;
    const epoch=await this.refresh(this.view,this.category,cursor,true,false,direction);
    if(epoch!==this.epoch||!this.reviewPage)return;
    const entries=this.visibleEntries();
    if(selectionOffset!==null&&entries.length){
      const index=Math.max(0,Math.min(entries.length-1,selectionOffset<0?entries.length+selectionOffset:selectionOffset));
      return this.focusRecord(entries[index].id,modifiers);
    }
  }
  async save(name,category,message,admitted=()=>true){
    const epoch=this.epoch,page=this.reviewPage;
    if(!page||this.changing||this.client.unresolved||this.saveLookup||this.view==='deleted')return;
    const current=()=>{
      this.current(epoch);
      if(this.reviewPage!==page||!admitted())throw libraryError('owned_cancelled');
    };
    this.saveLookup=true;
    try{
      return await submitLibraryBoard({
        client:this.client,name,category,message,page,check:current,
        write:(command,args,options)=>this.change(command,args,page.generation,options.checkCurrent,options.review),
        confirm:(...args)=>this.confirmOverwrite?.(...args),
      });
    }catch(error){
      if(epoch===this.epoch&&error.code!=='owned_cancelled')this.status('Could not verify the saved board. Try Refresh.',true);
    }finally{this.saveLookup=false;}
  }
  updatePaging(){
    void this.continuousBoards?.resume();
    const nav=this.find('[data-carousel]');
    if(!nav)return;
    nav.hidden=this.continuousBoards.api.enabled||!this.cursor&&!this.pageCursor;
    this.find('[data-carousel-prev]').disabled=this.loading||!this.pageCursor;
    this.find('[data-carousel-next]').disabled=this.loading||!this.cursor;
  }
  recoveryControls(){
    const unresolved=this.client.unresolved,review=this.find('[data-owned-acknowledge]');
    review.hidden=!(this.reviewPage&&unknownLibraryOriginal(this.client));
    this.find('[data-reconcile]').hidden=!unresolved;
    this.find('[data-retry-library]').hidden=true;
    this.find('.outcome').hidden=!unresolved;
    this.presentationChanged?.();
  }
  handleKey(event){
    if((!this.reviewPage&&!this.canSelectRetainedRows)||this.drag||!canReadLibraryPresentation(this)||!['saved','deleted'].includes(this.view))return;
    return this.keyboard.handle(event,{loadedOnly:!this.reviewPage});
  }
  get canSelectRetainedRows(){
    // A retained display can accept local selection until its connection retires.
    // Fresh previews and record actions still need the admitted page.
    return !this.host.hidden&&this.host.open!==false&&this.boardDisplayAuthority?.connection===this.client.generation;
  }
  get working(){return this.changing;}
  get canBrowseSavedMove(){return Boolean(this.moveAuthority);}
  visibleEntries(){
    return [...this.find('[data-items]').children].flatMap(row=>{
      const binding=this.rowBindings.get(row.dataset.savedRow??row.dataset.deletedRow??row.dataset.item);
      return binding?[binding.record]:[];
    });
  }
  async selectAllRecordBoards(){
    const page=this.reviewPage,selected=this.selected,list=this.find('[data-items]'),epoch=this.epoch;
    if(!page||this.loading||this.appending||!canReadLibraryBoardSelection(this))return;
    const scope={collection:page.collection,policyRevision:page.revision,generation:page.generation};
    const stillVisible=libraryReadCurrent(this,()=>!this.host.hidden&&this.host.open!==false
      &&page.connection===this.client.generation&&page===this.reviewPage&&canReadLibraryBoardSelection(this));
    this.appending=true;
    try{
      return await selectLibraryBoardCategory(this.client,scope,this.boardQuery(),{
        list,surface:this.host,stillVisible,current:()=>stillVisible()&&selected===this.selected,
        publish:(entries,selection,anchor)=>{
          this.completePage=true;
          this.cursor=this.pageCursor=this.previousCursor=null;
          this.cursorStack=[];
          this.selected=selection;
          this.selectionAnchor=anchor;
          this.clearPreview();
          this.publishBoardRows(this.visibleEntries(),entries);
          this.syncEmptyBoardView();
          this.status('');
        },
        failed:failure=>{
          if(failure==='authority')this.retireReadProjection();
          this.status('Could not select the category. Review the current rows and try again.');
        },
      });
    }finally{
      if(epoch===this.epoch){
        this.appending=false;
        this.continuousBoards.observe();
      }
    }
  }
  focusRecord(identity,modifiers){
    const binding=this.rowBindings.get(identity);
    if(!binding)return;
    binding.preview.focus({preventScroll:true});
    revealLibraryRecord(this.find('[data-items]'),binding.row);
    return this.selectRow(binding.record,binding.epoch,modifiers);
  }
  find(selector){return this.host.querySelector(selector);}
  connect(hass,draft,workspace,load,{panel=this,observationScope,invalidated}={}){
    this.client.connect(hass);this.draft=draft;
    this.rail.activate(this.railSource);
    this.load=load;
    this.controls??=captureLibrarySurfaceControls(this.host);
    this.watcher?.cancel();this.watcher=null;
    if(!observationScope||workspace?.capabilities?.observation_version!==1)return;
    this.observeWindow=()=>watchLibraryWindow(panel,{records:this,workspace,scope:observationScope,invalidated});
    this.watcher=this.observeWindow();
  }
  close(){
    const restoreControls=this.controls;
    if(!restoreControls)return;
    this.watcher?.cancel();this.watcher=null;
    this.controls=this.observeWindow=null;
    this.draft=this.load=null;
    this.endDrag();this.editors.close('saved',false);
    this.retireReadProjection();
    this.rail.retire(this.railSource);
    this.find('[data-items]').classList.remove('thumbnail-list');
    this.find('[data-empty]').textContent='';
    restoreControls();
    this.status('');
  }
  disconnect(){this.pageRead?.retire();this.client.disconnect();}
  current(epoch){if(epoch!==this.epoch||this.host.hidden)throw libraryError('library_session_changed');}
  clearReadProjection(){
    this.reviewPage=this.pageGeneration=this.categoryProjection=this.boardDisplayAuthority=null;
    this.clearPreview();
    this.find('[data-items]').replaceChildren();
    this.rail.clear(this.railSource);
    this.rowBindings.clear();
    this.retainedRows=null;
    this.selected=new Set();
    this.selectionAnchor=null;
    this.updateSelectionActions();
  }
  retireReadProjection(){
    this.watcher?.cancel();
    this.endDrag();this.editors.close('saved',false);
    this.pageRead?.retire();
    this.pageRead=null;
    if(this.moveAuthority)this.changing=false;
    this.moveAuthority=null;
    this.epoch++;
    this.loading=this.appending=false;
    this.client.cancelReads();
    this.categoryNames.clear();
    this.clearReadProjection();
    this.updatePaging();
  }
  status(text,readFailed=false){
    this.find('[data-status]').textContent=text;this.readFailed=readFailed;
    this.presentationChanged?.();
  }
  readCategories(check,collection,prepared){
    return this.rail.read(this.railSource,this.client,
      this.boardQuery().include_originals?{include_originals:true}:{},check,prepared,collection);
  }
  async readProjection(trashed,category,cursor,check,extent,authority){
    if(!this.client.owned)await this.client.statusWhenIdle(check);
    check();
    const limit=this.view==='boards'&&this.thumbnail?LIBRARY_THUMBNAILS:LIBRARY_BOARD_RECORD_PAGE_SIZE;
    const firstPage=!cursor&&!(extent>limit);
    if(firstPage&&authority?.observation)
      return this.readObservedBoardProjection(category,trashed,limit,authority,check);
    const policy=await openLibraryPresentation(this.client,check,authority);check();
    if(firstPage&&policy.observation_version===1)
      return this.readObservedBoardProjection(category,trashed,limit,policy,check);
    const {categories,page:rows,cursor:admittedCursor}=await this.readPageProjection(this.client,policy,check,{
      position:{cursor},
      query:window=>({...this.boardQuery(trashed,category),cursor:window.cursor,limit,include_categories:true}),
      extent:()=>extent,
      readCategories:prepared=>this.readCategories(check,policy.collection,prepared),
    });check();
    return {policy,categories,rows,cursor:admittedCursor};
  }
  async readObservedBoardProjection(category,trashed,limit,baseline,check){
    const {collection,policy_revision}=baseline;
    const {page:rows,categories}=await readLibraryBoardEnvelope(
      async()=>({page:await this.readBoardObservation(this.client,category||null,{collection,policy_revision},
        {limit,recent:this.view!=='boards',trashed,includeOriginals:this.boardQuery().include_originals===true},baseline.generation,check)}),
      page=>this.readCategories(check,collection,page.category_page),check,{policyRevision:policy_revision});
    const policy={...rows.observation,generation:rows.generation,observation_version:1};
    return {policy,categories,rows,cursor:null};
  }
  clearSelection(){
    this.selected.clear();
    this.selectionAnchor=null;
    this.clearPreview();
    this.updateSelectionActions();
  }
  async refreshObserved(policy){
    const visible=this.observeVisibleRecords?.();
    if(visible)return visible;
    const viewing=this.captureView();
    const finish=['saved','deleted'].includes(this.view)&&beginWorkflowTiming('peerRefresh',this.client.product??'Flagship','boards');
    if(!finish)return this.refreshObservedBoards(viewing,policy);
    try{
      const result=await this.refreshObservedBoards(viewing,policy);
      finish(result?'ready':viewing()?'failed':'superseded');
      return result;
    }finally{finish('failed');}
  }
  async refreshObservedBoards(viewing,observedPolicy){
    const page=this.reviewPage,categories=this.categoryProjection,epoch=this.epoch;
    if(page&&categories?.generation===page.generation){
      const current=libraryReadCurrent(this,()=>viewing()&&this.reviewPage===page&&!this.changing&&!this.loading);
      const check=()=>{
        this.current(epoch);
        if(!current()||page.connection!==this.client.generation)throw libraryError('owned_cancelled');
      };
      try{
        const policy=observedPolicy??await openLibraryPresentation(this.client,check,
          {collection:page.collection,policy_revision:page.revision});
        check();
        if(page.generation===policy.generation&&!this.client.unresolved
          &&page.collection===policy.collection&&page.revision===policy.policy_revision)return epoch;
        const query=this.boardQuery();
        const refill=()=>this.refreshVisibleBoards();
        const result=await reconcileBoardWindow({
          client:this.client,scope:this.boardListScope,policy,check,categories,category:query.category_id,savedId:this.savedId,
          trashed:query.trashed,usersOnly:query.include_originals?false:undefined,
          cursors:this.boardCursors(),cursorScope:this.boardCursorScope(query),rows:()=>this.visibleEntries(),
          advance:()=>this.advanceUnchangedBoardWindow(page,categories,policy.generation),
          adopt:({previous,next,rebased})=>{
            if(next.retainsBoardWindow)this.installBoardCursors(rebased);
            this.publishPeerBoardWindow(page,next.categories,previous,next.entries);
            return epoch;
          },refill,
        });
        return result===true?epoch:result;
      }catch(error){
        if(this.epoch!==epoch||error.code==='owned_cancelled')return;
        if(libraryReadFailure(error.code)==='authority'){
          if(this.watcher?.context)throw error;
          this.clearReadProjection();
        }
      }
    }
    if(viewing())return this.refreshVisibleBoards();
  }
  boardCursors(){return [this.cursor,this.pageCursor,this.previousCursor,...(this.cursorStack??[])];}
  boardCursorScope(query){
    const kind=(query.include_originals?'catalog-':'')+(query.recent?'items-recent':'items');
    return [kind,query.category_id,query.trashed,this.client.product];
  }
  installBoardCursors(anchors){[this.cursor,this.pageCursor,this.previousCursor,...this.cursorStack]=anchors;}
  advanceBoardCursors(page,generation){
    const anchors=rebaseBoardCursors(this.boardCursors(),page,generation,this.boardCursorScope(this.boardQuery()));
    if(!anchors)return false;
    this.installBoardCursors(anchors);
    return true;
  }
  advanceUnchangedBoardWindow(page,categories,generation){
    if(!this.advanceBoardCursors(page,generation))return false;
    this.reviewPage={...page,generation};
    this.pageGeneration=generation;
    this.categoryProjection={...categories,generation};
    return true;
  }
  publishPeerBoardUpdate(page,categories,policy,delta){
    const previous=this.visibleEntries();
    const next=projectBoardPeerWindow(previous,categories,policy.generation,delta,{
      category:this.category,savedId:this.savedId,trashed:this.view==='deleted',
      hasContinuation:Boolean(this.cursor||this.pageCursor||this.previousCursor||this.cursorStack?.length),
    });
    if(!next)return false;
    if(next.retainsBoardWindow&&!this.advanceBoardCursors(page,policy.generation))return false;
    this.publishPeerBoardWindow(page,next.categories,previous,next.entries);
    return true;
  }
  publishPeerBoardWindow(page,categories,previous,next){
    this.reviewPage={...page,generation:categories.generation};
    this.pageGeneration=categories.generation;
    this.categoryProjection=categories;
    this.renderCategories(categories);
    this.publishBoardRows(previous,next);
    this.syncEmptyBoardView();
    this.status('');
  }
  publishBoardRows(previous,next,{sameView=true,reusableRows=this.rowBindings,recoverPreview=true}={}){
    ({selected:this.selected,anchor:this.selectionAnchor}=retainLibraryBoardSelection(next,this.selected,this.selectionAnchor,sameView));
    const original=previous&&new Map(previous.map(row=>[row.id,row]));
    const epoch=this.epoch;
    const selected=this.selected.size===1&&next.find(row=>this.selected.has(row.id));
    const hadPreview=Boolean(this.previewIdentity||this.previewRecord);
    const retained=selected&&retainRecordPreview(this.previewRecord,sameView,
      frame=>matchesLibraryBoardRecord(selected,frame,this.previewScope));
    const pending=selected&&selected.id===this.previewIdentity&&!this.previewRecord&&original?.get(selected.id)===selected;
    const restore=sameView&&captureLibraryBoardViewport(this.find('[data-items]'),this.host);
    this.reconcileBoardRows(next,reusableRows,sameView,original);
    this.updateSelectionActions();
    restore&&restore();
    if(!pending&&(!retained||!this.previewAttached(selected.id))){
      if(hadPreview)this.clearPreview();
      if(retained)this.paintPreview(retained);
      else if(selected&&(!previous||hadPreview))void this.preview(selected,epoch,recoverPreview);
    }
    if(this.view==='boards'&&this.thumbnail&&!this.selected.size&&next.length)
      void this.selectRow(next[0],epoch,undefined,recoverPreview);
    this.updatePaging();
  }
  reconcileBoardRows(entries,previous,sameView,unchanged=null){
    const host=this.find('[data-items]'),epoch=this.epoch;
    const isBoardsView=this.view==='boards'&&Boolean(this.thumbnail);
    const render=(row,prior)=>prior&&unchanged?.get(row.id)===row?prior:this.renderRow(row,epoch,prior);
    this.retainedRows=entries;
    this.rowBindings=adoptLibraryBoardRecords(host,entries,{
      previous:sameView?previous:null,selected:this.selected,horizontal:isBoardsView,render,
    });
    if(isBoardsView)this.fillSourceThumbnails();
  }
  async refresh(view,category='',cursor=null,recover=true,retain=false,direction=0,recoverPreview=true){
    const viewing=this.captureView();
    // Display proof survives a transient read failure. Mutation readiness
    // still requires the independently admitted reviewPage.
    if(this.boardDisplayAuthority&&this.boardDisplayAuthority.connection!==this.client.generation)
      this.clearReadProjection();
    const displayed=this.boardDisplayAuthority;
    const authority=displayed&&{...displayed,generation:this.pageGeneration??displayed.generation};
    const sameView=retain&&view===this.view&&category===this.category&&!cursor&&Boolean(authority);
    const extent=sameView&&view!=='boards'?this.visibleEntries().length:undefined;
    const reusableRows=this.rename?null:this.rowBindings;
    this.endDrag();
    // Retire this projection through its own epoch. The Rotation browser
    // shares the carrier and can keep its separately admitted point reads.
    const epoch=++this.epoch;this.view=view;this.category=category;this.pageGeneration=null;this.reviewPage=null;this.appending=false;
    return this.loadWindow(active=>libraryReadCurrent(this,()=>active()&&viewing()&&!this.host.hidden&&this.host.open!==false),
      read=>this.beginRecordWindow(read,{view,category,cursor,recover,direction,recoverPreview,
        authority,sameView,extent,reusableRows,epoch}));
  }
  beginRecordWindow(read,{view,category,cursor,recover,direction,recoverPreview,authority,sameView,extent,reusableRows,epoch}){
    const host=this.find('[data-items]');
    this.pageRead=read;
    const {current:readCurrent,check}=read;
    const retainPreview=sameView&&Boolean(this.previewRecord);
    this.loading=true;
    this.find('[data-owned-acknowledge]').hidden=true;
    this.editors.close('saved',false);
    if(!sameView){
      this.selected=new Set();this.selectionAnchor=null;this.keyboard.api.listTypeAhead=null;
    }
    this.updateSelectionActions();
    if(retainPreview){this.hover?.cancel();this.selectedPreviews.retire();}
    else this.clearPreview();
    if(!sameView){
      this.rowBindings=new Map();
      this.retainedRows=null;
      host.replaceChildren();
      this.find('[data-empty]').textContent='';
    }
    for(const {row,preview} of this.rowBindings.values())
      for(const control of row.querySelectorAll('button,input'))if(control!==preview)control.disabled=true;
    this.updatePaging();
    this.presentationChanged?.();
    const prepare=()=>read.read(attempt=>{
      if(attempt)cursor=null;
      return this.readProjection(view==='deleted',category,cursor,check,extent,authority);
    },{retry:recover,retryBusy:true});
    const adopt=projection=>{
      const {policy,categories,rows}=projection;
      cursor=projection.cursor;
      this.categoryProjection=categories;
      if(!cursor)this.cursorStack=[];
      else if(direction>0)this.cursorStack=[...(this.cursorStack??[]),this.pageCursor];
      else if(direction<0)this.cursorStack=this.cursorStack?.slice(0,-1)??[];
      this.previousCursor=this.cursorStack?.at(-1)??null;
      this.pageCursor=cursor;this.cursor=rows.next_cursor;this.pageGeneration=rows.generation;
      this.completePage=!cursor&&!rows.next_cursor;
      this.reviewPage={collection:policy.collection,generation:policy.generation,
        revision:policy.policy_revision,connection:this.client.generation};
      this.boardDisplayAuthority={collection:policy.collection,policy_revision:policy.policy_revision,
        connection:this.client.generation,generation:policy.generation,observation:policy.observation_version===1};
    };
    const paint=({categories,rows})=>{
      this.renderCategories(categories);
      this.publishBoardRows(null,rows.entries,{sameView,reusableRows,recoverPreview});
      this.recoveryControls();
      this.status('');
      this.syncEmptyBoardView();
      return epoch;
    };
    const failed=error=>{
      if(!readCurrent())return;
      const failure=libraryReadFailure(error.code);
      if(failure==='retired')return;
      if(failure==='authority')this.retireReadProjection();
      this.status(error.code==='unsupported_connected_library'?'Library storage is unavailable for this product.':'Could not load Library. Try Refresh.',true);
    };
    const settled=()=>{
      if(this.pageRead===read)this.pageRead=null;
      if(epoch!==this.epoch)return;
      this.loading=false;
      this.updatePaging();
      // The rail was drawn while this read still blocked writes. Publish readiness
      // only for the page that still owns the dialog, tab and connection.
      if(readCurrent()){
        if(this.observeWindow&&!this.watcher?.context&&this.reviewPage)this.watcher=this.observeWindow();
        this.presentationChanged?.();
      }
      this.watcher?.poke();
    };
    return {prepare,adopt,paint,failed,settled};
  }
  renderCategories(categories){
    this.categoryNames=new Map(categories.entries.map(row=>[row.id,row.name]));
    const saved=categories.entries.find(row=>row.id===this.savedId);
    const projection={...categories,counts:{...categories.counts,
      saved_active:saved?.active_count??'0',saved_deleted:saved?.deleted_count??'0'}};
    if(!this.rail.publish(this.railSource,projection,this.view,this.category))return;
    for(const target of this.categoryRail.querySelectorAll('[data-category-id]')){
      const id=target.dataset.categoryId;
      target.draggable=this.view==='saved'&&Boolean(id)&&id!==this.savedId&&!this.client.unresolved;
    }
  }
  canEdit(epoch){
    return epoch===this.epoch&&!this.host.hidden&&this.view==='saved'&&!!this.reviewPage&&
      !libraryWriteBlocked(this);
  }
  get drag(){return this.savedDrag?.source;}
  endDrag(){if(this.drag?.kind==='boards')this.savedDrag.clear();}
  renameRow(item,row,epoch){
    if(!this.canEdit(epoch)||this.rename)return;
    const editing=this.editors.createSaved(row,this.rowBindings.get(row.id).preview);
    const categories=new Map(this.categoryNames);
    if(!categories.has(row.category_id))categories.set(row.category_id,row.category_name??row.category_id);
    editing.select.replaceChildren(...[...categories].map(([id,label])=>new Option(label,id)));
    editing.select.value=row.category_id;
    editing.restoreFocus=item.querySelector('[data-saved-action="edit"]');
    this.editors.saved=editing;this.editors.attachSaved(editing);this.syncRename();
  }
  syncRename(){
    const editing=this.rename;
    if(!editing)return;
    let name;
    try{name=this.names.normalize(editing.input.value);}catch{editing.save.disabled=true;return;}
    editing.save.disabled=!this.canEdit(editing.epoch)||!name||!editing.select.value||
      name===editing.originalName&&editing.select.value===editing.originalCategory;
  }
  async saveRename(){
    const editing=this.rename;
    if(!editing||!this.editors.current('saved',editing)||!this.canEdit(editing.epoch))return;
    this.syncRename();
    if(editing.save.disabled)return;
    const name=this.names.normalize(editing.input.value),category_id=editing.select.value;
    const renamed=name!==editing.originalName,moved=category_id!==editing.originalCategory;
    const {identity,revision,epoch,generation}=editing;
    const before=this.host.getRootNode?.()?.activeElement||this.host.ownerDocument?.activeElement;
    this.editors.close('saved',!before||editing.element.contains(before)||before===editing.restoreFocus);
    await this.change(renamed&&moved?'edit':renamed?'rename':'move',
      {identity,revision,...(renamed?{name}:{}),...(moved?{category_id}:{})},generation);
    const root=this.host.getRootNode?.(),document=this.host.ownerDocument;
    const focused=root?.activeElement||document?.activeElement;
    if(this.epoch===epoch+1&&this.view==='saved'&&
        (!focused||focused===document?.body||focused===root?.host||focused===editing.restoreFocus))
      this.rowBindings.get(identity)?.row.querySelector('[data-saved-action="edit"]')?.focus();
  }
  get thumbnailNavigation(){
    return this.sourceNavigation?this.sourceNavigation():0;
  }
  fillSourceThumbnails(){
    const navigation=this.thumbnailNavigation,page=this.reviewPage,epoch=this.epoch;
    if(this.view!=='boards'||!this.thumbnail||navigation===null||!page)return;
    const bindings=[...this.rowBindings.values()].filter(binding=>!binding.item&&binding.read?.navigation!==navigation);
    const authority={collection:page.collection,policy_revision:page.revision};
    const current=libraryReadCurrent(this,()=>this.view==='boards'&&!this.host.hidden&&this.host.open!==false
      &&this.thumbnailNavigation===navigation&&this.reviewPage?.collection===page.collection&&this.reviewPage?.revision===page.revision);
    const check=()=>{if(!current())throw libraryError('owned_cancelled');};
    const rows=bindings.length<=LIBRARY_THUMBNAILS?bindings.map(binding=>binding.record):[];
    const readFrame=createLibraryBoardFrameReader(this.client,rows,page.generation,authority,check,this.previewScope);
    for(const binding of bindings)void this.fillThumbnail(binding,epoch,readFrame);
  }
  fillThumbnail(binding,epoch,readFrame=null){
    const navigation=this.thumbnailNavigation,id=binding.record.id;
    if(navigation===null||binding.item)return;
    if(binding.read?.navigation===navigation)return binding.read.task;
    const current=libraryReadCurrent(this,()=>this.view==='boards'&&!this.host.hidden&&this.host.open!==false
      &&this.thumbnailNavigation===navigation&&this.rowBindings.get(id)===binding);
    if(!current()||epoch!==this.epoch)return;
    const readPoint=()=>this.readPreview(binding.record,epoch,current);
    const task=readFrame?readFrame(binding.record,readPoint):readPoint();
    const read=binding.read={navigation,task};
    return publishLibraryBoardFrame(current,()=>task,item=>{
      binding.item=item;
      binding.visual=this.thumbnail(binding.row,item,epoch,binding.visual);
      this.sourcePreviewChanged?.();
    },error=>{
      if(libraryReadFailure(error.code)==='authority'){
        this.retireReadProjection();
        this.status('Library access changed. Refresh to review current content.',true);
      }
    }).finally(()=>{if(binding.read===read)binding.read=null;});
  }
  loadSelected(){
    const preview=this.previewRecord;
    const row=preview&&this.rowBindings.get(preview.id);
    const selected=()=>this.previewRecord===preview&&this.selected.size===1&&this.selected.has(preview.id);
    if(row&&matchesLibraryBoardRecord(row.record,preview,this.previewScope)&&this.reviewPage&&selected())
      return this.activateRow('load',row.row,row.record,row.epoch,selected);
  }
  renderRow(row,epoch,prior){
    const retained=matchesLibraryBoardRecord(row,prior?.item,this.previewScope)?prior.item:null;
    if(this.view==='boards'&&this.thumbnail){
      const button=prior?.row??document.createElement('button');
      button.type='button';button.dataset.item=row.id;
      button.setAttribute('aria-label',catalogBoardName(row));button.title=catalogBoardName(row);
      button.onclick=()=>this.selectRow(row,epoch);
      button.setAttribute('aria-pressed',String(this.selected.has(row.id)));
      const binding={record:row,row:button,button,preview:button,epoch,item:retained,read:null};
      binding.visual=this.thumbnail(button,retained??row,epoch,prior?.visual);
      return binding;
    }
    const trashed=this.view==='deleted';
    const record={...row,category_name:row.category_name??this.categoryNames.get(row.category_id)};
    const preview=prior?.button??document.createElement('button');
    preview.type='button';preview.dataset.item=row.id;
    let binding;
    const build=preview=>libraryBoardRecordRow(record,preview,{deleted:trashed,synced:true,
      capturedLabel:date=>date?friendlyDateTime(date):'',
      activate:command=>this.activateRow(command,binding.row,binding.record,binding.epoch)});
    binding=reconcileBoardRecord(record,preview,{context:this.view,prior,synced:true,build});
    binding.record=row;
    binding.epoch=epoch;
    binding.preview=preview;
    binding.item=retained;
    if(binding!==prior){
      preview.onclick=event=>this.selectRow(binding.record,binding.epoch,event);
      binding.row.onclick=event=>{if(!event.target.closest('button,input,select,a,form'))return preview.onclick(event);};
      preview.onpointerenter=event=>{if(event.pointerType!=='touch')this.hover?.schedule(preview);};
      preview.onfocus=()=>this.hover?.schedule(preview);
      preview.onpointerleave=preview.onblur=()=>this.hover?.cancel();
    }
    const {row:item,actions}=binding;
    preview.disabled=false;
    this.hoverRows.set(preview,row);
    for(const action of actions.children)action.disabled=this.client.unresolved||action.dataset.savedAction==='load'&&!this.load;
    if(this.view==='saved')item.draggable=!this.client.unresolved&&row.can_move!==false;
    return binding;
  }
  selectRow(row,epoch,event,recoverPreview=true){
    const retained=!this.reviewPage&&this.canSelectRetainedRows&&this.rowBindings.get(row.id)?.record===row;
    if((epoch!==this.epoch&&!retained)||this.rename)return;
    const entries=this.visibleEntries();
    if(!entries.some(entry=>entry.id===row.id&&entry.revision===row.revision&&entry.category_id===row.category_id))return;
    const selection=planLibraryBoardSelection(entries,this.selected,row.id,this.view,this.selectionAnchor,event);
    if(!selection)return;
    this.selected=new Set(selection.identities);this.selectionAnchor=selection.anchor;
    this.updateSelectionActions();
    const remaining=selection.identities.length===1&&entries.find(entry=>entry.id===selection.identities[0]);
    if(retained){
      if(this.previewIdentity!==remaining?.id)this.clearPreview();
      return;
    }
    if(remaining)return this.preview(remaining,epoch,recoverPreview);
    this.clearPreview();
  }
  captureHover(row,group){
    const entry=this.hoverRows.get(row);
    if(!entry||group!==this.rowBindings.get(entry.id)?.row)return null;
    const epoch=this.epoch,page=this.reviewPage;
    const owner={row,group,entry,epoch,page,readVerified:valid=>this.readPresentedBoard(entry,page,()=>{
      if(!valid())throw libraryError('owned_cancelled');
    },()=>this.readPreview(entry,epoch,valid))};
    return this.canPreviewHover(owner)?owner:null;
  }
  canPreviewHover({entry,epoch,page}){
    return Boolean(page)&&page===this.reviewPage&&epoch===this.epoch&&!this.host.hidden&&
      this.previewIdentity!==entry.id&&!this.drag&&!this.rename&&!this.changing&&!this.client.unresolved;
  }
  async activateRow(command,item,row,epoch,stillSelected=()=>true){
    const page=this.reviewPage;
    if(epoch!==this.epoch||!page||this.host.hidden||this.changing||this.client.unresolved)return;
    if(command==='edit')return this.renameRow(item,row,epoch);
    if(command==='load'){
      if(!this.load)return;
      const load=this.load;
      const pattern=this.captureBoardPattern?.(row);
      const current=libraryReadCurrent(this,()=>{
        const shown=this.rowBindings.get(row.id)?.record;
        return !this.host.hidden&&this.load===load&&!this.client.unresolved&&stillSelected()&&
          this.reviewPage?.collection===page.collection&&this.reviewPage?.revision===page.revision&&
          shown?.revision===row.revision&&shown.category_id===row.category_id;
      });
      const check=()=>{if(!current())throw libraryError('owned_cancelled');};
      try{
        const record=await readLibraryBoardPresentationPreview(this.client,row,check,{
          authority:{collection:page.collection,policy_revision:page.revision},generation:page.generation,
          scope:this.previewScope,readPoint:()=>this.readPreview(row,epoch,current),
        });
        if(pattern&&(record.color_pattern!==true||JSON.stringify(record.colors)!==JSON.stringify(PATTERN_COLORS)))
          throw libraryError('stale_revision');
        if(current())return load(pattern?createColorPattern(pattern,this.client.product):record.message,
          this.view==='deleted'||record.is_original?null:row.id);
      }catch(error){
        if(current()&&libraryReadFailure(error.code)!=='retired')
          this.status('Could not load the board into Playground. Try Refresh.');
      }
      return;
    }
    if(row['can_'+command]===false)return;
    return this.change(command,{identity:row.id,revision:row.revision},this.pageGeneration);
  }
  clearPreview(){
    this.hover?.cancel();
    this.selectedPreviews.retire();
    this.previewIdentity=null;this.previewRecord=null;
    this.patternChanged?.(null);
    if(this.previewHost===this.detail)this.detail.replaceChildren();
    else this.previewHost?.remove();
    this.previewHost=null;
    this.inlineBoardPreview=null;
    if(this.controls)this.find('[data-load]').disabled=true;
  }
  paintPreview(item){
    const binding=this.rowBindings.get(item.id);
    if(binding&&this.reviewPage?.connection===this.client.generation
      &&matchesLibraryBoardRecord(binding.record,item,this.previewScope))binding.item=item;
    const paint=(element,message)=>renderStoredBoardPreview(element,message,this.display,'Saved board preview');
    if(this.view==='boards'){
      this.previewHost=this.detail;
      this.detail.classList.add('board');
      paint(this.detail,item.message);
      appendLibraryRecordPreviewBadges(this.detail,item,{date:item.captured_utc});
    }else{
      const row=binding?.row;
      if(!row)return;
      const context=JSON.stringify([this.view,this.reviewPage?.connection,this.reviewPage?.collection,this.reviewPage?.revision]);
      this.inlineBoardPreview=reconcileInlineBoardPreview(this.inlineBoardPreview,row,item,{
        context,display:JSON.stringify(this.display),paint,synced:this.view==='saved',
      });
      this.previewHost=this.inlineBoardPreview.element;
    }
    this.previewIdentity=item.id;
    this.previewRecord=item;
    this.patternChanged?.(item);
    this.updateSelectionActions();
  }
  previewAttached(identity){
    if(!this.previewHost)return false;
    if(this.view==='boards')return this.previewHost===this.detail;
    const row=this.rowBindings.get(identity)?.row;
    return Boolean(row&&this.previewHost.parentElement===row);
  }
  preview(row,epoch,recover=true){
    const page=this.reviewPage,navigation=this.view==='boards'?this.thumbnailNavigation:0;
    const viewing=this.captureView();
    if(!page||epoch!==this.epoch||this.host.hidden||navigation===null||page.connection!==this.client.generation)return;
    const retained=retainRecordPreview(this.previewRecord,true,
      record=>matchesLibraryBoardRecord(row,record,this.previewScope));
    if(retained&&this.previewAttached(row.id))return;
    this.clearPreview();
    this.previewIdentity=row.id;
    const current=libraryReadCurrent(this,()=>{
      const shown=this.rowBindings.get(row.id)?.record;
      return viewing()&&!this.host.hidden&&this.reviewPage?.collection===page.collection
        &&this.reviewPage?.revision===page.revision&&(this.view!=='boards'||this.thumbnailNavigation===navigation)
        &&shown&&shown.revision===row.revision&&shown.category_id===row.category_id;
    });
    return this.selectedPreviews.select({
      previewProduct:this.view!=='boards'&&!this.rowBindings.get(row.id)?.item?.message?this.client.product:null,
      current,
      read:async(check,admitted)=>{
        const binding=this.rowBindings.get(row.id);
        return this.readPresentedBoard(row,page,check,
          ()=>binding?.read?.navigation===navigation?binding.read.task:this.readPreview(row,epoch,admitted));
      },
      publish:item=>this.paintPreview(item),
      failed:error=>{
        if(recover&&boardPreviewNeedsMetadata(error.code))return this.refresh(this.view,this.category,null,true,true,0,false);
        if(libraryReadFailure(error.code)==='authority')this.retireReadProjection();
        this.status('Could not load board preview. Try Refresh.',true);
      },
    });
  }
  readPresentedBoard(row,page,check,readPoint){
    return readLibraryBoardPresentationPreview(this.client,row,check,{
      authority:{collection:page.collection,policy_revision:page.revision},generation:page.generation,
      cached:this.rowBindings.get(row.id)?.item,scope:this.previewScope,readPoint,
    });
  }
  async readPreview(row,epoch,isCurrent=()=>true){
    const current=libraryReadCurrent(this,isCurrent);
    const check=()=>{this.current(epoch);if(!current())throw libraryError('owned_cancelled');};
    return readVerifiedLibraryBoard(this.client,row,check,this.previewScope);
  }
  get previewScope(){return {trashed:this.view==='deleted',product:this.client.product};}
  hasVerifiedPreview(identity){
    const binding=this.rowBindings.get(identity);
    return Boolean(binding&&this.reviewPage?.connection===this.client.generation&&!this.host.hidden&&
      matchesLibraryBoardRecord(binding.record,binding.item,this.previewScope));
  }
  async applyCommittedChange(command,args,result,page,epoch,allowPartial=false){
    if(command==='rename'&&this.view!=='deleted')return this.applyCommittedRename(args,result,page,epoch);
    if((isBoardRemovalBatch(command)||['delete','restore','purge'].includes(command))&&await this.applyCommittedRemoval(command,args,result,page,epoch))return true;
    if(this.view==='boards'||['move','edit','overwrite'].includes(command))return false;
    const created=command==='create';
    const partial=!this.completePage;
    if(partial&&(!allowPartial||created)||!this.pageGeneration||result.status!=='committed'||
      BigInt(result.generation)!==BigInt(page.generation)+1n||created&&this.rowBindings.size>=32)return false;
    const removed=created?[]:args.identities??[args.identity];
    if(removed.some(identity=>!this.rowBindings.has(identity)))return false;
    const matches=value=>value?.product===this.client.product&&value.generation===result.generation&&value.policy_revision===page.revision;
    const categories=await this.readCategories(()=>this.current(epoch),page.collection);this.current(epoch);
    if(!matches(categories)||categories.next_cursor)return false;
    let added;
    if(created){
      const latest=await this.client.page('page_items',{
        ...this.boardQuery(false),limit:1,
      },()=>this.current(epoch));this.current(epoch);
      added=latest?.entries?.[0];
      const reference=result.references[0];
      if(!matches(latest)||latest.entries.length!==1||added?.id!==reference.id||
        added.revision!==reference.revision||this.rowBindings.has(added.id))return false;
    }
    const count=this.view==='deleted'?'deleted':'active';
    const visible=this.category?categories.entries.find(row=>row.id===this.category)?.[count+'_count']:categories.counts[count];
    const retained=this.rowBindings.size+(created?1:-removed.length);
    if(visible==null||(partial?BigInt(visible)<BigInt(retained):visible!==String(retained)))return false;
    if(page.connection!==this.client.generation)return false;
    const previous=this.visibleEntries(),gone=new Set(removed);
    const next=added?[added,...previous]:previous.filter(row=>!gone.has(row.id));
    this.categoryProjection=categories;
    this.renderCategories(categories);
    this.pageGeneration=result.generation;
    this.reviewPage={...page,generation:result.generation};
    if(partial){
      // Every visible removal is proven, but the remaining page may have unloaded rows.
      this.cursor=this.pageCursor=this.previousCursor=null;
      this.cursorStack=[];
    }
    this.publishBoardRows(previous,next);
    if(!partial)this.syncEmptyBoardView();
    this.status('');
    return true;
  }
  async applyCommittedRemoval(command,args,result,page,epoch){
    const currentPage=this.reviewPage,categories=this.categoryProjection;
    const view=command==='delete_selected'||command==='delete'?'saved':'deleted';
    if(this.view!==view||!this.completePage||!currentPage||!this.client.owned
      ||currentPage.generation!==page.generation||currentPage.collection!==page.collection
      ||currentPage.connection!==page.connection||currentPage.revision!==page.revision)return false;
    const previous=this.visibleEntries();
    const input={command,args,result,page,categories,rows:previous,category:this.category,product:this.client.product};
    const projection=projectBoardRemovalWindow(input);
    if(!projection)return false;
    const check=()=>{
      this.current(epoch);
      if(this.reviewPage!==currentPage||this.categoryProjection!==categories||page.connection!==this.client.generation)
        throw libraryError('owned_cancelled');
    };
    const policy=await openLibraryPresentation(this.client,check,{collection:page.collection,policy_revision:page.revision});
    check();
    if(policy.generation!==result.generation)return false;
    this.categoryProjection=projection.categories;
    this.pageGeneration=result.generation;
    this.reviewPage={...currentPage,generation:result.generation};
    this.renderCategories(projection.categories);
    this.publishBoardRows(previous,projection.rows);
    this.syncEmptyBoardView();
    this.status('');
    return true;
  }
  async applyCommittedRename(args,result,page,epoch){
    const categories=this.categoryProjection,reference=result.references?.[0];
    if(result.status!=='committed'||result.references?.length!==1||reference.id!==args.identity
      ||categories?.generation!==page.generation||BigInt(result.generation)!==BigInt(page.generation)+1n)return false;
    const check=()=>{
      this.current(epoch);
      if(this.reviewPage!==page||page.connection!==this.client.generation)throw libraryError('owned_cancelled');
    };
    const policy=await openLibraryPresentation(this.client,check,{collection:page.collection,policy_revision:page.revision});
    check();
    if(policy.generation!==result.generation)return false;
    const prior=this.rowBindings.get(args.identity)?.record;
    const entry=prior?.revision===args.revision&&verifiedSavedBoardEdit(result,page.generation,policy,prior,
      {name:args.name,category:prior.category_id},this.client.product);
    if(entry)return this.publishPeerBoardUpdate(page,categories,policy,{renames:[entry]});
    const delta=await this.client.readPeerChanges(policy,'boards',page.generation,check);
    check();
    return delta?.renames?.length===1&&delta.renames[0].id===reference.id&&delta.renames[0].revision===reference.revision
      &&this.publishPeerBoardUpdate(page,categories,policy,delta);
  }
  syncEmptyBoardView(){
    const target=this.find('[data-empty]'),text=this.rowBindings.size?'':libraryEmptyText(this.view,{product:this.client.product,category:this.category});
    if(target.textContent!==text)target.textContent=text;
  }
  updateSelectionActions(){
    void this.continuousBoards?.resume();
    void this.selectedPreviews.sync();
    const load=this.find('[data-load]');
    load.hidden=this.view!=='boards';
    load.disabled=!this.load||!this.reviewPage||!this.previewRecord||!this.selected.has(this.previewRecord.id)||this.client.unresolved;
    const disabled=!this.pageGeneration||this.changing||this.client.unresolved||this.selected.size===0;
    for(const [command,view] of [['delete','saved'],['restore','deleted'],['purge','deleted']]){
      const action=this.find(`[data-${command}-selected]`);
      action.hidden=this.view!==view||this.selected.size<2;
      action.disabled=disabled||this.view!==view||
        [...this.selected].some(id=>this.rowBindings.get(id)?.record['can_'+command]===false);
    }
    for(const [identity,{row,preview}] of this.rowBindings){
      const selected=String(this.selected.has(identity));
      row.dataset.selected=selected;
      preview.setAttribute('aria-pressed',selected);
      const actions=row.querySelector('[data-saved-actions],[data-deleted-actions]');
      if(actions)actions.hidden=this.selected.size>1;
    }
  }
  async changeSelection(command,capture=null){
    const page=this.reviewPage,epoch=this.epoch;
    if(!page||!this.pageGeneration||libraryWriteBlocked(this)||
      this.view!==(command==='delete_selected'?'saved':'deleted'))return;
    if(capture){
      if(capture.page!==page||capture.epoch!==epoch||capture.client!==this.client)return;
    }else if(this.selected.size<2||[...this.selected].some(id=>this.rowBindings.get(id)?.record['can_'+command.split('_')[0]]===false))return;
    const presentation=capture?.presentation??{needsRead:false};
    const check=()=>{
      this.current(epoch);
      if(page.connection!==this.client.generation)throw libraryError('library_session_changed');
    };
    this.changing=true;
    this.endDrag();
    this.updateSelectionActions();
    let failure;
    try{
      if(capture)await this.recovery.executeOwnedBulk(capture,check,true,this);
      else await this.recovery.reviewBoardSelection(command,this,check,{page,epoch,presentation});
    }catch(error){
      failure=error;
    }finally{
      this.changing=false;
      if(epoch===this.epoch){
        this.updateSelectionActions();
        this.recoveryControls();
        let current=epoch;
        if(failure&&!failure.targetDenied&&libraryReadFailure(failure.code)==='authority'){
          this.retireReadProjection();
          current=this.epoch;
        }else if(!this.client.unresolved&&(presentation.needsRead||failure&&libraryReadFailure(failure.code)==='retry')){
          current=await this.refresh(this.view,this.category,null,true,true);
        }
        if(current===this.epoch&&failure?.bulkProgress&&(failure.code!=='owned_cancelled'||failure.bulkProgress.completed))
          this.status((failure.code==='library_checkpoint_unavailable'?checkpointFailure+' ':'')+bulkFailureText(failure.bulkProgress));
      }
      this.watcher?.poke();
    }
  }
  // The typed records surface has its own DOM bindings and view lifetime.
  // Admission, verified counts, membership and refill are owned by Saved.
  get pageScope(){return this.boardListScope;}
  get pageEntries(){return this.retainedRows??[];}
  mutation(action,args,check,options){
    check();
    return this.client.mutate(action,args,options);
  }
  async settleBoardBatch(part,result,check,recovered){
    if(recovered)return; // The original lookup refreshes the current view once.
    const {command,entries,page,epoch,generation}=part;
    const painted=await this.applyCommittedChange(command,boardBatchArguments(entries,generation),result,
      {...page,generation},epoch,true);
    check();
    if(!painted||!this.completePage)part.presentation.needsRead=true;
  }
  get categoryPage(){return this.categoryProjection;}
  get savedSelection(){return this.selected;}
  get deletedSelection(){return this.selected;}
  get completeBoardWindow(){return this.completePage;}
  beginBoardMove(move){
    this.moveAuthority=move;
    this.changing=true;
    this.updateSelectionActions();
  }
  finishBoardMove(move){
    if(this.moveAuthority!==move)return;
    this.moveAuthority=null;
    this.changing=false;
    this.recoveryControls();
    this.updateSelectionActions();
    this.watcher?.poke();
  }
  publishSavedMoveWindow({previous,entries,categories,complete}){
    this.categoryProjection=categories;
    this.renderCategories(categories);
    this.pageGeneration=categories.generation;
    this.reviewPage={...this.reviewPage,generation:categories.generation};
    this.completePage=complete;
    this.publishBoardRows(previous,entries);
    if(complete)this.syncEmptyBoardView();
  }
  refillBoardWindow(){
    if(!this.loading)return this.refresh(this.view,this.category,null,true,true);
  }
  async acknowledgeOriginal(){
    const pending=unknownLibraryOriginal(this.client),page=this.reviewPage,epoch=this.epoch;
    if(this.changing||!page||!pending)return;
    const admitted=()=>{
      if(epoch!==this.epoch||this.host.hidden||page!==this.reviewPage||pending!==this.client.pending)
        throw libraryError('owned_cancelled');
    };
    this.changing=true;
    try{
      const original=await this.client.ownedWriter.reviewAndRecoverOriginal({
        expected:page,admitted,confirm:review=>this.confirmLibraryReview?.(review),
      });
      if(!original)return;
      this.current(epoch);
      await this.refreshOriginalOutcome(original,epoch);
    }catch(error){
      if(epoch===this.epoch&&error.code!=='owned_cancelled'){
        if(libraryReadFailure(error.code)==='authority'){
          this.retireReadProjection();
          this.status('Library access changed. Refresh to review current content.',true);
          return;
        }
        const current=error.code==='stale_generation'?await this.refresh(this.view,this.category):epoch;
        if(current===this.epoch)this.status('Review the latest Library before acknowledging the previous change.');
      }
    }finally{this.changing=false;this.watcher?.poke();}
  }
  async refreshOriginalOutcome(original,epoch){
    const check=()=>this.current(epoch);
    await this.recovery.confirmRecovered(this.host,original,check,this);
    // A bounded refill owns the new epoch and has already updated controls.
    if(this.epoch===epoch)this.recoveryControls();
  }
  async change(command,args,expectedGeneration,admit=null,review=null){
    if(this.changing||command!=='reconcile'&&this.client.unresolved)return;
    this.endDrag();
    const page=this.reviewPage;
    this.changing=true;
    this.updateSelectionActions();
    const epoch=this.epoch;
    try{
      if(command!=='reconcile'&&(!page||page.connection!==this.client.generation))
        throw libraryError('library_session_changed');
      const result=command==='reconcile'?await this.client.reconcile():await this.client.mutate(command,args,{
        expectedGeneration,expectedCollection:page.collection,expectedPolicyRevision:page.revision,
        review,requestDelta:this.client.owned&&(['rename','delete','restore','purge'].includes(command)||isBoardRemovalBatch(command)),
        checkCurrent:()=>{this.current(epoch);admit?.();},
      });
      this.current(epoch);
      if(result.status==='pending'){
        const loaded=await this.refresh(this.view,this.category);
        if(loaded===this.epoch)this.status('The original outcome is unavailable. Review the current Library before acknowledging.');
        return;
      }
      if(command==='reconcile')await this.refreshOriginalOutcome(result,epoch);
      else{
        if(!await this.applyCommittedChange(command,args,result,page,epoch))
          await this.refresh(this.view,this.category,null,true,true);
      }
      return result;
    }catch(error){
      if(epoch===this.epoch){
        if(error.code==='owned_cancelled')return;
        if(isBoardRemovalBatch(command)&&libraryReadFailure(error.code)==='authority'){
          this.retireReadProjection();
          this.recoveryControls();
          this.status('Library access changed. Refresh to review current content.',true);
          return;
        }
        if(['stale_generation','stale_revision','library_session_changed'].includes(error.code)&&!this.client.unresolved){
          const loaded=await this.refresh(this.view,this.category);
          if(loaded===this.epoch)this.status('The Library changed. Review the current rows and try again.');
          return;
        }
        this.recoveryControls();
        this.status(error.code==='library_checkpoint_unavailable'?checkpointFailure:
          this.client.unresolved?'Check the original outcome before making another change.':'Could not change the Library. Try Refresh.');
      }
    }finally{this.changing=false;this.updateSelectionActions();this.watcher?.poke();}
  }
}
