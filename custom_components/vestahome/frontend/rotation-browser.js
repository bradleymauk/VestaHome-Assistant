import {appendLibraryRecordPreviewBadges,recordRow} from './record-row.js';
import {RotationCarousel,rotationTimingCaption,validateRotation} from './rotation-components.js';
import {buttonFamily} from './button-families.js';
import {editButton,trashButton,LIBRARY_COPY_ICON} from './library-icons.js';
import {ROTATION_LABELS} from './board-labels.js';
import {libraryDragPreview,matchesProjectionValue,reconcileCategoryRows} from './library-layout.js';
import {recordNavigationIndex,recordPageSize} from './record-navigation.js';
import {readRotationPreviewPage} from './rotation-preview-reader.js';
import {beginLibraryTiming,measureLibraryWork} from './library-timing.js';
import {RotationBrowseMenu} from './rotation-browser-menu.js';
import {detachDeletedRotationDraft} from './rotation-draft-refresh.js';
import {recordReadCurrent,retainRecordPreview} from './record-read-scope.js';

export const ROTATION_BROWSER_PAGE_SIZE=20;
const EMPTY=Object.freeze([]);
const stalePage=()=>Object.assign(new Error('Rotation Library changed.'),{code:'stale_page'});
const isStalePage=code=>code==='stale_page'||code==='stale_generation';
const metadataOnly=({definition,occurrences,...metadata})=>metadata;
const property=(element,key,value)=>{if(element[key]!==value)element[key]=value;};

