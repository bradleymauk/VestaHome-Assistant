import {recordRow} from './record-row.js';
import {RotationCarousel,rotationTimingCaption,validateRotation} from './rotation-components.js';
import {buttonFamily} from './button-families.js';
import {editButton,trashButton} from './library-icons.js';
import {ROTATION_LABELS,UI_LABELS} from './board-labels.js';
import {libraryDragPreview,reconcileCategoryRows} from './library-layout.js';
import {recordNavigationIndex,recordPageSize} from './record-navigation.js';

export const ROTATION_BROWSER_PAGE_SIZE=8;
const EMPTY=Object.freeze([]);

// One displayed page of validated definitions. Metadata can span the Library;
// browsing never adopts a definition into the editable draft or queues writes.
export class RotationBrowser{
  constructor(editor,host){this.editor=editor;this.host=host;this.epoch=0;this.offset=0;this.records=new Map();this.carousels=new Map();host.dataset.rotationBrowser='';host.hidden=true;host.addEventListener('keydown',event=>this.key(event));}
  restoreTarget(){if(this.targetLabel&&this.targetHome)this.targetHome.insertBefore(this.targetLabel,this.targetAnchor?.parentElement===this.targetHome?this.targetAnchor:null);}
  clear(){this.epoch++;this.finishDrag();this.records.clear();this.carousels?.clear();this.restoreTarget();this.host.replaceChildren();this.host.removeAttribute('aria-busy');this.host.hidden=true;}
  current(row){return Boolean(row&&this.editor.active&&this.editor.rotationsNav.open&&this.host.getAttribute('aria-busy')!=='true'&&this.records.get(row.id)===row&&!this.editor.owner.working&&!this.editor.owner.client.unresolved);}
  select(row){if(!this.current(row))return;this.editor.savedSelect.value=row.id;this.editor.selectSaved();this.sync();}
  edit(row){if(!this.current(row)||!row.can_edit||this.editor.showDeleted)return;this.select(row);return this.editor.load();}
  key(event){
    if(event.key==='Escape'&&this.drag){event.preventDefault();event.stopPropagation();this.finishDrag();return;}
    if(event.defaultPrevented||event.isComposing||event.altKey)return;
    const row=event.target.closest('[data-record]');if(!row||event.target.closest('[data-record-action]')||!['ArrowUp','ArrowDown','Home','End','PageUp','PageDown'].includes(event.key))return;
    const values=[...this.records.values()],index=values.findIndex(value=>value.id===row.dataset.record);if(index<0||!this.current(values[index]))return;
    const next=recordNavigationIndex(event.key,index,values.length,recordPageSize(this.host.querySelector('.rotation-browser-rows'),row));
    event.preventDefault();event.stopPropagation();if(!event.ctrlKey&&!event.metaKey)this.select(values[next]);const choice=this.host.querySelector('[data-record="'+values[next].id+'"]').querySelector('.record-row-select');for(const button of this.host.querySelectorAll('.record-row-select'))button.tabIndex=button===choice?0:-1;choice.focus();choice.scrollIntoView?.({block:'nearest'});
  }
  startDrag(value,row,event){
    if(!this.current(value)||this.editor.showDeleted||!value.can_edit||!event.dataTransfer||event.target.closest('[data-record-action]')){event.preventDefault();return;}
    event.stopPropagation();this.finishDrag();this.drag={id:value.id,revision:value.revision,epoch:this.editor.epoch,scope:this.editor.scope,...(this.editor.navigation.collection?{collection:this.editor.navigation.collection}:{})};event.dataTransfer.clearData();event.dataTransfer.setData('text/vestahome-rotation',this.editor.scope+':'+value.id);event.dataTransfer.effectAllowed='move';this.editor.owner.library?.classList.add('rotation-category-dragging');const preview=row.querySelector('.board');if(preview)this.dragPreview=libraryDragPreview(preview,event);
  }
  finishDrag(){this.drag=null;this.dragPreview?.();this.dragPreview=null;this.editor.owner.library?.classList.remove('rotation-category-dragging');this.editor.categories?.clearDrops?.();for(const row of this.editor.navigation.host?.querySelectorAll('[data-rotation-drop]')||[])delete row.dataset.rotationDrop;}
  async remove(row){
    if(!this.current(row)||!row.can_edit||this.editor.showDeleted)return;
    const target={id:row.id,revision:row.revision};
    await this.editor.run(async check=>{
      const result=await this.editor.owner.client.mutate('rotation_delete',{identity:target.id,revision:target.revision});check();
      if(result.status!=='committed')return;
      // Deleting a saved source does not discard its current editable draft.
      if(this.editor.saved?.id===target.id)this.editor.saved=null;
      this.editor.savedSelect.value='';await this.editor.refreshSources(check);
    });
  }
  entries(){const navigation=this.editor.navigation;return navigation.selected===''?navigation.items:navigation.byCategory.get(navigation.selected)||EMPTY;}
  async read(check,{reset=true}={}){
    if(!this.editor.navigation.loaded)throw new Error('Rotation Library unavailable.');
    const editor=this.editor,epoch=++this.epoch,editorEpoch=editor.epoch,category=editor.navigation.selected,items=this.entries();
    if(reset)this.offset=0;this.offset=Math.min(this.offset,Math.max(0,Math.floor((items.length-1)/ROTATION_BROWSER_PAGE_SIZE)*ROTATION_BROWSER_PAGE_SIZE));
    const valid=()=>{check();if(epoch!==this.epoch||editorEpoch!==editor.epoch||!editor.rotationsNav.open||category!==editor.navigation.selected||items!==this.entries())throw Object.assign(new Error('Rotation browser changed.'),{code:'owned_cancelled'});};
    const retained=new Map(this.records),rows=new Map([...this.host.querySelectorAll('[data-record]')].map(row=>[row.dataset.record,row])),oldCarousels=new Map(this.carousels),oldList=this.host.querySelector('.rotation-browser-rows'),scroll=reset?0:oldList?.scrollTop||0;
    this.host.hidden=false;this.host.setAttribute('aria-busy','true');this.sync();
    try{
      const policy=await editor.owner.client.ownedPolicy();valid();
      if(policy.collection!==editor.navigation.collection||policy.policy_revision!==editor.navigation.policyRevision||policy.generation!==editor.navigation.generation)throw new Error('Rotation Library changed.');
      const values=[];
      for(const row of items.slice(this.offset,this.offset+ROTATION_BROWSER_PAGE_SIZE)){
        valid();const value=await editor.request('rotation_get',{identity:row.id});valid();
        if(value.id!==row.id||value.revision!==row.revision||value.category_id!==row.category_id||value.trashed!==Boolean(editor.showDeleted))throw new Error('Rotation Library changed.');
        validateRotation(value.definition,editor.owner.workspace.values);values.push({...row,...value});
      }
      const after=await editor.owner.client.ownedPolicy();valid();
      if(after.collection!==policy.collection||after.policy_revision!==policy.policy_revision||after.generation!==policy.generation)throw new Error('Rotation Library changed.');
      this.restoreTarget();const list=oldList||document.createElement('div');list.className='rotation-browser-rows';this.records.clear();this.carousels.clear();
      const next=values.map(value=>{const previous=retained.get(value.id),reuse=rows.has(value.id)&&JSON.stringify(previous)===JSON.stringify(value),record=reuse?previous:value;this.records.set(record.id,record);if(reuse&&oldCarousels.has(record.id))this.carousels.set(record.id,oldCarousels.get(record.id));return reuse?rows.get(record.id):this.row(record);});
      reconcileCategoryRows(list,next);reconcileCategoryRows(this.host,[list]);list.scrollTop=scroll;
      if(!values.length){const empty=document.createElement('p');empty.className='rotation-browser-empty text-secondary';empty.textContent=editor.showDeleted?ROTATION_LABELS.NoDeletedRotations:ROTATION_LABELS.NoSavedRotations;list.append(empty);}
      this.paging(items.length);this.publication();this.sync();
    }catch(error){if(epoch===this.epoch){this.records.clear();this.carousels.clear();this.restoreTarget();this.host.replaceChildren();}throw error;}
    finally{if(epoch===this.epoch){this.host.removeAttribute('aria-busy');this.sync();}}
  }
  row(value){
    const edit=editButton(buttonFamily(document.createElement('button'),'Icon'),ROTATION_LABELS.EditRotation),remove=trashButton(buttonFamily(document.createElement('button'),'Destructive'),ROTATION_LABELS.DeleteRotation);edit.type=remove.type='button';edit.dataset.rotationRowEdit='';remove.dataset.rotationRowDelete='';edit.onclick=()=>this.edit(value);remove.onclick=()=>this.remove(value);
    const result=recordRow(value,{select:()=>this.select(value),edit:()=>this.edit(value),actions:[remove,edit]});result.row.classList.add('rotation-browse-row');result.row.draggable=true;result.row.ondragstart=event=>this.startDrag(value,result.row,event);result.row.ondragend=()=>this.finishDrag();
    const preview=document.createElement('div'),carousel=new RotationCarousel(preview,(host,message)=>this.editor.owner.board(host,message),()=>this.select(value)),caption=document.createElement('p');carousel.render(value.definition.entries);caption.className='rotation-record-timing';caption.textContent=rotationTimingCaption(value.definition);this.carousels.set(value.id,carousel);result.row.append(preview,caption);return result.row;
  }
  paging(total){
    const footer=document.createElement('div'),status=document.createElement('span');footer.className='rotation-browser-paging';status.className='text-secondary';status.textContent=total?`${this.offset+1}–${Math.min(total,this.offset+ROTATION_BROWSER_PAGE_SIZE)} of ${total}`:'';
    for(const [label,delta] of [[ROTATION_LABELS.PreviousRotations,-1],[ROTATION_LABELS.NextRotations,1]]){
      const button=buttonFamily(document.createElement('button'),'Secondary');button.type='button';button.textContent=label;button.dataset.rotationPage=String(delta);button.disabled=delta<0?this.offset===0:this.offset+ROTATION_BROWSER_PAGE_SIZE>=total;button.dataset.unavailable=String(button.disabled);
      button.onclick=()=>{if(button.disabled||!this.editor.active||this.editor.owner.working||this.editor.owner.client.unresolved)return;this.offset+=delta*ROTATION_BROWSER_PAGE_SIZE;return this.editor.run(check=>this.read(check,{reset:false}));};footer.append(button);
    }
    footer.append(status);this.host.append(footer);
  }
  publication(){
    const editor=this.editor;if(!editor.target)return;
    const footer=document.createElement('div');footer.className='rotation-browser-publication';
    if(!this.targetLabel){this.targetLabel=editor.target.parentElement;this.targetHome=this.targetLabel.parentElement;this.targetAnchor=this.targetLabel.nextSibling;}
    footer.append(this.targetLabel);
    for(const [label,action] of [[ROTATION_LABELS.CheckOriginal,'original'],[ROTATION_LABELS.AcknowledgeUncertainty,'acknowledge']]){
      const button=buttonFamily(document.createElement('button'),'Secondary');button.type='button';button.textContent=label;button.dataset.rotationRecovery=action;button.onclick=()=>{if(editor.pending&&!editor.owner.working)return editor[action]();};footer.append(button);
    }
    for(const [label,action,family] of [[UI_LABELS.PublishScheduledOption,'schedule','Secondary'],[UI_LABELS.PublishNow,'publish','Primary']]){
      const button=buttonFamily(document.createElement('button'),family);button.type='button';button.textContent=label;button.dataset.rotationPublication=action;button.onclick=()=>{const value=this.records.get(editor.savedSelect.value);if(!this.current(value)||!value.available||editor.pending||!editor.target.value)return;return editor[action](value);};footer.append(button);
    }
    const status=document.createElement('p');status.className='text-secondary';status.setAttribute('role','status');status.dataset.rotationBrowserStatus='';footer.append(status);this.host.append(footer);
  }
  sync(){
    const busy=this.editor.owner.working||this.editor.owner.client.unresolved||!!this.editor.refreshPending||this.host.getAttribute('aria-busy')==='true';
    for(const carousel of this.carousels?.values()||[])carousel.setDisabled(busy);
    for(const row of this.host.querySelectorAll('[data-record]')){
      const value=this.records.get(row.dataset.record),choice=row.querySelector('.record-row-select'),selected=value?.id===this.editor.savedSelect.value;choice.disabled=busy;choice.tabIndex=selected||!this.records.has(this.editor.savedSelect.value)&&row===this.host.querySelector('[data-record]')?0:-1;choice.setAttribute('aria-pressed',String(selected));row.dataset.selected=String(selected);
      for(const action of row.querySelectorAll('[data-record-action]')){action.hidden=!!this.editor.showDeleted;action.disabled=busy||!value?.can_edit;}
      for(const option of row.querySelectorAll('[data-occurrence]'))option.disabled=busy;
    }
    for(const button of this.host.querySelectorAll('[data-rotation-page]'))button.disabled=busy||button.dataset.unavailable==='true';
    const selected=this.records.get(this.editor.savedSelect.value);
    const minimum=(selected?.definition?.entries.length??0)<2;
    for(const button of this.host.querySelectorAll('[data-rotation-publication]')){button.disabled=busy||!selected?.available||minimum||!!this.editor.showDeleted||!!this.editor.pending||!this.editor.target?.value;button.title=minimum?ROTATION_LABELS.RotationMinimum:'';}
    for(const button of this.host.querySelectorAll('[data-rotation-recovery]')){button.hidden=!this.editor.pending;button.disabled=this.editor.owner.working;}
    if(this.editor.target)this.editor.target.disabled=busy;
    const status=this.host.querySelector('[data-rotation-browser-status]');if(status)status.textContent=selected&&minimum?ROTATION_LABELS.RotationMinimum:this.editor.host.querySelector('[data-rotation-status]').textContent;
  }
}
