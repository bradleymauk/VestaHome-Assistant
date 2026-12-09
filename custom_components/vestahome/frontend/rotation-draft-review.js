import {ROTATION_LABELS,UI_LABELS} from './board-labels.js';
import {buttonFamily} from './button-families.js';
import {dialogChrome,savedFeedback,syncDialogChrome,confirmDialogOnEnter} from './dialog-chrome.js';
import {rotationCategoryOptions,rotationMetadataPages} from './rotation-metadata.js';
import {RotationCarousel} from './rotation-components.js';
import {validateRotation} from './rotation-definition.js';
import {createUuid} from './original-checkpoint.js';
import {rotationCategoryCreation} from './rotation-category-creation.js';
import {installCategoryAddOption} from './library-layout.js';

// Transient decisions only. The editor owns the draft and the existing writer
// owns authority, exact revisions and uncertain outcomes; closing never replays.
const noteDefinitionIdentity=definition=>[definition.frequency_minutes,definition.duration_minutes,
  definition.entries.map(entry=>[entry.id,entry.board,entry.message.bits])];

export class RotationDraftReview {
  constructor(editor){this.editor=editor;}
  dialog(title){
    const dialog=document.createElement('dialog'),heading=document.createElement('h2');
    dialog.dataset.compactSave='';dialog.dataset.rotationReview='';heading.textContent=title;heading.id='rotation-review-'+createUuid();dialog.setAttribute('aria-labelledby',heading.id);dialog.append(heading);
    return dialog;
  }
  button(label,family='Secondary'){
    const button=buttonFamily(document.createElement('button'),family);button.type='button';button.textContent=label;
    if(family==='Primary')button.classList.add('primary');return button;
  }
  show(dialog,focus){
    this.editor.reviewDialogs??=new Set();this.editor.reviewDialogs.add(dialog);
    this.editor.owner.workspace.shadowRoot.append(dialog);dialogChrome(dialog);dialog.showModal();focus.focus();
  }
  decision(title,help,choices,preview=null){
    const editor=this.editor,dialog=this.dialog(title),text=document.createElement('p'),footer=document.createElement('footer');
    text.className='rotation-review-help text-primary';text.textContent=help;dialog.append(text,footer);
    if(preview){const cards=document.createElement('div');dialog.dataset.rotationCollision='';footer.before(cards);new RotationCarousel(cards,(host,message)=>editor.owner.board(host,message)).render(preview.entries);}
    return new Promise(resolve=>{
      let done=false;const finish=value=>{if(done)return;done=true;editor.reviewDialogs?.delete(dialog);if(editor.reviewDialog===dialog)editor.reviewDialog=null;dialog.close();dialog.remove();resolve(value);};
      const hasDefault=choices.filter(choice=>choice[1]!=='cancel').length===1;
      for(const [label,value,family,disabled=false] of choices){const button=this.button(label,family);button.disabled=disabled;if(value==='cancel')button.dataset.close='';button.onclick=()=>{if(!button.disabled)finish(value);};footer.append(button);if(value!=='cancel'&&hasDefault)confirmDialogOnEnter(dialog,button);}
      dialog.oncancel=event=>{event.preventDefault();finish('cancel');};dialog.onclose=()=>finish('cancel');editor.reviewDialog=dialog;
      this.show(dialog,footer.querySelector('.primary')||footer.firstElementChild);
    });
  }
  draft(){return this.decision(ROTATION_LABELS.RotationDraftHeading,ROTATION_LABELS.RotationDraftHelp,[[UI_LABELS.Cancel,'cancel'],[UI_LABELS.Save,'save','Secondary',this.editor.entries.length<2],[UI_LABELS.Overwrite,'overwrite','Primary']]);}
  async overwrite(row,check){
    const editor=this.editor,value=await editor.request('rotation_get',{identity:row.id});check();
    if(value.id!==row.id||value.revision!==row.revision||value.trashed||!value.can_edit)throw new Error('Rotation Library changed.');
    validateRotation(value.definition,editor.owner.workspace.values,editor.product);
    return this.decision(ROTATION_LABELS.OverwriteRotationHeading,row.name+'\n'+UI_LABELS.OverwriteRecoveryHelp,[[UI_LABELS.Cancel,'cancel'],[UI_LABELS.Overwrite,'overwrite','Primary']],value.definition);
  }
  async saveMetadata(request,check){
    const editor=this.editor,{navigation,owner}=editor;
    if(navigation?.loaded&&navigation.collection&&navigation.policyRevision){
      const {collection,generation,policyRevision,categories,items}=navigation;
      const policy=await (editor.client??owner.client).ownedPolicy();check();
      if(policy.collection!==collection||policy.policy_revision!==policyRevision)throw new Error('Rotation Library changed.');
      // Navigation holds fully read metadata. The live generation proves that
      // its category tree and collision candidates still describe this save.
      if(policy.generation===generation&&navigation.loaded
        &&navigation.categories===categories&&navigation.items===items){
        return {categories:{entries:categories,generation},items:{entries:items,generation}};
      }
    }
    const categories=await rotationMetadataPages(request,check,'rotation_categories');
    const items=await rotationMetadataPages(request,check,'rotation_items',{tags:[],match_all:false,trashed:false});check();
    if(categories.generation!==items.generation)throw new Error('Rotation Library changed.');
    return {categories,items};
  }
  async save(check,{refresh=false}={}){
    const editor=this.editor,definition=structuredClone(editor.definition()),snapshot=editor.draftSnapshot(),request=(op,args)=>editor.request(op,args);
    let {categories,items}=await this.saveMetadata(request,check);check();
    const original=editor.saved?items.entries.find(row=>row.id===editor.saved.id):null;
    if(editor.saved&&(!original||original.revision!==editor.saved.revision))throw new Error('Rotation Library changed.');
    let categoryScope=editor.navigation?.collection?{expectedCollection:editor.navigation.collection,expectedPolicyRevision:editor.navigation.policyRevision}:{};
    const owner=original?.ownership?.owner_group??null;
    const dialog=this.dialog(ROTATION_LABELS.SaveRotationHeading),nameLabel=document.createElement('label'),name=document.createElement('input'),categoryLabel=document.createElement('label'),category=document.createElement('select'),error=document.createElement('p'),footer=document.createElement('footer'),cancel=this.button(UI_LABELS.Cancel),save=this.button(UI_LABELS.Save,'Primary');
    name.maxLength=80;name.setAttribute('aria-label',ROTATION_LABELS.RotationName);nameLabel.textContent=ROTATION_LABELS.RotationName;nameLabel.append(name);
    category.setAttribute('aria-label',UI_LABELS.Category);categoryLabel.textContent=UI_LABELS.Category;categoryLabel.append(category);
    const options=rows=>{const values=rotationCategoryOptions(rows),navigation=editor.navigation;return navigation?.order&&categoryScope.expectedCollection?navigation.order.project(categoryScope.expectedCollection,values,rows.find(row=>row.parent===null)?.id):values;};
    category.replaceChildren(...options(categories.entries).map(row=>new Option(row.label,row.id)));
    const initial=editor.saved?.category_id||editor.host.querySelector('[data-rotation-category]').value;if(categories.entries.some(row=>row.id===initial))category.value=initial;
    error.className='text-error';error.setAttribute('role','alert');cancel.dataset.close='';footer.append(cancel,save);dialog.append(nameLabel,categoryLabel,error,footer);
    return new Promise((resolve,reject)=>{
      let done=false,busy=false;const finish=(value,failure)=>{if(done)return;done=true;editor.reviewDialogs?.delete(dialog);if(editor.reviewDialog===dialog)editor.reviewDialog=null;dialog.close();dialog.remove();name.value='';failure?reject(failure):resolve(value);};
      const lock=value=>{busy=value;for(const control of [name,category,cancel,save])control.disabled=value;dialog.setAttribute('closedby',value?'none':'closerequest');syncDialogChrome(dialog);};
      cancel.onclick=()=>{if(!busy)finish(false);};dialog.oncancel=event=>{event.preventDefault();if(!busy)finish(false);};dialog.onclose=()=>finish(false);
      const addCategory=async()=>{
        if(busy||done)return;lock(true);error.textContent='';
        try{
          const categorySnapshot=categoryScope.expectedCollection&&categoryScope.expectedPolicyRevision
            ?{entries:categories.entries,collection:categoryScope.expectedCollection,policyRevision:categoryScope.expectedPolicyRevision}:null;
          check();const created=await rotationCategoryCreation(editor).create(check,{parent:dialog,snapshot:categorySnapshot});check();if(done)return;
          if(editor.draftSnapshot()!==snapshot)throw new Error('Rotation draft changed.');
          if(created){
            const canRetainItems=created.verifiedBaseGeneration===items.generation
              &&created.collection===categoryScope.expectedCollection&&created.policyRevision===categoryScope.expectedPolicyRevision;
            const freshItems=canRetainItems?{...items,generation:created.generation}
              :await rotationMetadataPages(request,check,'rotation_items',{tags:[],match_all:false,trashed:false});check();
            if(freshItems.generation!==created.generation||original&&!freshItems.entries.some(row=>row.id===original.id&&row.revision===original.revision))throw new Error('Rotation Library changed.');
            categories={entries:created.entries,generation:created.generation};items=freshItems;categoryScope={expectedCollection:created.collection,expectedPolicyRevision:created.policyRevision};
            category.replaceChildren(...options(categories.entries).map(row=>new Option(row.label,row.id)));category.value=created.category.id;installCategoryAddOption(category,addCategory);
          }else if((editor.client??editor.owner.client).unresolved){finish(false);return;}
          editor.reviewDialog=dialog;lock(false);category.focus();
        }catch(failure){finish(false,failure);}
      };
      installCategoryAddOption(category,addCategory);
      save.onclick=async()=>{
        if(busy||done)return;error.textContent='';let normalized;
        try{normalized=editor.owner.names.normalize(name.value);}catch{error.textContent=ROTATION_LABELS.RotationNameRequired;name.focus();return;}
        lock(true);
        try{
          check();if(editor.draftSnapshot()!==snapshot)throw new Error('Rotation draft changed.');const matches=items.entries.filter(row=>(row.ownership?.owner_group??null)===owner&&editor.owner.names.key(row.name)===editor.owner.names.key(normalized));
          // Linked ownership namespaces may expose equal names. Never guess a
          // destination when metadata cannot identify a unique replacement.
          if(matches.length>1)throw new Error(ROTATION_LABELS.RotationNameAmbiguous);
          const target=matches[0];
          if(target){
            const approved=await this.overwrite(target,check);check();editor.reviewDialog=dialog;
            if(approved!=='overwrite'){lock(false);name.focus();return;}
          }
          if(editor.draftSnapshot()!==snapshot)throw new Error('Rotation draft changed.');const args={identity:target?.id??original?.id??createUuid(),revision:target?.revision??original?.revision??'0',name:target?.name??normalized,category_id:target?.category_id??category.value,private:original?.private===true,definition};
          if(!target&&!categories.entries.some(row=>row.id===category.value))throw new Error('Rotation category changed.');
          let expectedArchive;
          if(editor.note&&args.revision!=='0'){
            const previous=await editor.request('rotation_get',{identity:args.identity});check();
            if(previous?.id!==args.identity||previous.revision!==args.revision)throw new Error('Rotation Library changed.');
            validateRotation(previous.definition,editor.owner.workspace.values,'Note');
            expectedArchive=JSON.stringify(noteDefinitionIdentity(previous.definition))!==JSON.stringify(noteDefinitionIdentity(definition));
          }
          editor.committingSaveDialog=dialog;
          const result=await (editor.client??editor.owner.client).mutate('rotation_save',args,{expectedGeneration:items.generation,...categoryScope,expectedArchive,...(refresh?{requestDelta:true}:{})});check();
          if(result.status!=='committed'){finish(false);return;}
          const [saved]=result.references;
          if(!saved||saved.id!==args.identity||result.references.length>2)throw new Error('Rotation save not confirmed.');
          let projected=false;
          try{
            editor.saved={id:args.identity,revision:saved.revision,category_id:args.category_id};
            editor.host.querySelector('[data-rotation-name]').value=args.name;
            const savedCategory=editor.host.querySelector('[data-rotation-category]');
            savedCategory.replaceChildren?.(...options(categories.entries).map(row=>new Option(row.label,row.id)));
            savedCategory.value=args.category_id;editor.markDraftClean();
            if(refresh)projected=await editor.applySavedRotationDelta(result,{categories,items,categoryScope,args},check);
          }catch{
            // The receipt is verified. Presentation failures can only require a fresh read.
            check();
          }
          await savedFeedback(save);check();finish(refresh?{projected}:true);
        }catch(failure){finish(false,failure);}
        finally{if(editor.committingSaveDialog===dialog)editor.committingSaveDialog=null;}
      };
      dialog.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.isComposing&&!event.repeat&&event.target===name){event.preventDefault();if(!busy)save.click();}});
      editor.reviewDialog=dialog;this.show(dialog,name);
    });
  }
}
