import {UI_LABELS,ROTATION_LABELS} from './board-labels.js';
import {recordRow} from './record-row.js';
import {appendAuthorPreview} from './author-badge.js';
import {RotationCarousel,rotationTimingCaption} from './rotation-components.js';
import {rotationCategoryOptions} from './rotation-metadata.js';
import {rotationCategoryOrder} from './rotation-category-order.js';
import {friendlyDateTime,friendlyDate} from './date-display.js';
import {trashButton,LIBRARY_EXPANDER_ICON} from './library-icons.js';
import {buttonFamily} from './button-families.js';
import {categoryDeleteReview} from './category-delete-review.js';
import {libraryError} from './library-client.js';
import {reconcileCategoryRows} from './library-layout.js';
import {recordNavigationIndex} from './record-navigation.js';
import {DELETED_ROTATION_BATCH,DELETED_ROTATION_WINDOW,rotationDeletedScope,deletedRotationPolicy,deletedRotationMetadata,readDeletedRotations,readDeletedRotationPayloads} from './deleted-rotation-reader.js';

// The permanent Library owns connection, admission, receipts and authority.
// This view owns only Deleted navigation, metadata selection and a bounded
// payload window. No trashed definition can enter the editable Rotation draft.
export class DeletedRotations{
  constructor(owner){
    this.owner=owner;this.workspace=owner.workspace;this.epoch=0;this.section='boards';this.category='';this.selection=new Set();this.payloads=new Map();this.rows=new Map();this.order=rotationCategoryOrder(this.workspace);
    const q=selector=>owner.library.querySelector(selector),sidebar=q('[data-library-sidebar]'),content=q('[data-library-content]');
    this.boardRail=q('[data-category-rail]');this.boardHome=this.boardRail.parentElement;this.boardAnchor=this.boardRail.nextSibling;
    this.nav=document.createElement('nav');this.nav.className='deleted-category-sections';this.nav.dataset.deletedCategories='';this.boardHeader=this.header(UI_LABELS.Boards,'boards');this.boardPanel=document.createElement('div');this.rotationHeader=this.header(ROTATION_LABELS.Rotations,'rotations');this.categories=document.createElement('div');this.categories.className='deleted-rotation-categories';this.nav.append(this.boardHeader,this.boardPanel,this.rotationHeader,this.categories);sidebar.append(this.nav);
    this.host=document.createElement('section');this.host.dataset.deletedRotations='';this.list=document.createElement('div');this.list.className='deleted-rotation-list';this.list.setAttribute('role','listbox');this.list.setAttribute('aria-multiselectable','true');this.list.setAttribute('aria-label',ROTATION_LABELS.DeletedRotationsHeading);this.host.append(this.list);content.append(this.host);
    this.footer=document.createElement('div');this.footer.className='deleted-rotation-actions';this.purge=this.button(ROTATION_LABELS.PurgeRotation,'Destructive');trashButton(this.purge,ROTATION_LABELS.PurgeRotation);this.restore=this.button(ROTATION_LABELS.RestoreRotation,'Secondary');this.progress=document.createElement('p');this.progress.className='text-secondary';this.progress.setAttribute('role','status');this.footer.append(this.progress,this.purge,this.restore);(q('[data-library-footer-actions]')||q('footer')).append(this.footer);this.purge.onclick=()=>this.lifecycle('purge');this.restore.onclick=()=>this.lifecycle('restore');
    this.list.addEventListener('scroll',()=>this.scroll());this.list.addEventListener('keydown',event=>this.key(event));this.sync();
    this.categories.addEventListener('keydown',event=>this.categoryKey(event));
  }
  button(text,family='Secondary'){const button=buttonFamily(document.createElement('button'),family);button.type='button';button.textContent=text;return button;}
  header(text,section){const button=this.button('','Link'),label=document.createElement('span');button.innerHTML=LIBRARY_EXPANDER_ICON;label.textContent=text;button.append(label);button.className='deleted-section-header';button.setAttribute('aria-expanded','false');button.onclick=()=>this.selectSection(this.section===section?(section==='boards'?'rotations':'boards'):section);return button;}
  active(){return this.owner.client.owned&&this.owner.view==='deleted'&&this.owner.library.open&&this.workspace.isConnected;}
  blocked(){return !this.active()||!this.scope||this.refreshing||this.visibilityPending||this.owner.working||this.owner.client.unresolved;}
  clear(){this.epoch++;this.refreshing=false;this.visibilityPending=false;this.scheduled=null;this.review?.close();this.scope=null;this.catalog=null;this.payloads.clear();this.rows.clear();this.selection.clear();this.anchor=null;this.list.replaceChildren();this.categories.replaceChildren();this.progress.textContent='';this.pendingWindow=null;this.sync();}
  deferVisibility(){if(this.active()&&this.scope){this.visibilityPending=true;this.review?.close();this.sync();}}
  begin({retainPixels=false}={}){if(!retainPixels||!this.scope){this.clear();return;}this.epoch++;this.scheduled=null;this.pendingWindow=null;this.refreshing=true;this.review?.close();this.sync();}
  filtered(catalog=this.catalog,category=this.category){return (catalog?.entries||[]).filter(row=>!category||row.category_id===category);}
  async prepare(policy,check){
    if(!this.active())return null;const epoch=this.epoch,scope=rotationDeletedScope(policy),current=()=>{check();if(epoch!==this.epoch||!this.active())throw libraryError('owned_cancelled');};
    if(this.refreshing&&(scope.collection!==this.scope.collection||scope.policyRevision!==this.scope.policyRevision))throw libraryError('connected_unauthorized');
    const catalog=await readDeletedRotations(this.owner.client,scope,current),requested=this.pendingCategory??this.category,category=catalog.categories.some(row=>row.id===requested)?requested:'';
    const entries=this.filtered(catalog,category),retained=category===this.category&&this.payloads.size?entries.findIndex(row=>this.payloads.has(row.id)):-1,start=Math.max(0,retained),count=retained>=0?DELETED_ROTATION_WINDOW:DELETED_ROTATION_BATCH;
    const payloads=await readDeletedRotationPayloads(this.owner.client,scope,entries.slice(start,start+count),this.workspace.values,current);current();return {epoch,catalog,category,payloads};
  }
  commit(stage,check){
    if(!stage)return;check();if(stage.epoch!==this.epoch||!this.active())throw libraryError('owned_cancelled');
    this.scope=stage.catalog.scope;this.catalog=stage.catalog;this.category=stage.category;this.pendingCategory=null;this.refreshing=false;this.visibilityPending=false;this.payloads=stage.payloads;const identities=new Set(this.filtered().map(row=>row.id));this.selection=new Set([...this.selection].filter(id=>identities.has(id)));if(!identities.has(this.anchor))this.anchor=null;this.renderCategories();this.render();this.sync();
  }
  selectSection(section){
    if(this.blocked()||!['boards','rotations'].includes(section))return;
    this.owner.clearSelection();this.selection.clear();this.anchor=null;this.section=section;this.sync();
  }
  renderCategories(){
    const catalog=this.catalog;if(!catalog){this.categories.replaceChildren();return;}
    const counts=new Map();for(const row of catalog.entries)counts.set(row.category_id,(counts.get(row.category_id)||0)+1);
    const root=catalog.categories.find(row=>row.parent===null),options=this.order.project(this.scope.collection,rotationCategoryOptions(catalog.categories),root.id);
    const byId=new Map(catalog.categories.map(row=>[row.id,row]));
    this.categories.replaceChildren(...[{id:'',label:ROTATION_LABELS.AllRotations},...options].map(option=>{const button=this.button(''),name=document.createElement('span'),count=document.createElement('span');name.textContent=byId.get(option.id)?.name??option.label;count.textContent=option.id?counts.get(option.id)||0:catalog.entries.length;count.className='category-count text-secondary';button.append(name,count);button.dataset.deletedRotationCategory=option.id;button.style.paddingInlineStart=(8+12*(option.label.split(' / ').length-1))+'px';button.setAttribute('aria-pressed',String(option.id===this.category));button.setAttribute('aria-label',option.label+' ('+count.textContent+')');button.onclick=()=>this.selectCategory(option.id);return button;}));
  }
  render(){
    const retained=new Map(this.rows);this.rows.clear();const entries=this.filtered(),nodes=entries.map((entry,index)=>{
      const previous=retained.get(entry.id);if(previous&&JSON.stringify(previous.entry)===JSON.stringify(entry)){previous.entry=entry;this.rows.set(entry.id,previous);return previous.row;}
      const purge=this.button(ROTATION_LABELS.PurgeRotation,'Destructive'),restore=this.button(ROTATION_LABELS.RestoreRotation);trashButton(purge,ROTATION_LABELS.PurgeRotation);
      restore.textContent=UI_LABELS.RestoreMessage;restore.setAttribute('aria-label',ROTATION_LABELS.RestoreRotation);
      const deletedDate=entry.deleted_utc?friendlyDateTime(entry.deleted_utc):friendlyDate(null);
      const dateText=UI_LABELS.DeletedDatePrefix+deletedDate;
      const record={id:entry.id,name:entry.name,created_utc:entry.deleted_utc,ownership:entry.ownership,
        author:entry.author,author_accent:entry.author_accent};
      const {row,choice}=recordRow(record,{dateText,select:event=>{if(current())this.select(this.rows.get(entry.id).entry,event);},actions:[purge,restore]});
      const current=()=>this.active()&&this.rows.get(entry.id)?.row===row;
      row.classList.add('deleted-rotation-row');row.setAttribute('role','option');choice.tabIndex=index===0?0:-1;choice.setAttribute('aria-label',entry.name+' · '+(entry.author||ROTATION_LABELS.UnknownDeletedAuthor));
      purge.onclick=event=>{event.stopPropagation();if(current())return this.lifecycle('purge',[entry.id]);};restore.onclick=event=>{event.stopPropagation();if(current())return this.lifecycle('restore',[entry.id]);};
      const preview=document.createElement('div');preview.className='deleted-rotation-preview rotation-preview-attribution';row.append(preview);this.rows.set(entry.id,{row,choice,preview,purge,restore,entry});return row;
    });reconcileCategoryRows(this.list,nodes);
    if(!entries.length){const empty=document.createElement('p');empty.className='rotation-browser-empty text-secondary';empty.textContent=ROTATION_LABELS.NoDeletedRotations;this.list.append(empty);}
    this.paint();
  }
  paint(){
    for(const [id,value]of this.rows){
      let payload=this.payloads.get(id);if(payload&&value.painted&&JSON.stringify(value.painted)===JSON.stringify(payload)){payload=value.painted;this.payloads.set(id,payload);}if(value.initialized&&value.painted===payload)continue;
      if(value.painted){const height=value.preview.getBoundingClientRect().height;if(height>120)value.preview.style.minHeight=height+'px';}
      value.preview.replaceChildren();value.painted=payload;value.initialized=true;value.carousel=null;
      if(payload){
        value.preview.removeAttribute('aria-label');const carousel=document.createElement('div'),caption=document.createElement('p');
        caption.className='rotation-record-timing';caption.textContent=rotationTimingCaption(payload.definition);value.preview.append(carousel,caption);
        value.carousel=new RotationCarousel(carousel,(host,message)=>this.owner.board(host,message));value.carousel.render(payload.definition.entries);
        appendAuthorPreview(value.preview,value.entry);
      }else{value.preview.setAttribute('aria-label',ROTATION_LABELS.DeletedPreviewDeferred);value.preview.style.minHeight||='120px';}
    }
  }
  select(entry,event={}){
    if(this.blocked()||this.section!=='rotations'||!this.scope||this.rows.get(entry.id)?.entry!==entry)return;
    const entries=this.filtered(),control=event.ctrlKey||event.metaKey;
    if(event.shiftKey&&this.anchor){const start=entries.findIndex(row=>row.id===this.anchor),end=entries.indexOf(entry);if(!control)this.selection.clear();for(const row of entries.slice(Math.min(Math.max(0,start),end),Math.max(start,end)+1))this.selection.add(row.id);}
    else if(control){if(this.selection.has(entry.id))this.selection.delete(entry.id);else this.selection.add(entry.id);this.anchor=entry.id;}
    else{this.selection=new Set([entry.id]);this.anchor=entry.id;}
    this.sync();
  }
  key(event){
    if(this.blocked()||this.section!=='rotations'||!this.list.contains(event.target)||event.defaultPrevented||event.isComposing||event.repeat||event.target.closest('[data-record-action]'))return;const entries=this.filtered(),row=event.target.closest('[data-record]'),index=entries.findIndex(entry=>entry.id===row?.dataset.record);if(index<0)return;
    if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='a'){event.preventDefault();event.stopPropagation();this.selection=new Set(entries.map(entry=>entry.id));this.anchor??=entries[index].id;this.sync();return;}
    if(event.key==='Delete'){event.preventDefault();event.stopPropagation();if(!this.selection.has(entries[index].id))this.selection=new Set([entries[index].id]);return this.lifecycle('purge');}
    if(!['ArrowUp','ArrowDown','Home','End','PageUp','PageDown',' '].includes(event.key))return;event.preventDefault();event.stopPropagation();const page=Math.max(1,Math.floor(this.list.clientHeight/(this.rows.get(entries[index].id)?.row.getBoundingClientRect().height||180))||1),delta=event.key==='PageDown'?page:event.key==='PageUp'?-page:event.key==='ArrowDown'?1:event.key==='ArrowUp'?-1:0,next=event.key==='Home'?0:event.key==='End'?entries.length-1:Math.max(0,Math.min(entries.length-1,index+delta));this.select(entries[next],event);this.rows.get(entries[next].id)?.choice.focus();this.queueWindow(Math.max(0,next-DELETED_ROTATION_BATCH));
  }
  async selectCategory(category){
    if(this.blocked()||this.section!=='rotations'||category===this.category||!this.catalog||category&&!this.catalog.categories.some(row=>row.id===category))return;
    const scope=this.scope,epoch=this.epoch;
    return this.owner.run(this.owner.library,async valid=>{
      const check=()=>{valid();if(this.scope!==scope||epoch!==this.epoch||!this.active())throw libraryError('owned_cancelled');};
      try{await deletedRotationPolicy(this.owner.client,scope,check);const payloads=await readDeletedRotationPayloads(this.owner.client,scope,this.filtered(this.catalog,category).slice(0,DELETED_ROTATION_BATCH),this.workspace.values,check);await deletedRotationPolicy(this.owner.client,scope,check);check();this.category=category;this.selection.clear();this.anchor=null;this.payloads=payloads;this.renderCategories();this.render();this.list.scrollTop=0;}
      catch(error){if(epoch!==this.epoch||this.scope!==scope||!this.active())throw error;if(error.code==='stale_page'){this.pendingCategory=category;await this.owner.items(null,valid);}else{if(error.code!=='owned_cancelled')this.owner.invalidateOwnedLibrary();throw error;}}
    });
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
    this.queueWindow(Math.max(0,low-DELETED_ROTATION_BATCH));
  }
  queueWindow(start){
    this.pendingWindow=start;if(this.scheduled||this.blocked()||this.section!=='rotations')return;
    const epoch=this.epoch,ticket={epoch};this.scheduled=ticket;this.windowTask=Promise.resolve().then(async()=>{if(this.scheduled!==ticket)return;this.scheduled=null;if(epoch!==this.epoch||this.blocked()||this.section!=='rotations')return;const next=this.pendingWindow;this.pendingWindow=null;await this.loadWindow(next);});
  }
  async loadWindow(start=0){
    if(this.blocked()||this.section!=='rotations'||!this.scope)return;const entries=this.filtered().slice(start,start+DELETED_ROTATION_WINDOW);if(entries.every(row=>this.payloads.has(row.id)))return;
    const scope=this.scope,epoch=this.epoch;
    return this.owner.run(this.owner.library,async valid=>{
      const check=()=>{valid();if(epoch!==this.epoch||this.scope!==scope||!this.active())throw libraryError('owned_cancelled');};
      try{await deletedRotationPolicy(this.owner.client,scope,check);const next=new Map(entries.filter(row=>this.payloads.has(row.id)).map(row=>[row.id,this.payloads.get(row.id)])),missing=entries.filter(row=>!next.has(row.id));for(let offset=0;offset<missing.length;offset+=DELETED_ROTATION_BATCH){for(const [id,value]of await readDeletedRotationPayloads(this.owner.client,scope,missing.slice(offset,offset+DELETED_ROTATION_BATCH),this.workspace.values,check))next.set(id,value);}await deletedRotationPolicy(this.owner.client,scope,check);check();this.payloads=next;this.paint();}
      catch(error){if(epoch!==this.epoch||this.scope!==scope||!this.active())throw error;if(error.code==='stale_page')await this.owner.items(null,valid);else{if(error.code!=='owned_cancelled')this.owner.invalidateOwnedLibrary();throw error;}}
    });
  }
  async lifecycle(command,identities=[...this.selection]){
    if(this.blocked()||this.section!=='rotations'||!this.scope||!['restore','purge'].includes(command)||!identities.length||new Set(identities).size!==identities.length)return;
    const captured=identities.map(id=>this.rows.get(id)?.entry);if(captured.some(row=>!row||!(row['can_'+command]??row.can_edit)))return;const scope=this.scope,epoch=this.epoch;
    return this.owner.run(this.owner.library,async valid=>{
      const check=()=>{valid();if(epoch!==this.epoch||this.scope!==scope||!this.active()||this.section!=='rotations')throw libraryError('owned_cancelled');};
      try{
      await deletedRotationPolicy(this.owner.client,scope,check);
      for(const entry of captured){const fresh=deletedRotationMetadata(await this.owner.client.transport('request',{version:2,op:'rotation_metadata',collection:scope.collection,identity:entry.id}));check();if(fresh.id!==entry.id||fresh.revision!==entry.revision||fresh.category_id!==entry.category_id||!(fresh['can_'+command]??fresh.can_edit))throw libraryError('stale_revision');}
      if(command==='purge'){const choice=await categoryDeleteReview(this,ROTATION_LABELS.PurgeRotationsHeading,ROTATION_LABELS.PurgeRotationsHelp.replace('{0}',String(captured.length)),[[ROTATION_LABELS.PurgeRotation,'purge','Destructive']]);check();if(choice!=='purge')return;}
      let generation=scope.generation;
      for(const [index,entry]of captured.entries()){
        this.progress.textContent=ROTATION_LABELS.RotationRecoveryProgress.replace('{0}',String(index+1)).replace('{1}',String(captured.length));
        const result=await this.owner.client.mutate('rotation_'+command,{identity:entry.id,revision:entry.revision},{expectedGeneration:generation,expectedCollection:scope.collection,expectedPolicyRevision:scope.policyRevision});check();
        // Purge acknowledges deletion without a reference to a surviving record.
        const receipt=command==='purge'?result.references?.length===0:result.references?.length===1&&result.references[0].id===entry.id;
        if(result.status!=='committed'||!receipt)throw libraryError('library_action_pending');generation=result.generation;
      }
      this.clear();await this.owner.items(null,valid);
      }catch(error){if(epoch===this.epoch&&scope===this.scope&&this.active()){this.progress.textContent='';if(error.code!=='owned_cancelled'){if(error.code==='connected_unauthorized'||error.code==='library_session_changed')this.owner.invalidateOwnedLibrary();else this.clear();}}throw error;}
    });
  }
  sync(){
    const active=this.active()&&!this.visibilityPending,rotations=active&&this.section==='rotations',busy=this.blocked(),multiple=this.selection.size>1;this.nav.hidden=!active;this.host.hidden=!rotations||!this.scope;
    if(active){if(this.boardRail.parentElement!==this.boardPanel)this.boardPanel.append(this.boardRail);if(this.owner.rotation?.boardsNav)this.owner.rotation.boardsNav.hidden=true;this.owner.library.dataset.deletedCategories='true';this.owner.library.dataset.deletedKind=this.section;}
    else{if(this.boardRail.parentElement===this.boardPanel)this.boardHome.insertBefore(this.boardRail,this.boardAnchor?.parentElement===this.boardHome?this.boardAnchor:null);if(this.owner.rotation?.boardsNav)this.owner.rotation.boardsNav.hidden=false;delete this.owner.library.dataset.deletedCategories;delete this.owner.library.dataset.deletedKind;}
    this.boardPanel.hidden=rotations;this.categories.hidden=!rotations;this.boardHeader.setAttribute('aria-expanded',String(active&&!rotations));this.rotationHeader.setAttribute('aria-expanded',String(rotations));this.boardHeader.disabled=this.rotationHeader.disabled=busy;
    for(const button of this.categories.querySelectorAll('button')){button.disabled=busy||!this.scope;button.title=button.getAttribute('aria-label');}
    for(const [id,value]of this.rows){const selected=this.selection.has(id);value.row.dataset.selected=String(selected);value.row.setAttribute('aria-selected',String(selected));value.choice.setAttribute('aria-pressed',String(selected));value.choice.disabled=busy;value.carousel?.setDisabled(busy);for(const [command,button]of [['purge',value.purge],['restore',value.restore]]){button.hidden=multiple;button.disabled=busy||!(value.entry['can_'+command]??value.entry.can_edit);}}
    this.footer.hidden=!rotations||!multiple;this.restore.textContent=UI_LABELS.RestoreMessage;this.restore.setAttribute('aria-label',ROTATION_LABELS.RestoreRotation);
    for(const [command,button]of [['purge',this.purge],['restore',this.restore]])button.disabled=busy||[...this.selection].some(id=>{const entry=this.rows.get(id)?.entry;return !entry||!(entry['can_'+command]??entry.can_edit);});
    if(rotations){const bundled=this.owner.library.querySelector('[data-restore-bundled]');if(bundled)bundled.hidden=true;}
    const layout=active?'deleted-categories':this.owner.view;if(this.layoutMode!==layout){this.layoutMode=layout;this.owner.libraryLayout?.view(this.owner.view);}
    if(!busy&&this.pendingWindow!==null&&this.pendingWindow!==undefined)this.queueWindow(this.pendingWindow);
  }
}
