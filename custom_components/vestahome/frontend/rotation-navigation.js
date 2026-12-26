import {groupRotationsByCategory,rotationCategoryOptions,rotationCategoryDisplayName,rotationDisplayCategories} from './rotation-metadata.js';
import {ROTATION_LABELS} from './board-labels.js';
import {recordNavigationIndex} from './record-navigation.js';
import {beginLibraryTiming} from './library-timing.js';
import {matchesProjectionValue,paintProjectionCount} from './library-layout.js';

const sameRows=(previous,rows)=>previous?.length===rows.length
  &&rows.every((row,index)=>matchesProjectionValue(previous[index],row));

// Ordinary count/metadata updates must not detach retained category hit targets.
function publishChoices(host,rows){
  if(host.children.length===rows.length&&rows.every((row,index)=>host.children[index]===row))return;
  const top=host.scrollTop,left=host.scrollLeft,focused=host.getRootNode?.().activeElement;
  host.replaceChildren(...rows);
  if(focused?.isConnected&&host.contains?.(focused)&&host.getRootNode().activeElement!==focused)focused.focus({preventScroll:true});
  if(Number.isFinite(top))host.scrollTop=top;if(Number.isFinite(left))host.scrollLeft=left;
}

// Metadata-only folder navigation. Changing folders never replaces the draft;
// loading a saved definition remains an explicit point read.
export class RotationNavigation{
  constructor(host,selector,onSelect,{order=null}={}){
    this.host=host;this.selector=selector;this.onSelect=onSelect;this.selected='';this.order=order;this.epoch=0;
    host.classList.add('rotation-categories');host.setAttribute('aria-label','Rotation categories');
    host.onkeydown=event=>this.key(event);
  }
  update(categories,items,{collection=null,generation=null,policyRevision=null,window=null}={}){
    categories=rotationDisplayCategories(categories);
    const unchanged=this.loaded&&!window&&!this.window&&collection===this.collection&&policyRevision===this.policyRevision
      &&sameRows(this.categories,categories)&&sameRows(this.items,items);
    this.loaded=true;
    this.collection=collection;this.generation=generation;this.policyRevision=policyRevision;this.window=window;
    if(unchanged)return;
    this.categories=categories;this.items=items;this.options=rotationCategoryOptions(categories);
    if(this.order&&collection)this.options=this.order.project(collection,this.options,categories.find(row=>row.parent===null)?.id);
    this.byCategory=groupRotationsByCategory(items);
    if(this.selected!==''&&!categories.some(row=>row.id===this.selected))this.selected='';
    this.render();
  }
  clear(){this.epoch++;this.beforeRender?.();this.loaded=false;this.window=null;this.collection=this.generation=this.policyRevision=null;this.categories=[];this.items=[];this.options=[];this.byCategory=new Map();this.selected=null;this.host.replaceChildren();this.selector.replaceChildren();}
  applyOrder(){
    if(this.order&&this.collection){const root=this.categories.find(row=>row.parent===null);this.options=this.order.project(this.collection,rotationCategoryOptions(this.categories),root?.id);}
    this.render();
  }
  select(id){
    if(id===this.selected||id!==''&&!this.categories.some(row=>row.id===id))return;
    this.selected=id;
    this.selector.value='';
    this.render();
    return this.onSelect(id);
  }
  async key(event){
    if(event.defaultPrevented||event.isComposing||event.altKey||event.target.closest('input,select,textarea'))return;
    const row=event.target.closest('[data-rotation-category-id]'),rows=[...this.host.querySelectorAll('[data-rotation-category-id]')],index=rows.indexOf(row),next=recordNavigationIndex(event.key,index,rows.length);
    if(index<0||row.disabled||next===null)return;event.preventDefault();event.stopPropagation();const id=rows[next].dataset.rotationCategoryId,epoch=this.epoch;
    await this.select(id);if(this.loaded&&epoch===this.epoch&&this.selected===id){const target=[...this.host.querySelectorAll('[data-rotation-category-id]')].find(button=>button.dataset.rotationCategoryId===id);if(!target?.disabled)target?.focus();}
  }
  render(){
    const finish=beginLibraryTiming('rotation-navigation');
    try{
    this.beforeRender?.();
    const byId=new Map(this.categories.map(row=>[row.id,row]));
    const root=this.categories.find(row=>row.parent===null)?.id,options=[...this.options.filter(row=>row.id!==root),...this.options.filter(row=>row.id===root)];
    const retained=new Map([...this.host.children].map(button=>[button.dataset?.rotationCategoryId,button]));
    const counts=this.window?.counts,totalCount=counts?[...counts.values()].reduce((sum,count)=>sum+count,0):this.items.length;
    publishChoices(this.host,[{id:'',label:ROTATION_LABELS.AllRotations},...options].map(row=>{
      const button=retained.get(row.id)||document.createElement('button'),category=byId.get(row.id),name=button.children[0]||document.createElement('span'),count=button.children[1]||document.createElement('span');
      if(!retained.has(row.id)){
        button.type='button';button.dataset??={};button.dataset.rotationCategoryId=row.id;
        name.className='rotation-category-name';count.className='category-count text-secondary';
        button.replaceChildren(name,count);
        button.onclick=()=>this.select(row.id);
      }
      const label=category?rotationCategoryDisplayName(category):row.label,total=row.id===''?totalCount:counts?.get(row.id)??this.byCategory.get(row.id)?.length??0;
      if(name.textContent!==label)name.textContent=label;paintProjectionCount(button,count,row.label,total);
      const pressed=String(row.id===this.selected);
      if(button.getAttribute?.('aria-pressed')!==pressed)button.setAttribute('aria-pressed',pressed);
      const tabIndex=row.id===this.selected?0:-1;
      if(button.tabIndex!==tabIndex)button.tabIndex=tabIndex;
      return button;
    }));
    const selected=this.selector.value;
    const items=this.selected===''?this.items:this.byCategory.get(this.selected)||[];
    const previous=new Map([...this.selector.children].map(option=>[option.value,option]));
    const option=(label,value)=>{const choice=previous.get(value)||new Option(label,value);if(choice.text!==label)choice.text=label;return choice;};
    publishChoices(this.selector,[option('Saved rotations',''),...items.map(row=>option(row.name,row.id))]);
    if(items.some(row=>row.id===selected))this.selector.value=selected;
    this.afterRender?.();
    }finally{finish();}
  }
  sync(busy){
    for(const button of this.host.children)if(button.disabled!==busy)button.disabled=busy;
    if(this.selector.disabled!==busy)this.selector.disabled=busy;
  }
}
