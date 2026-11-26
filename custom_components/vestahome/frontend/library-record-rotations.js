import {UI_LABELS,ROTATION_LABELS} from './board-labels.js';
import {recordRow,appendLibraryRecordPreviewBadges} from './record-row.js';
import {RotationCarousel,rotationTimingCaption} from './rotation-components.js';
import {rotationCategoryOptions} from './rotation-metadata.js';
import {rotationCategoryOrder} from './rotation-category-order.js';
import {friendlyDateTime,friendlyDate} from './date-display.js';
import {trashButton,LIBRARY_EXPANDER_ICON,LIBRARY_EDIT_ICON} from './library-icons.js';
import {buttonFamily} from './button-families.js';
import {categoryDeleteReview} from './category-delete-review.js';
import {libraryError} from './library-client.js';
import {VerifiedLibraryBatches,LIBRARY_SELECTION_LIMIT} from './library-bulk-actions.js';
import {reconcileCategoryRows} from './library-layout.js';
import {recordNavigationIndex} from './record-navigation.js';
import {libraryTypeAhead} from './library-list-keyboard.js';
import {savedDeleteDelta,savedDeleteRevises} from './saved-delete-delta.js';
import {detachDeletedRotationDraft} from './rotation-draft-refresh.js';
import {LIBRARY_RECORD_ROTATION_BATCH,LIBRARY_RECORD_ROTATION_WINDOW,rotationRecordScope,libraryRecordRotationPolicy,libraryRecordRotationMetadata,readLibraryRecordRotations,readLibraryRecordRotationPayloads} from './library-record-rotation-reader.js';

