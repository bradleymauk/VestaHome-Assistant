import {LibraryClient,libraryError} from './library-client.js';

const request=(op,fields)=>({version:3,product:'Note',op,...fields});

export class NoteLibrary {
  constructor(host,values,display,savedId){
    this.host=host;this.display=display;this.savedId=savedId;this.epoch=0;
    this.client=new LibraryClient(values,'Note');
    this.client.confirmOwnedChange=({command,arguments:args})=>globalThis.confirm?.(command==='purge_selected'
      ?`Permanently delete the ${args.identities.length} selected Note boards? This cannot be undone.`
      :'Confirm this Library change?')===true;
    host.innerHTML='<aside><label>Category<select data-note-category></select></label><div data-note-drop-targets hidden aria-label="Move to category"></div></aside><div><p role="status"></p><input data-note-name maxlength="80" aria-label="Saved Note name"><button data-note-save>Save draft</button><div data-note-rows></div><button data-note-selected disabled>Delete selected</button><button data-note-purge hidden disabled>Delete permanently</button><button data-note-next hidden>More</button><div data-note-preview role="img" aria-label="Note preview"></div><button data-note-refresh>Refresh</button><button data-note-outcome hidden>Check original outcome</button><button data-note-review hidden>Acknowledge current Library review</button></div>';
    this.find('[data-note-refresh]').onclick=()=>this.refresh(this.view);
    this.find('[data-note-category]').onchange=()=>this.refresh(this.view,this.find('[data-note-category]').value);
    this.find('[data-note-next]').onclick=()=>this.refresh(this.view,this.category,this.cursor);
    this.find('[data-note-save]').onclick=()=>{
      const name=this.find('[data-note-name]').value.trim();
      if(name&&this.draft&&this.pageGeneration&&this.view!=='deleted')
        return this.change('create',{name,category_id:this.category||this.savedId,message:this.draft()},this.pageGeneration);
    };
    this.find('[data-note-outcome]').onclick=()=>this.change('reconcile');
    this.find('[data-note-review]').onclick=()=>this.acknowledgeOriginal();
    this.find('[data-note-selected]').onclick=()=>this.changeSelection(this.view==='deleted'?'restore_selected':'delete_selected');
    this.find('[data-note-purge]').onclick=()=>this.changeSelection('purge_selected');
  }
  find(selector){return this.host.querySelector(selector);}
  connect(hass,draft){
    if(this.user!==hass?.user?.id){this.client.pending=null;this.missingOriginal=null;}
    this.user=hass?.user?.id;this.client.connect(hass);this.draft=draft;
  }
  close(){this.epoch++;this.endDrag();this.client.cancelReads();this.draft=null;}
  retire(){this.close();this.client.disconnect();}
  current(epoch){if(epoch!==this.epoch||this.host.hidden)throw libraryError('library_session_changed');}
  status(text){this.find('[role="status"]').textContent=text;}
  async refresh(view,category='',cursor=null,recover=true){
    this.endDrag();
    const epoch=++this.epoch;this.view=view;this.category=category;this.pageGeneration=null;this.reviewPage=null;
    this.find('[data-note-review]').hidden=true;
    this.selected=new Set();this.rename=null;
    this.find('[data-note-purge]').hidden=view!=='deleted';
    this.find('[data-note-selected]').textContent=view==='deleted'?'Restore selected':'Delete selected';
    this.updateSelectionActions();
    this.clearPreview();
    this.rowNodes=new Map();
    this.find('[data-note-rows]').replaceChildren();
    this.find('[data-note-next]').hidden=true;
    this.find('[data-note-save]').disabled=true;
    this.find('[data-note-drop-targets]').replaceChildren();
    try{
      await this.client.waitForIdle();this.current(epoch);
      await this.client.statusWhenIdle(()=>this.current(epoch));this.current(epoch);
      const policy=await this.client.ownedPolicy();this.current(epoch);
      const categories=await this.client.transport('request',request('categories'));this.current(epoch);
      const trashed=view==='deleted';
      const rows=await this.client.transport('request',request('items',{
        trashed,category_id:category||null,cursor,limit:32
      }));this.current(epoch);
      if(categories?.product!=='Note'||rows?.product!=='Note'||categories.generation!==rows.generation
        ||policy.generation!==rows.generation||categories.policy_revision!==rows.policy_revision
        ||categories.policy_revision!==undefined&&categories.policy_revision!==policy.policy_revision)
        throw libraryError('stale_generation');
      this.cursor=rows.next_cursor;this.pageGeneration=rows.generation;
      this.completePage=!cursor&&!rows.next_cursor&&!categories.next_cursor&&categories.policy_revision!==undefined;
      this.reviewPage={collection:policy.collection,generation:policy.generation,
        revision:policy.policy_revision,connection:this.client.generation};
      this.renderCategories(categories);
      const host=this.find('[data-note-rows]');
      for(const row of rows.entries)host.append(this.renderRow(row,epoch));
      this.find('[data-note-next]').hidden=!this.cursor;
      this.find('[data-note-save]').disabled=trashed||!this.draft||this.client.unresolved;
      this.find('[data-note-outcome]').hidden=!this.client.unresolved;
      this.updateReviewAction();
      this.status(rows.entries.length?'':trashed?'No deleted Note boards':'No saved Note boards');
    }catch(error){
      if(epoch!==this.epoch)return;
      if(error.code==='stale_generation'&&recover)return this.refresh(view,category,null,false);
      this.status(error.code==='unsupported_connected_library'?'Note Library storage is unavailable.':'Could not load Note Library. Try Refresh.');
    }
  }
  renderCategories(categories){
    const select=this.find('[data-note-category]'),count=this.view==='deleted'?'deleted':'active';
    select.replaceChildren(new Option('All categories ('+categories.counts[count]+')',''),
      ...categories.entries.map(row=>new Option(row.name+' ('+row[count+'_count']+')',row.id)));
    select.value=this.category;
    const targets=this.find('[data-note-drop-targets]');
    targets.replaceChildren(...categories.entries.map(category=>{
      const target=document.createElement('button');
      target.type='button';target.textContent=category.name;
      const accepts=()=>this.drag&&this.canEdit(this.drag.epoch)&&this.drag.row.category_id!==category.id;
      target.ondragover=event=>{
        if(!accepts())return;
        event.preventDefault();
        event.dataTransfer.dropEffect='move';
      };
      target.ondrop=event=>{
        if(!accepts())return;
        event.preventDefault();
        const {row}=this.drag;
        this.endDrag();
        return this.change('move',{identity:row.id,revision:row.revision,category_id:category.id},this.pageGeneration);
      };
      return target;
    }));
  }
  canEdit(epoch){
    return epoch===this.epoch&&!this.host.hidden&&this.view==='saved'&&!!this.reviewPage&&
      !this.changing&&!this.client.unresolved;
  }
  endDrag(){
    this.drag=null;
    this.find('[data-note-drop-targets]').hidden=true;
  }
  renameRow(item,row,epoch){
    if(!this.canEdit(epoch)||this.rename)return;
    const editor=document.createElement('form'),name=document.createElement('input');
    const cancel=document.createElement('button'),save=document.createElement('button');
    name.value=row.name;name.maxLength=80;name.required=true;name.setAttribute('aria-label','Note name');
    cancel.type='button';cancel.textContent='cancel';save.type='submit';save.textContent='save';
    const original=[...item.children];
    const reset=()=>{
      this.rename=null;item.replaceChildren(...original);item.draggable=true;
      original.at(-1)?.focus();
    };
    cancel.onclick=reset;
    editor.onkeydown=event=>{
      if(event.key!=='Escape'||event.isComposing)return;
      event.preventDefault();event.stopPropagation();reset();
    };
    editor.onsubmit=async event=>{
      event.preventDefault();
      const next=name.value.trim();
      if(!this.canEdit(epoch)||!next)return;
      reset();
      if(next===row.name)return;
      await this.change('rename',{identity:row.id,revision:row.revision,name:next},this.pageGeneration);
      const root=this.host.getRootNode?.(),document=this.host.ownerDocument;
      const focused=root?.activeElement||document?.activeElement;
      if(this.epoch===epoch+1&&!this.host.hidden&&this.view==='saved'&&
          (!focused||focused===document?.body||focused===root?.host||focused===original.at(-1)))
        this.rowNodes.get(row.id)?.querySelector('[data-note-rename]')?.focus();
    };
    this.rename=reset;item.draggable=false;
    editor.append(name,cancel,save);item.replaceChildren(editor);name.focus();name.select?.();
  }
  renderRow(row,epoch){
    const trashed=this.view==='deleted';
    const item=document.createElement('div'),preview=document.createElement('button'),action=document.createElement('button');
    preview.textContent=row.name;preview.onclick=()=>this.preview(row,epoch);
    action.textContent=trashed?'Restore':'Delete';
    action.disabled=this.client.unresolved;
    action.onclick=()=>{
      if(epoch===this.epoch)return this.change(trashed?'restore':'delete',{identity:row.id,revision:row.revision},this.pageGeneration);
    };
    const selectRow=document.createElement('input');
    selectRow.type='checkbox';selectRow.setAttribute('aria-label',`Select ${row.name}`);
    selectRow.disabled=this.client.unresolved;
    selectRow.onchange=()=>{
      if(epoch!==this.epoch)return;
      if(selectRow.checked)this.selected.add(row.id);
      else this.selected.delete(row.id);
      this.updateSelectionActions();
    };
    item.append(preview,action,selectRow);
    if(this.view==='saved'){
      const rename=document.createElement('button');
      rename.type='button';rename.textContent='rename';rename.setAttribute('data-note-rename','');
      rename.disabled=this.client.unresolved;
      rename.onclick=()=>this.renameRow(item,row,epoch);
      item.append(rename);
      item.draggable=!this.client.unresolved;
      item.ondragstart=event=>{
        if(!this.canEdit(epoch)||this.rename||!event.dataTransfer){event.preventDefault();return;}
        this.drag={row,epoch};
        event.dataTransfer.clearData?.();
        event.dataTransfer.effectAllowed='move';
        event.dataTransfer.setData('application/x-vestahome-saved-records','internal');
        this.find('[data-note-drop-targets]').hidden=false;
      };
      item.ondragend=()=>this.endDrag();
    }
    this.rowNodes.set(row.id,item);
    return item;
  }
  clearPreview(){
    this.previewIdentity=null;this.previewTicket=null;
    this.find('[data-note-preview]').replaceChildren();
  }
  async preview(row,epoch){
    this.previewIdentity=row.id;
    const ticket=this.previewTicket={};
    try{
      const item=await this.client.transport('request',request('get',{identity:row.id}));
      this.current(epoch);
      if(ticket!==this.previewTicket)return;
      const bits=item?.message?.bits;
      if(item?.device_type!=='Note'||item.id!==row.id||item.revision!==row.revision||
        item.message?.version!==1||item.message.rows!==3||item.message.columns!==15||
        !Array.isArray(bits)||bits.length!==3||bits.some(line=>!Array.isArray(line)||line.length!==15||
          line.some(bit=>bit==='Degree'||!this.client.values.has(bit))))throw libraryError('invalid_library_response');
      const cells=bits.flat().map(bit=>{
        const cell=document.createElement('span');cell.className='cell';cell.dataset.color=bit;
        cell.textContent=bit==='Heart'?'♥':this.display[bit]||'';return cell;
      });
      this.find('[data-note-preview]').replaceChildren(...cells);
    }catch{if(epoch===this.epoch&&ticket===this.previewTicket)this.status('Could not load Note preview. Try Refresh.');}
  }
  async applyCommittedChange(command,args,result,page,epoch){
    if(command==='rename'||command==='move')return false;
    const created=command==='create';
    if(!this.completePage||!this.pageGeneration||result.status!=='committed'||
      BigInt(result.generation)!==BigInt(page.generation)+1n||created&&this.rowNodes.size>=32)return false;
    const removed=created?[]:args.identities??[args.identity];
    if(removed.some(identity=>!this.rowNodes.has(identity)))return false;
    const matches=value=>value?.product==='Note'&&value.generation===result.generation&&value.policy_revision===page.revision;
    const categories=await this.client.transport('request',request('categories'));this.current(epoch);
    if(!matches(categories)||categories.next_cursor)return false;
    let added;
    if(created){
      const latest=await this.client.transport('request',request('items',{
        trashed:false,category_id:this.category||null,limit:1,
      }));this.current(epoch);
      added=latest?.entries?.[0];
      const reference=result.references[0];
      if(!matches(latest)||latest.entries.length!==1||added?.id!==reference.id||
        added.revision!==reference.revision||this.rowNodes.has(added.id))return false;
    }
    const count=this.view==='deleted'?'deleted':'active';
    const visible=this.category?categories.entries.find(row=>row.id===this.category)?.[count+'_count']:categories.counts[count];
    if(visible!==String(this.rowNodes.size+(created?1:-removed.length)))return false;
    if(page.connection!==this.client.generation)return false;
    const host=this.find('[data-note-rows]');
    for(const identity of removed){
      this.rowNodes.get(identity).remove();
      this.rowNodes.delete(identity);this.selected.delete(identity);
      if(this.previewIdentity===identity)this.clearPreview();
    }
    if(added)host.prepend(this.renderRow(added,epoch));
    this.renderCategories(categories);
    this.pageGeneration=result.generation;
    this.reviewPage={...page,generation:result.generation};
    this.status(this.rowNodes.size?'':this.view==='deleted'?'No deleted Note boards':'No saved Note boards');
    return true;
  }
  updateSelectionActions(){
    const disabled=this.changing||this.client.unresolved||this.selected.size===0;
    this.find('[data-note-selected]').disabled=disabled;
    this.find('[data-note-purge]').disabled=disabled||this.view!=='deleted';
  }
  changeSelection(command){
    if(!this.pageGeneration||this.selected.size===0||command==='purge_selected'&&this.view!=='deleted')return;
    return this.change(command,{identities:[...this.selected],generation:this.pageGeneration},this.pageGeneration);
  }
  updateReviewAction(){
    this.find('[data-note-review]').hidden=!(this.reviewPage&&this.missingOriginal
      &&this.missingOriginal===this.client.pending&&this.missingOriginal.phase==='unknown');
  }
  async acknowledgeOriginal(){
    const pending=this.missingOriginal,page=this.reviewPage,epoch=this.epoch;
    if(this.changing||!page||!pending||pending!==this.client.pending||pending.phase!=='unknown')return;
    if(globalThis.confirm?.('I reviewed the current Library. This does not establish whether the original change was committed.')!==true)return;
    this.changing=true;
    try{
      const original=await this.client.reconcile();
      this.current(epoch);
      if(original.status==='pending')await this.client.ownedWriter.acknowledge({...page,pending});
      this.current(epoch);
      this.missingOriginal=null;
      await this.refresh(this.view,this.category);
    }catch(error){
      if(epoch===this.epoch){
        if(error.code==='stale_generation')await this.refresh(this.view,this.category);
        this.status('Review the latest Library before acknowledging the previous change.');
      }
    }finally{this.changing=false;}
  }
  async change(command,args,expectedGeneration){
    if(this.changing||command!=='reconcile'&&this.client.unresolved)return;
    this.endDrag();
    const page=this.reviewPage;
    this.changing=true;
    this.updateSelectionActions();
    const epoch=this.epoch;
    try{
      if(command!=='reconcile'&&(!page||page.connection!==this.client.generation))
        throw libraryError('library_session_changed');
      const result=command==='reconcile'?await this.client.reconcile():await this.client.mutate(command,args,{
        expectedGeneration,expectedCollection:page.collection,expectedPolicyRevision:page.revision,
        checkCurrent:()=>this.current(epoch),
      });
      this.current(epoch);
      if(result.status==='pending'){
        this.missingOriginal=this.client.pending;
        await this.refresh(this.view,this.category);
        if(this.reviewPage)this.status('The original outcome is unavailable. Review the current Library before acknowledging.');
        return;
      }
      this.missingOriginal=null;
      if(command==='reconcile'||!await this.applyCommittedChange(command,args,result,page,epoch))
        await this.refresh(this.view,this.category);
    }catch(error){
      if(epoch===this.epoch){
        if(error.code==='owned_cancelled')return;
        if((error.code==='stale_generation'||error.code==='library_session_changed')&&!this.client.unresolved){
          await this.refresh(this.view,this.category);
          if(this.reviewPage)this.status('The Library changed. Review the current rows and try again.');
          return;
        }
        this.find('[data-note-outcome]').hidden=!this.client.unresolved;
        this.status(this.client.unresolved?'Check the original outcome before making another change.':'Could not change the Note Library. Try Refresh.');
      }
    }finally{this.changing=false;this.updateSelectionActions();}
  }
}
