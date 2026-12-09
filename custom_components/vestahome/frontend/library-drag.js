// Owns one installed gesture surface and its ephemeral drag image/marks.
const DRAG_TYPE='application/x-vestahome-library';
export class LibraryDrag {
  constructor(api){this.api=api;this.source=null;this.preview=null;}
  install() {
    if(this.installed)return;this.installed=true;
    this.api.library.addEventListener('dragstart',event=>{
      if(this.api.active?.()===false)return;
      this.api.cancelLibraryHover();this.api.listTypeAhead=null;
      const row=event.target.closest('[data-item],[data-category-id]');if(!row||!this.api.workspace.isConnected||!this.api.library.open||this.api.view==='deleted'||!event.dataTransfer){event.preventDefault();return;}
      const kind=row.hasAttribute('data-item')?'item':'category',id=kind==='item'?row.dataset.item:row.dataset.categoryId;
      const entry=(kind==='item'?this.api.pageEntries:this.api.categoryPage?.entries||[]).find(item=>item.id===id);
      const queuing=kind==='item'&&this.api.view==='boards'&&this.api.client.owned;if(!entry||id===this.api.savedId||!this.api.railReady||(queuing?!this.api.canQueue?.(id,'move'):this.api.working||this.api.client.unresolved)){event.preventDefault();return;}
      this.source={kind,id,row,revision:entry.revision,is_original:entry.is_original,trashed:Boolean(this.api.trashed(entry)),category_id:entry.category_id,scope:this.api.pageScope?.category_id,users_only:this.api.pageScope?.users_only===true,generation:kind==='item'?this.api.pageScope.generation:this.api.categoryPage.generation,epoch:this.api.epoch,session:this.api.librarySession,view:this.api.view};
      event.dataTransfer.clearData();event.dataTransfer.setData(DRAG_TYPE,'internal');event.dataTransfer.effectAllowed='move';
      this.preview?.();this.preview=this.api.preview(row,event);
    });
    const plan=event=>{
      if(this.api.active?.()===false)return null;
      const source=this.source,target=event.target.closest('[data-item],[data-category-id],[data-add-category]');
      if(!source||!target||!event.dataTransfer?.types.includes(DRAG_TYPE)||(source.kind==='item'&&source.view==='boards'&&this.api.client.owned?!this.api.canQueue?.(source.id,'move'):this.api.working||this.api.client.unresolved)||source.epoch!==this.api.epoch||source.session!==this.api.librarySession||source.view!==this.api.view||!this.api.library.open||!this.api.workspace.isConnected)return null;
      const box=target.getBoundingClientRect(),rail=target.closest('[data-category-rail]'),horizontal=source.kind==='category'?rail?.ownerDocument?.defaultView?.getComputedStyle(rail).display==='flex':this.api.view==='boards',after=horizontal?event.clientX>box.x+box.width/2:event.clientY>box.y+box.height/2;
      if(target.hasAttribute('data-add-category'))return source.kind==='item'?{kind:'new',element:target}:null;
      if(target.hasAttribute('data-category-id')){const id=target.dataset.categoryId;if(!id)return null;if(source.kind==='item')return id!==source.category_id?{kind:'move',id,element:target}:null;if(id===source.id||(id===this.api.savedId&&after))return null;return {kind:'category',id,after,element:target};}
      const entry=this.api.pageEntries.find(item=>item.id===target.dataset.item);return source.kind==='item'&&source.scope&&entry?.category_id===source.scope&&entry.id!==source.id?{kind:'item',id:entry.id,revision:entry.revision,after,element:target}:null;
    };
    this.api.library.addEventListener('dragover',event=>{this.clearDropMark();const target=plan(event);if(!target){if(this.source&&event.dataTransfer)event.dataTransfer.dropEffect='none';return;}event.preventDefault();event.dataTransfer.dropEffect='move';target.element.dataset.dropPosition=['item','category'].includes(target.kind)?target.after?'after':'before':'move';});
    this.api.library.addEventListener('dragleave',event=>{const row=event.target.closest?.('[data-drop-position]');if(row&&!row.contains(event.relatedTarget)||!this.api.library.contains(event.relatedTarget))this.clearDropMark();});
    this.api.library.addEventListener('drop',event=>{const target=plan(event),source=this.source;this.clearDrag();if(!target)return;event.preventDefault();event.stopPropagation();if(target.kind==='new'){if(!this.api.working&&!this.api.client.unresolved)this.api.openNewCategory(source);}else if(target.kind==='move'&&source.view==='boards'&&this.api.client.owned)this.api.queueMove(source,target);else if(!this.api.working&&!this.api.client.unresolved)this.api.applyDrop(source,target);});
    this.api.library.addEventListener('dragend',()=>this.clearDrag());
    this.api.library.addEventListener('keydown',event=>{if(event.key==='Escape'&&this.source){event.preventDefault();this.clearDrag();}});
    this.api.library.addEventListener('close',()=>{this.clearDrag();this.api.cancelPolicy();});
  }
  clearDropMark() {for(const row of this.api.library.querySelectorAll?.('[data-drop-position]')||[])delete row.dataset.dropPosition;}
  clearDrag() {const preview=this.preview;this.preview=null;this.source=null;this.clearDropMark();preview?.();}
}
