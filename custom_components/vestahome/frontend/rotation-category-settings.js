import {CategorySettingsPanel} from './category-settings-panel.js';
import {rotationMetadataPages,rotationCategoryOptions,rotationDisplayCategories} from './rotation-metadata.js';
import {libraryError} from './library-client.js';
import {createUuid} from './original-checkpoint.js';
import {savedFeedback} from './dialog-chrome.js';
import {categoryDeleteReview} from './category-delete-review.js';
import {UI_LABELS,ROTATION_LABELS,rotationCategoryDeleteHelp} from './board-labels.js';
import {rotationCategoryOrder,reorderedRotationCategories} from './rotation-category-order.js';

const COMMANDS=new Set(['rotation_add_category','rotation_update_category','rotation_delete_category']);

// Settings borrows the Boards row/inline-edit owner. Only metadata operations
// differ; shared parentage never becomes a display-order mutation.
export class RotationCategorySettings extends CategorySettingsPanel{
  constructor(settings){super(settings,{noun:'rotations',commands:COMMANDS});this.order=rotationCategoryOrder(this.workspace);}
  get protectedId(){return this.page?.entries.find(row=>row.parent===null)?.id;}
  async snapshot(valid){
    if(!this.client.owned)throw libraryError('unauthorized');
    const before=await this.client.ownedPolicy(true);valid();
    const request=(op,args)=>this.client.transport('request',{version:2,op,collection:before.collection,...args});
    const categories=await rotationMetadataPages(request,valid,'rotation_categories');
    const items=await rotationMetadataPages(request,valid,'rotation_items',{trashed:false,tags:[],match_all:false});
    const after=await this.client.ownedPolicy();valid();
    if(before.collection!==after.collection||before.policy_revision!==after.policy_revision||before.generation!==categories.generation||categories.generation!==items.generation||after.generation!==items.generation)throw libraryError('stale_generation');
    categories.entries=rotationDisplayCategories(categories.entries);
    const roots=categories.entries.filter(row=>row.parent===null),counter=value=>typeof value==='string'&&/^[1-9][0-9]{0,18}$/.test(value)&&BigInt(value)<2n**63n;
    if(roots.length!==1||categories.entries.some(row=>!counter(row.revision)))throw libraryError('stale_page');
    const labels=new Map(rotationCategoryOptions(categories.entries).map(row=>[row.id,row.label])),counts=new Map(),ids=new Set(categories.entries.map(row=>row.id));
    for(const item of items.entries){if(!ids.has(item.category_id))throw libraryError('stale_page');counts.set(item.category_id,(counts.get(item.category_id)||0)+1);}
    const byId=new Map(categories.entries.map(row=>[row.id,row])),entries=[...labels.keys()].map(id=>{const row=byId.get(id);return {...row,display_name:row.parent===null?row.name:labels.get(row.id).slice(roots[0].name.length+3),active_count:counts.get(row.id)||0};});
    return {collection:before.collection,policyRevision:before.policy_revision,canManage:before.manage_categories,generation:categories.generation,orderRevision:this.order.revision(before.collection),entries:this.order.project(before.collection,entries,roots[0].id)};
  }
  async read(_cursor,valid){
    this.focusId=this.editing||this.focusId;
    this.page=null;this.categoryRows?.clear();this.q('[data-category-rows]').replaceChildren();this.editing=this.removing=null;
    const page=await this.snapshot(valid);valid();
    this.page=page;this.editing=this.removing=null;this.draw();this.q('[data-category-status]').textContent='';
  }
  async commit(command,args,valid,generation=this.page?.generation){
    if(this.client.unresolved)throw libraryError('library_action_pending');
    if(command!=='rotation_add_category'&&this.page?.canManage===false)throw libraryError('connected_unauthorized');
    const result=await this.client.mutate(command,args,{expectedGeneration:generation,expectedCollection:this.page?.collection,expectedPolicyRevision:this.page?.policyRevision});valid();
    if(result.status!=='committed')throw libraryError('library_action_pending');
    this.library.recordResult(command,result);return result;
  }
  add(){if(this.locked()||!this.create.open)return;return this.run(async valid=>{
    const name=this.library.names.normalize(this.create.querySelector('input').value),root=this.page?.entries.find(row=>row.parent===null);
    if(!root)throw libraryError('stale_page');
    await this.commit('rotation_add_category',{identity:createUuid(),name,parent:root.id},valid);await this.read(null,valid);this.create.close();
  });}
  rename(entry,value){if(this.locked()||!entry.parent)return;return this.run(async valid=>{
    const name=this.library.names.normalize(value),button=[...this.q('[data-category-rows]').querySelectorAll('button')].find(button=>button.textContent===UI_LABELS.Save);
    await this.commit('rotation_update_category',{identity:entry.id,revision:entry.revision,name,parent:entry.parent},valid);await savedFeedback(button);valid();await this.read(null,valid);
  });}
  beginRemove(entry){if(this.locked()||!entry.parent)return;this.editing=null;this.draw();return this.run(async valid=>{
    const page=await this.snapshot(valid),fresh=page.entries.find(row=>row.id===entry.id);
    if(!fresh?.parent||fresh.revision!==entry.revision||fresh.parent!==entry.parent)throw libraryError('stale_revision');
    if(fresh.active_count&&!await this.confirmRemoval(fresh)){valid();return;}valid();
    await this.commit('rotation_delete_category',{identity:fresh.id,revision:fresh.revision},valid,page.generation);await this.read(null,valid);
  });}
  confirmRemoval(entry){
    return categoryDeleteReview(this,ROTATION_LABELS.DeleteCategoryHeading.replace('{0}',entry.name),rotationCategoryDeleteHelp(entry.active_count),[[ROTATION_LABELS.RemoveRotationCategory,'remove','Primary']]);
  }
  reorder(entry,direction,drop=null){
    if(this.locked()||!this.page||entry.id===this.protectedId)return;
    const captured=this.page;
    return this.run(async valid=>{
      const page=await this.snapshot(valid);valid();
      if(page.collection!==captured.collection||page.policyRevision!==captured.policyRevision||page.generation!==captured.generation||page.orderRevision!==captured.orderRevision||drop&&drop.generation!==captured.generation)throw libraryError('stale_generation');
      const identities=reorderedRotationCategories(page.entries,entry.id,drop?{target:drop.target,after:drop.after}:{direction});if(!identities)return;
      const stored=this.order.write(page.collection,identities,page.orderRevision);valid();
      this.page={...page,orderRevision:this.order.revision(page.collection),entries:this.order.project(page.collection,page.entries,this.protectedId)};this.focusId=entry.id;this.draw();
      const editor=this.library.rotation;if(editor?.navigation?.loaded&&editor.navigation.collection===page.collection)editor.applyCategoryOrder();
      this.q('[data-category-status]').textContent=stored?'':ROTATION_LABELS.CategoryOrderSessionOnly;
    });
  }
}
