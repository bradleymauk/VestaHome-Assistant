// Synthetic, memory-only Library prototype. Never imported by the installed HA UI.
// The fake adapter is replaceable; it is not a durable repository or a backend oracle.
import { validateMessage } from './editor.js';

function fail(code) {const error=new Error(code);error.code=code;throw error;}
export class ReviewNames {
  constructor(rules) {this.rules=rules;this.spaces=new Set(rules.trimCodePoints);this.upper=new Map(rules.ordinalUpperPairs);}
  normalize(value) {
    if(typeof value!=='string')fail('invalid_library_name');
    const chars=[...value];while(chars.length&&this.spaces.has(chars[0].codePointAt(0)))chars.shift();while(chars.length&&this.spaces.has(chars.at(-1).codePointAt(0)))chars.pop();
    const name=chars.join('');
    if(!name.length||name.length>this.rules.maximumUtf16Units||chars.some(char=>{const point=char.codePointAt(0);return point>=0xd800&&point<=0xdfff;}))fail('invalid_library_name');
    return name;
  }
  key(value) {return [...this.normalize(value)].map(char=>String.fromCodePoint(this.upper.get(char.codePointAt(0))??char.codePointAt(0))).join('');}
  restored(value,occupied) {
    const name=this.normalize(value);if(!occupied.has(this.key(name)))return name;
    for(let count=1;count<=occupied.size+1;count++) {
      const suffix=` (restored ${count})`;let base='';for(const char of name){if(base.length+char.length+suffix.length>this.rules.maximumUtf16Units)break;base+=char;}
      const candidate=base+suffix;if(!occupied.has(this.key(candidate)))return candidate;
    }
    fail('invalid_library_name');
  }
}

export class ReviewLibrary {
  constructor(metadata) {this.names=new ReviewNames(metadata.library_names);this.values=new Set(metadata.logical_values);this.savedId=metadata.library_names.savedCategoryId;this.categories=[{id:this.savedId,name:'Saved'}];this.records=new Map();this.markers=new Set();this.sequence=0;}
  id() {return `00000000-0000-4000-8000-${(++this.sequence).toString(16).padStart(12,'0')}`;}
  list(trashed=false) {return [...this.records.values()].filter(item=>item.trashed===trashed).reverse().map(item=>structuredClone(item));}
  get(id,revision,trashed=false) {const item=this.records.get(id);if(!item||item.revision!==revision||item.trashed!==trashed)fail('stale_revision');return structuredClone(item);}
  matches(name) {return this.list().filter(item=>this.names.key(item.name)===this.names.key(name));}
  category(name) {
    name=this.names.normalize(name);if(this.categories.some(item=>this.names.key(item.name)===this.names.key(name)))fail('duplicate_category');
    const category={id:this.id(),name};this.categories.splice(this.categories.length-1,0,category);return category;
  }
  create(name,categoryId,message) {
    name=this.names.normalize(name);validateMessage(message,this.values);
    if(!this.categories.some(category=>category.id===categoryId))fail('category_missing');if(this.matches(name).length)fail('duplicate_name');
    const item={id:this.id(),name,categoryId,message:structuredClone(message),revision:1,trashed:false};this.records.set(item.id,item);return structuredClone(item);
  }
  overwrite(id,revision,message) {
    const item=this.get(id,revision);validateMessage(message,this.values);
    const backup={...structuredClone(item),id:this.id(),revision:1,trashed:true};
    const replacement={...item,message:structuredClone(message),revision:item.revision+1};
    this.records.set(backup.id,backup);this.records.set(item.id,replacement);return structuredClone(replacement);
  }
  delete(id,revision) {const item=this.get(id,revision);item.trashed=true;item.revision++;this.records.set(id,item);return structuredClone(item);}
  restore(id,revision) {
    const item=this.get(id,revision,true),occupied=new Set(this.list().map(active=>this.names.key(active.name)));
    item.name=this.names.restored(item.name,occupied);item.trashed=false;item.revision++;this.records.set(id,item);return structuredClone(item);
  }
  purge(id,revision) {this.get(id,revision,true);this.records.delete(id);this.markers.add(id);}
}

const HELP='Temporary demo Library. All saved items are lost on page reload. Nothing is sent to HA or a board.';
const ERRORS={invalid_library_name:'Enter a name containing 1–80 UTF-16 units after trimming.',duplicate_name:'That name already exists for this board type.',duplicate_category:'That category name already exists.',stale_revision:'The item changed. Select it again before continuing.',category_missing:'That category is no longer available.',draft_changed:'The draft changed. Cancel and open Save again.'};

