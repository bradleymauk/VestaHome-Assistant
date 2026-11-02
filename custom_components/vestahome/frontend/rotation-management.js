import {ROTATION_LABELS} from './board-labels.js';
import {dialogChrome} from './dialog-chrome.js';

// Metadata selection borrows the editor's guarded writer. It never hydrates a
// trashed definition or grants source/publication authority.
export class RotationManagement{
  constructor(editor,host){
    this.editor=editor;
    host.insertAdjacentHTML('beforeend',`<label class="inline-check"><input type="checkbox" data-rotation-trash>${ROTATION_LABELS.ShowDeletedRotations}</label><button type="button" data-rotation-restore>${ROTATION_LABELS.RestoreRotation}</button><button type="button" data-rotation-purge class="danger">${ROTATION_LABELS.PurgeRotation}</button><label>${ROTATION_LABELS.RotationCategoryName}<input data-rotation-folder-name maxlength="80"></label><label>${ROTATION_LABELS.RotationCategoryParent}<select data-rotation-folder-parent aria-label="${ROTATION_LABELS.RotationCategoryParent}"></select></label><button type="button" data-rotation-folder-save>${ROTATION_LABELS.SaveRotationCategory}</button><button type="button" data-rotation-folder-remove>${ROTATION_LABELS.RemoveRotationCategory}</button>`);
    this.q=selector=>host.querySelector(selector);
    this.q('[data-rotation-trash]').onchange=()=>{if(editor.owner.working||editor.owner.client.unresolved)return;editor.showDeleted=this.q('[data-rotation-trash]').checked;editor.savedSelect.value='';editor.run(check=>editor.refreshRotations(check));};
    this.q('[data-rotation-restore]').onclick=()=>this.lifecycle('restore');this.q('[data-rotation-purge]').onclick=()=>this.lifecycle('purge');
    this.q('[data-rotation-folder-save]').onclick=()=>this.folder(false);this.q('[data-rotation-folder-remove]').onclick=()=>this.folder(true);
  }
  update(categories,items){
    this.categories=categories;this.items=items;
    this.q('[data-rotation-folder-parent]').replaceChildren(...this.editor.navigation.options.map(row=>new Option(row.label,row.id)));
    this.selectCategory();
  }
  selectCategory(){
    const row=this.categories?.find(row=>row.id===this.editor.navigation.selected);
    this.q('[data-rotation-folder-name]').value=row?.name||'';this.q('[data-rotation-folder-parent]').value=row?.parent||'';this.sync();
  }
  sync(){
    const editor=this.editor,busy=editor.owner.working||editor.owner.client.unresolved,row=this.items?.find(row=>row.id===editor.savedSelect.value),category=this.categories?.find(row=>row.id===editor.navigation.selected);
    for(const input of [this.q('[data-rotation-trash]'),this.q('[data-rotation-folder-name]'),this.q('[data-rotation-folder-parent]')])input.disabled=busy;
    for(const action of ['restore','purge'])this.q('[data-rotation-'+action+']').disabled=busy||!editor.showDeleted||!row;
    for(const action of ['save','remove'])this.q('[data-rotation-folder-'+action+']').disabled=busy||!category?.parent;
    if(!category?.parent){this.q('[data-rotation-folder-name]').disabled=true;this.q('[data-rotation-folder-parent]').disabled=true;}
  }
  async lifecycle(command){
    const editor=this.editor,row=this.items?.find(row=>row.id===editor.savedSelect.value);
    if(!row||!editor.showDeleted||editor.owner.working||editor.owner.client.unresolved)return;
    await editor.run(async check=>{
      if(command==='purge'&&!await this.confirmPurge(row.name))return;check();
      const result=await editor.owner.client.mutate('rotation_'+command,{identity:row.id,revision:row.revision});check();
      if(result.status==='committed'){if(editor.saved?.id===row.id)editor.resetDraft(true);await editor.refreshSources(check);}
    });
  }
  async folder(remove){
    const editor=this.editor,row=this.categories?.find(row=>row.id===editor.navigation.selected);
    if(!row?.parent||editor.owner.working||editor.owner.client.unresolved)return;
    const args={identity:row.id,revision:row.revision};
    if(!remove)Object.assign(args,{name:this.q('[data-rotation-folder-name]').value.trim(),parent:this.q('[data-rotation-folder-parent]').value});
    await editor.run(async check=>{await editor.owner.client.mutate(remove?'rotation_delete_category':'rotation_update_category',args);check();await editor.refreshSources(check);});
  }
  confirmPurge(name){
    const editor=this.editor,dialog=document.createElement('dialog'),help=document.createElement('p'),footer=document.createElement('footer'),cancel=document.createElement('button'),approve=document.createElement('button');
    help.textContent='Permanently delete '+name+'? Saved content cannot be restored. Publication History is retained.';
    cancel.textContent='cancel';approve.textContent=ROTATION_LABELS.PurgeRotation;approve.className='danger';footer.append(cancel,approve);dialog.append(help,footer);editor.owner.workspace.shadowRoot.append(dialog);dialogChrome(dialog);dialog.showModal();
    return new Promise(resolve=>{let done=false;const finish=value=>{if(done)return;done=true;dialog.close();dialog.remove();if(editor.reviewDialog===dialog)editor.reviewDialog=null;resolve(value);};editor.reviewDialog=dialog;cancel.onclick=()=>finish(false);approve.onclick=()=>finish(true);dialog.oncancel=event=>{event.preventDefault();finish(false);};dialog.onclose=()=>finish(false);});
  }
  clear(){this.categories=[];this.items=[];this.q('[data-rotation-folder-name]').value='';this.q('[data-rotation-folder-parent]').replaceChildren();}
}
