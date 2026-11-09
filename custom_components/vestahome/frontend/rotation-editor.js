import {RotationDraftReview} from './rotation-draft-review.js';
import {RotationHistoryTransfer} from './rotation-history-transfer.js';
import {RotationBrowser} from './rotation-browser.js';
import {RotationCategories} from './rotation-categories.js';
import {RotationDraftRefresh} from './rotation-draft-refresh.js';
import {ROTATION_LABELS} from './board-labels.js';
import {libraryDragPreview} from './library-layout.js';
import {RotationNavigation} from './rotation-navigation.js';
import {publicationControls} from './publication-controls.js';
import {RotationCarousel,rotationTransition,rotationStepper,validateRotation} from './rotation-components.js';
import {scheduleId} from './schedule-panel.js';
import {dialogChrome} from './dialog-chrome.js';
import {rotationMetadataPages,rotationCategoryOptions} from './rotation-metadata.js';
import {rotationCategoryOrder} from './rotation-category-order.js';
import {RotationTargetPreview} from './rotation-target-preview.js';
import {RotationComposerLayout} from './rotation-composer-layout.js';
import {libraryError} from './library-client.js';
import {LIBRARY_EXPANDER_ICON} from './library-icons.js';
import {boardFeedback} from './board-feedback.js';
import {savedFeedback} from './dialog-chrome.js';
import {ROTATION_BLANK_ID} from './rotation-blank-source.js';
const q=(root,selector)=>root.querySelector(selector);
const rotationControl=(editor,selector)=>editor.host.querySelector(selector)||editor.layout?.footer.querySelector(selector);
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
    rotationControl(this,'[data-mode-now]').onclick=()=>rotationControl(this,'[data-now]').focus();
    rotationControl(this,'[data-name]').oninput=()=>this.sync();
    this.target=document.createElement('select');this.target.setAttribute('aria-label','Publish to board');const targetLabel=document.createElement('label');targetLabel.textContent='Board';targetLabel.append(this.target);rotationControl(this,'[data-now]').before(targetLabel);
    this.target.onchange=async()=>{if(this.owner.working||this.owner.client.unresolved)return;this.targetPreview.selecting=true;try{await this.run(async check=>{await this.targetPreview.select(check);check();await this.discoverPending(check);this.sync();});}finally{this.targetPreview.selecting=false;this.targetPreview.update();}};
    this.carousel=new RotationCarousel(rotationControl(this,'[data-rotation-items]'),(element,message)=>owner.board(element,message),id=>{this.selected=id;this.transition.show(this.entries.find(entry=>entry.id===id)?.transition);this.render();});
    this.transition=rotationTransition(rotationControl(this,'[data-transition]'),value=>{const entry=this.entries.find(row=>row.id===this.selected);if(entry)entry.transition=value;},choice=>owner.workspace.transitionContent(choice));
    rotationControl(this,'[data-frequency]').replaceChildren(...[2,...Array.from({length:12},(_,i)=>(i+1)*5)].map(value=>new Option(String(value),String(value))));rotationControl(this,'[data-frequency]').value='5';
    const frequency=document.createElement('input');frequency.type='number';frequency.min='2';frequency.max='60';frequency.step='5';frequency.value='5';frequency.dataset.frequency='';frequency.setAttribute('aria-label','rotation frequency');rotationControl(this,'[data-frequency]').replaceWith(frequency);rotationStepper(frequency,[2,...Array.from({length:12},(_,i)=>(i+1)*5)]);rotationStepper(rotationControl(this,'[data-duration]'));
    this.tab.onclick=()=>this.open();rotationControl(this,'[data-add]').onclick=()=>this.add();
    for(const [selector,action] of [['left',()=>this.move(-1)],['right',()=>this.move(1)],['remove',()=>this.remove()],['new',()=>this.resetDraft()],['save',()=>this.save()],['delete',()=>this.delete()],['now',()=>this.publish()],['schedule',()=>this.schedule()],['original',()=>this.original()],['acknowledge',()=>this.acknowledge()]])rotationControl(this,selector==='delete'?'[data-rotation-delete]':'[data-'+selector+']').onclick=action;
    root.addEventListener('dragstart',event=>this.startSourceDrag(event),true);
    root.addEventListener('click',event=>{if(event.target.closest('[data-view]'))this.close();},true);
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
    this.draftRefresh=new RotationDraftRefresh(this);this.refreshNotice=document.createElement('p');this.refreshNotice.className='text-secondary rotation-refresh-notice';this.refreshNotice.textContent=ROTATION_LABELS.RefreshingLibrary;this.refreshNotice.setAttribute('role','status');this.refreshNotice.hidden=true;q(root,'.library-content').append(this.refreshNotice);
  }
  startSourceDrag(event){
    const row=event.target.closest('[data-item]');
    if(!this.active||!row||this.owner.working||this.owner.client.unresolved||!event.dataTransfer)return false;
    // The Library's move gesture clears its transfer. A rotation instead owns a
    // copy gesture; stop propagation before that sibling owner can consume it.
    event.stopPropagation();event.dataTransfer.clearData();event.dataTransfer.setData('text/vestahome-board',row.dataset.item);event.dataTransfer.effectAllowed='copy';
    this.layout?.clearDrag();this.dragSource=row.dataset.item;this.dragPreview?.();this.dragPreview=libraryDragPreview(row,event);return true;
  }
  chooseNavigation(section){
    if(!this.active||this.owner.working||this.owner.client.unresolved||!['boards','rotations'].includes(section))return;
    if(section==='rotations'&&!this.navigation?.loaded&&!this.navigation?.items?.length)return;
    this.boardsNav.open=section==='boards';this.rotationsNav.open=section==='rotations';this.categories?.cancel(false);
    if(section==='boards')this.browser.clear();else this.run(check=>this.browser.read(check));this.sync();
  }
  async run(action){const epoch=this.epoch;return this.owner.run(this.owner.library,async valid=>{const check=()=>{valid();if(epoch!==this.epoch||!this.active)throw Object.assign(new Error('Rotation view changed.'),{code:'owned_cancelled'});};check();await action(check);});}
  async request(op,args={}){const policy=await this.owner.client.ownedPolicy();if(this.pending&&this.pending.collection!==policy.collection)throw new Error('The original publication belongs to another collection.');return this.owner.client.transport('request',{version:2,op,collection:policy.collection,...args});}
  async refreshSources(check){
    await this.owner.items(null,check);check();
  }
  async refreshRotations(check){
    const clean=this.draftSnapshot()===this.cleanDraft;
    const selectedCategory=rotationControl(this,'[data-rotation-category]').value;
    const policy=await this.owner.client.ownedPolicy();check();
    const request=(op,args)=>this.request(op,args);
    const categories=await rotationMetadataPages(request,check,'rotation_categories');
    const items=await rotationMetadataPages(request,check,'rotation_items',{tags:[],match_all:false,trashed:false});check();
    if(categories.generation!==items.generation)throw new Error('Rotation Library changed.');
    const options=rotationCategoryOptions(categories.entries);
    rotationControl(this,'[data-rotation-category]').replaceChildren(...options.map(row=>new Option(row.label,row.id)));
    this.navigation.update(categories.entries,items.entries,{collection:policy.collection,generation:items.generation,policyRevision:policy.policy_revision});this.applyCategoryOrder(false);
    this.sync();
    const category=options.some(row=>row.id===selectedCategory)?selectedCategory:this.saved?.category_id;if(options.some(row=>row.id===category))rotationControl(this,'[data-rotation-category]').value=category;
    if(clean)this.markDraftClean();
    if(this.active&&this.rotationsNav.open)await this.browser.read(check,{reset:false});
    return items.generation;
  }
  applyCategoryOrder(refreshNavigation=true){
    if(refreshNavigation)this.navigation.applyOrder();
    const selector=rotationControl(this,'[data-rotation-category]'),selected=selector.value;
    selector.replaceChildren(...this.navigation.options.map(row=>new Option(row.label,row.id)));
    if(this.navigation.options.some(row=>row.id===selected))selector.value=selected;
  }
  async open(){
    if(this.owner.working||this.owner.client.unresolved||!this.owner.client.owned)return;
    const switching=this.owner.view!=='graphics';
    this.opening=true;this.active=true;this.refreshPending=true;this.refreshRetained=false;this.epoch++;const epoch=this.epoch;this.boardsNav.open=true;this.rotationsNav.open=false;this.render();
    try{
    if(switching)await this.owner.switchLibraryView('graphics');
    if(epoch!==this.epoch||!this.active)return;
    await this.run(async check=>{
      try{
      // Tab navigation reads native metadata only. Execution activation belongs
      // to the user's Publish/Schedule action, never opening a browse surface.
      await this.targetPreview.refreshTargets(check);
      if(!switching)await this.refreshSources(check);
      this.targetPreview.populate();
      }catch(error){if(epoch===this.epoch)this.close();throw error;}
    });
    }finally{if(epoch===this.epoch){this.opening=false;this.render();}}
  }
  close(){this.layout?.close?.();this.dragPreview?.();this.dragPreview=null;this.opening=false;this.active=false;this.refreshPending=false;this.refreshRetained=false;this.epoch++;const reviews=new Set([...(this.reviewDialogs||[]),this.reviewDialog]);this.reviewDialog=null;this.reviewDialogs?.clear();for(const review of reviews)review?.close();this.categories?.cancel(false);this.browser?.clear();this.savedSelect.replaceChildren();this.target.replaceChildren();this.sync();}
  libraryClosed(){if(this.owner.library.open)return;this.close();this.resetDraft(true);}
  sync(){
    const sections=this.active&&Boolean(this.refreshPending||this.navigation?.loaded||this.navigation?.items?.length);
    if(!sections&&this.boardsNav){this.boardsNav.open=true;this.rotationsNav.open=false;}
    if(this.active&&this.boardsNav&&!this.boardsNav.open&&!this.rotationsNav.open)this.boardsNav.open=true;
    if(!this.active&&this.boardsNav)this.boardsNav.open=true;
    const summary=this.boardsNav?.querySelector?.('summary');if(summary)summary.hidden=!sections;
    const browsing=this.active&&this.rotationsNav.open;
    if(!browsing)this.browser?.restoreTarget?.();
    this.owner.library.dataset.rotationActive=String(this.active);
    this.owner.library.dataset.rotationBrowsing=String(browsing);
    this.tab.hidden=!this.owner.client.owned;
    this.owner.library.dataset.rotationOpening=String(Boolean(this.opening));
    const hideRefreshing=!this.opening&&!!this.refreshPending&&!this.refreshRetained;
    this.host.inert=Boolean(this.opening);
    this.host.hidden=!this.active||browsing||hideRefreshing;this.savedSelect.hidden=true;if(this.browser)this.browser.host.hidden=!browsing||hideRefreshing;if(this.refreshNotice)this.refreshNotice.hidden=!this.active||!this.refreshPending||!!this.refreshRetained;this.tab.setAttribute('aria-pressed',String(this.active));
    this.tab.setAttribute('aria-selected',String(this.active));
    for(const button of this.owner.library.querySelectorAll('[data-view]'))button.setAttribute('aria-pressed',String(!this.active&&button.dataset.view===this.owner.view));
    if(this.owner.graphicColors)this.owner.graphicColors.hidden=this.active&&this.owner.graphicColors.style.visibility==='hidden';
    if(this.rotationsNav)this.rotationsNav.hidden=!sections;
    if(this.navigationDivider)this.navigationDivider.hidden=!sections;
    q(this.owner.library,'.library-detail').hidden=this.active;
    if(this.active)for(const button of this.owner.library.querySelectorAll('footer [data-load],footer [data-delete],footer [data-owned-copy]'))button.hidden=true;
    const refreshing=!!this.refreshPending;
    for(const selector of ['now','schedule'])rotationControl(this,'[data-'+selector+']').disabled=this.owner.working||refreshing||this.owner.client.unresolved||!!this.pending||this.entries.length<2;
    rotationControl(this,'[data-now]').disabled=rotationControl(this,'[data-now]').disabled||!this.target.value;
    rotationControl(this,'[data-schedule]').disabled=rotationControl(this,'[data-schedule]').disabled||!this.target.value;
    rotationControl(this,'[data-original]').hidden=rotationControl(this,'[data-acknowledge]').hidden=!this.pending;
    for(const surface of [this.host,this.layout?.footer].filter(Boolean))for(const control of surface.querySelectorAll('input,select,button:not([data-now]):not([data-schedule])'))control.disabled=this.owner.working||refreshing||this.owner.client.unresolved;
    this.navigation?.sync(this.owner.working||refreshing||this.owner.client.unresolved);
    this.browser?.sync();
    this.categories?.sync();
    this.layout?.sync();this.targetPreview?.update();
    rotationControl(this,'[data-save]').disabled=this.owner.working||refreshing||this.owner.client.unresolved||this.entries.length<2;
    rotationControl(this,'[data-rotation-delete]').disabled=this.owner.working||refreshing||this.owner.client.unresolved||!this.saved||!!this.showDeleted;
    for(const control of this.host.querySelectorAll('[data-left],[data-right],[data-remove]'))control.disabled=this.owner.working||refreshing||this.owner.client.unresolved||!this.selected;
    this.transition?.setDisabled(!this.active||!!this.opening||this.owner.working||refreshing||this.owner.client.unresolved||!this.selected);
    this.carousel?.setDisabled(this.owner.working||this.owner.client.unresolved||!!this.refreshPending);
    if(this.pending)for(const selector of ['original','acknowledge'])rotationControl(this,'[data-'+selector+']').disabled=this.owner.working;
  }
  definition(){return validateRotation({version:1,frequency_minutes:Number(rotationControl(this,'[data-frequency]').value),duration_minutes:Number(rotationControl(this,'[data-duration]').value),entries:this.entries.map(({name,...entry})=>entry)},this.owner.workspace.values);}
  async add(identity=this.owner.selected?.id){
    if(!this.active||!identity||identity==='b34fa6e0-4d76-4fcb-9f82-51dad74b0001')return;if(this.entries.length>=120){rotationControl(this,'[data-rotation-status]').textContent=ROTATION_LABELS.RotationLimit;return;}
    await this.run(async check=>{
      const selected=this.owner.selected?.id===identity?this.owner.selected:null;
      const source=selected||this.owner.pageEntries?.find(row=>row.id===identity);
      const item=identity===ROTATION_BLANK_ID?await this.owner.client.rotationBlankSource():await this.owner.client.get(identity,source?.is_original?'get_original':'get');check();
      const message=selected?.message??item.message;validateRotation({version:1,frequency_minutes:5,duration_minutes:20,entries:[{id:uid(),board:identity,message,transition:null}]},this.owner.workspace.values);
      const entry={id:uid(),board:identity,message:structuredClone(message),transition:null,name:item.name};validateRotation({...this.definition(),entries:[...this.entries.map(({name,...value})=>value),entry].map(({name,...value})=>value)},this.owner.workspace.values);this.entries.push(entry);this.selected=entry.id;this.render();
      this.owner.focusAfterElement=[...this.carousel.host.querySelectorAll('[data-occurrence]')].find(row=>row.dataset.occurrence===entry.id);
    });
  }
  move(delta){this.moveOccurrence(this.selected,delta);}
  moveOccurrence(identity,delta){if(this.owner.working||this.owner.client.unresolved)return;const index=this.entries.findIndex(row=>row.id===identity),next=index+delta;if(index<0||next<0||next>=this.entries.length)return;[this.entries[index],this.entries[next]]=[this.entries[next],this.entries[index]];this.render();}
  remove(){this.removeOccurrence(this.selected);}
  removeOccurrence(identity){if(this.owner.working||this.owner.client.unresolved)return;this.entries=this.entries.filter(row=>row.id!==identity);if(this.selected===identity)this.selected=this.entries[0]?.id;this.render();}
  invalidate(){this.close();this.resetDraft(true);this.navigation?.clear();}
  resetDraft(force=false){if(this.owner.working&&!force)return;this.entries=[];this.saved=null;this.selected=null;this.savedSelect.value='';rotationControl(this,'[data-name]').value='';rotationControl(this,'[data-frequency]').value='5';rotationControl(this,'[data-duration]').value='20';rotationControl(this,'[data-rotation-status]').textContent='';this.markDraftClean?.();this.render();}
  render(){this.carousel.render(this.entries,this.selected);this.transition.show(this.entries.find(row=>row.id===this.selected)?.transition);this.sync();}
  draftSnapshot(){return JSON.stringify({name:rotationControl(this,'[data-name]').value,category:rotationControl(this,'[data-rotation-category]').value,frequency:rotationControl(this,'[data-frequency]').value,duration:rotationControl(this,'[data-duration]').value,entries:this.entries.map(({name,...entry})=>entry)});}
  selectSaved(){this.sync();}
  categorySelected(){if(this.browser&&this.active&&this.rotationsNav.open&&!this.owner.working&&!this.owner.client.unresolved)return this.run(check=>this.browser.read(check));}
  markDraftClean(){this.cleanDraft=this.draftSnapshot();}
  async save(){if(this.owner.working||this.owner.client.unresolved||this.entries.length<2)return;await this.run(async check=>{if(await this.draftReview.save(check)){check();await this.refreshSources(check);}});}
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
      const value=await this.request('rotation_get',{identity:target.id});check();
      if(value.id!==target.id||value.revision!==target.revision||value.trashed||!value.can_edit)throw new Error('Rotation Library changed.');
      validateRotation(value.definition,this.owner.workspace.values);
      this.saved={id:value.id,revision:value.revision,category_id:value.category_id};this.entries=structuredClone(value.definition.entries).map((entry,index)=>({...entry,name:this.owner.pageEntries?.find(source=>source.id===entry.board)?.name||('Board '+(index+1))}));this.selected=this.entries[0]?.id;
      rotationControl(this,'[data-name]').value=value.name;rotationControl(this,'[data-frequency]').value=value.definition.frequency_minutes;rotationControl(this,'[data-duration]').value=value.definition.duration_minutes;rotationControl(this,'[data-rotation-category]').value=value.category_id;
      this.markDraftClean();this.boardsNav.open=true;this.rotationsNav.open=false;this.render();
    });
  }
  useHistory(read,current){return new RotationHistoryTransfer(this).load(read,current);}
  async delete(){if(!this.saved)return;await this.run(async check=>{await this.owner.client.mutate('rotation_delete',{identity:this.saved.id,revision:this.saved.revision});check();this.resetDraft(true);await this.refreshSources(check);});}
  async schedule(capture=null){
    if((capture?.definition.entries.length??this.entries.length)<2)return;
    if(capture&&(!this.browser.current(capture)||!capture.available))return;
    const captured=capture?structuredClone(capture.definition):null;
    return this.run(async check=>{
    const panel=this.owner.workspace.schedulePanel;if(!panel||(captured?.entries.length??this.entries.length)<2||!this.target.value||this.pending)return;
    const target=await this.activateTarget(check);check();
    const definition=captured??structuredClone(this.definition()),epoch=panel.epoch;await panel.open();check();
    if(panel!==this.owner.workspace.schedulePanel||epoch!==panel.epoch||!panel.dialog.open||panel.working||target!==this.target.value
      ||panel.page?.state!=='ready'||!panel.page.connected||!panel.page.targets?.some(board=>board.id===target))return;
    panel.beginEdit({id:uid(),definition:{target_id:target,message:{version:1,kind:'rotation',definition},options:{},local:'',repeat:'once'}},true);
  });}
  async review(prepared,entries=this.entries){
    const dialog=document.createElement('dialog'),help=document.createElement('p'),cards=document.createElement('div'),footer=document.createElement('footer'),cancel=document.createElement('button'),approve=document.createElement('button');
    help.textContent=(prepared.active_run?'Another user has a rotation running. ':'')+(prepared.quiet_blocked?'Quiet Hours are active. ':'')+'Approve this captured rotation and target: '+prepared.name;
    cancel.textContent='cancel';cancel.dataset.close='';approve.textContent=prepared.acknowledge?'acknowledge uncertainty':prepared.active_run?'override':'publish rotation';approve.className='primary';footer.append(cancel,approve);dialog.append(help,cards,footer);this.owner.workspace.shadowRoot.append(dialog);new RotationCarousel(cards,(host,message)=>this.owner.board(host,message)).render(prepared.acknowledge?[]:entries);dialogChrome(dialog);dialog.showModal();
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
    this.pending={collection:page.collection,operation};this.sync();
    const result=await this.request('rotation_publish_execute',{operation,permit:prepared.permit,confirmed});check();
    if(!['uncertain','publishing'].includes(result.state))this.pending=null;
    boardFeedback(rotationControl(this,'[data-rotation-status]'),result.state==='running'?'':'Publication is not confirmed. Check the original result.',result.state==='running'?'idle':'error');if(result.state==='running')savedFeedback(rotationControl(this,'[data-now]'));this.sync();
  });}
  async original(){if(!this.pending)return;await this.run(async check=>{const result=await this.request('rotation_publish_original',{operation:this.pending.operation});check();if(result&&result.state!=='uncertain')this.pending=null;rotationControl(this,'[data-rotation-status]').textContent='Original checked. Nothing was resent.';this.sync();});}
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
    if(result!==null){if(result?.target!==target||result.state!=='uncertain'||typeof result.operation!=='string'||result.archived!==false||Object.hasOwn(result,'definition')||Object.hasOwn(result,'permit'))throw new Error('Original unavailable.');this.pending={collection:result.collection,operation:result.operation};rotationControl(this,'[data-rotation-status]').textContent='An original rotation remains uncertain. Check or acknowledge it before publishing.';}
  }
  async acknowledge(){if(!this.pending)return;await this.run(async check=>{const result=await this.request('rotation_publish_original',{operation:this.pending.operation});check();if(!await this.review({name:'Acknowledge uncertainty. This sends nothing.',acknowledge:true}))return;check();if(result?.state==='uncertain')await this.request('rotation_publish_acknowledge',{operation:this.pending.operation,revision:result.revision,confirmed:true});check();this.pending=null;this.sync();});}
}
