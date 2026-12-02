import {libraryError} from './library-client.js';
import {UI_LABELS as SHARED_UI_LABELS,BOARD_LABELS} from './board-labels.js';
import {buttonFamily} from './button-families.js';
import {refreshInlineCategoryPicker} from './library-layout.js';
const UI_LABELS=Object.freeze({...SHARED_UI_LABELS,...BOARD_LABELS});
const q=(root,selector)=>root.querySelector(selector);

// Owns transient row drafts/DOM/input callbacks. Admission, client reads,
// mutation/original recovery and category creation remain with their owners.
export class LibraryInlineEditors {
  constructor(api) {this.api=api;}
  current(kind,editing) {
    const state=this.api.state();
    return Boolean(editing&&this[kind]===editing&&state.connected&&state.open&&editing.row.isConnected&&editing.epoch===state.epoch&&editing.session===state.session&&(kind!=='saved'||state.view==='saved'));
  }
  assertSaved(editing) {
    if(!this.current('saved',editing))throw libraryError('library_session_changed');
    if(editing.stale)throw libraryError('stale_generation');
  }
  assertCategory(editing) {if(!this.current('category',editing))throw libraryError('library_session_changed');}
  close(kind,restore=true) {
    const editing=this[kind];this[kind]=null;if(!editing)return;
    editing.select?.disposeAreaPicker?.();delete editing.host?.dataset.savedEditing;editing.element.remove();
    if(kind==='category'||editing.hidRow)editing.row.hidden=false;
    editing.input.value='';if(editing.select)editing.select.value='';
    if(restore)this.restoreFocus(editing);
  }
  restoreFocus(editing) {
    const state=this.api.state();
    const target=editing.restoreFocus??editing.row;
    if(target.isConnected&&!target.disabled&&state.connected&&state.open)target.focus();
  }
  createSaved(item,row,kind='board') {
    const element=document.createElement('div');element.className='saved-inline-editor';element.setAttribute('role','group');element.setAttribute('aria-label','Edit saved board');element.dataset.savedEditor='';
    element.innerHTML=`<label><input data-library-name maxlength="80" aria-label="Saved board name"></label><label><select data-category aria-label="${UI_LABELS.CategoryName}"></select></label><div class="saved-edit-actions"><button data-inline-cancel>${UI_LABELS.Cancel}</button><button data-inline-save class="primary">${UI_LABELS.Save}</button></div>`;
    const input=q(element,'[data-library-name]'),select=q(element,'[data-category]'),save=q(element,'[data-inline-save]');input.value=item.name;
    if(kind==='rotation'){element.setAttribute('aria-label','Edit saved rotation');input.setAttribute('aria-label','Saved rotation name');}
    const state=this.api.state();return {element,input,select,save,row,kind,identity:item.id,revision:item.revision,originalName:item.name,originalCategory:item.category_id,generation:state.generation,epoch:state.epoch,session:state.session};
  }
  attachSaved(editing) {
    const current=()=>this.current('saved',editing);
    const changed=()=>{if(current()){if(editing.duplicate){editing.duplicate=false;editing.input.removeAttribute('aria-invalid');delete editing.element.dataset.invalid;}this.api.changed();}};
    editing.input.oninput=changed;
    editing.select.addEventListener?.('change',()=>{if(current())this.api.changed();});
    const cancel=()=>{if(current()&&!this.api.state().working){this.close('saved',false);this.api.changed();this.restoreFocus(editing);}};
    q(editing.element,'[data-inline-cancel]').onclick=cancel;
    editing.element.onkeydown=event=>{if(!['Escape','Enter'].includes(event.key)||event.isComposing||event.keyCode===229||event.repeat||event.ctrlKey||event.metaKey||event.altKey||event.shiftKey||event.key==='Enter'&&event.target!==editing.input)return;event.preventDefault();event.stopPropagation();if(event.key==='Escape')cancel();else if(current()&&!this.api.state().working&&!editing.save.disabled)return this.api.saveSaved();};
    editing.save.onclick=()=>{if(current())return this.api.saveSaved();};
    const host=editing.row.closest?.('[data-record-list-row]')??(editing.kind==='rotation'?editing.row:editing.row.closest?.('[data-saved-row]'));
    if(host){editing.host=host;host.dataset.savedEditing='';host.append(editing.element);}
    else{editing.row.parentElement.insertBefore(editing.element,editing.row.nextSibling);editing.row.hidden=true;editing.hidRow=true;}
    refreshInlineCategoryPicker(editing.select);
    this.api.focus(editing.input);
  }
  openCategory(category,target) {
    const element=document.createElement('div'),input=document.createElement('input'),save=buttonFamily(document.createElement('button'),'Primary'),cancel=buttonFamily(document.createElement('button'),'Secondary');element.className='category-inline-editor';element.dataset.categoryEditor='';element.setAttribute('role','group');element.setAttribute('aria-label','Edit category');input.maxLength=80;input.value=category.name;input.setAttribute('aria-label',UI_LABELS.CategoryName);save.type='button';save.className='primary';save.textContent=UI_LABELS.Save;save.dataset.categoryInlineSave='';save.style.width='auto';cancel.type='button';cancel.textContent=UI_LABELS.Cancel;cancel.dataset.categoryInlineCancel='';
    const state=this.api.state(),editing={row:target.row,element,input,save,identity:category.id,revision:category.revision,epoch:state.epoch,session:state.session};this.category=editing;
    const current=()=>this.current('category',editing);
    input.oninput=()=>{if(current())this.api.changed();};
    input.onkeydown=event=>{if(!['Escape','Enter'].includes(event.key)||event.isComposing||event.keyCode===229||event.repeat)return;event.preventDefault();event.stopPropagation();if(!current()||this.api.state().working)return;if(event.key==='Escape'){this.close('category');this.api.changed();}else if(!save.disabled)this.api.saveCategory();};
    cancel.onclick=()=>{if(current()&&!this.api.state().working){this.close('category');this.api.changed();}};
    save.onclick=()=>{if(current()&&!this.api.state().working)return this.api.saveCategory();};element.append(input,cancel,save);target.row.parentElement.append(element);target.row.hidden=true;target.row.draggable=false;this.api.focus(input);
  }
}