// Scroll through verified definition batches without adopting a draft or
// queuing writes. Foreground operations retain priority over preview reads.
export class RotationBrowser{
  constructor(editor,host){this.editor=editor;this.host=host;this.epoch=0;this.offset=0;this.extent=ROTATION_BROWSER_PAGE_SIZE;this.records=new Map();this.carousels=new Map();this.contextMenu=new RotationBrowseMenu(this);host.dataset.rotationBrowser='';host.hidden=true;host.addEventListener('contextmenu',event=>this.contextMenu.open(event));host.addEventListener('keydown',event=>{if(event.key==='ContextMenu'||event.shiftKey&&event.key==='F10')this.contextMenu.open(event);else this.key(event);});host.addEventListener('scroll',()=>this.more(),true);}
  more(){
    const list=this.host.querySelector('.rotation-browser-rows');
    if(!list||!list.clientHeight||list.scrollHeight-list.scrollTop-list.clientHeight>160||this.offset+this.extent>=this.entries().length){this.morePending=false;return;}
    this.morePending=true;
    if(!this.previewEligible()||!this.authorized()||this.readOwner||this.previewPending||this.previewDrain)return;
    this.morePending=false;this.extent+=ROTATION_BROWSER_PAGE_SIZE;return this.browse({reset:false,retainVerified:true});
  }
  clear(){this.contextMenu?.close(false);this.retirePreview();this.morePending=false;this.moreScheduled=null;this.readOwner=null;this.epoch++;this.finishDrag();this.records.clear();for(const carousel of this.carousels?.values()||[])carousel.dispose();this.carousels?.clear();this.host.replaceChildren();this.host.removeAttribute('aria-busy');this.host.hidden=true;}
  authorized(){const nav=this.editor.navigation;return Boolean(nav.loaded&&this.verified?.collection===nav.collection&&this.verified.policyRevision===nav.policyRevision&&this.verified.generation===nav.generation);}
  busy(){return this.editor.owner.working||this.editor.owner.client.unresolved||!!this.editor.refreshPending||this.host.getAttribute('aria-busy')==='true'&&!this.readOwner?.background;}
  current(row){return Boolean(row?.definition&&this.editor.active&&this.editor.rotationsNav.open&&this.authorized()&&this.records.get(row.id)===row&&!this.busy());}
  canQueue(value,action){
    const editor=this.editor,owner=editor.owner;
    if(!owner.getCarouselMutations)return this.current(value)&&!!value?.can_edit&&!editor.showDeleted;
    return Boolean(value?.definition&&value.can_edit&&!editor.showDeleted&&editor.active&&editor.rotationsNav.open&&!editor.refreshPending&&this.authorized()
      &&this.records.get(value.id)===value&&owner.admitsCarouselGesture()&&owner.getCarouselMutations().canAccept(value.id,'rotation',action));
  }
  enqueue(value,action,run){
    if(!this.canQueue(value,action))return false;
    const editor=this.editor,owner=editor.owner,nav=editor.navigation,epoch=editor.epoch,session=owner.librarySession;
    const {collection,policyRevision}=nav,category=nav.selected;
    if(!owner.getCarouselMutations)return run();
    const current=()=>!owner.client.unresolved&&owner.library.open&&owner.workspace.isConnected&&session===owner.librarySession
      &&editor.active&&editor.rotationsNav.open&&!editor.showDeleted&&epoch===editor.epoch&&nav.selected===category
      &&nav.collection===collection&&nav.policyRevision===policyRevision
      &&nav.items.some(row=>row.id===value.id&&row.revision===value.revision&&row.category_id===value.category_id&&row.can_edit);
    const accepted=owner.getCarouselMutations().enqueue({id:value.id,type:'rotation',action,current,run});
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
  edit(row){if(!this.current(row)||!row.can_edit||this.editor.showDeleted)return;this.select(row);return this.editor.load();}
  copy(row){
    if(!this.current(row)||this.editor.showDeleted||this.editor.pending)return;
    const editor=this.editor,epoch=this.epoch,editorEpoch=editor.epoch;
    const current=()=>{if(epoch!==this.epoch||editorEpoch!==editor.epoch||!editor.active||!editor.rotationsNav.open||this.records.get(row.id)!==row)throw stalePage();};
    return editor.useHistory(async (check,policy)=>{
      const value=await editor.request('rotation_get',{identity:row.id},policy);check();
      if(value?.id!==row.id||value.revision!==row.revision||value.trashed||value.category_id!==row.category_id)throw stalePage();
      return value;
    },current);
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
    const next=recordNavigationIndex(event.key,index,values.length,recordPageSize(this.host.querySelector('.rotation-browser-rows'),row));
    event.preventDefault();event.stopPropagation();if(!event.ctrlKey&&!event.metaKey)this.select(values[next]);const choice=this.host.querySelector('[data-record="'+values[next].id+'"]').querySelector('.record-row-select');for(const button of this.host.querySelectorAll('.record-row-select'))button.tabIndex=button===choice?0:-1;choice.focus();choice.scrollIntoView?.({block:'nearest'});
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
      const nav=this.editor.navigation;
      const result=await this.editor.owner.client.mutate('rotation_delete',{identity:target.id,revision:target.revision},
        {expectedGeneration:nav.generation,expectedCollection:nav.collection,expectedPolicyRevision:nav.policyRevision,requestDelta:true});check();
      if(result.status!=='committed')return;
      // Deleting a saved source does not discard its current editable draft.
      detachDeletedRotationDraft(this.editor,[target]);
      if(this.editor.savedSelect.value===target.id)this.editor.savedSelect.value='';
      if(!result.delta||!await this.editor.applyBrowseRotationDelta(result,row,null,check))await this.editor.refreshSources(check);
    }));
  }
  entries(){const navigation=this.editor.navigation;return navigation.selected===''?navigation.items:navigation.byCategory.get(navigation.selected)||EMPTY;}
  retainMoveDefinition(prior,row,deleting,proof=null){
    const previous=this.records.get(row.id);
    if(!deleting&&previous?.revision===prior.revision&&previous.category_id===prior.category_id){
      this.records.set(row.id,{...previous,...row});
      const verified=this.verified;
      // The caller has checked this exact one-step metadata-only commit and its
      // fresh closing policy. It changed no occurrence or unrelated definition.
      if(verified&&proof?.definition_unchanged===true&&proof.collection===verified.collection
        &&proof.policy_revision===verified.policyRevision&&proof.base_generation===verified.generation
        &&/^[0-9]+$/.test(proof.generation)&&BigInt(proof.generation)===BigInt(verified.generation)+1n)
        this.verified={...verified,generation:proof.generation};
    }
  }
  previewEligible(){const editor=this.editor,owner=editor.owner;return editor.active&&editor.rotationsNav.open&&editor.navigation.loaded&&owner.library?.open!==false&&owner.workspace.isConnected!==false&&!owner.working&&!owner.client.unresolved&&!editor.refreshPending&&!this.drag&&!owner.drag&&!owner.carouselMutations?.active&&!owner.carouselMutations?.pending?.length;}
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
      try{await this.read(check,{...request,preview:read});}
      catch(error){
        if(!current()||!this.previewEligible()){if(current())this.retirePreview(true);continue;}
        this.retirePreview();
        if(error.code==='owned_cancelled')continue;
        if(isStalePage(error.code))await editor.run(valid=>editor.refreshSources(valid,'navigation'),{readOnly:true});
        else await editor.run(()=>{throw error;},{readOnly:true});
      }finally{if(this.previewRead===read)this.previewRead=null;}
    }}finally{this.previewDrain=false;this.sync();}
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
        const after=await editor.owner.client.ownedPolicy(false,preview?valid:null);valid();
        if(after.collection!==collection||after.policy_revision!==policyRevision)
          throw Object.assign(new Error('Rotation Library changed.'),{code:'connected_unauthorized'});
        if(after.generation!==generation)throw stalePage();
      };
      const page=items.slice(this.offset,this.offset+this.extent);
      const cached=(row,staging=false)=>retainRecordPreview(retained.get(row.id),
        (retainVerified||staging&&this.verified?.generation===generation)&&this.verified?.collection===collection&&this.verified.policyRevision===policyRevision,
        value=>Boolean(value.definition)&&(!value.occurrences||this.verified.generation===generation)&&value.revision===row.revision
          &&value.category_id===row.category_id&&value.can_edit===row.can_edit&&value.trashed===deleted);
      const missing=page.filter(row=>!cached(row));
      const projected=(payloads,staging=false)=>page.map(row=>
        cached(row,staging)||{...metadataOnly(row),...payloads.get(row.id)});
      if(!deferBackfill&&missing.length>0&&(!retained.size||metadataFirst||!preview)){
        if(!this.authorized())await prove();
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
        (value,row)=>{if(!value||value.id!==row.id||value.revision!==row.revision||value.category_id!==row.category_id||value.trashed!==deleted||value.can_edit!==row.can_edit)throw stalePage();validateRotation(value.definition,editor.owner.workspace.values);},stalePage);}finally{finishWire();}
      await prove();
      finishPaint=beginLibraryTiming('rotation-preview-dom');
      const values=projected(payloads);
      this.verified={collection,policyRevision,generation};
      this.paintRows(values,category,reset&&!metadataPainted);
      if(deferBackfill&&missing.length){this.browse({reset:false,retainVerified:true});this.deferredBackfill=true;}
    }catch(error){
      try{valid();}catch(obsolete){
        if(metadataPainted&&!retained.size&&this.readOwner===readOwner)this.clear();
        throw obsolete;
      }
      if(verifiedRows&&(isStalePage(error.code)||error.code==='library_busy')){
        // A preview read can be overtaken by a write. Keep the last admitted
        // metadata, but require a new proof before making previews actionable.
        this.paintRows(verifiedRows.map(metadataOnly),category,false);
      }else{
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
  paintRows(values,category,reset){
    const editor=this.editor,retained=new Map(this.records);
    const rows=new Map([...this.host.querySelectorAll('[data-record]')].map(row=>[row.dataset.record,row]));
    const oldCarousels=new Map(this.carousels),oldList=this.host.querySelector('.rotation-browser-rows');
    const finishState=beginLibraryTiming('rotation-row-state');
    const focused=editor.owner.workspace.shadowRoot?.activeElement,focusInside=this.host.contains(focused),focusRow=focusInside?focused?.closest?.('[data-record]')?.dataset.record??null:null;
    const scroll=reset?0:oldList?.scrollTop||0,left=reset?0:oldList?.scrollLeft||0;
    const list=oldList||document.createElement('div');list.className='rotation-browser-rows';list.tabIndex=-1;this.records.clear();this.carousels.clear();
    finishState();
    const next=measureLibraryWork('rotation-row-build',()=>values.map(value=>{const previous=retained.get(value.id),reuse=rows.has(value.id)&&matchesProjectionValue(previous,value),record=reuse?previous:value;this.records.set(record.id,record);if(reuse&&oldCarousels.has(record.id))this.carousels.set(record.id,oldCarousels.get(record.id));return reuse?rows.get(record.id):this.row(record);}));
    for(const [id,carousel]of oldCarousels)if(this.carousels.get(id)!==carousel)carousel.dispose();
    measureLibraryWork('rotation-row-reconcile',()=>{
      reconcileCategoryRows(list,next);reconcileCategoryRows(this.host,[list]);list.scrollTop=scroll;
      if(!values.length){const empty=document.createElement('p');empty.className='rotation-browser-empty text-secondary';empty.textContent=editor.showDeleted?ROTATION_LABELS.NoDeletedRotations:category?ROTATION_LABELS.NoRotationsInCategory:ROTATION_LABELS.NoSavedRotations;list.append(empty);}
    });
    this.sync();
    measureLibraryWork('rotation-row-focus',()=>{
      if(focusInside&&this.host.contains(focused))focused.focus({preventScroll:true});
      else if(focusRow){const choice=this.host.querySelector('[data-record="'+focusRow+'"]')?.querySelector('.record-row-select');(choice??this.host.querySelector('.record-row-select'))?.focus({preventScroll:true});}
      list.scrollTop=scroll;list.scrollLeft=left;
    });
  }
  row(value){
    const edit=editButton(buttonFamily(document.createElement('button'),'Primary'),ROTATION_LABELS.EditRotation),remove=trashButton(buttonFamily(document.createElement('button'),'Destructive'),ROTATION_LABELS.DeleteRotation);edit.type=remove.type='button';edit.dataset.rotationRowEdit='';remove.dataset.rotationRowDelete='';edit.onclick=()=>this.edit(value);remove.onclick=()=>this.remove(value);
    const copy=buttonFamily(document.createElement('button'),'Icon');copy.type='button';copy.dataset.rotationRowCopy='';copy.innerHTML=LIBRARY_COPY_ICON;copy.title='copy to editor';copy.setAttribute('aria-label','copy to editor');copy.onclick=()=>this.copy(value);
    const result=recordRow(value,{select:()=>this.select(value),edit:()=>this.edit(value),actions:[remove,copy,edit]});result.row.classList.add('rotation-browse-row');result.row.ondragstart=event=>this.startDrag(value,result.row,event);result.row.ondragend=()=>this.finishDrag();
    if(!value.definition){const pending=document.createElement('p');pending.className='rotation-browser-empty text-secondary';pending.textContent='Loading preview…';result.row.append(pending);return result.row;}
    const preview=document.createElement('div'),track=document.createElement('div'),carousel=new RotationCarousel(track,(host,message)=>this.editor.owner.board(host,message),()=>this.select(value),{deferOffscreen:true}),caption=document.createElement('p');this.carousels.set(value.id,carousel);preview.className='rotation-preview-attribution';preview.append(track);carousel.render(value.definition.entries,null,{occurrences:value.occurrences,synced:true,showEmpty:true});caption.className='rotation-record-timing';caption.textContent=rotationTimingCaption(value.definition);appendLibraryRecordPreviewBadges(preview,value,{synced:true,author:false});result.row.append(preview,caption);return result.row;
  }
  sync({layout=true}={}){this.contextMenu?.sync();return measureLibraryWork('rotation-browser-controls',()=>this.syncControls(layout));}
  syncControls(layout){
    // The opt-in review must follow this browser's asynchronous metadata read,
    // including category changes that do not resync the outer Library panel.
    this.editor.owner.moveBenchmark?.sync();
    const busy=this.busy(),rowBusy=busy||!this.authorized();
    for(const carousel of this.carousels?.values()||[])carousel.setDisabled(rowBusy);
    const owner=this.editor.owner,selectionVisible=Boolean(this.records.get(this.editor.savedSelect.value)?.definition)&&!owner.isCarouselMovePending?.(this.editor.savedSelect.value);
    const firstVisible=[...this.host.querySelectorAll('[data-record]')].find(row=>this.records.get(row.dataset.record)?.definition&&!owner.isCarouselMovePending?.(row.dataset.record));
    for(const row of this.host.querySelectorAll('[data-record]')){
      const value=this.records.get(row.dataset.record),choice=row.querySelector('.record-row-select'),selected=value?.id===this.editor.savedSelect.value;property(choice,'disabled',rowBusy||!value?.definition);property(choice,'tabIndex',selected&&selectionVisible||!selectionVisible&&row===firstVisible?0:-1);if(choice.getAttribute('aria-pressed')!==String(selected))choice.setAttribute('aria-pressed',String(selected));property(row.dataset,'selected',String(selected));
      const pending=owner.isCarouselMutationPending?.(value?.id);
      const canMove=this.canQueue(value,'move');
      owner.paintPendingBoard?.(row,pending);property(row,'draggable',canMove);property(choice,'draggable',canMove);
      for(const action of row.querySelectorAll('[data-record-action]')){
        property(action,'hidden',!!this.editor.showDeleted);
        property(action,'disabled',!value?.definition||(Object.hasOwn(action.dataset,'rotationRowDelete')?!this.canQueue(value,'delete'):
          Boolean(rowBusy||pending||(Object.hasOwn(action.dataset,'rotationRowCopy')?!!this.editor.pending:!value.can_edit))));
      }
      for(const option of row.querySelectorAll('[data-occurrence]'))property(option,'disabled',rowBusy);
    }
    for(const button of this.host.querySelectorAll('[data-rotation-page]')){const unavailable=button.dataset.rotationPage==='-1'?this.offset===0:this.offset+ROTATION_BROWSER_PAGE_SIZE>=this.entries().length;button.dataset.unavailable=String(unavailable);button.disabled=busy||unavailable;}
    const selected=this.records.get(this.editor.savedSelect.value);
    const minimum=(selected?.definition?.entries.length??0)<2;
    for(const button of this.host.querySelectorAll('[data-rotation-publication]')){button.disabled=rowBusy||!selected?.available||minimum||!!this.editor.showDeleted||!!this.editor.pending||!this.editor.target?.value;button.title=minimum?ROTATION_LABELS.RotationMinimum:'';}
    if(this.editor.target&&this.editor.rotationsNav.open)this.editor.target.disabled=rowBusy;
    if(layout)this.editor.layout?.sync();
    this.schedulePreview();
    if(this.morePending&&!this.moreScheduled&&this.previewEligible()&&!this.readOwner&&!this.previewDrain){const ticket={};this.moreScheduled=ticket;Promise.resolve().then(()=>{if(this.moreScheduled!==ticket)return;this.moreScheduled=null;return this.more();}).catch(error=>this.editor.run(()=>{throw error;},{readOnly:true}));}
  }
}
