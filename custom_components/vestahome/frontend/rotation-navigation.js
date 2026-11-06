import {rotationCategoryOptions} from './rotation-metadata.js';
import {ROTATION_LABELS} from './board-labels.js';
import {recordNavigationIndex} from './record-navigation.js';

// Metadata-only folder navigation. Changing folders never replaces the draft;
// loading a saved definition remains an explicit point read.
export class RotationNavigation{
  constructor(host,selector,onSelect,{order=null}={}){
    this.host=host;this.selector=selector;this.onSelect=onSelect;this.selected='';this.order=order;this.epoch=0;
    host.classList.add('rotation-categories');host.setAttribute('aria-label','Rotation categories');
    host.onkeydown=event=>this.key(event);
  }
  update(categories,items,{collection=null,generation=null,policyRevision=null}={}){
    this.loaded=true;
    this.collection=collection;this.generation=generation;this.policyRevision=policyRevision;
    this.categories=categories;this.items=items;this.options=rotationCategoryOptions(categories);
    if(this.order&&collection)this.options=this.order.project(collection,this.options,categories.find(row=>row.parent===null)?.id);
    this.byCategory=new Map();for(const item of items){let group=this.byCategory.get(item.category_id);if(!group){group=[];this.byCategory.set(item.category_id,group);}group.push(item);}
    if(this.selected!==''&&!categories.some(row=>row.id===this.selected))this.selected='';
    this.render();
  }
  clear(){this.epoch++;this.beforeRender?.();this.loaded=false;this.collection=this.generation=this.policyRevision=null;this.categories=[];this.items=[];this.options=[];this.byCategory=new Map();this.selected=null;this.host.replaceChildren();this.selector.replaceChildren();}
  applyOrder(){
    if(this.order&&this.collection){const root=this.categories.find(row=>row.parent===null);this.options=this.order.project(this.collection,rotationCategoryOptions(this.categories),root?.id);}
    this.render();
  }
  select(id){if(id!==''&&!this.categories.some(row=>row.id===id))return;this.selected=id;this.render();return this.onSelect(id);}
  async key(event){
    if(event.defaultPrevented||event.isComposing||event.altKey||event.target.closest('input,select,textarea'))return;
    const row=event.target.closest('[data-rotation-category-id]'),rows=[...this.host.querySelectorAll('[data-rotation-category-id]')],index=rows.indexOf(row),next=recordNavigationIndex(event.key,index,rows.length);
    if(index<0||row.disabled||next===null)return;event.preventDefault();event.stopPropagation();const id=rows[next].dataset.rotationCategoryId,epoch=this.epoch;
    await this.select(id);if(this.loaded&&epoch===this.epoch&&this.selected===id){const target=[...this.host.querySelectorAll('[data-rotation-category-id]')].find(button=>button.dataset.rotationCategoryId===id);if(!target?.disabled)target?.focus();}
  }
  render(){
    this.beforeRender?.();
    const byId=new Map(this.categories.map(row=>[row.id,row]));
    const root=this.categories.find(row=>row.parent===null)?.id,options=[...this.options.filter(row=>row.id!==root),...this.options.filter(row=>row.id===root)];
    this.host.replaceChildren(...[{id:'',label:ROTATION_LABELS.AllRotations},...options].map(row=>{
      const button=document.createElement('button'),category=byId.get(row.id),name=document.createElement('span'),count=document.createElement('span');
      button.type='button';button.dataset??={};button.dataset.rotationCategoryId=row.id;name.textContent=category?.name??row.label;name.className='rotation-category-name';count.textContent=row.id===''?this.items.length:this.byCategory.get(row.id)?.length||0;count.className='category-count text-secondary';button.replaceChildren(name,count);
      button.setAttribute('aria-label',row.label+' ('+count.textContent+')');button.setAttribute('aria-pressed',String(row.id===this.selected));
      button.tabIndex=row.id===this.selected?0:-1;
      button.title=row.label;
      button.style.paddingInlineStart=(8+12*(row.label.split(' / ').length-1))+'px';
      button.onclick=()=>this.select(row.id);return button;
    }));
    const selected=this.selector.value;
    const items=this.selected===''?this.items:this.byCategory.get(this.selected)||[];
    this.selector.replaceChildren(new Option('Saved rotations',''),...items.map(row=>new Option(row.name,row.id)));
    if(items.some(row=>row.id===selected))this.selector.value=selected;
    this.afterRender?.();
  }
  sync(busy){for(const button of this.host.querySelectorAll('button'))button.disabled=busy;this.selector.disabled=busy;}
}