// The permanent Library owns connection, admission, receipts and authority.
// Saved and Deleted share navigation, selection and a bounded preview window.
export class LibraryRecordRotations{
  constructor(owner){
    this.owner=owner;this.workspace=owner.workspace;this.epoch=0;this.section='boards';this.category='';this.selection=new Set();this.payloads=new Map();this.rows=new Map();this.order=rotationCategoryOrder(this.workspace);
    const q=selector=>owner.library.querySelector(selector),sidebar=q('[data-library-sidebar]'),content=q('[data-library-content]');
    this.boardRail=q('[data-category-rail]');this.boardHome=this.boardRail.parentElement;this.boardAnchor=this.boardRail.nextSibling;
    this.nav=document.createElement('nav');this.nav.className='library-record-category-sections';this.nav.dataset.deletedCategories='';this.boardHeader=this.header(UI_LABELS.Boards,'boards');this.boardPanel=document.createElement('div');this.rotationHeader=this.header(ROTATION_LABELS.Rotations,'rotations');this.categories=document.createElement('div');this.categories.className='library-record-rotation-categories';this.nav.append(this.boardHeader,this.boardPanel,this.rotationHeader,this.categories);sidebar.append(this.nav);
    this.host=document.createElement('section');this.host.dataset.recordRotations='';this.list=document.createElement('div');this.list.className='library-record-rotation-list';this.list.setAttribute('role','listbox');this.list.setAttribute('aria-multiselectable','true');this.list.setAttribute('aria-label',ROTATION_LABELS.DeletedRotationsHeading);this.host.append(this.list);content.append(this.host);
    this.footer=document.createElement('div');this.footer.className='library-record-rotation-actions';this.purge=this.button(ROTATION_LABELS.PurgeRotation,'Destructive');trashButton(this.purge,ROTATION_LABELS.PurgeRotation);this.restore=this.button(ROTATION_LABELS.RestoreRotation,'Primary');this.restore.textContent=UI_LABELS.RestoreMessage;this.footer.append(this.purge,this.restore);(q('[data-library-footer-actions]')||q('footer')).append(this.footer);this.restore.onclick=()=>this.lifecycle('restore');
    this.purge.onclick=()=>this.lifecycle(this.saved?'delete':'purge');
    this.list.tabIndex=-1;this.list.addEventListener('scroll',()=>this.scroll());this.list.addEventListener('keydown',event=>this.key(event));this.sync();
    this.categories.addEventListener('keydown',event=>this.categoryKey(event));
  }
  button(text,family='Secondary'){const button=buttonFamily(document.createElement('button'),family);button.type='button';button.textContent=text;return button;}
  header(text,section){const button=this.button('','Link'),label=document.createElement('span');button.innerHTML=LIBRARY_EXPANDER_ICON;label.textContent=text;button.append(label);button.className='deleted-section-header';button.setAttribute('aria-expanded','false');button.onclick=()=>this.selectSection(this.section===section?(section==='boards'?'rotations':'boards'):section);return button;}
  get saved(){return this.owner.view==='saved';}
  active(){return this.owner.client.owned&&(this.saved||this.owner.view==='deleted')&&this.owner.library.open&&this.workspace.isConnected;}
  resetNavigation(){this.section='boards';this.category='';this.pendingCategory=null;this.clear();}
  canAct(entry,command){return Boolean(entry&&(this.saved&&command==='restore'||(entry['can_'+command]??entry.can_edit)));}
  selectedFor(command){return [...this.selection].filter(id=>this.canAct(this.rows.get(id)?.entry,command));}
  readPayloads(scope,entries,check){return readLibraryRecordRotationPayloads(this.owner.client,scope,entries,this.workspace.values,check,!this.saved);}
  blocked(){return !this.active()||!this.scope||this.refreshing||this.visibilityPending||this.owner.working||this.owner.client.unresolved||Boolean(this.owner.inlineSaved);}
  navigationBlocked(){return !this.active()||this.refreshing||this.visibilityPending||this.owner.working||this.owner.client.unresolved||Boolean(this.owner.inlineSaved)||!this.scope&&!this.owner.pageScope?.authority;}
  clear(){this.nameSearch=null;if(this.owner.inlineSaved?.kind==='rotation')this.owner.closeInlineSaved(false);this.retireWindow();this.epoch++;this.refreshing=false;this.visibilityPending=false;this.review?.close();this.scope=null;this.catalog=null;this.payloads.clear();for(const value of this.rows.values())value.carousel?.dispose();this.rows.clear();this.selection.clear();this.anchor=null;this.list.replaceChildren();this.categories.replaceChildren();this.sync();}
  deferVisibility(){if(this.active()&&this.scope){this.retireWindow();this.visibilityPending=true;this.review?.close();this.sync();}}
  begin({retainPixels=false}={}){if(!retainPixels||!this.scope){this.clear();return;}this.retireWindow();this.epoch++;this.refreshing=true;this.review?.close();this.sync();}
  filtered(catalog=this.catalog,category=this.category){return (catalog?.entries||[]).filter(row=>!category||row.category_id===category);}
  async prepare(policy,check,{visibleOnly=false}={}){
    if(!this.active())return null;const epoch=this.epoch,scope=rotationRecordScope(policy),current=()=>{check();if(epoch!==this.epoch||!this.active())throw libraryError('owned_cancelled');};
    if(this.refreshing&&(scope.collection!==this.scope.collection||scope.policyRevision!==this.scope.policyRevision))throw libraryError('connected_unauthorized');
    if(visibleOnly&&this.section==='boards'){current();return {epoch,deferred:true,scope};}
    const catalog=await readLibraryRecordRotations(this.owner.client,scope,current,!this.saved),requested=this.pendingCategory??this.category,category=catalog.categories.some(row=>row.id===requested)?requested:'';
    const entries=this.filtered(catalog,category),retained=category===this.category&&this.payloads.size?entries.findIndex(row=>this.payloads.has(row.id)):-1,start=Math.max(0,retained),count=retained>=0?LIBRARY_RECORD_ROTATION_WINDOW:LIBRARY_RECORD_ROTATION_BATCH;
    const payloads=this.section==='rotations'?await this.readPayloads(scope,entries.slice(start,start+count),current):new Map();
    current();return {epoch,catalog,category,payloads};
  }
  commit(stage,check){
    if(!stage)return;check();if(stage.epoch!==this.epoch||!this.active())throw libraryError('owned_cancelled');
    if(stage.deferred){this.clear();return;}
    this.scope=stage.catalog.scope;this.catalog=stage.catalog;this.category=stage.category;this.pendingCategory=null;this.refreshing=false;this.visibilityPending=false;this.payloads=stage.payloads;const identities=new Set(this.filtered().map(row=>row.id));this.selection=new Set([...this.selection].filter(id=>identities.has(id)));if(!identities.has(this.anchor))this.anchor=null;this.renderCategories();this.render();this.sync();
  }
  selectSection(section){
    if(this.navigationBlocked()||section===this.section||!['boards','rotations'].includes(section))return;
    this.retireWindow();
    this.owner.clearSelection();this.selection.clear();this.anchor=null;this.section=section;this.sync();
    const boards=this.owner.pageScope, rotations=this.scope;
    if(section==='rotations'&&!rotations)return this.openCatalog();
    if(boards?.authority&&(boards.generation!==rotations.generation
      ||boards.authority.collection!==rotations.collection||boards.authority.policy_revision!==rotations.policyRevision))
      return this.owner.run(this.owner.library,valid=>this.owner.items(null,valid,0,{reason:'navigation'}),{readOnly:true});
    if(section==='rotations'){if(!this.payloads.size)return this.loadWindow(0,LIBRARY_RECORD_ROTATION_BATCH);this.scroll();}
  }
  openCatalog(){
    const owner=this.owner,epoch=this.epoch,ownerEpoch=owner.epoch,session=owner.librarySession;
    const current=()=>epoch===this.epoch&&ownerEpoch===owner.epoch&&session===owner.librarySession&&this.active()&&this.section==='rotations';
    owner.library.dataset.libraryLoading='true';owner.library.setAttribute('aria-busy','true');
    return owner.run(owner.library,async valid=>{
      const check=()=>{valid();if(!current())throw libraryError('owned_cancelled');};
      try{
        const policy=await owner.client.ownedPolicy(false,check);check();const boards=owner.pageScope;
        if(!boards?.authority||boards.authority.collection!==policy.collection||boards.authority.policy_revision!==policy.policy_revision)throw libraryError('connected_unauthorized');
        // The page refresh retires this preview epoch; retain its Library fence.
        if(boards.generation!==policy.generation)return owner.items(null,valid,0,{reason:'background'});
        const stage=await this.prepare(policy,check);check();await libraryRecordRotationPolicy(owner.client,rotationRecordScope(policy),check);check();this.commit(stage,check);
      }catch(error){
        if(current()&&error.code==='stale_page')return owner.items(null,valid,0,{reason:'background'});
        if(current()&&error.code!=='owned_cancelled')owner.invalidateOwnedLibrary();
        throw error;
      }
    },{readOnly:true}).finally(()=>{if(current()){owner.library.dataset.libraryLoading='false';owner.library.removeAttribute('aria-busy');this.sync();}});
  }
  renderCategories(){
    const catalog=this.catalog;if(!catalog){this.categories.replaceChildren();return;}
    const counts=new Map();for(const row of catalog.entries)counts.set(row.category_id,(counts.get(row.category_id)||0)+1);
    const root=catalog.categories.find(row=>row.parent===null);
    const options=this.order.project(this.scope.collection,rotationCategoryOptions(catalog.categories),root.id).filter(option=>counts.has(option.id)||option.id===this.category);
    const ordered=[...options.filter(option=>option.id!==root.id),...options.filter(option=>option.id===root.id)];
    const byId=new Map(catalog.categories.map(row=>[row.id,row]));
    const focused=[...this.categories.querySelectorAll('button')].find(button=>button===this.workspace.shadowRoot.activeElement)?.dataset.deletedRotationCategory;
    this.categories.replaceChildren(...[{id:'',label:ROTATION_LABELS.AllRotations},...ordered].map(option=>{const button=this.button(''),name=document.createElement('span'),count=document.createElement('span');name.textContent=byId.get(option.id)?.name??option.label;count.textContent=option.id?counts.get(option.id)??0:catalog.entries.length;count.className='category-count text-secondary';button.append(name,count);button.dataset.deletedRotationCategory=option.id;button.setAttribute('aria-pressed',String(option.id===this.category));button.setAttribute('aria-label',option.label+' ('+count.textContent+')');button.onclick=()=>this.selectCategory(option.id);return button;}));
    if(focused!==undefined)[...this.categories.querySelectorAll('button')].find(button=>button.dataset.deletedRotationCategory===focused)?.focus({preventScroll:true});
  }
  render(){
    const retained=new Map(this.rows);this.rows.clear();const entries=this.filtered(),nodes=entries.map((entry,index)=>{
      const previous=retained.get(entry.id);if(previous&&JSON.stringify(previous.entry)===JSON.stringify(entry)){previous.entry=entry;this.rows.set(entry.id,previous);return previous.row;}
      const removeLabel=this.saved?ROTATION_LABELS.DeleteRotation:ROTATION_LABELS.PurgeRotation;
      const purge=this.button(removeLabel,'Destructive'),restore=this.button(this.saved?ROTATION_LABELS.UseInEditor:UI_LABELS.RestoreMessage,'Primary'),edit=this.saved?this.button(UI_LABELS.LibraryCategoryEdit):null;restore.dataset.recordUse='';trashButton(purge,removeLabel);
      if(edit){edit.innerHTML=LIBRARY_EDIT_ICON;edit.title=UI_LABELS.LibraryCategoryEdit;edit.setAttribute('aria-label',UI_LABELS.LibraryCategoryEdit+' — '+entry.name);edit.dataset.recordEdit='';}
      restore.setAttribute('aria-label',this.saved?ROTATION_LABELS.UseInEditor:ROTATION_LABELS.RestoreRotation);
      const date=this.saved?entry.created_utc:entry.deleted_utc,displayDate=date?friendlyDateTime(date):friendlyDate(null);
      const dateText=this.saved?displayDate:UI_LABELS.DeletedDatePrefix+displayDate;
      const record={id:entry.id,name:entry.name,created_utc:date,ownership:entry.ownership,
        category_name:this.catalog.categories.find(category=>category.id===entry.category_id)?.name||'',author:entry.author,author_accent:entry.author_accent};
      const {row,choice}=recordRow(record,{dateText,select:event=>{if(current())this.select(this.rows.get(entry.id).entry,event);},actions:edit?[purge,edit,restore]:[purge,restore]});
      const current=()=>this.active()&&this.rows.get(entry.id)?.row===row;
      row.classList.add('library-record-rotation-row');row.setAttribute('role','option');choice.tabIndex=index===0?0:-1;choice.setAttribute('aria-label',entry.name+' · '+(entry.author||ROTATION_LABELS.UnknownDeletedAuthor));
      purge.onclick=event=>{event.stopPropagation();if(current())return this.lifecycle(this.saved?'delete':'purge',[entry.id]);};restore.onclick=event=>{event.stopPropagation();if(current())return this.saved?this.useSaved(this.rows.get(entry.id).entry):this.lifecycle('restore',[entry.id]);};
      if(edit)edit.onclick=event=>{event.stopPropagation();if(current())return this.beginMetadataEdit(this.rows.get(entry.id).entry);};
      row.ondblclick=event=>{const control=event.target.closest('button,input,select,textarea,a,[contenteditable="true"]');if(control&&control!==choice||event.target.closest('[data-record-action]'))return;event.stopPropagation();if(current()&&this.saved)return this.useSaved(this.rows.get(entry.id).entry);};
      const preview=document.createElement('div');preview.className='library-record-rotation-preview rotation-preview-attribution';row.append(preview);this.rows.set(entry.id,{row,choice,preview,purge,edit,restore,entry});return row;
    });for(const [id,value]of retained)if(this.rows.get(id)!==value)value.carousel?.dispose();reconcileCategoryRows(this.list,nodes);
    if(!entries.length){const empty=document.createElement('p');empty.className='rotation-browser-empty text-secondary';empty.textContent=this.saved?ROTATION_LABELS.NoSavedRotations:ROTATION_LABELS.NoDeletedRotations;this.list.append(empty);}
    this.paint();
  }
  paint(){
    for(const [id,value]of this.rows){
      let payload=this.payloads.get(id);if(payload&&value.painted&&JSON.stringify(value.painted)===JSON.stringify(payload)){payload=value.painted;this.payloads.set(id,payload);}if(value.initialized&&value.painted===payload)continue;
      if(value.painted){const height=value.preview.getBoundingClientRect().height;if(height>120)value.preview.style.minHeight=height+'px';}
      value.carousel?.dispose();value.preview.replaceChildren();value.painted=payload;value.initialized=true;value.carousel=null;
      if(payload){
        value.preview.removeAttribute('aria-label');const carousel=document.createElement('div'),caption=document.createElement('p');
        caption.className='rotation-record-timing';caption.textContent=rotationTimingCaption(payload.definition);value.preview.append(carousel,caption);
        value.carousel=new RotationCarousel(carousel,(host,message)=>this.owner.board(host,message),(_id,event)=>this.select(value.entry,event),{deferOffscreen:true});value.carousel.render(payload.definition.entries,null,{occurrences:payload.occurrences,synced:true});
        if(!payload.definition.entries.length){const empty=document.createElement('p');empty.className='rotation-empty text-secondary';empty.textContent=ROTATION_LABELS.RotationEmpty.split('\n')[0];carousel.append(empty);}
        appendLibraryRecordPreviewBadges(value.preview,value.entry,{synced:this.saved});
      }else{value.preview.setAttribute('aria-label',ROTATION_LABELS.DeletedPreviewDeferred);value.preview.style.minHeight||='120px';}
    }
  }
  select(entry,event={}){
    this.nameSearch=null;
    if(this.saved&&this.owner.inlineSaved?.kind==='rotation'&&!this.owner.working&&!this.owner.client.busy&&!this.owner.client.unresolved
      &&this.section==='rotations'&&this.scope&&this.rows.get(entry.id)?.entry===entry
      &&(this.owner.inlineSaved.identity!==entry.id||event.ctrlKey||event.metaKey||event.shiftKey))this.owner.closeInlineSaved(false);
    if(this.blocked()||this.section!=='rotations'||!this.scope||this.rows.get(entry.id)?.entry!==entry)return;
    const entries=this.filtered(),control=event.ctrlKey||event.metaKey;
    if(event.shiftKey&&this.anchor){const start=entries.findIndex(row=>row.id===this.anchor),end=entries.indexOf(entry);if(!control)this.selection.clear();for(const row of entries.slice(Math.min(Math.max(0,start),end),Math.max(start,end)+1))this.selection.add(row.id);}
    else if(control){if(this.selection.has(entry.id))this.selection.delete(entry.id);else this.selection.add(entry.id);this.anchor=entry.id;}
    else{this.selection=new Set([entry.id]);this.anchor=entry.id;}
    if(this.selection.size>1)this.selection=new Set(entries.filter(row=>this.selection.has(row.id)&&(this.saved?this.canAct(row,'delete'):this.canAct(row,'restore')||this.canAct(row,'purge'))).map(row=>row.id));
    this.focusRecord(entry.id);this.sync();
  }
  focusRecord(identity){
    // Keep one row in the Tab order without rewriting every retained button on
    // each held arrow. A pointer click may already have focused this choice.
    for(const [id,value]of this.rows){const index=id===identity?0:-1;if(value.choice.tabIndex!==index)value.choice.tabIndex=index;}
    const choice=this.rows.get(identity)?.choice;if(choice&&this.workspace.shadowRoot.activeElement!==choice)choice.focus({preventScroll:true});
  }
  key(event){
    if(this.blocked()||this.section!=='rotations'||!this.list.contains(event.target)||event.defaultPrevented||event.isComposing||event.keyCode===229||event.altKey||event.target.matches?.('input,textarea,select')||event.target.closest('[contenteditable]:not([contenteditable="false"])'))return;const entries=this.filtered(),row=event.target.closest('[data-record]'),index=entries.findIndex(entry=>entry.id===row?.dataset.record);if(index<0)return;
    if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='a'){event.preventDefault();event.stopPropagation();this.selection=new Set(entries.filter(entry=>this.saved?this.canAct(entry,'delete'):this.canAct(entry,'restore')||this.canAct(entry,'purge')).map(entry=>entry.id));this.anchor??=entries[index].id;this.sync();return;}
    if(event.key==='Delete'){if(event.repeat||event.ctrlKey||event.metaKey||event.shiftKey)return;event.preventDefault();event.stopPropagation();if(!this.selection.has(entries[index].id))this.selection=new Set([entries[index].id]);return this.lifecycle(this.saved?'delete':'purge');}
    if(!event.ctrlKey&&!event.metaKey&&[...event.key].length===1&&event.key!==' '&&this.owner.names?.key){
      const previous=this.nameSearch?.catalog===this.catalog&&this.nameSearch.category===this.category?this.nameSearch.state:null;
      const match=libraryTypeAhead(entries,entries[index].id,event.key,previous,event.timeStamp??performance.now(),text=>this.owner.names.key(text));
      this.nameSearch=null;if(!match)return;
      event.preventDefault();event.stopPropagation();const next=entries.findIndex(entry=>entry.id===match.identity);
      this.select(entries[next]);this.nameSearch={catalog:this.catalog,category:this.category,state:match.state};
      this.rows.get(match.identity)?.row.scrollIntoView?.({block:'nearest'});this.queueWindow(Math.max(0,next-(LIBRARY_RECORD_ROTATION_WINDOW-LIBRARY_RECORD_ROTATION_BATCH)));return;
    }
    this.nameSearch=null;
    if(!['ArrowUp','ArrowDown','Home','End','PageUp','PageDown',' '].includes(event.key)||event.repeat&&event.key===' ')return;
    event.preventDefault();event.stopPropagation();
    const page=Math.max(1,Math.floor(this.list.clientHeight/(this.rows.get(entries[index].id)?.row.getBoundingClientRect().height||180))||1),delta=event.key==='PageDown'?page:event.key==='PageUp'?-page:event.key==='ArrowDown'?1:event.key==='ArrowUp'?-1:0,next=event.key==='Home'?0:event.key==='End'?entries.length-1:Math.max(0,Math.min(entries.length-1,index+delta));
    if(event.shiftKey&&!this.anchor)this.anchor=entries[index].id;
    if(!(event.ctrlKey||event.metaKey)||event.shiftKey||event.key===' ')this.select(entries[next],event);else this.focusRecord(entries[next].id);
    this.rows.get(entries[next].id)?.row.scrollIntoView?.({block:'nearest'});this.queueWindow(Math.max(0,next-(LIBRARY_RECORD_ROTATION_WINDOW-LIBRARY_RECORD_ROTATION_BATCH)));
  }
  async selectCategory(category){
    if(this.blocked()||this.section!=='rotations'||!this.catalog||category&&!this.catalog.categories.some(row=>row.id===category))return;
    if(category===this.category){if(this.windowRead?.category!==undefined&&this.windowRead.category!==category||this.pendingWindow!=null&&this.pendingWindowCategory!==category)this.retireWindow();return;}
    // Retain the current authorized category while replacement previews stage,
    // without putting unrelated foreground actions into the global busy state.
    this.retireWindow();return this.loadWindow(0,LIBRARY_RECORD_ROTATION_BATCH,category);
  }
  async categoryKey(event){
    if(this.blocked()||event.defaultPrevented||event.isComposing||event.altKey)return;
    const row=event.target.closest('[data-deleted-rotation-category]'),rows=[...this.categories.querySelectorAll('[data-deleted-rotation-category]')],index=rows.indexOf(row),next=recordNavigationIndex(event.key,index,rows.length);
    if(index<0||next===null)return;event.preventDefault();event.stopPropagation();const category=rows[next].dataset.deletedRotationCategory,epoch=this.epoch;
    await this.selectCategory(category);if(epoch===this.epoch&&this.active()&&this.category===category){const target=[...this.categories.querySelectorAll('[data-deleted-rotation-category]')].find(button=>button.dataset.deletedRotationCategory===category);if(!target?.disabled)target?.focus();}
  }
  scroll(){
    if(!this.scope||this.section!=='rotations')return;const rows=[...this.rows.values()],top=this.list.getBoundingClientRect().top;let low=0,high=rows.length;
    while(low<high){const middle=(low+high)>>1;if(rows[middle].row.getBoundingClientRect().bottom<top)low=middle+1;else high=middle;}
    // Keep four rows behind the viewport, not twenty: a 24-row window must
    // cover the visible rows below its top as well as the previous overscan.
    this.queueWindow(Math.max(0,low-(LIBRARY_RECORD_ROTATION_WINDOW-LIBRARY_RECORD_ROTATION_BATCH)));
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
  windowEligible(){return !this.blocked()&&this.section==='rotations'&&!this.owner.drag&&!this.owner.carouselMutations?.active&&!this.owner.carouselMutations?.pending?.length;}
  retireWindow(resume=false){
    const read=this.windowRead;
    if(read){if(resume&&!read.retired&&read.scope===this.scope&&this.pendingWindow==null){this.pendingWindow=read.start;this.pendingWindowCount=read.count;this.pendingWindowCategory=read.category;}read.retired=true;}
    this.scheduled=null;if(!resume)this.pendingWindow=null;
  }
  loadWindow(start=0,count=LIBRARY_RECORD_ROTATION_WINDOW,category=this.category){
    if(this.blocked()||this.section!=='rotations'||!Number.isInteger(start)||start<0||!Number.isInteger(count)||count<1||count>LIBRARY_RECORD_ROTATION_WINDOW||category&&!this.catalog.categories.some(row=>row.id===category))return;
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
    const entries=this.filtered(this.catalog,category).slice(start,start+count);if(category===this.category&&entries.every(row=>this.payloads.has(row.id)))return;
    const scope=this.scope,epoch=this.epoch,ownerEpoch=this.owner.epoch,session=this.owner.librarySession,visibleCategory=this.category,view=this.owner.view;
    const read={scope,start,count,category,retired:false};this.windowRead=read;
    const current=()=>this.windowRead===read&&!read.retired&&epoch===this.epoch&&scope===this.scope&&visibleCategory===this.category&&view===this.owner.view&&ownerEpoch===this.owner.epoch&&session===this.owner.librarySession&&this.active();
    const check=()=>{if(!current()||!this.windowEligible())throw libraryError('owned_cancelled');};
    try{
      const next=new Map(entries.filter(row=>this.payloads.has(row.id)).map(row=>[row.id,this.payloads.get(row.id)])),missing=entries.filter(row=>!next.has(row.id));
      for(const [id,value]of await this.readPayloads(scope,missing,check))next.set(id,value);
      await libraryRecordRotationPolicy(this.owner.client,scope,check);check();
      const top=this.list.scrollTop,left=this.list.scrollLeft,focused=this.workspace.shadowRoot.activeElement,record=focused?.closest?.('[data-record]')?.dataset.record;
      const changed=category!==this.category,focusedRow=record&&this.list.contains(focused)?this.rows.get(record)?.row:null;
      const frame=focusedRow?.getBoundingClientRect&&this.list.getBoundingClientRect(),before=focusedRow?.getBoundingClientRect();
      const keepVisible=!changed&&frame&&before&&before.bottom>frame.top&&before.top<frame.bottom;
      this.payloads=next;
      if(changed){this.category=category;this.selection.clear();this.anchor=null;this.renderCategories();this.render();}else this.paint();
      if(record&&!this.list.contains(focused))(this.rows.get(record)?.choice??this.list).focus({preventScroll:true});this.list.scrollTop=changed?0:top;this.list.scrollLeft=changed?0:left;
      // Deferred pixels can grow rows above the caret. Retain an already-visible
      // focused row, but never pull a manually scrolled-away caret back on screen.
      if(keepVisible&&this.rows.get(record)?.row===focusedRow){const after=focusedRow.getBoundingClientRect();if(after.top<frame.top||after.bottom>frame.bottom)focusedRow.scrollIntoView?.({block:'nearest',inline:'nearest'});}
    }catch(error){
      if(!current()||!this.windowEligible()){if(current())this.retireWindow(true);return;}
      this.retireWindow();
      if(error.code==='stale_page'){this.pendingCategory=category;await this.owner.run(this.owner.library,valid=>this.owner.items(null,valid),{readOnly:true});}
      else{if(error.code!=='owned_cancelled')this.owner.invalidateOwnedLibrary();await this.owner.run(this.owner.library,()=>{throw error;},{readOnly:true});}
    }finally{if(this.windowRead===read)this.windowRead=null;}
  }
  beginMetadataEdit(entry){
    const owner=this.owner;
    if(!this.saved||this.blocked()||this.section!=='rotations'||this.selection.size>1||!entry.can_edit||this.rows.get(entry.id)?.entry!==entry)return;
    this.select(entry);
    const scope=this.scope,epoch=this.epoch,session=owner.librarySession;
    return owner.run(owner.library,async valid=>{
      const check=()=>{valid();if(epoch!==this.epoch||scope!==this.scope||session!==owner.librarySession||!this.active()||this.section!=='rotations'||this.rows.get(entry.id)?.entry!==entry)throw libraryError('owned_cancelled');};
      await libraryRecordRotationPolicy(owner.client,scope,check);
      const payload=(await this.readPayloads(scope,[entry],check)).get(entry.id);check();
      await libraryRecordRotationPolicy(owner.client,scope,check);check();
      if(!payload?.can_edit)throw libraryError('connected_unauthorized');
      owner.closeInlineSaved(false);owner.closeInlineCategory(false);
      const editing=owner.getInlineEditors().createSaved(entry,this.rows.get(entry.id).row,'rotation');
      Object.assign(editing,{scope,recordEpoch:epoch,entry,original:JSON.stringify(payload)});
      editing.select.replaceChildren(...rotationCategoryOptions(this.catalog.categories).map(row=>new Option(row.label,row.id)));editing.select.value=entry.category_id;
      owner.inlineSaved=editing;owner.getInlineEditors().attachSaved(editing);
    },{readOnly:true});
  }
  saveMetadata(){
    const owner=this.owner,editing=owner.inlineSaved;
    if(!this.saved||!editing||editing.kind!=='rotation'||owner.working||owner.client.unresolved)return;
    return owner.run(owner.library,async valid=>{
      const check=()=>{valid();owner.assertInlineSaved(editing);if(editing.scope!==this.scope||editing.recordEpoch!==this.epoch||this.section!=='rotations'||this.rows.get(editing.identity)?.entry!==editing.entry)throw libraryError('owned_cancelled');};
      check();const name=owner.names.normalize(editing.input.value),category=editing.select.value,scope=editing.scope;
      if(name===editing.entry.name&&category===editing.entry.category_id)return;
      if(!this.catalog.categories.some(row=>row.id===category))throw libraryError('stale_generation');
      await libraryRecordRotationPolicy(owner.client,scope,check);
      const payload=(await this.readPayloads(scope,[editing.entry],check)).get(editing.identity);check();
      if(!payload?.can_edit||JSON.stringify(payload)!==editing.original)throw libraryError('stale_revision');
      await libraryRecordRotationPolicy(owner.client,scope,check);check();
      const args={identity:editing.identity,revision:editing.revision,name,category_id:category,private:payload.private===true||payload.ownership?.private===true,definition:payload.definition};
      let result;
      try{
        result=await owner.client.mutate('rotation_save',args,{expectedGeneration:scope.generation,expectedCollection:scope.collection,expectedPolicyRevision:scope.policyRevision});valid();
        if(result.status!=='committed'||result.references.length!==1||result.references[0].id!==editing.identity)throw libraryError('library_action_pending');
      }finally{
        // A submitted draft is retired even if its reply is uncertain. Only
        // the existing receipt owner may resolve that original operation.
        if(owner.inlineSaved===editing)owner.closeInlineSaved(false);
      }
      await owner.items(null,valid);
    });
  }
  async useSaved(entry){
    const owner=this.owner,editor=owner.rotation;
    if(!this.saved||!editor||this.blocked()||this.section!=='rotations'||this.selection.size>1||this.rows.get(entry.id)?.entry!==entry)return;
    const scope=this.scope,session=owner.librarySession;
    const current=()=>{if(session!==owner.librarySession||!owner.library.open||!this.workspace.isConnected||owner.client.unresolved)throw libraryError('owned_cancelled');};
    try{
      await editor.useSaved(async (check,policy)=>{
        const live=rotationRecordScope(policy);
        if(live.collection!==scope.collection||live.policyRevision!==scope.policyRevision)throw libraryError('connected_unauthorized');
        const values=await readLibraryRecordRotationPayloads(owner.client,live,[entry],this.workspace.values,check,false);
        return values.get(entry.id);
      },current);
    }catch(error){if(session===owner.librarySession&&owner.library.open)return owner.run(owner.library,()=>{throw error;},{readOnly:true});}
  }
  async lifecycle(command,identities=this.selectedFor(command)){
    const allowed=this.saved?command==='delete':['restore','purge'].includes(command);
    if(this.blocked()||this.section!=='rotations'||!this.scope||!allowed||!identities.length||new Set(identities).size!==identities.length)return;
    const captured=identities.map(id=>this.rows.get(id)?.entry);if(captured.some(row=>!this.canAct(row,command)))return;const scope=this.scope,epoch=this.epoch;
    if(captured.length>LIBRARY_SELECTION_LIMIT)return;
    if(captured.length>64)return this.lifecycleBatches(command,captured,scope);
    return this.owner.run(this.owner.library,async valid=>{
      const check=()=>{valid();if(epoch!==this.epoch||this.scope!==scope||!this.active()||this.section!=='rotations')throw libraryError('owned_cancelled');};
      try{
      await libraryRecordRotationPolicy(this.owner.client,scope,check);
      if(command==='restore'&&captured.length<=64){
        const targets=captured.map(entry=>({identity:entry.id,revision:entry.revision}));
        const result=await this.owner.client.mutate('rotation_restore_selected',{targets},{
          expectedGeneration:scope.generation,expectedCollection:scope.collection,
          expectedPolicyRevision:scope.policyRevision,requestDelta:true,
        });check();
        if(result.status!=='committed')throw libraryError('library_action_pending');
        if(result.delta){
          const policy=await this.owner.client.ownedPolicy();check();
          if(policy.collection!==scope.collection||policy.policy_revision!==scope.policyRevision)throw libraryError('connected_unauthorized');
          if(this.applySelectionDelta(scope,captured,result,policy,false))return;
        }
        const scrollTop=this.list.scrollTop;await this.owner.items(null,valid);this.list.scrollTop=scrollTop;return;
      }
      if(command==='delete'&&captured.length>1){
        const choice=await categoryDeleteReview(this,ROTATION_LABELS.DeleteSavedRotations,'Move the selected rotations to Deleted?',
          [['confirm','delete','Destructive']],{purgeNames:captured.map(entry=>entry.name)});
        check();if(choice!=='delete')return;
        const targets=captured.map(entry=>({identity:entry.id,revision:entry.revision}));
        const result=await this.owner.client.mutate('rotation_delete_selected',{targets},{
          expectedGeneration:scope.generation,expectedCollection:scope.collection,
          expectedPolicyRevision:scope.policyRevision,requestDelta:true,
        });check();
        if(result.status==='committed')detachDeletedRotationDraft(this.owner.rotation,captured);
        if(result.delta){
          const policy=await this.owner.client.ownedPolicy();check();
          if(this.applySelectionDelta(scope,captured,result,policy,true))return;
        }
        const scrollTop=this.list.scrollTop;
        await this.owner.items(null,valid);this.list.scrollTop=scrollTop;return;
      }
      if(command==='purge'){
        const help=`Delete the ${captured.length} selected rotation${captured.length===1?'':'s'}? This cannot be undone.`;
        const choice=await categoryDeleteReview(this,UI_LABELS.DeleteManageItemsConfirmationTitle,help,
          [['confirm','purge','Destructive']],{purgeNames:captured.map(entry=>entry.name)});
        check();
        if(choice!=='purge')return;
        const targets=captured.map(entry=>({identity:entry.id,revision:entry.revision}));
        const result=await this.owner.client.mutate('rotation_purge_selected',{targets},{
          expectedGeneration:scope.generation,expectedCollection:scope.collection,
          expectedPolicyRevision:scope.policyRevision,removalDelta:true,
        });
        check();
        const live=await this.owner.client.ownedPolicy();check();
        if(this.applyPurgeDelta(scope,targets,result,rotationRecordScope(live)))return;
        this.clear();await this.owner.items(null,valid);return;
      }
      for(const entry of captured){const fresh=libraryRecordRotationMetadata(await this.owner.client.transport('request',{version:2,op:'rotation_metadata',collection:scope.collection,identity:entry.id}),!this.saved);check();if(fresh.id!==entry.id||fresh.revision!==entry.revision||fresh.category_id!==entry.category_id||!this.canAct(fresh,command))throw libraryError('stale_revision');}
      let generation=scope.generation;
      for(const entry of captured){

        const result=await this.owner.client.mutate('rotation_'+command,{identity:entry.id,revision:entry.revision},{expectedGeneration:generation,expectedCollection:scope.collection,expectedPolicyRevision:scope.policyRevision});check();
        const receipt=result.references?.length===1&&result.references[0].id===entry.id;
        if(result.status!=='committed'||!receipt)throw libraryError('library_action_pending');generation=result.generation;
        if(command==='delete')detachDeletedRotationDraft(this.owner.rotation,[entry]);
      }
      this.clear();await this.owner.items(null,valid);
      }catch(error){if(epoch===this.epoch&&scope===this.scope&&this.active()){if(error.code!=='owned_cancelled'){if(error.code==='connected_unauthorized'||error.code==='library_session_changed')this.owner.invalidateOwnedLibrary();else this.clear();}}throw error;}
    });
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
    this.commit({epoch:this.epoch,category:this.category,payloads,catalog:{...this.catalog,scope:live,entries}},()=>{});
    this.advanceBoardProjection(scope,live);
    return true;
  }
  advanceBoardProjection(base,next){
    const owner=this.owner,scope=owner.pageScope,rail=owner.categoryPage,originals=owner.deletedOriginalSnapshot;
    if(!scope?.authority||!['saved','deleted'].includes(owner.view)||scope.trashed!==(owner.view==='deleted')
      ||scope.recent!==true||Boolean(scope.users_only)!==(owner.view==='saved')
      ||scope.generation!==base.generation||rail?.generation!==base.generation
      ||scope.authority.collection!==base.collection||scope.authority.policy_revision!==base.policyRevision
      ||next.collection!==base.collection||next.policyRevision!==base.policyRevision
      ||BigInt(next.generation)!==BigInt(base.generation)+1n
      ||originals&&originals.generation!==base.generation)return false;
    const keys=['itemCursor','itemPrevious','itemNext','itemPageAnchor'],cursors=keys.map(key=>owner[key]);
    const kind=(owner.client.catalog?'catalog-':'')+(scope.users_only?'user-items':'items')+'-recent';
    if(cursors.some(cursor=>cursor&&(cursor.collection_id!==base.collection||cursor.generation!==base.generation
      ||cursor.scope?.length!==3||cursor.scope[0]!==kind||cursor.scope[1]!==scope.category_id||cursor.scope[2]!==scope.trashed)))return false;
    // Called only after a verified rotation-only delta: board membership,
    // counts, original overlays and keyset ordering are unchanged.
    owner.pageScope={...scope,generation:next.generation};owner.categoryPage={...rail,generation:next.generation};
    for(const [index,cursor] of cursors.entries())if(cursor)owner[keys[index]]={...cursor,generation:next.generation};
    if(originals)owner.deletedOriginalSnapshot={...originals,generation:next.generation};
    if(owner.thumbnailScope===scope)owner.thumbnailScope=owner.pageScope;
    owner.watchOwnedLibrary?.();return true;
  }
  async verifyBatchCatalog(scope,remaining,command,check){
    const catalog=this.catalog,admitted=this.scope,trashed=!this.saved;
    await libraryRecordRotationPolicy(this.owner.client,scope,check);
    if(this.catalog!==catalog||this.scope!==admitted)throw libraryError('owned_cancelled');
    const matches=value=>value?.collection===scope.collection&&value.policyRevision===scope.policyRevision&&value.generation===scope.generation;
    const projected=new Map((catalog?.entries||[]).map(row=>[row.id,row]));
    // A fresh global generation proves unchanged remaining revisions. Only the
    // admitted catalog and verified target-only deltas can supply these rows.
    const reuse=catalog?.scope===admitted&&matches(admitted)&&matches(catalog.scope)&&projected.size===catalog.entries.length
      &&remaining.every(row=>{const live=projected.get(row.id);return live&&live.trashed===trashed&&typeof live.can_edit==='boolean'
        &&['can_restore','can_purge'].every(key=>!Object.hasOwn(live,key)||typeof live[key]==='boolean');});
    let rows=projected;
    if(!reuse){
      const fresh=await readLibraryRecordRotations(this.owner.client,scope,check,trashed);
      await libraryRecordRotationPolicy(this.owner.client,scope,check);
      rows=new Map(fresh.entries.map(row=>[row.id,row]));
    }
    for(const entry of remaining){
      const live=rows.get(entry.id);
      if(!live||live.revision!==entry.revision||live.category_id!==entry.category_id)throw libraryError('stale_revision');
      libraryRecordRotationMetadata(live,trashed);
      if(!this.canAct(live,command))throw libraryError('connected_unauthorized');
    }
  }
  lifecycleBatches(command,captured,initial){
    const owner=this.owner,epoch=owner.epoch,session=owner.librarySession,view=owner.view,category=this.category;
    return owner.run(owner.library,async valid=>{
      const check=()=>{valid();if(epoch!==owner.epoch||session!==owner.librarySession||view!==owner.view||!this.active()||this.section!=='rotations'||category!==this.category)throw libraryError('owned_cancelled');};
      await libraryRecordRotationPolicy(owner.client,initial,check);
      if(command!=='restore'){
        const choice=await categoryDeleteReview(this,command==='delete'?ROTATION_LABELS.DeleteSavedRotations:UI_LABELS.DeleteManageItemsConfirmationTitle,command==='delete'?'Move the selected rotations to Deleted?':`Delete the ${captured.length} selected rotations? This cannot be undone.`,[['confirm',command,'Destructive']],{purgeNames:captured.map(row=>row.name)});
        check();if(choice!==command)return;
      }
      const sequence=new VerifiedLibraryBatches(owner.client,{
        check,command:'rotation_'+command+'_selected',reviewed:command!=='restore',
        validate:(scope,remaining,current)=>this.verifyBatchCatalog(scope,remaining,command,current),
        write:(batch,scope)=>owner.client.mutate('rotation_'+command+'_selected',{targets:batch.map(row=>({identity:row.id,revision:row.revision}))},{expectedGeneration:scope.generation,expectedCollection:scope.collection,expectedPolicyRevision:scope.policyRevision,...(command==='purge'?{removalDelta:true}:{requestDelta:true})}),
        settle:async(batch,result,base,current,recovered=false)=>{
          if(command==='delete'&&result.status==='committed')detachDeletedRotationDraft(owner.rotation,batch);
          const policy=await owner.client.ownedPolicy(false,current,'settlement-policy');current();
          if(policy.collection!==base.collection||policy.policy_revision!==base.policyRevision)throw libraryError('connected_unauthorized');
          const top=this.list.scrollTop;
          if(this.scope?.generation===base.generation&&(command==='purge'?this.applyPurgeDelta(base,batch.map(row=>({identity:row.id,revision:row.revision})),result,rotationRecordScope(policy)):this.applySelectionDelta(base,batch,result,policy,command==='delete')))return;
          await owner.items(null,current,0,{reason:recovered?'receipt-recovery':'mutation-fallback'});this.list.scrollTop=top;
        },
      });
      owner.bulkSequence=sequence;await sequence.run(captured,initial);owner.bulkSequence=null;
    });
  }
  applySelectionDelta(scope,captured,result,policy,deleting){
    const rows=savedDeleteDelta(result,scope,policy,captured.length,true);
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
    const payloads=new Map([...this.payloads].filter(([id])=>!removed.has(id)));
    this.commit({epoch:this.epoch,category:this.category,payloads,catalog:{...this.catalog,scope:rotationRecordScope(policy),entries}},()=>{});
    this.advanceBoardProjection(scope,rotationRecordScope(policy));
    this.list.scrollTop=scrollTop;
    return true;
  }
  sync(){
    // A visibility hold retires payload pixels, not the user's section. Keeping
    // the context also prevents the hidden Boards list from flashing into view.
    const active=this.active(),rotations=active&&this.section==='rotations',busy=this.blocked(),multiple=this.selection.size>1;this.nav.hidden=!active;this.host.hidden=!rotations||!this.scope||this.visibilityPending;
    if(active){if(this.boardRail.parentElement!==this.boardPanel)this.boardPanel.append(this.boardRail);if(this.owner.rotation?.boardsNav)this.owner.rotation.boardsNav.hidden=true;this.owner.library.dataset.deletedCategories='true';this.owner.library.dataset.deletedKind=this.section;}
    else{if(this.boardRail.parentElement===this.boardPanel)this.boardHome.insertBefore(this.boardRail,this.boardAnchor?.parentElement===this.boardHome?this.boardAnchor:null);if(this.owner.rotation?.boardsNav)this.owner.rotation.boardsNav.hidden=false;delete this.owner.library.dataset.deletedCategories;delete this.owner.library.dataset.deletedKind;}
    this.boardPanel.hidden=rotations;this.categories.hidden=!rotations;this.boardHeader.setAttribute('aria-expanded',String(active&&!rotations));this.rotationHeader.setAttribute('aria-expanded',String(rotations));this.boardHeader.disabled=this.rotationHeader.disabled=this.navigationBlocked();
    for(const button of this.categories.querySelectorAll('button')){button.disabled=busy||!this.scope;button.title=button.getAttribute('aria-label');}
    const remove=this.saved?'delete':'purge',removeLabel=this.saved?ROTATION_LABELS.DeleteRotation:ROTATION_LABELS.PurgeRotation;
    this.list.setAttribute('aria-label',this.saved?ROTATION_LABELS.Rotations:ROTATION_LABELS.DeletedRotationsHeading);
    for(const [id,value]of this.rows){const selected=this.selection.has(id);value.row.dataset.selected=String(selected);value.row.setAttribute('aria-selected',String(selected));value.choice.setAttribute('aria-pressed',String(selected));value.choice.disabled=busy;value.carousel?.setDisabled(busy);for(const [command,button]of [[remove,value.purge],['restore',value.restore]]){button.hidden=multiple;button.disabled=busy||!this.canAct(value.entry,command);}if(value.edit){value.edit.hidden=multiple;value.edit.disabled=busy||!value.entry.can_edit;}}
    this.footer.hidden=!rotations||!multiple;this.restore.hidden=this.saved;this.purge.title=removeLabel;this.purge.setAttribute('aria-label',removeLabel);
    for(const [command,button]of [[remove,this.purge],['restore',this.restore]]){const count=this.selectedFor(command).length;button.disabled=busy||!count||count>LIBRARY_SELECTION_LIMIT;}
    if(rotations){const bundled=this.owner.library.querySelector('[data-restore-bundled]');if(bundled)bundled.hidden=true;}
    const layout=active?'deleted-categories':this.owner.view;if(this.layoutMode!==layout){this.layoutMode=layout;this.owner.libraryLayout?.view(this.owner.view);}
    if(!busy&&this.pendingWindow!==null&&this.pendingWindow!==undefined)this.scheduleWindow();
  }
}