export class ReviewLibraryPanel {
  constructor(workspace,metadata,renderBoard) {
    this.workspace=workspace;this.metadata=metadata;this.renderBoard=renderBoard;this.model=new ReviewLibrary(metadata);this.selected=null;this.undo=[];
    const root=workspace.shadowRoot;
    const style=document.createElement('style');style.textContent='.library-review{width:min(960px,calc(100% - 40px));max-width:960px;max-height:90vh;overflow:auto}.library-review .library-layout{display:grid;grid-template-columns:160px minmax(0,1fr);gap:16px}.library-review .library-layout.flat{grid-template-columns:minmax(0,1fr)}.library-review nav{display:grid;align-content:start;gap:6px}.library-review .library-cards{display:flex;gap:10px;overflow:auto;min-height:120px;padding:8px}.library-review .library-cards button{display:grid;min-width:210px;max-width:240px;color:var(--primary-text-color);border:1px solid var(--divider-color)}.library-review .library-cards.flat-list{display:grid}.library-review .flat-list button{display:flex;max-width:none;justify-content:start}.library-review .flat-list .board{width:180px}.library-review button[aria-pressed="true"]{outline:2px solid var(--primary-color);outline-offset:-2px}.library-review .board{width:100%}.library-review .library-detail{margin-top:20px;min-height:160px}.library-review footer,.library-review .tabs{display:flex;gap:8px;flex-wrap:wrap;justify-content:end;margin-top:16px}.library-review header{padding:0;background:none;justify-content:space-between}.library-review input{width:100%}.library-review .temporary{color:var(--secondary-text-color);font-size:12px}';root.append(style);
    this.openButton=root.querySelector('[data-library]');this.saveButton=root.querySelector('[data-save-board]');this.openButton.disabled=this.saveButton.disabled=false;this.openButton.title=this.saveButton.title=HELP;
    const settings=root.querySelector('[data-settings]');settings.removeAttribute('href');settings.setAttribute('aria-disabled','true');settings.setAttribute('tabindex','-1');settings.title='Configuration is unavailable in the temporary demo.';
    this.save=this.dialog('Save board',`<label>Name<input data-name-input maxlength="80" aria-label="Saved board name"></label><label>Category<select data-save-category aria-label="Save category"></select></label><p data-error role="alert" class="error"></p><footer><button data-cancel>Cancel</button><button data-save class="primary">Save</button></footer>`);
    this.overwrite=this.dialog('Overwrite existing board',`<h3 data-existing-name></h3><div class="board" data-existing></div><p>The previous version will remain recoverable in Deleted.</p><footer><button data-cancel>Cancel</button><button data-overwrite class="primary">Overwrite</button></footer>`);
    this.library=this.dialog('Library',`<div class="tabs"><button data-view="graphics">Graphics</button><button data-view="saved">Saved</button><button data-view="deleted">Deleted</button></div><div class="library-layout"><nav data-categories aria-label="Library categories"></nav><div><div class="library-cards" data-items></div><p data-empty></p><div class="library-detail"><div class="board" data-detail></div><p class="muted">Preview</p></div></div></div><label>New category<input data-category-input aria-label="New category name" maxlength="80"></label><button data-add-category>Add category</button><p data-error role="alert" class="error"></p><p data-status role="status"></p><footer><button data-delete>Delete</button><button data-restore>Restore</button><button data-purge>Delete permanently</button><button data-close>Close</button><button data-load class="primary">use in playground</button></footer>`);
    this.purge=this.dialog('Delete permanently?',`<p>The selected demo item cannot be recovered after this deletion.</p><footer><button data-cancel>Cancel</button><button data-confirm>Delete permanently</button></footer>`);
    this.wire();
    workspace.addEventListener('vestahome-workspace-detached',()=>this.reset());
  }
  dialog(title,body) {
    const dialog=document.createElement('dialog');dialog.className='library-review';dialog.setAttribute('aria-label',title);dialog.innerHTML='<h2></h2><p class="temporary"></p>'+body;dialog.querySelector('h2').textContent=title;dialog.querySelector('.temporary').textContent=HELP;this.workspace.shadowRoot.append(dialog);return dialog;
  }
  error(dialog,error) {dialog.querySelector('[data-error]').textContent=ERRORS[error.code]||'The demo action could not complete. Nothing was sent.';}
  board(element,message) {this.renderBoard(element,message.bits.flat(),this.metadata.display);element.setAttribute('role','img');element.setAttribute('aria-label',element.getAttribute('aria-label').replace('Last observed board.','Saved board preview.'));}
  validName(input,button) {try{this.model.names.normalize(input.value);button.disabled=false;}catch{button.disabled=true;}button.title=button.disabled?'Enter a valid name first.':'';}
  currentCapture() {if(this.workspace.draft.revision!==this.capture.revision)fail('draft_changed');}
  wire() {
    const name=this.save.querySelector('[data-name-input]'),saveAction=this.save.querySelector('[data-save]');
    this.saveButton.onclick=()=>{
      this.workspace.stopPreview();this.workspace.update();this.capture={revision:this.workspace.draft.revision,message:structuredClone(this.workspace.draft.message())};
      name.value='';this.save.querySelector('[data-error]').textContent='';
      const categories=this.save.querySelector('[data-save-category]');categories.replaceChildren(...this.model.categories.map(category=>new Option(category.name,category.id)));categories.value=this.model.savedId;
      this.validName(name,saveAction);this.save.showModal();name.focus();
    };
    name.oninput=()=>{this.save.querySelector('[data-error]').textContent='';this.validName(name,saveAction);};
    this.save.querySelector('[data-cancel]').onclick=()=>this.save.close();
    this.save.onclose=()=>{if(this.save.open)return;this.capture=null;name.value='';if(this.workspace.isConnected)this.saveButton.focus();};
    saveAction.onclick=()=>{try{
      this.currentCapture();const matches=this.model.matches(name.value);if(matches.length>1)fail('stale_revision');
      if(matches.length){this.target=matches[0];this.overwrite.querySelector('[data-existing-name]').textContent=this.target.name+' · '+this.model.categories.find(category=>category.id===this.target.categoryId).name;this.board(this.overwrite.querySelector('[data-existing]'),this.target.message);this.overwrite.showModal();this.overwrite.querySelector('[data-cancel]').focus();}
      else{this.model.create(name.value,this.save.querySelector('[data-save-category]').value,this.capture.message);this.save.close();}
    }catch(error){this.error(this.save,error);}};
    this.overwrite.querySelector('[data-cancel]').onclick=()=>this.overwrite.close();this.overwrite.onclose=()=>{if(this.overwrite.open)return;this.target=null;this.overwrite.querySelector('[data-existing]').replaceChildren();this.overwrite.querySelector('[data-existing-name]').textContent='';if(this.save.open)name.focus();};
    this.overwrite.querySelector('[data-overwrite]').onclick=()=>{try{this.currentCapture();this.model.overwrite(this.target.id,this.target.revision,this.capture.message);this.overwrite.close();this.save.close();}catch(error){this.overwrite.close();this.error(this.save,error);}};
    this.openButton.onclick=()=>{this.selected=null;this.undo=[];this.view='graphics';this.categoryId=this.model.savedId;this.loaded=false;this.library.querySelector('[data-category-input]').value='';this.library.querySelector('[data-error]').textContent='';this.library.querySelector('[data-status]').textContent='';this.renderLibrary();this.library.showModal();this.library.querySelector('[data-view]').focus();};
    this.library.onclose=()=>{if(this.library.open)return;this.selected=null;this.undo=[];this.library.querySelector('[data-category-input]').value='';for(const selector of ['[data-items]','[data-detail]','[data-categories]'])this.library.querySelector(selector).replaceChildren();if(this.workspace.isConnected){if(this.loaded)this.workspace.input.focus();else this.openButton.focus();}};
    this.library.querySelector('[data-close]').onclick=()=>this.library.close();
    for(const button of this.library.querySelectorAll('[data-view]'))button.onclick=()=>{this.view=button.dataset.view;this.selected=null;this.renderLibrary();};
    const categoryName=this.library.querySelector('[data-category-input]'),add=this.library.querySelector('[data-add-category]');
    categoryName.oninput=()=>{this.library.querySelector('[data-error]').textContent='';this.validName(categoryName,add);};
    add.onclick=()=>{try{this.categoryId=this.model.category(categoryName.value).id;categoryName.value='';this.selected=null;this.renderLibrary();}catch(error){this.error(this.library,error);}};
    this.library.querySelector('[data-delete]').onclick=()=>this.deleteSelected();
    this.library.querySelector('[data-restore]').onclick=()=>this.act(item=>this.model.restore(item.id,item.revision));
    this.library.querySelector('[data-purge]').onclick=()=>{this.purge.showModal();this.purge.querySelector('[data-cancel]').focus();};
    this.purge.querySelector('[data-cancel]').onclick=()=>this.purge.close();this.purge.onclose=()=>this.library.querySelector('[data-close]').focus();
    this.purge.querySelector('[data-confirm]').onclick=()=>{this.act(item=>this.model.purge(item.id,item.revision));this.purge.close();};
    this.library.querySelector('[data-load]').onclick=()=>{try{const item=this.model.get(this.selected.id,this.selected.revision);validateMessage(item.message,this.workspace.values);this.workspace.edit(()=>this.workspace.draft.load(item.message,this.workspace.values));this.loaded=true;this.library.close();}catch(error){this.error(this.library,error);}};
    this.library.onkeydown=event=>{
      if(event.target.matches('input,textarea,select'))return;
      if(event.key==='Delete'&&this.view!=='deleted'&&this.selected){event.preventDefault();this.deleteSelected();}
      if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='z'){event.preventDefault();const item=this.undo.pop();if(item){try{const restored=this.model.restore(item.id,item.revision);this.library.querySelector('[data-status]').textContent='Restored temporarily: '+restored.name;this.selected=null;this.renderLibrary();}catch(error){this.error(this.library,error);}}}
    };
  }
  reset() {this.loaded=false;this.selected=null;this.undo=[];this.capture=null;this.target=null;for(const dialog of [this.purge,this.overwrite,this.save,this.library]){dialog.close();for(const input of dialog.querySelectorAll('input'))input.value='';for(const error of dialog.querySelectorAll('[data-error],[data-status]'))error.textContent='';}}
  act(operation) {try{this.library.querySelector('[data-error]').textContent='';const item=this.model.get(this.selected.id,this.selected.revision,this.view==='deleted');operation(item);this.selected=null;this.renderLibrary();}catch(error){this.error(this.library,error);}}
  deleteSelected() {this.act(item=>{const deleted=this.model.delete(item.id,item.revision);this.undo.push({id:deleted.id,revision:deleted.revision});if(this.undo.length>5)this.undo.shift();});}
  renderLibrary() {
    const root=this.library,deleted=this.view==='deleted',active=this.workspace.shadowRoot.activeElement,hadFocus=root.contains(active);for(const button of root.querySelectorAll('[data-view]'))button.setAttribute('aria-pressed',String(button.dataset.view===this.view));
    root.querySelector('.library-layout').classList.toggle('flat',this.view!=='graphics');root.querySelector('[data-items]').classList.toggle('flat-list',this.view!=='graphics');
    const nav=root.querySelector('[data-categories]');nav.hidden=this.view!=='graphics';nav.replaceChildren(...this.model.categories.map(category=>{const button=document.createElement('button');button.textContent=category.name+' · '+this.model.list().filter(item=>item.categoryId===category.id).length;button.setAttribute('aria-pressed',String(category.id===this.categoryId));button.onclick=()=>{this.categoryId=category.id;this.selected=null;this.renderLibrary();};return button;}));
    const records=this.model.list(deleted).filter(item=>this.view!=='graphics'||item.categoryId===this.categoryId);
    root.querySelector('[data-items]').replaceChildren(...records.map(item=>{const button=document.createElement('button');button.dataset.item=item.id;button.setAttribute('aria-label',item.name);button.setAttribute('aria-pressed',String(this.selected?.id===item.id));const board=document.createElement('div');board.className='board';this.board(board,item.message);const label=document.createElement('span');label.textContent=item.name+' · '+this.model.categories.find(category=>category.id===item.categoryId).name;button.append(board,label);button.onclick=()=>{this.selected={id:item.id,revision:item.revision};this.renderLibrary();};return button;}));
    root.querySelector('[data-empty]').textContent=records.length?'':deleted?'No deleted demo items.':'No saved demo boards in this view.';
    const detail=root.querySelector('[data-detail]');detail.hidden=!this.selected;if(this.selected)this.board(detail,this.model.get(this.selected.id,this.selected.revision,deleted).message);
    for(const action of ['delete','load','restore','purge']){const button=root.querySelector(`[data-${action}]`);button.hidden=['restore','purge'].includes(action)!==deleted;button.disabled=!this.selected;button.title=this.selected?'':'Select a compatible board first.';}
    this.validName(root.querySelector('[data-category-input]'),root.querySelector('[data-add-category]'));
    if(hadFocus&&(!active.isConnected||active.disabled)){const selected=this.selected?root.querySelector(`[data-item="${this.selected.id}"]`):null;(selected||root.querySelector(`[data-view="${this.view}"]`)).focus();}
  }
}

export function mountReviewLibrary(workspace,metadata,renderer) {
  return new Promise(resolve=>{
    let observer;
    const mount=()=>{if(!workspace.preview)return false;observer?.disconnect();removeEventListener('pagehide',cancel);const panel=new ReviewLibraryPanel(workspace,metadata,renderer);workspace.reviewLibrary=panel;resolve(panel);return true;};
    const cancel=()=>{observer?.disconnect();resolve(null);};
    if(!mount()){observer=new MutationObserver(mount);observer.observe(workspace.shadowRoot,{childList:true,subtree:true});addEventListener('pagehide',cancel,{once:true});}
  });
}
