import {RotationManagement} from './rotation-management.js';
import {ROTATION_LABELS} from './board-labels.js';
import {libraryDragPreview} from './library-layout.js';
import {RotationNavigation} from './rotation-navigation.js';
import {publicationControls} from './publication-controls.js';
import {RotationCarousel,rotationTransition,rotationStepper,validateRotation} from './rotation-components.js';
import {scheduleId} from './schedule-panel.js';
import {dialogChrome} from './dialog-chrome.js';
import {rotationMetadataPages,rotationCategoryOptions} from './rotation-metadata.js';
const q=(root,selector)=>root.querySelector(selector);
const uid=()=>scheduleId();

// A presentation draft borrowing Library's authenticated writer, source controls and lifecycle.
// Playback belongs to the server. No draft/permit/message is persisted or replayed.
export class RotationEditor{
  constructor(owner){
    this.owner=owner;this.entries=[];this.epoch=0;this.active=false;this.saved=null;this.pending=null;this.scope=uid();
    const root=owner.library;this.tab=document.createElement('button');this.tab.textContent='rotation';this.tab.type='button';q(root,'.library-tabs').append(this.tab);
    this.tab.setAttribute('role','tab');
    this.host=document.createElement('section');this.host.hidden=true;this.host.dataset.rotationEditor='';
    this.host.innerHTML='<div data-rotation-items></div><div class="rotation-actions"><button data-add>add selected board</button><button data-left>move left</button><button data-right>move right</button><button data-remove>remove</button></div><div data-transition></div><div class="rotation-actions"><label>Frequency (minutes)<select data-frequency></select></label><label>Duration (minutes)<input data-duration type="number" min="10" max="240" step="5" value="20"></label><label>Name<input data-name aria-label="Rotation name" maxlength="80"></label><label>Category<select data-rotation-category aria-label="Rotation category"></select></label><button data-save>save rotation</button><button data-new>new rotation</button><button data-rotation-delete>delete rotation</button></div><div class="rotation-publication" data-publication></div><div class="rotation-actions"><button data-original hidden>check original</button><button data-acknowledge hidden>acknowledge uncertainty</button></div><p data-rotation-status role="status"></p>';
    q(root,'.library-content').append(this.host);
    q(this.host,'[data-publication]').innerHTML=publicationControls({now:'data-mode-now',schedule:'data-schedule',send:'data-now',help:'data-publish-help'});
    q(this.host,'[data-mode-now]').onclick=()=>q(this.host,'[data-now]').focus();
    q(this.host,'[data-name]').oninput=()=>this.sync();
    this.target=document.createElement('select');this.target.setAttribute('aria-label','Publish to board');const targetLabel=document.createElement('label');targetLabel.textContent='Board';targetLabel.append(this.target);q(this.host,'[data-now]').before(targetLabel);
    this.target.onchange=()=>this.run(async check=>{await this.discoverPending(check);this.sync();});
    this.carousel=new RotationCarousel(q(this.host,'[data-rotation-items]'),(element,message)=>owner.board(element,message),id=>{this.selected=id;this.transition.show(this.entries.find(entry=>entry.id===id)?.transition);this.render();});
    this.transition=rotationTransition(q(this.host,'[data-transition]'),value=>{const entry=this.entries.find(row=>row.id===this.selected);if(entry)entry.transition=value;},choice=>owner.workspace.transitionContent(choice));
    q(this.host,'[data-frequency]').replaceChildren(...[2,...Array.from({length:12},(_,i)=>(i+1)*5)].map(value=>new Option(String(value),String(value))));q(this.host,'[data-frequency]').value='5';
    const frequency=document.createElement('input');frequency.type='number';frequency.min='2';frequency.max='60';frequency.step='5';frequency.value='5';frequency.dataset.frequency='';frequency.setAttribute('aria-label','rotation frequency');q(this.host,'[data-frequency]').replaceWith(frequency);rotationStepper(frequency,[2,...Array.from({length:12},(_,i)=>(i+1)*5)]);rotationStepper(q(this.host,'[data-duration]'));
    this.tab.onclick=()=>this.open();q(this.host,'[data-add]').onclick=()=>this.add();
    for(const [selector,action] of [['left',()=>this.move(-1)],['right',()=>this.move(1)],['remove',()=>this.remove()],['new',()=>this.resetDraft()],['save',()=>this.save()],['delete',()=>this.delete()],['now',()=>this.publish()],['schedule',()=>this.schedule()],['original',()=>this.original()],['acknowledge',()=>this.acknowledge()]])q(this.host,selector==='delete'?'[data-rotation-delete]':'[data-'+selector+']').onclick=action;
    this.host.ondragover=event=>{if(this.active&&!this.owner.working&&!this.owner.client.unresolved){event.preventDefault();event.dataTransfer.dropEffect=event.dataTransfer.types.includes('text/vestahome-occurrence')?'move':'copy';}};
    this.host.ondrop=event=>{event.preventDefault();event.stopPropagation();if(!this.active||this.owner.working||this.owner.client.unresolved)return;const occurrence=event.dataTransfer.getData('text/vestahome-occurrence');if(occurrence.startsWith(this.scope+':')){const index=this.entries.findIndex(row=>row.id===occurrence.slice(this.scope.length+1)),target=this.entries.findIndex(row=>row.id===event.target.closest('[data-occurrence]')?.dataset.occurrence);if(index>=0&&target>=0){const [entry]=this.entries.splice(index,1);this.entries.splice(target,0,entry);this.render();}return;}const id=event.dataTransfer.getData('text/vestahome-board');if(id)this.add(id);};
    this.carousel.host.ondragstart=event=>{const id=event.target.closest('[data-occurrence]')?.dataset.occurrence;if(!id||this.owner.working)return;event.stopPropagation();event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('text/vestahome-occurrence',this.scope+':'+id);};
    root.addEventListener('dragstart',event=>this.startSourceDrag(event),true);
    root.addEventListener('click',event=>{if(event.target.closest('[data-view]'))this.close();},true);
    root.addEventListener('close',()=>{this.close();this.resetDraft(true);});
    this.savedSelect=document.createElement('select');this.savedSelect.setAttribute('aria-label','Saved rotations');this.savedSelect.size=5;this.savedSelect.onchange=()=>{this.management?.sync();if(!this.showDeleted)this.load();};
    q(root,'[data-category-rail]').after(this.savedSelect);this.savedSelect.hidden=true;
    const rail=q(root,'.category-sidebar'),boards=document.createElement('details'),rotations=document.createElement('details'),boardsTitle=document.createElement('summary'),rotationsTitle=document.createElement('summary');
    boardsTitle.textContent='Boards';rotationsTitle.textContent='Rotations';boards.append(boardsTitle,...[...rail.children].filter(child=>child!==this.savedSelect));rotations.append(rotationsTitle,this.savedSelect);rail.append(boards,rotations);boards.open=true;this.boardsNav=boards;this.rotationsNav=rotations;
    const folders=document.createElement('nav');rotationsTitle.after(folders);this.navigation=new RotationNavigation(folders,this.savedSelect,()=>this.management?.selectCategory());
    boards.ontoggle=()=>{if(boards.open)rotations.open=false;};rotations.ontoggle=()=>{if(rotations.open)boards.open=false;};
    const categoryName=document.createElement('input'),categoryAdd=document.createElement('button');categoryName.placeholder='New rotation subcategory';categoryName.setAttribute('aria-label','New rotation subcategory');categoryName.maxLength=80;categoryAdd.type='button';categoryAdd.textContent='add category';rotations.append(categoryName,categoryAdd);categoryAdd.onclick=()=>this.run(async check=>{await this.owner.client.mutate('rotation_add_category',{identity:uid(),name:categoryName.value.trim(),parent:this.navigation.selected||q(this.host,'[data-rotation-category]').value});check();categoryName.value='';await this.refreshSources(check);});
    this.management=new RotationManagement(this,rotations);
  }
  startSourceDrag(event){
    const row=event.target.closest('[data-item]');
    if(!this.active||!row||this.owner.working||this.owner.client.unresolved||!event.dataTransfer)return false;
    // The Library's move gesture clears its transfer. A rotation instead owns a
    // copy gesture; stop propagation before that sibling owner can consume it.
    event.stopPropagation();event.dataTransfer.clearData();event.dataTransfer.setData('text/vestahome-board',row.dataset.item);event.dataTransfer.effectAllowed='copy';
    this.dragPreview?.();this.dragPreview=libraryDragPreview(row,event);return true;
  }
  async run(action){return this.owner.run(this.owner.library,async valid=>{const epoch=this.epoch;const check=()=>{valid();if(epoch!==this.epoch||!this.active)throw new Error('Rotation view changed.');};await action(check);});}
  async request(op,args={}){const policy=await this.owner.client.ownedPolicy();if(this.pending&&this.pending.collection!==policy.collection)throw new Error('The original publication belongs to another collection.');return this.owner.client.transport('request',{version:2,op,collection:policy.collection,...args});}
  async refreshSources(check){
    await this.owner.categories(this.owner.library,null,check);await this.owner.items(null,check);check();
    await this.refreshRotations(check);
  }
  async refreshRotations(check){
    const selectedCategory=q(this.host,'[data-rotation-category]').value;
    const request=(op,args)=>this.request(op,args);
    const categories=await rotationMetadataPages(request,check,'rotation_categories');
    const items=await rotationMetadataPages(request,check,'rotation_items',{tags:[],match_all:false,trashed:!!this.showDeleted});check();
    if(categories.generation!==items.generation)throw new Error('Rotation Library changed.');
    const options=rotationCategoryOptions(categories.entries);
    q(this.host,'[data-rotation-category]').replaceChildren(...options.map(row=>new Option(row.label,row.id)));
    this.navigation.update(categories.entries,items.entries);
    this.management.update(categories.entries,items.entries);
    this.savedSelect.value=this.saved?.id??'';
    const category=this.saved?.category_id??selectedCategory;if(options.some(row=>row.id===category))q(this.host,'[data-rotation-category]').value=category;
  }
  async open(){
    if(this.owner.working||this.owner.client.unresolved)return;
    if(this.owner.view!=='graphics')await this.owner.switchLibraryView('graphics');
    this.active=true;this.epoch++;this.boardsNav.open=true;this.rotationsNav.open=false;this.sync();
    await this.run(async check=>{
      await this.refreshRotations(check);
      const schedules=await this.request('schedules');check();this.target.replaceChildren(new Option('choose a board',''),...(schedules.targets||[]).map(row=>new Option(row.name,row.id)));
    });this.render();
  }
  close(){this.dragPreview?.();this.dragPreview=null;this.active=false;this.epoch++;const review=this.reviewDialog;this.reviewDialog=null;review?.close();this.savedSelect.replaceChildren();this.target.replaceChildren();this.sync();}
  sync(){
    this.host.hidden=!this.active;this.savedSelect.hidden=!this.active;this.tab.setAttribute('aria-pressed',String(this.active));
    this.tab.setAttribute('aria-selected',String(this.active));
    for(const button of this.owner.library.querySelectorAll('[data-view]'))button.setAttribute('aria-pressed',String(!this.active&&button.dataset.view===this.owner.view));
    if(this.owner.graphicColors)this.owner.graphicColors.hidden=this.active&&this.owner.graphicColors.style.visibility==='hidden';
    if(this.rotationsNav)this.rotationsNav.hidden=!this.active;
    q(this.owner.library,'.library-detail').hidden=this.active;
    if(this.active)for(const button of this.owner.library.querySelectorAll('footer [data-load],footer [data-delete],footer [data-owned-copy]'))button.hidden=true;
    for(const selector of ['now','schedule'])q(this.host,'[data-'+selector+']').disabled=this.owner.working||this.owner.client.unresolved||!!this.pending||!this.entries.length;
    q(this.host,'[data-now]').disabled=q(this.host,'[data-now]').disabled||!this.target.value;
    q(this.host,'[data-schedule]').disabled=q(this.host,'[data-schedule]').disabled||!this.target.value;
    q(this.host,'[data-original]').hidden=q(this.host,'[data-acknowledge]').hidden=!this.pending;
    for(const control of this.host.querySelectorAll('input,select,button:not([data-now]):not([data-schedule])'))control.disabled=this.owner.working||this.owner.client.unresolved;
    this.navigation?.sync(this.owner.working||this.owner.client.unresolved);this.management?.sync();
    q(this.host,'[data-save]').disabled=this.owner.working||this.owner.client.unresolved||!this.entries.length||!q(this.host,'[data-name]').value.trim();
    q(this.host,'[data-rotation-delete]').disabled=this.owner.working||this.owner.client.unresolved||!this.saved||!!this.showDeleted;
    for(const control of this.host.querySelectorAll('[data-left],[data-right],[data-remove]'))control.disabled=this.owner.working||this.owner.client.unresolved||!this.selected;
    this.transition?.setDisabled(this.owner.working||this.owner.client.unresolved||!this.selected);
    if(this.pending)for(const selector of ['original','acknowledge'])q(this.host,'[data-'+selector+']').disabled=this.owner.working;
  }
  definition(){return validateRotation({version:1,frequency_minutes:Number(q(this.host,'[data-frequency]').value),duration_minutes:Number(q(this.host,'[data-duration]').value),entries:this.entries.map(({name,...entry})=>entry)},this.owner.workspace.values);}
  async add(identity=this.owner.selected?.id){
    if(!this.active||!identity)return;if(this.entries.length>=120){q(this.host,'[data-rotation-status]').textContent=ROTATION_LABELS.RotationLimit;return;}
    await this.run(async check=>{
      const selected=this.owner.selected?.id===identity?this.owner.selected:null;
      const source=selected||this.owner.pageEntries?.find(row=>row.id===identity);
      const item=await this.owner.client.get(identity,source?.is_original?'get_original':'get');check();
      const message=selected?.message??item.message;validateRotation({version:1,frequency_minutes:5,duration_minutes:20,entries:[{id:uid(),board:identity,message,transition:null}]},this.owner.workspace.values);
      const entry={id:uid(),board:identity,message:structuredClone(message),transition:null,name:item.name};validateRotation({...this.definition(),entries:[...this.entries.map(({name,...value})=>value),entry].map(({name,...value})=>value)},this.owner.workspace.values);this.entries.push(entry);this.selected=entry.id;this.render();
    });
  }
  move(delta){if(this.owner.working)return;const index=this.entries.findIndex(row=>row.id===this.selected),next=index+delta;if(index<0||next<0||next>=this.entries.length)return;[this.entries[index],this.entries[next]]=[this.entries[next],this.entries[index]];this.render();}
  remove(){if(this.owner.working)return;this.entries=this.entries.filter(row=>row.id!==this.selected);this.selected=this.entries[0]?.id;this.render();}
  invalidate(){this.close();this.resetDraft(true);this.navigation?.clear();this.management?.clear();}
  resetDraft(force=false){if(this.owner.working&&!force)return;this.entries=[];this.saved=null;this.selected=null;this.savedSelect.value='';q(this.host,'[data-name]').value='';q(this.host,'[data-frequency]').value='5';q(this.host,'[data-duration]').value='20';q(this.host,'[data-rotation-status]').textContent='';this.render();}
  render(){this.carousel.render(this.entries,this.selected);this.transition.show(this.entries.find(row=>row.id===this.selected)?.transition);this.sync();}
  async save(){await this.run(async check=>{const args={identity:this.saved?.id??uid(),revision:this.saved?.revision??'0',name:q(this.host,'[data-name]').value.trim(),category_id:q(this.host,'[data-rotation-category]').value,definition:this.definition()};const result=await this.owner.client.mutate('rotation_save',args);check();if(result.status==='committed'){this.saved={id:args.identity,revision:result.references[0].revision,category_id:args.category_id};await this.refreshSources(check);q(this.host,'[data-rotation-status]').textContent='Rotation saved.';}});}
  async load(){if(this.showDeleted)return;const identity=this.savedSelect.value;if(!identity)return;await this.run(async check=>{const value=await this.request('rotation_get',{identity});check();validateRotation(value.definition,this.owner.workspace.values);this.saved=value;this.entries=structuredClone(value.definition.entries).map((entry,index)=>({...entry,name:this.owner.pageEntries?.find(source=>source.id===entry.board)?.name||('Board '+(index+1))}));this.selected=this.entries[0]?.id;q(this.host,'[data-name]').value=value.name;q(this.host,'[data-frequency]').value=value.definition.frequency_minutes;q(this.host,'[data-duration]').value=value.definition.duration_minutes;q(this.host,'[data-rotation-category]').value=value.category_id;this.render();});}
  async delete(){if(!this.saved)return;await this.run(async check=>{await this.owner.client.mutate('rotation_delete',{identity:this.saved.id,revision:this.saved.revision});check();this.resetDraft(true);await this.refreshSources(check);});}
  async schedule(){return this.run(async check=>{
    const panel=this.owner.workspace.schedulePanel,target=this.target.value;if(!panel||!this.entries.length||!target)return;
    const definition=structuredClone(this.definition()),epoch=panel.epoch;await panel.open();check();
    if(panel!==this.owner.workspace.schedulePanel||epoch!==panel.epoch||!panel.dialog.open||panel.working||target!==this.target.value
      ||panel.page?.state!=='ready'||!panel.page.connected||!panel.page.targets?.some(board=>board.id===target))return;
    panel.beginEdit({id:uid(),definition:{target_id:target,message:{version:1,kind:'rotation',definition},options:{},local:'',repeat:'once'}},true);
  });}
  async review(prepared){
    const dialog=document.createElement('dialog'),help=document.createElement('p'),cards=document.createElement('div'),footer=document.createElement('footer'),cancel=document.createElement('button'),approve=document.createElement('button');
    help.textContent=(prepared.active_run?'Another user has a rotation running. ':'')+(prepared.quiet_blocked?'Quiet Hours are active. ':'')+'Approve this captured rotation and target: '+prepared.name;
    cancel.textContent='cancel';cancel.dataset.close='';approve.textContent=prepared.acknowledge?'acknowledge uncertainty':prepared.active_run?'override':'publish rotation';approve.className='primary';footer.append(cancel,approve);dialog.append(help,cards,footer);this.owner.workspace.shadowRoot.append(dialog);new RotationCarousel(cards,(host,message)=>this.owner.board(host,message)).render(prepared.acknowledge?[]:this.entries);dialogChrome(dialog);dialog.showModal();
    return new Promise(resolve=>{let done=false;const finish=value=>{if(done)return;done=true;dialog.close();dialog.remove();if(this.reviewDialog===dialog)this.reviewDialog=null;resolve(value);};this.reviewDialog=dialog;cancel.onclick=()=>finish(false);approve.onclick=()=>finish(true);dialog.oncancel=event=>{event.preventDefault();finish(false);};dialog.onclose=()=>finish(false);});
  }
  async publish(){await this.run(async check=>{
    await this.discoverPending(check);if(this.pending){this.sync();return;}
    const definition=this.definition(),page=await this.request('schedules');check();
    const target=page.targets?.find(row=>row.id===this.target.value);if(!target)throw new Error('Choose a board.');
    const operation=uid(),prepared=await this.request('rotation_publish_prepare',{operation,target:target.id,name:q(this.host,'[data-name]').value.trim()||'Rotation',definition});check();
    const confirmed=prepared.quiet_blocked||prepared.active_run?await this.review(prepared):false;check();if((prepared.quiet_blocked||prepared.active_run)&&!confirmed)return;
    this.pending={collection:page.collection,operation};this.sync();
    const result=await this.request('rotation_publish_execute',{operation,permit:prepared.permit,confirmed});check();
    if(!['uncertain','publishing'].includes(result.state))this.pending=null;
    q(this.host,'[data-rotation-status]').textContent=result.state==='running'?'Rotation started.':'Publication is not confirmed. Check the original result.';this.sync();
  });}
  async original(){if(!this.pending)return;await this.run(async check=>{const result=await this.request('rotation_publish_original',{operation:this.pending.operation});check();if(result&&result.state!=='uncertain')this.pending=null;q(this.host,'[data-rotation-status]').textContent='Original checked. Nothing was resent.';this.sync();});}
  async discoverPending(check){
    if(this.pending||!this.target.value)return;
    const target=this.target.value,result=await this.request('rotation_publish_pending',{target});check();
    if(target!==this.target.value)throw new Error('Board changed.');
    if(result!==null){if(result?.target!==target||result.state!=='uncertain'||typeof result.operation!=='string'||result.archived!==false||Object.hasOwn(result,'definition')||Object.hasOwn(result,'permit'))throw new Error('Original unavailable.');this.pending={collection:result.collection,operation:result.operation};q(this.host,'[data-rotation-status]').textContent='An original rotation remains uncertain. Check or acknowledge it before publishing.';}
  }
  async acknowledge(){if(!this.pending)return;await this.run(async check=>{const result=await this.request('rotation_publish_original',{operation:this.pending.operation});check();if(!await this.review({name:'Acknowledge uncertainty. This sends nothing.',acknowledge:true}))return;check();if(result?.state==='uncertain')await this.request('rotation_publish_acknowledge',{operation:this.pending.operation,revision:result.revision,confirmed:true});check();this.pending=null;this.sync();});}
}
