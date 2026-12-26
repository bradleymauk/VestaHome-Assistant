import {libraryEmptyText} from './library-board-rows.js';
import {appendLibraryRecordPreviewBadges,recordRow} from './record-row.js';
import {RotationCarousel,rotationTimingCaption} from './rotation-components.js';
import {validateRotation} from './rotation-definition.js';
import {buttonFamily} from './button-families.js';
import {editButton,trashButton,LIBRARY_COPY_ICON} from './library-icons.js';
import {ROTATION_LABELS} from './board-labels.js';
import {libraryDragPreview,matchesProjectionValue,reconcileCategoryRows,revealLibraryRecord} from './library-layout.js';
import {recordNavigationIndex,recordPageSize} from './record-navigation.js';
import {readRotationPreviewPage,readVisibleRotationPreviews} from './rotation-preview-reader.js';
import {beginLibraryTiming,measureLibraryWork} from './library-timing.js';
import {RotationBrowseMenu} from './rotation-browser-menu.js';
import {deleteSavedRotation} from './rotation-lifecycle.js';
import {canReadLibraryPresentation,libraryReadFailure,libraryWriteBlocked,recordReadCurrent,retainRecordPreview} from './record-read-scope.js';
import {MAX_LIBRARY_READ_RETRIES} from './library-navigation.js';
import {appendRotationPage} from './rotation-metadata.js';
import {libraryRecordRotationPolicy,libraryRecordRotationMetadata} from './library-record-rotation-reader.js';
import {libraryMoveFloor,onlyLibraryMovesSince,retainedRotationMovePreview} from './library-move-projection.js';

export const ROTATION_BROWSER_PAGE_SIZE=20;
const EMPTY=Object.freeze([]);
const stalePage=()=>Object.assign(new Error('Rotation Library changed.'),{code:'stale_page'});
const metadataOnly=({definition,occurrences,...metadata})=>metadata;
const property=(element,key,value)=>{if(element[key]!==value)element[key]=value;};

