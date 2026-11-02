import {rotationCategoryOptions} from './rotation-metadata.js';

// Metadata-only folder navigation. Changing folders never replaces the draft;
// loading a saved definition remains an explicit point read.
export class RotationNavigation{
  constructor(host,selector,onSelect){
    this.host=host;this.selector=selector;this.onSelect=onSelect;
    host.classList.add('rotation-categories');host.setAttribute('aria-label','Rotation categories');
  }
  update(categories,items){
    this.categories=categories;this.items=items;this.options=rotationCategoryOptions(categories);
    this.byCategory=new Map();for(const item of items){let group=this.byCategory.get(item.category_id);if(!group){group=[];this.byCategory.set(item.category_id,group);}group.push(item);}
    if(!categories.some(row=>row.id===this.selected))this.selected=categories.find(row=>row.parent===null)?.id;
    this.render();
  }
  clear(){this.categories=[];this.items=[];this.options=[];this.byCategory=new Map();this.selected=null;this.host.replaceChildren();this.selector.replaceChildren();}
  select(id){if(!this.categories.some(row=>row.id===id))return;this.selected=id;this.render();this.onSelect(id);}
  render(){
    const byId=new Map(this.categories.map(row=>[row.id,row]));
    this.host.replaceChildren(...this.options.map(row=>{
      const button=document.createElement('button'),category=byId.get(row.id);
      button.type='button';button.textContent=category.name+' ('+(this.byCategory.get(row.id)?.length||0)+')';
      button.setAttribute('aria-label',row.label);button.setAttribute('aria-pressed',String(row.id===this.selected));
      button.style.paddingInlineStart=(8+12*(row.label.split(' / ').length-1))+'px';
      button.onclick=()=>this.select(row.id);return button;
    }));
    const selected=this.selector.value;
    this.selector.replaceChildren(new Option('Saved rotations',''),...(this.byCategory.get(this.selected)||[]).map(row=>new Option(row.name,row.id)));
    if(this.items.some(row=>row.id===selected&&row.category_id===this.selected))this.selector.value=selected;
  }
  sync(busy){for(const button of this.host.querySelectorAll('button'))button.disabled=busy;this.selector.disabled=busy;}
}
