import {LibraryInlineEditors} from './library-inline-editors.js';
import {LibraryContextMenu} from './library-context-menu.js';
import {dismissRowEditOnOutsidePointer,savedFeedback} from './dialog-chrome.js';
import {buttonFamily} from './button-families.js';
import {UI_LABELS,ROTATION_LABELS,rotationCategoryDeleteHelp} from './board-labels.js';
import {rotationMetadataPages} from './rotation-metadata.js';
import {RotationCategorySorting} from './rotation-category-sorting.js';
import {rotationCategoryCreation} from './rotation-category-creation.js';

// Rotation categories borrow the same row editor/menu and guarded writer as
// Boards. No separate rename/reparent form or optimistic category mutation.
export class RotationCategories{
  constructor(editor,host){
    this.editor=editor;
    this.inline=new LibraryInlineEditors({state:()=>({connected:editor.owner.workspace.isConnected,open:editor.owner.library.open,epoch:editor.epoch,session:editor.owner.librarySession,working:this.blocked()}),changed:()=>this.sync(),focus:input=>input.focus(),saveCategory:()=>this.save()});
    this.add=buttonFamily(document.createElement('button'),'Secondary');this.add.type='button';this.add.dataset.rotationAddCategory='';this.add.textContent=UI_LABELS.AddLibraryCategory;host.append(this.add);this.add.onclick=()=>this.create();
    this.add.ondragover=event=>{if(!this.dropSource(event))return;event.preventDefault();event.stopPropagation();this.clearDrops();this.add.dataset.rotationDrop='';event.dataTransfer.dropEffect='move';};
    this.add.ondragleave=event=>{if(!this.add.contains(event.relatedTarget))delete this.add.dataset.rotationDrop;};
    this.add.ondrop=event=>{const drag=this.dropSource(event,true);if(!drag)return;event.preventDefault();event.stopPropagation();const captured={...drag};editor.browser.finishDrag();return this.create(captured);};
    const dialog=document.createElement('dialog'),choices=document.createElement('div');dialog.className='library-context';choices.setAttribute('role','menu');dialog.append(choices);editor.owner.workspace.shadowRoot.append(dialog);
    this.menu=new LibraryContextMenu({dialog,choices,surface:editor.owner.library,canRestore:()=>this.active(),viewport:()=>editor.owner.workspace.ownerDocument.defaultView,active:()=>editor.owner.workspace.shadowRoot.activeElement,choose:action=>this.choose(action)});
    editor.navigation.host.addEventListener('contextmenu',event=>{const row=event.target.closest('[data-rotation-category-id]');if(!row||this.blocked())return;const category=editor.navigation.categories.find(value=>value.id===row.dataset.rotationCategoryId);if(!category?.parent)return;event.preventDefault();event.stopPropagation();this.menu.show({row,category,epoch:editor.epoch},[{action:'edit',label:UI_LABELS.LibraryCategoryEdit},{action:'delete',label:ROTATION_LABELS.RemoveRotationCategory}],event)?.focus();});
    editor.navigation.host.addEventListener('dragover',event=>{const target=this.dropTarget(event);if(!target)return;event.preventDefault();event.stopPropagation();event.dataTransfer.dropEffect='move';this.clearDrops();target.row.dataset.rotationDrop='';});
    editor.navigation.host.addEventListener('dragleave',event=>{const row=event.target.closest('[data-rotation-drop]');if(row&&!row.contains(event.relatedTarget))delete row.dataset.rotationDrop;});
    editor.navigation.host.addEventListener('drop',event=>{const target=this.dropTarget(event,true);if(!target)return;event.preventDefault();event.stopPropagation();const drag={...editor.browser.drag};editor.browser.finishDrag();return this.move(drag,target.category);});
    this.sorting=new RotationCategorySorting(editor);editor.navigation.beforeRender=()=>this.cancel(false);editor.navigation.afterRender=()=>this.sorting.bind();this.sorting.bind();
    dismissRowEditOnOutsidePointer(editor.owner.library,{row:()=>this.inline.category?.element,blocked:()=>this.blocked(),cancel:()=>this.cancel(false)});
  }
  active(){return this.editor.active&&this.editor.rotationsNav.open&&this.editor.owner.library.open&&this.editor.owner.workspace.isConnected;}
  blocked(){return !this.active()||this.editor.owner.working||this.editor.owner.client.unresolved;}
  clearDrops(){delete this.add.dataset.rotationDrop;for(const row of this.editor.navigation.host.querySelectorAll('[data-rotation-drop]'))delete row.dataset.rotationDrop;}
  dropSource(event,readPayload=false){const drag=this.editor.browser?.drag;if(this.blocked()||this.editor.showDeleted||!drag||drag.epoch!==this.editor.epoch||drag.scope!==this.editor.scope||drag.collection&&drag.collection!==this.editor.navigation.collection||!Array.from(event.dataTransfer?.types||[]).includes('text/vestahome-rotation'))return null;if(readPayload&&event.dataTransfer.getData('text/vestahome-rotation')!==drag.scope+':'+drag.id)return null;return drag;}
  dropTarget(event,readPayload=false){const drag=this.dropSource(event,readPayload),row=event.target.closest('[data-rotation-category-id]');if(!drag||!row)return null;const category=this.editor.navigation.categories.find(value=>value.id===row.dataset.rotationCategoryId);return category?{category,row}:null;}
  cancel(restore=true){this.sorting?.clear();this.inline.close('category',restore);this.menu?.close(false);}
  sync(){this.add.disabled=this.blocked()||!this.editor.navigation.categories?.some(row=>row.parent===null);for(const button of this.inline.category?.element.querySelectorAll('button,input')||[])button.disabled=this.blocked();this.sorting?.sync();}
  choose(action){const target=this.menu.target;this.menu.close(false);if(!target||this.blocked()||target.epoch!==this.editor.epoch||!this.editor.navigation.categories.includes(target.category))return;if(action==='edit')this.edit(target.category,target.row);else if(action==='delete')return this.remove(target.category);}
  edit(category,row){if(this.blocked()||!category.parent||!this.editor.navigation.categories.includes(category))return;this.cancel(false);this.inline.openCategory(category,{row});this.sync();}
  async save(){
    const editing=this.inline.category;if(this.blocked()||!editing)return;
    const category=this.editor.navigation.categories.find(row=>row.id===editing.identity&&row.revision===editing.revision);if(!category?.parent)return;
    await this.editor.run(async check=>{this.inline.assertCategory(editing);const name=this.editor.owner.names.normalize(editing.input.value),result=await this.editor.owner.client.mutate('rotation_update_category',{identity:category.id,revision:category.revision,name,parent:category.parent});check();if(result.status==='committed'){await savedFeedback(editing.save);check();this.cancel(false);await this.editor.refreshSources(check);}});
  }
  async create(drag=null){
    if(this.blocked()||drag&&(drag.epoch!==this.editor.epoch||drag.scope!==this.editor.scope))return;this.cancel(false);
    await this.editor.run(async check=>{const created=await rotationCategoryCreation(this.editor).create(check,{prompt:()=>this.name()});check();if(!created)return;if(drag)await this.moveCurrent(drag,created.category,check,created.collection);else await this.editor.refreshSources(check);});
  }
  async move(drag,category){
    if(this.blocked()||drag.epoch!==this.editor.epoch||drag.scope!==this.editor.scope||!this.editor.navigation.categories.includes(category))return;
    return this.editor.run(check=>this.moveCurrent(drag,category,check));
  }
  async moveCurrent(drag,category,check,expectedCollection=drag.collection){
      const policy=await this.editor.owner.client.ownedPolicy();check();if(expectedCollection&&policy.collection!==expectedCollection)throw new Error('Rotation Library changed.');
      const request=(op,args)=>this.editor.owner.client.transport('request',{version:2,op,collection:policy.collection,...args}),categories=await rotationMetadataPages(request,check,'rotation_categories'),items=await rotationMetadataPages(request,check,'rotation_items',{trashed:false,tags:[],match_all:false});check();
      const target=categories.entries.find(row=>row.id===category.id),source=items.entries.find(row=>row.id===drag.id);if(categories.generation!==items.generation||!target||!source||source.revision!==drag.revision||!this.editor.rotationsNav.open||drag.epoch!==this.editor.epoch)throw new Error('Rotation Library changed.');
      if(source.category_id===target.id)return;
      if(policy.generation!==items.generation)throw new Error('Rotation Library changed.');
      const value=await request('rotation_get',{identity:source.id});check();if(value.id!==source.id||value.revision!==source.revision||value.trashed||!value.can_edit)throw new Error('Rotation Library changed.');
      const args={identity:value.id,revision:value.revision,name:value.name,category_id:target.id,definition:value.definition,private:value.private,tags:value.tags};
      const result=await this.editor.owner.client.mutate('rotation_save',args,{expectedGeneration:items.generation,expectedCollection:policy.collection,expectedPolicyRevision:policy.policy_revision});check();if(result.status==='committed'){
        const reference=result.references?.find(row=>row.id===value.id);
        if(reference&&this.editor.saved?.id===value.id&&this.editor.saved.revision===value.revision)this.editor.saved={id:value.id,revision:reference.revision,category_id:target.id};
        this.editor.navigation.selected=target.id;this.editor.savedSelect.value=value.id;await this.editor.refreshSources(check);
      }
  }
  name(){return rotationCategoryCreation(this.editor).name();}
  async remove(category){
    if(this.blocked()||!category.parent||!this.editor.navigation.categories.includes(category))return;
    const target={...category};this.cancel(false);
    await this.editor.run(async check=>{
      const request=(op,args)=>this.editor.request(op,args),categories=await rotationMetadataPages(request,check,'rotation_categories'),items=await rotationMetadataPages(request,check,'rotation_items',{trashed:false,tags:[],match_all:false});check();
      const fresh=categories.entries.find(row=>row.id===target.id);if(categories.generation!==items.generation||!fresh?.parent||fresh.revision!==target.revision||fresh.parent!==target.parent)throw new Error('Rotation category changed.');
      const count=items.entries.filter(row=>row.category_id===target.id).length;
      if(count){const choice=await this.editor.draftReview.decision(ROTATION_LABELS.DeleteCategoryHeading.replace('{0}',target.name),rotationCategoryDeleteHelp(count),[[UI_LABELS.Cancel,'cancel'],[ROTATION_LABELS.RemoveRotationCategory,'remove','Primary']]);check();if(choice!=='remove')return;}
      const result=await this.editor.owner.client.mutate('rotation_delete_category',{identity:target.id,revision:target.revision},{expectedGeneration:items.generation});check();if(result.status==='committed')await this.editor.refreshSources(check);
    });
  }
}