// Scroll through verified definition batches without adopting a draft or
// queuing writes. Foreground operations retain priority over preview reads.
export class RotationBrowser{
  constructor(editor,host){this.editor=editor;this.host=host;this.epoch=0;this.offset=0;this.extent=ROTATION_BROWSER_PAGE_SIZE;this.records=new Map();this.carousels=new Map();this.contextMenu=new RotationBrowseMenu(this);host.dataset.rotationBrowser='';host.hidden=true;host.addEventListener('contextmenu',event=>this.contextMenu.open(event));host.addEventListener('keydown',event=>{if(event.key==='ContextMenu'||event.shiftKey&&event.key==='F10')this.contextMenu.open(event);else this.key(event);});host.addEventListener('scroll',event=>{if(event.target===this.host.querySelector('.rotation-browser-rows'))this.refreshPreviewWindow();},true);}
  refreshPreviewWindow(){
    const rows=this.visiblePreviewRows([...this.records.values()]);
    if(this.previewEligible()&&!this.previewDrain&&rows.some(row=>!row.definition||row.occurrences===null))
      void this.browse({reset:false,retainVerified:true,metadataFirst:true});
    return this.more();
  }
  visiblePreviewRows(records){
    const list=this.host.querySelector('.rotation-browser-rows');
    if(!list?.clientHeight)return records.slice(0,ROTATION_BROWSER_PAGE_SIZE);
    const viewport=list.getBoundingClientRect();
    const visible=[...list.querySelectorAll('[data-record]')].findIndex(row=>row.getBoundingClientRect().bottom>viewport.top);
    return records.slice(Math.max(0,visible),Math.max(0,visible)+ROTATION_BROWSER_PAGE_SIZE);
  }
  more(){
    const list=this.host.querySelector('.rotation-browser-rows');
    if(!list||!list.clientHeight||list.scrollHeight-list.scrollTop-list.clientHeight>160
      ||this.offset+this.extent>=this.entries().length&&!this.editor.navigation.window?.next){this.morePending=false;return;}
    this.morePending=true;
    if(!this.previewEligible()||!this.authorized()||this.readOwner||this.previewPending||this.previewDrain)return;
    this.morePending=false;this.extent+=ROTATION_BROWSER_PAGE_SIZE;return this.browse({reset:false,retainVerified:true});
  }
  clear(){this.contextMenu?.close(false);this.retirePreview();this.morePending=false;this.moreScheduled=null;this.readOwner=null;this.epoch++;this.displayed=null;this.verified=null;this.finishDrag();this.records.clear();for(const carousel of this.carousels?.values()||[])carousel.dispose();this.carousels?.clear();this.host.replaceChildren();this.host.removeAttribute('aria-busy');this.host.hidden=true;}
  authorized(){const nav=this.editor.navigation;return Boolean(nav.loaded&&this.verified?.collection===nav.collection&&this.verified.policyRevision===nav.policyRevision&&this.verified.generation===nav.generation);}
  get actionScope(){return this.editor.actionScope??this.editor.owner;}
  busy(){return !canReadLibraryPresentation(this.actionScope)||!!this.editor.refreshPending&&!this.editor.refreshRetained||this.host.getAttribute('aria-busy')==='true'&&!this.readOwner?.background;}
  current(row,{inFlight=false}={}){
    return Boolean(row?.definition&&this.editor.active&&this.editor.rotationsNav.open&&this.authorized()
      &&this.records.get(row.id)===row&&(inFlight||!this.busy()));
  }
  canQueue(value,action){
    const editor=this.editor,owner=editor.owner;
    if(!owner.getCarouselMutations)return this.canEdit(value);
    return Boolean(value?.definition&&value.can_edit&&!editor.showDeleted&&editor.active&&editor.rotationsNav.open
      &&!editor.refreshPending&&!editor.note?.changing&&this.authorized()&&this.records.get(value.id)===value
      &&owner.admitsCarouselGesture(this.actionScope.client)&&owner.getCarouselMutations().canAccept(value.id,'rotation',action));
  }
  enqueue(value,action,run){
    if(!this.canQueue(value,action))return false;
    const editor=this.editor,owner=editor.owner,nav=editor.navigation,epoch=editor.epoch,session=owner.librarySession;
    const {collection,policyRevision}=nav,category=nav.selected;
    if(!owner.getCarouselMutations)return run();
    const client=this.actionScope.client,generation=client.generation;
    const current=()=>this.actionScope.client===client&&client.generation===generation&&!client.unresolved
      &&owner.library.open&&owner.workspace.isConnected&&session===owner.librarySession
      &&editor.active&&editor.rotationsNav.open&&!editor.showDeleted&&!editor.note?.changing
      &&epoch===editor.epoch&&nav===editor.navigation&&nav.selected===category
      &&nav.collection===collection&&nav.policyRevision===policyRevision
      &&nav.items.some(row=>row.id===value.id&&row.revision===value.revision&&row.category_id===value.category_id&&row.can_edit);
    const accepted=owner.getCarouselMutations().enqueue({id:value.id,client,type:'rotation',action,current,run});
    if(accepted&&action==='move'&&editor.savedSelect?.value===value.id){
      const values=[...this.records.values()],index=values.indexOf(value),next=[...values.slice(index+1),...values.slice(0,index).reverse()].find(row=>!owner.isCarouselMovePending?.(row.id));
      editor.savedSelect.value=next?.id||'';editor.selectSaved();
    }
    return accepted;
  }
  select(row){if(!this.current(row))return;const selector=this.editor.savedSelect;
    // A pending category can narrow the hidden selector before its old verified
    // rows are replaced. Keep the clicked row's exact identity available to Edit.
    if(selector.options&&![...selector.options].some(option=>option.value===row.id))selector.append(new Option(row.name,row.id));
    selector.value=row.id;this.editor.selectSaved();}
  canUseRow(row){
    return this.current(row)&&!this.editor.showDeleted&&!libraryWriteBlocked(this.actionScope)
      &&!this.editor.owner.isCarouselMutationPending?.(row.id,this.actionScope.client);
  }
  canEdit(row){return this.canUseRow(row)&&row.can_edit;}
  canCopy(row){return this.canUseRow(row)&&!this.editor.pending;}
  edit(row){if(!this.canEdit(row))return;this.select(row);return this.editor.load();}
  copy(row){
    if(!this.canCopy(row))return;
    const editor=this.editor,epoch=this.epoch,editorEpoch=editor.epoch;
    const current=()=>{if(epoch!==this.epoch||editorEpoch!==editor.epoch||!editor.active||!editor.rotationsNav.open||this.records.get(row.id)!==row)throw stalePage();};
    return editor.useHistory(async (check,policy)=>{
      const value=await editor.request('rotation_get',{identity:row.id},policy);check();
      if(value?.id!==row.id||value.revision!==row.revision||value.trashed||value.category_id!==row.category_id)throw stalePage();
      return value;
    },current,{copySaved:true});
  }
  key(event){
    if(event.key==='Escape'&&this.drag){event.preventDefault();event.stopPropagation();this.finishDrag();return;}
    if(event.defaultPrevented||event.isComposing||event.keyCode===229||event.altKey)return;
    const row=event.target.closest('[data-record]');if(!row)return;
    const action=event.target.closest('[data-record-action]');
    if((event.key==='Delete'||event.key==='Enter')&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey
      &&!event.target.closest('input,textarea,select,[contenteditable]:not([contenteditable="false"])')&&(event.key==='Delete'||!action)){
      const selected=this.records.get(this.editor.savedSelect.value);
      if(!selected||!this.current(selected))return;
      event.preventDefault();event.stopPropagation();
      if(event.repeat)return;
      if(event.key==='Delete'){if(this.canQueue(selected,'delete'))return this.remove(selected);}
      else return this.edit(selected);
      return;
    }
    if(action||!['ArrowUp','ArrowDown','Home','End','PageUp','PageDown'].includes(event.key))return;
    const values=[...this.records.values()].filter(value=>!this.editor.owner.isCarouselMovePending?.(value.id)),index=values.findIndex(value=>value.id===row.dataset.record);if(index<0||!this.current(values[index]))return;
    const list=this.host.querySelector('.rotation-browser-rows');
    const next=recordNavigationIndex(event.key,index,values.length,recordPageSize(list,row));
    event.preventDefault();event.stopPropagation();if(!event.ctrlKey&&!event.metaKey)this.select(values[next]);
    const choice=list.querySelector('[data-record="'+values[next].id+'"]').querySelector('.record-row-select');
    for(const button of list.querySelectorAll('.record-row-select'))button.tabIndex=button===choice?0:-1;
    choice.focus({preventScroll:true});revealLibraryRecord(list,choice);
  }
  startDrag(value,row,event){
    if(!this.canQueue(value,'move')||!event.dataTransfer||event.target.closest('[data-record-action]')){event.preventDefault();return;}
    event.stopPropagation();this.finishDrag();this.drag={id:value.id,revision:value.revision,category_id:value.category_id,epoch:this.editor.epoch,scope:this.editor.scope,...(this.editor.navigation.collection?{collection:this.editor.navigation.collection}:{})};event.dataTransfer.clearData();event.dataTransfer.setData('text/vestahome-rotation',this.editor.scope+':'+value.id);event.dataTransfer.effectAllowed='move';this.editor.owner.library?.classList.add('rotation-category-dragging');
    const message=value.definition?.entries[0]?.message;
    const board=message&&row.ownerDocument?row.ownerDocument.createElement('div'):null;
    if(board){board.className='board';this.editor.owner.board(board,message);}
    this.dragPreview=libraryDragPreview(row,event,{label:value.name,board});
  }
  finishDrag(){this.drag=null;this.dragPreview?.();this.dragPreview=null;this.editor.owner.library?.classList.remove('rotation-category-dragging');this.editor.categories?.clearDrops?.();for(const row of this.editor.navigation.host?.querySelectorAll('[data-rotation-drop]')||[])delete row.dataset.rotationDrop;this.schedulePreview();}
  async remove(row){
    const target={id:row.id,revision:row.revision};
    return this.enqueue(row,'delete',()=>this.editor.run(async check=>{
      // Deleting a saved source does not discard its current editable draft.
      const result=await deleteSavedRotation(this.editor,target,this.editor.navigation,check);
      if(!result)return;
      if(this.editor.savedSelect.value===target.id)this.editor.savedSelect.value='';
      if(!result.delta||!await this.editor.applyBrowseRotationDelta(result,row,null,check))await this.editor.refreshSources(check);
    }));
  }
  entries(){const navigation=this.editor.navigation;return navigation.selected===''?navigation.items:navigation.byCategory.get(navigation.selected)||EMPTY;}
  stageObservedRows(reset=false){
    const {collection,generation,policyRevision,selected,moveFloors}=this.editor.navigation;
    const entries=this.entries();
    if(reset){this.offset=0;this.extent=ROTATION_BROWSER_PAGE_SIZE;}
    this.offset=Math.min(this.offset,Math.max(0,Math.floor((entries.length-1)/ROTATION_BROWSER_PAGE_SIZE)*ROTATION_BROWSER_PAGE_SIZE));
    const sameAuthority=this.displayed?.collection===collection&&this.displayed.policyRevision===policyRevision;
    const onlyMoves=sameAuthority&&onlyLibraryMovesSince({generation,move_floors:moveFloors},libraryMoveFloor(this.editor.client?.product,'rotations'),this.displayed.generation);
    const staged=entries.slice(this.offset,this.offset+this.extent).map(row=>{
      if(onlyMoves){
        const moved=retainedRotationMovePreview(this.records.get(row.id),row);
        if(moved)return moved;
      }
      const value=retainRecordPreview(this.records.get(row.id),sameAuthority,value=>Boolean(value.definition)
        &&value.revision===row.revision&&value.category_id===row.category_id
        &&value.can_edit===row.can_edit&&value.trashed===Boolean(this.editor.showDeleted));
      if(!value)return metadataOnly(row);
      return this.displayed.generation===generation?value:{...value,occurrences:null};
    });
    this.verified=null;
    this.displayed={collection,policyRevision,generation};
    this.paintRows(staged,selected,reset);
    return [...this.records.values()];
  }
  adoptMetadataChange(prior,row,proof=null){
    const previous=this.records.get(row.id);
    if(previous?.revision===prior.revision&&previous.category_id===prior.category_id){
      if(row.trashed)this.records.delete(row.id);
      else this.records.set(row.id,{...previous,...row});
      const verified=this.verified;
      // The caller has checked this exact one-step metadata-only commit and its
      // fresh closing policy. It changed no occurrence or unrelated definition.
      if(verified&&proof&&(row.trashed||proof.definition_unchanged===true)&&proof.collection===verified.collection
        &&proof.policy_revision===verified.policyRevision&&proof.base_generation===verified.generation
        &&/^[0-9]+$/.test(proof.generation)&&BigInt(proof.generation)===BigInt(verified.generation)+1n)
        this.verified={...verified,generation:proof.generation};
    }
  }
  previewEligible(){const editor=this.editor,owner=editor.owner;return editor.active&&editor.rotationsNav.open&&editor.navigation.loaded
    &&owner.library?.open!==false&&owner.workspace.isConnected!==false&&canReadLibraryPresentation(this.actionScope)
    &&(!editor.refreshPending||editor.refreshRetained||editor.canBrowseRetainedCatalog?.())&&!this.drag&&!owner.drag
    &&!owner.carouselMutations?.active&&!owner.carouselMutations?.pending?.length;}
  retirePreview(resume=false){
    const read=this.previewRead;if(read){if(resume&&!read.retired&&!this.previewPending)this.previewPending=read.request;read.retired=true;}
    this.previewScheduled=null;if(!resume){this.previewPending=null;this.deferredBackfill=false;}
  }
  async finishDeferredBackfill(){
    if(!this.deferredBackfill||!this.previewEligible())return;
    this.deferredBackfill=false;this.schedulePreview();await this.previewTask;
  }
  browse({reset=true,retainVerified=false,metadataFirst=false}={}){
    if(reset){this.morePending=false;this.moreScheduled=null;}
    if(reset)this.extent=ROTATION_BROWSER_PAGE_SIZE;
    const items=this.entries();this.offset=reset?0:Math.max(0,Math.min(this.offset,Math.max(0,Math.floor((items.length-1)/ROTATION_BROWSER_PAGE_SIZE)*ROTATION_BROWSER_PAGE_SIZE)));
    const request={category:this.editor.navigation.selected,offset:this.offset,reset,retainVerified,metadataFirst,extent:this.extent};
    const reading=this.previewRead;if(reading&&!reading.retired&&Object.keys(request).every(key=>request[key]===reading.request[key]))return this.previewTask;
    this.previewPending=request;this.previewScheduled=null;if(reading)reading.retired=true;
    if(this.previewDrain)return this.previewTask;
    if(!this.previewEligible())return;
    const task=this.drainPreviews();this.previewTask=task;return task;
  }
  schedulePreview(){
    if(!this.previewPending||this.previewScheduled||this.previewDrain||!this.previewEligible())return;
    const ticket={};this.previewScheduled=ticket;
    this.previewTask=Promise.resolve().then(()=>{if(this.previewScheduled!==ticket)return;this.previewScheduled=null;if(!this.previewEligible())return;const task=this.drainPreviews();this.previewTask=task;return task;});
  }
  async drainPreviews(){
    this.previewDrain=true;
    try{while(this.previewPending&&this.previewEligible()){
      let request=this.previewPending;this.previewPending=null;
      if(request.category!==this.editor.navigation.selected)request={...request,category:this.editor.navigation.selected,offset:0,reset:true};
      this.offset=request.offset;
      const editor=this.editor,owner=editor.owner,editorEpoch=editor.epoch;
      const read={request,retired:false};this.previewRead=read;
      const current=recordReadCurrent(owner,owner.library,()=>this.previewRead===read&&!read.retired&&editor.epoch===editorEpoch&&editor.active&&editor.rotationsNav.open);
      const check=()=>{if(!current()||!this.previewEligible())throw Object.assign(new Error('Rotation browser changed.'),{code:'owned_cancelled'});};
      try{
        const nav=editor.navigation,window=nav.window;
        if(window?.next&&this.offset+this.extent>nav.items.length){
          const client=editor.client??owner.client;
          const valid=()=>{check();if(nav.window!==window||window.category!==nav.selected)throw stalePage();};
          let more;
          try{more=await appendRotationPage(client,valid,nav,{window,entries:nav.items});}
          catch(error){
            if(['invalid_page_cursor','invalid_library_response'].includes(error.code))throw stalePage();
            throw error;
          }
          for(const row of more.entries.slice(nav.items.length))libraryRecordRotationMetadata(row,false);
          await libraryRecordRotationPolicy(client,window,valid);valid();
          nav.update(nav.categories,more.entries,{...window,window:more.window});
        }
        await this.read(check,{...request,preview:read});
        if(!this.retryBrowse)this.previewRetries=0;
      }
      catch(error){
        if(!current()||!this.previewEligible()){if(current())this.retirePreview(true);continue;}
        this.retirePreview();
        const outcome=libraryReadFailure(error.code);
        if(outcome==='retired')continue;
        if(outcome==='retry'){
          // Release this preview owner before the catalogue schedules its successor.
          this.retryBrowse=true;
        }
        else owner.reportLibraryReadFailure?.(error,'rotation-preview');
      }finally{if(this.previewRead===read)this.previewRead=null;}
    }}finally{
      this.previewDrain=false;this.sync();
      if(this.retryBrowse){
        this.retryBrowse=false;
        this.previewRetries=(this.previewRetries??0)+1;
        if(this.previewRetries<=MAX_LIBRARY_READ_RETRIES)this.editor.retryRotationBrowse();
        else this.editor.owner.reportLibraryReadFailure?.({code:'stale_page'},'rotation-preview');
      }
    }
  }
  async read(check,{reset=true,retainVerified=false,preview=null,deferBackfill=false,metadataFirst=false}={}){
    if(!preview)this.retirePreview();
    if(!this.editor.navigation.loaded)throw new Error('Rotation Library unavailable.');
    const finishRead=beginLibraryTiming('rotation-browser');let finishPaint=()=>{};
    const editor=this.editor,epoch=++this.epoch,editorEpoch=editor.epoch,category=editor.navigation.selected,items=this.entries(),deleted=Boolean(editor.showDeleted);
    const {collection,generation,policyRevision}=editor.navigation;
    if(reset){this.offset=0;this.extent=ROTATION_BROWSER_PAGE_SIZE;}this.offset=Math.min(this.offset,Math.max(0,Math.floor((items.length-1)/ROTATION_BROWSER_PAGE_SIZE)*ROTATION_BROWSER_PAGE_SIZE));
    const offset=this.offset,readOwner={background:Boolean(preview)};this.readOwner=readOwner;
    const current=recordReadCurrent(editor.owner,editor.owner.library,()=>epoch===this.epoch&&editorEpoch===editor.epoch&&offset===this.offset&&editor.rotationsNav.open&&category===editor.navigation.selected&&items===this.entries()&&deleted===Boolean(editor.showDeleted)&&collection===editor.navigation.collection&&generation===editor.navigation.generation&&policyRevision===editor.navigation.policyRevision);
    const valid=()=>{check();if(!current())throw Object.assign(new Error('Rotation browser changed.'),{code:'owned_cancelled'});};
    const retained=new Map(this.records);
    let metadataPainted=false;
    let verifiedRows=this.authorized()?[...retained.values()]:null;
    this.host.hidden=false;this.host.setAttribute('aria-busy','true');this.sync();
    try{
      const policy={collection,generation,policy_revision:policyRevision};
      const prove=async()=>{
        const after=await (editor.client??editor.owner.client).ownedPolicy(false,preview?valid:null);valid();
        if(after.collection!==collection||after.policy_revision!==policyRevision)
          throw Object.assign(new Error('Rotation Library changed.'),{code:'connected_unauthorized'});
        return after.generation===generation;
      };
      const page=items.slice(this.offset,this.offset+this.extent);
      const cached=(row,staging=false)=>retainRecordPreview(retained.get(row.id),
        (retainVerified||staging&&this.verified?.generation===generation)&&this.verified?.collection===collection&&this.verified.policyRevision===policyRevision,
        value=>Boolean(value.definition)&&(!value.occurrences||this.verified.generation===generation)&&value.revision===row.revision
          &&value.category_id===row.category_id&&value.can_edit===row.can_edit&&value.trashed===deleted);
      const missing=page.filter(row=>!cached(row));
      const projected=(payloads,staging=false)=>page.map(row=>
        cached(row,staging)||{...metadataOnly(row),...payloads.get(row.id)});
      const validate=(value,row)=>{
        if(!value||value.id!==row.id||value.revision!==row.revision||value.category_id!==row.category_id||value.trashed!==deleted||value.can_edit!==row.can_edit)throw stalePage();
        validateRotation(value.definition,editor.owner.workspace.values,editor.product);
      };
      if(preview&&metadataFirst){
        // Peer Board writes can advance the catalog while the Rotation stays
        // unchanged. Admit each exact row independently; leave actions gated
        // on a closing proof for the complete catalog.
        await prove();
        const staged=this.stageObservedRows(reset);
        verifiedRows=staged;metadataPainted=true;
        const request=(op,args)=>editor.request(op,args,policy,valid);
        const missingVisible=this.visiblePreviewRows(staged).filter(row=>!row.definition||row.occurrences===null);
        const changed=await readVisibleRotationPreviews(request,policyRevision,missingVisible,valid,validate,(row,value)=>{
          measureLibraryWork('rotation-preview-dom',()=>this.paintPreview(row,value??metadataOnly(row)));
        },stalePage);
        if(await prove()&&!changed)this.verified={collection,policyRevision,generation};
        else this.retryBrowse=true;
        return;
      }
      if(!deferBackfill&&missing.length>0&&(!retained.size||metadataFirst||!preview)){
        if(!this.authorized()&&!await prove())throw stalePage();
        valid();
        const staged=projected(new Map(),true);
        this.paintRows(staged,category,reset);
        verifiedRows=staged;
        metadataPainted=true;
      }
      // A move burst defers preview payloads. The closing proof also applies
      // when the read publishes metadata alone.
      const finishWire=beginLibraryTiming('rotation-preview-wire');let payloads;
      try{payloads=await readRotationPreviewPage((op,args)=>editor.request(op,args,policy,preview?valid:null),generation,deferBackfill?[]:missing,valid,
        validate,stalePage);}finally{finishWire();}
      if(!await prove())throw stalePage();
      finishPaint=beginLibraryTiming('rotation-preview-dom');
      const values=projected(payloads);
      this.verified={collection,policyRevision,generation};
      this.displayed=this.verified;
      this.paintRows(values,category,reset&&!metadataPainted);
      if(deferBackfill&&missing.length){this.browse({reset:false,retainVerified:true});this.deferredBackfill=true;}
    }catch(error){
      try{valid();}catch(obsolete){
        if(metadataPainted&&!retained.size&&this.readOwner===readOwner)this.clear();
        throw obsolete;
      }
      const outcome=libraryReadFailure(error.code);
      if(verifiedRows&&outcome!=='authority'){
        // A preview read can be overtaken by a write. Keep the last admitted
        // metadata, but require a new proof before making previews actionable.
        if(outcome==='failed'||outcome==='retry'&&!(preview&&metadataFirst&&metadataPainted))
          this.paintRows(verifiedRows.map(metadataOnly),category,false);
      }else{
        this.displayed=null;
        this.verified=null;
        this.records.clear();
        for(const carousel of this.carousels.values())carousel.dispose();
        this.carousels.clear();
        this.host.replaceChildren();
      }
      throw error;
    }
    finally{try{if(this.readOwner===readOwner){this.readOwner=null;this.host.removeAttribute('aria-busy');this.sync();}}finally{finishPaint();finishRead();}}
  }
  paintPreview(expected,value){
    if(this.records.get(expected.id)!==expected)return;
    const prior=this.host.querySelector('[data-record="'+value.id+'"]'),list=prior?.parentElement;
    if(!list||!expected.definition&&!value.definition)return;
    const top=list.scrollTop,left=list.scrollLeft;
    this.updateRowPreview(prior,value);
    this.carousels.get(value.id)?.setDisabled(true);
    this.records.set(value.id,value);
    list.scrollTop=top;list.scrollLeft=left;
  }
  updateRowPreview(row,value){
    const carousel=this.carousels.get(value.id);
    if(carousel&&value.definition){
      carousel.render(value.definition.entries,null,{occurrences:value.occurrences,synced:true,showEmpty:true});
    }else{
      carousel?.dispose();
      this.carousels.delete(value.id);
      row.querySelector('[data-rotation-preview]')?.remove();
      row.querySelector('[data-rotation-timing]')?.remove();
      this.appendPreview(row,value);
    }
  }
  paintRows(values,category,reset){
    const editor=this.editor,retained=new Map(this.records);
    const rows=new Map([...this.host.querySelectorAll('[data-record]')].map(row=>[row.dataset.record,row]));
    const oldCarousels=new Map(this.carousels),oldList=this.host.querySelector('.rotation-browser-rows');
    const finishState=beginLibraryTiming('rotation-row-state');
    const focused=editor.owner.workspace.shadowRoot?.activeElement,focusInside=this.host.contains(focused),focusRow=focusInside?focused?.closest?.('[data-record]')?.dataset.record??null:null;
    const scroll=reset?0:oldList?.scrollTop||0,left=reset?0:oldList?.scrollLeft||0;
    const list=oldList||document.createElement('div');list.className='rotation-browser-rows';list.tabIndex=-1;this.records.clear();this.carousels.clear();
    finishState();
    const next=measureLibraryWork('rotation-row-build',()=>values.map(value=>{
      const previous=retained.get(value.id),row=rows.get(value.id);
      const reuse=row&&matchesProjectionValue(previous,value);
      const retainPreview=row&&previous?.definition&&value.definition
        &&matchesProjectionValue({...previous,occurrences:null},{...value,occurrences:null});
      const record=reuse?previous:value;
      this.records.set(record.id,record);
      if(!reuse&&!retainPreview)return this.row(record);
      if(oldCarousels.has(record.id))this.carousels.set(record.id,oldCarousels.get(record.id));
      if(!reuse)this.updateRowPreview(row,record);
      return row;
    }));
    for(const [id,carousel]of oldCarousels)if(this.carousels.get(id)!==carousel)carousel.dispose();
    measureLibraryWork('rotation-row-reconcile',()=>{
      if(!values.length){
        const empty=this.emptyRow??=document.createElement('p');
        empty.className='rotation-browser-empty text-secondary';
        const text=libraryEmptyText(editor.showDeleted?'deleted':'saved',{product:editor.product,category,rotations:true});
        if(empty.textContent!==text)empty.textContent=text;
        next.push(empty);
      }
      reconcileCategoryRows(list,next);reconcileCategoryRows(this.host,[list]);list.scrollTop=scroll;
    });
    this.sync();
    measureLibraryWork('rotation-row-focus',()=>{
      if(focusInside&&this.host.contains(focused))focused.focus({preventScroll:true});
      else if(focusRow){const choice=this.host.querySelector('[data-record="'+focusRow+'"]')?.querySelector('.record-row-select');(choice??this.host.querySelector('.record-row-select'))?.focus({preventScroll:true});}
      list.scrollTop=scroll;list.scrollLeft=left;
    });
  }
  row(value){
    const current=()=>this.records.get(value.id)??value;
    const edit=editButton(buttonFamily(document.createElement('button'),'Primary'),ROTATION_LABELS.EditRotation),remove=trashButton(buttonFamily(document.createElement('button'),'Destructive'),ROTATION_LABELS.DeleteRotation);edit.type=remove.type='button';edit.dataset.rotationRowEdit='';remove.dataset.rotationRowDelete='';edit.onclick=()=>this.edit(current());remove.onclick=()=>this.remove(current());
    const copy=buttonFamily(document.createElement('button'),'Icon');copy.type='button';copy.dataset.rotationRowCopy='';copy.innerHTML=LIBRARY_COPY_ICON;copy.title='copy to editor';copy.setAttribute('aria-label','copy to editor');copy.onclick=()=>this.copy(current());
    const result=recordRow(value,{select:()=>this.select(current()),edit:()=>this.edit(current()),actions:[remove,copy,edit]});result.row.classList.add('rotation-browse-row');result.row.ondragstart=event=>this.startDrag(current(),result.row,event);result.row.ondragend=()=>this.finishDrag();
    this.appendPreview(result.row,value);return result.row;
  }
  appendPreview(row,value){
    if(!value.definition){const pending=document.createElement('p');pending.dataset.rotationPreview='';pending.className='rotation-browser-empty text-secondary';pending.textContent='Loading preview…';row.append(pending);return;}
    const preview=document.createElement('div'),track=document.createElement('div'),carousel=new RotationCarousel(track,(host,message)=>this.editor.owner.board(host,message),()=>this.select(this.records.get(value.id)),{deferOffscreen:true}),caption=document.createElement('p');
    this.carousels.set(value.id,carousel);preview.dataset.rotationPreview='';preview.className='rotation-preview-attribution';preview.append(track);carousel.render(value.definition.entries,null,{occurrences:value.occurrences,synced:true,showEmpty:true});caption.dataset.rotationTiming='';caption.className='rotation-record-timing';caption.textContent=rotationTimingCaption(value.definition);appendLibraryRecordPreviewBadges(preview,value,{synced:true,author:false});row.append(preview,caption);
  }
  sync({layout=true}={}){this.contextMenu?.sync();return measureLibraryWork('rotation-browser-controls',()=>this.syncControls(layout));}
  syncControls(layout){
    // The opt-in review must follow this browser's asynchronous metadata read,
    // including category changes that do not resync the outer Library panel.
    this.editor.owner.moveBenchmark?.sync();
    const busy=this.busy(),authorized=this.authorized(),rowBusy=busy||!authorized;
    const retaining=authorized&&Boolean(this.readOwner||this.editor.refreshPending);
    const controls=[...this.host.querySelectorAll('button')];
    for(const control of controls){
      if(retaining&&!control.disabled)control.dataset.retainedReadControl='';
      else if(!retaining)delete control.dataset.retainedReadControl;
    }
    for(const carousel of this.carousels?.values()||[])carousel.setDisabled(rowBusy);
    const owner=this.editor.owner,selectionVisible=Boolean(this.records.get(this.editor.savedSelect.value)?.definition)&&!owner.isCarouselMovePending?.(this.editor.savedSelect.value);
    const firstVisible=[...this.host.querySelectorAll('[data-record]')].find(row=>this.records.get(row.dataset.record)?.definition&&!owner.isCarouselMovePending?.(row.dataset.record));
    for(const row of this.host.querySelectorAll('[data-record]')){
      const value=this.records.get(row.dataset.record),choice=row.querySelector('.record-row-select'),selected=value?.id===this.editor.savedSelect.value;property(choice,'disabled',rowBusy||!value?.definition);property(choice,'tabIndex',selected&&selectionVisible||!selectionVisible&&row===firstVisible?0:-1);if(choice.getAttribute('aria-pressed')!==String(selected))choice.setAttribute('aria-pressed',String(selected));property(row.dataset,'selected',String(selected));
      const pending=owner.isCarouselMutationPending?.(value?.id,this.actionScope.client);
      const canMove=this.canQueue(value,'move');
      owner.paintPendingBoard?.(row,pending);property(row,'draggable',canMove);property(choice,'draggable',canMove);
      for(const action of row.querySelectorAll('[data-record-action]')){
        property(action,'hidden',!!this.editor.showDeleted);
        const allowed=Object.hasOwn(action.dataset,'rotationRowDelete')?this.canQueue(value,'delete')
          :Object.hasOwn(action.dataset,'rotationRowCopy')?this.canCopy(value):this.canEdit(value);
        property(action,'disabled',!allowed);
      }
      for(const option of row.querySelectorAll('[data-occurrence]'))property(option,'disabled',rowBusy);
    }
    for(const button of this.host.querySelectorAll('[data-rotation-page]')){const unavailable=button.dataset.rotationPage==='-1'?this.offset===0:this.offset+ROTATION_BROWSER_PAGE_SIZE>=this.entries().length;button.dataset.unavailable=String(unavailable);button.disabled=busy||unavailable;}
    const selected=this.records.get(this.editor.savedSelect.value);
    const minimum=(selected?.definition?.entries.length??0)<2;
    for(const button of this.host.querySelectorAll('[data-rotation-publication]')){button.disabled=rowBusy||libraryWriteBlocked(this.actionScope)||!selected?.available||minimum||!!this.editor.showDeleted||!!this.editor.pending||!this.editor.target?.value;button.title=minimum?ROTATION_LABELS.RotationMinimum:'';}
    if(this.editor.target&&this.editor.rotationsNav.open)this.editor.target.disabled=rowBusy;
    if(layout)this.editor.layout?.sync();
    this.schedulePreview();
    if(this.morePending&&!this.moreScheduled&&this.previewEligible()&&!this.readOwner&&!this.previewDrain){const ticket={};this.moreScheduled=ticket;Promise.resolve().then(()=>{if(this.moreScheduled!==ticket)return;this.moreScheduled=null;return this.more();}).catch(error=>this.editor.run(()=>{throw error;},{readOnly:true}));}
  }
}
