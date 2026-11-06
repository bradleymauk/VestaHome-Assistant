import {categoryDropPosition} from './category-order-gesture.js';
import {libraryDragPreview} from './library-layout.js';
import {readRotationCategoryOrder,reorderedRotationCategories} from './rotation-category-order.js';
import {rotationCategoryOptions} from './rotation-metadata.js';
import {ROTATION_LABELS} from './board-labels.js';

const TYPE='text/vestahome-rotation-category';
export class RotationCategorySorting{
  constructor(editor){
    this.editor=editor;
    editor.navigation.host.addEventListener('keydown',event=>{if(event.key==='Escape'&&this.drag&&!event.isComposing){event.preventDefault();event.stopPropagation();this.clear();}});
  }
  blocked(){const editor=this.editor,nav=editor.navigation;return !editor.active||!editor.rotationsNav.open||!editor.owner.library.open||!editor.owner.workspace.isConnected||editor.owner.working||editor.owner.client.unresolved||!nav.loaded||!nav.collection||!nav.order||nav.generation===null||!!editor.categories?.inline.category;}
  rows(){return this.editor.navigation.host.querySelectorAll('[data-rotation-category-id]');}
  clear(){this.preview?.();this.preview=null;this.drag=null;for(const row of this.rows()){delete row.dataset.categoryDrop;row.classList.remove('category-dragging');}}
  sync(){const nav=this.editor.navigation,custom=new Set((nav.categories||[]).filter(row=>row.parent).map(row=>row.id)),blocked=this.blocked();for(const row of this.rows())row.draggable=!blocked&&custom.has(row.dataset.rotationCategoryId);}
  bind(){
    const editor=this.editor,nav=editor.navigation,byId=new Map((nav.categories||[]).map(row=>[row.id,row]));
    for(const row of this.rows()){
      const category=byId.get(row.dataset.rotationCategoryId);if(!category?.parent)continue;
      const current=()=>!this.blocked()&&nav.host.contains(row)&&nav.categories.includes(category);
      row.ondragstart=event=>{if(!current()||!event.dataTransfer){event.preventDefault();return;}this.clear();this.drag={id:category.id,epoch:editor.epoch,collection:nav.collection,generation:nav.generation,policyRevision:nav.policyRevision,orderRevision:nav.order.revision(nav.collection)};event.dataTransfer.effectAllowed='move';event.dataTransfer.setData(TYPE,editor.scope+':'+category.id);row.classList.add('category-dragging');this.preview=libraryDragPreview(row,event);};
      const position=(event,read=false)=>{const drag=this.drag;if(!current()||!drag||drag.epoch!==editor.epoch||drag.collection!==nav.collection||drag.orderRevision!==nav.order.revision(nav.collection)||!Array.from(event.dataTransfer?.types||[]).includes(TYPE)||read&&event.dataTransfer.getData(TYPE)!==editor.scope+':'+drag.id)return null;return categoryDropPosition(row,event,drag,category.id,null,nav.generation);};
      row.ondragover=event=>{for(const value of this.rows())delete value.dataset.categoryDrop;const target=position(event);if(target){event.preventDefault();event.stopPropagation();row.dataset.categoryDrop=target;event.dataTransfer.dropEffect='move';}};
      row.ondragleave=event=>{if(!row.contains(event.relatedTarget))delete row.dataset.categoryDrop;};
      row.ondrop=event=>{const target=position(event,true),drag=this.drag;this.clear();if(!target)return;event.preventDefault();event.stopPropagation();return this.reorder(drag.id,{target:category.id,after:target==='after'},drag);};
      row.ondragend=()=>this.clear();
      row.onkeydown=event=>{if(!current()||event.target!==row||event.isComposing||event.repeat||!event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||!['ArrowUp','ArrowDown'].includes(event.key))return;event.preventDefault();event.stopPropagation();return this.reorder(category.id,{direction:event.key==='ArrowUp'?-1:1});};
    }
    this.sync();
  }
  reorder(identity,move,gesture=null){
    if(this.blocked())return;
    const editor=this.editor,nav=editor.navigation,source=nav.categories.find(row=>row.id===identity);if(!source?.parent)return;
    const captured=gesture||{epoch:editor.epoch,collection:nav.collection,generation:nav.generation,policyRevision:nav.policyRevision,orderRevision:nav.order.revision(nav.collection)};
    return editor.run(async check=>{
      const page=await readRotationCategoryOrder(editor.owner.client,check);check();
      if(!editor.rotationsNav.open||captured.epoch!==editor.epoch||captured.collection!==page.collection||captured.policyRevision!==page.policyRevision||captured.generation!==page.generation||captured.orderRevision!==nav.order.revision(page.collection)||!nav.categories.includes(source))throw new Error('Rotation categories changed.');
      const fresh=page.entries.find(row=>row.id===identity);if(!fresh?.parent||fresh.parent!==source.parent||fresh.revision!==source.revision)throw new Error('Rotation categories changed.');
      const labels=rotationCategoryOptions(page.entries),byId=new Map(page.entries.map(row=>[row.id,row])),root=page.entries.find(row=>row.parent===null);
      const entries=nav.order.project(page.collection,labels,root.id).map(row=>byId.get(row.id)),order=reorderedRotationCategories(entries,identity,move);if(!order)return;
      const stored=nav.order.write(page.collection,order,captured.orderRevision);check();editor.applyCategoryOrder();
      editor.host.querySelector('[data-rotation-status]').textContent=stored?'':ROTATION_LABELS.CategoryOrderSessionOnly;
      [...this.rows()].find(row=>row.dataset.rotationCategoryId===identity)?.focus();
    });
  }
}
