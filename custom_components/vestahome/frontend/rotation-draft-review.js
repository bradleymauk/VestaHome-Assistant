import {ROTATION_LABELS,UI_LABELS} from './board-labels.js';
import {buttonFamily} from './button-families.js';
import {dialogChrome,savedFeedback,syncDialogChrome,confirmDialogOnEnter} from './dialog-chrome.js';
import {rotationCategoryOptions,rotationMetadataPages} from './rotation-metadata.js';
import {rotationMetadataChange,writeRotation} from './rotation-commands.js';
import {RotationCarousel} from './rotation-components.js';
import {validateRotation} from './rotation-definition.js';
import {createUuid} from './original-checkpoint.js';
import {rotationCategoryCreation} from './rotation-category-creation.js';
import {installCategoryAddOption} from './library-layout.js';

// Transient decisions only. The editor owns the draft and the existing writer
// owns authority, exact revisions and uncertain outcomes; closing never replays.
const definitionIdentity=definition=>[definition.frequency_minutes,definition.duration_minutes,
  definition.entries.map(({id,board,message,transition})=>[id,board,message.bits,
    transition===null?null:[transition.strategy,transition.step_interval_ms,transition.step_size]])];
const matchesPolicy=(scope,policy)=>scope.collection===policy?.collection&&scope.policyRevision===policy.policy_revision;
const requestPolicy=scope=>({collection:scope.collection,policy_revision:scope.policyRevision});
const changed=()=>new Error('Rotation Library changed.');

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
  async readReviewedDefinition(row,scope,check){
    const editor=this.editor;
    const reply=await editor.request('rotation_get',{identity:row.id,preview_revision:row.revision,policy_revision:scope.policyRevision},requestPolicy(scope),check);check();
    const value=reply?.entry;
    if(reply?.policy_revision!==scope.policyRevision||value?.id!==row.id||value.revision!==row.revision||value.trashed!==false||value.can_edit!==true)throw changed();
    validateRotation(value.definition,editor.owner.workspace.values,editor.product);
    return value.definition;
  }
  async readSaveCategories(check){
    const editor=this.editor,{navigation,owner}=editor;
    const client=editor.client??owner.client,policy=await client.ownedPolicy(false,check);check();
    const scope={collection:policy.collection,policyRevision:policy.policy_revision,generation:policy.generation};
    if(navigation?.loaded&&navigation.collection&&navigation.policyRevision){
      if(!matchesPolicy(navigation,policy))throw changed();
      if(navigation.generation===scope.generation)return {...scope,entries:navigation.categories};
    }
    const request=(op,args)=>editor.request(op,args,policy,check);
    const page=await rotationMetadataPages(request,check,'rotation_categories');
    const closing=await client.ownedPolicy(false,check);check();
    if(page.generation!==scope.generation||closing.generation!==scope.generation||!matchesPolicy(scope,closing))throw changed();
    return {...scope,entries:page.entries};
  }
  async readSaveCollision(name,original,scope,check){
    const editor=this.editor;
    const result=await editor.request('rotation_find_name',{name,editing:original?.id??null,revision:original?.revision??null,
      generation:scope.generation,policy_revision:scope.policyRevision},requestPolicy(scope),check);check();
    if(result?.generation!==scope.generation||result.policy_revision!==scope.policyRevision
      ||typeof result.blocked!=='boolean'||!Object.hasOwn(result,'entry')||result.blocked&&result.entry!==null)throw changed();
    if(result.blocked)return result;
    const row=result.entry;
    if(row!==null&&(row.kind!=='rotation'||typeof row.id!=='string'||row.id===original?.id||typeof row.category_id!=='string'
      ||typeof row.private!=='boolean'||typeof row.revision!=='string'||!/^([1-9][0-9]*)$/.test(row.revision)||row.trashed!==false||row.can_edit!==true
      ||editor.owner.names.key(row.name)!==editor.owner.names.key(name)))throw changed();
    return result;
  }
  async save(check,{refresh=false}={}){
    const editor=this.editor,snapshot=editor.draftSnapshot(),saved=editor.saved,copy=editor.copyMetadata;
    // A linked clean draft already represents the reviewed revision. Only
    // content saves and collision reviews need to materialize its definition.
    const clean=saved&&snapshot===editor.cleanDraft;
    const checkDraft=()=>{
      check();
      if(editor.draftSnapshot()!==snapshot||editor.saved!==saved||editor.copyMetadata!==copy)throw new Error('Rotation draft changed.');
    };
    let categories=await this.readSaveCategories(check);check();
    const original=saved?await editor.request('rotation_metadata',{identity:saved.id},requestPolicy(categories),check):null;check();
    if(saved&&(editor.saved!==saved||original?.id!==saved.id||original.revision!==saved.revision
      ||original.trashed!==false||original.can_edit!==true||typeof original.private!=='boolean'))throw changed();
    const dialog=this.dialog(ROTATION_LABELS.SaveRotationHeading),nameLabel=document.createElement('label'),name=document.createElement('input'),categoryLabel=document.createElement('label'),category=document.createElement('select'),error=document.createElement('p'),footer=document.createElement('footer'),cancel=this.button(UI_LABELS.Cancel),save=this.button(UI_LABELS.Save,'Primary');
    name.maxLength=80;name.setAttribute('aria-label',ROTATION_LABELS.RotationName);nameLabel.textContent=ROTATION_LABELS.RotationName;nameLabel.append(name);
    category.setAttribute('aria-label',UI_LABELS.Category);categoryLabel.textContent=UI_LABELS.Category;categoryLabel.append(category);
    const options=rows=>{const values=rotationCategoryOptions(rows),navigation=editor.navigation;return navigation?.order?navigation.order.project(categories.collection,values,rows.find(row=>row.parent===null)?.id):values;};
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
          check();const created=await rotationCategoryCreation(editor).create(check,{parent:dialog,snapshot:categories});check();if(done)return;
          if(editor.draftSnapshot()!==snapshot)throw new Error('Rotation draft changed.');
          if(created){
            categories=created;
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
          check();if(editor.draftSnapshot()!==snapshot)throw new Error('Rotation draft changed.');
          const collision=await this.readSaveCollision(normalized,original,categories,check);
          if(collision.blocked){error.textContent=ROTATION_LABELS.RotationNameUnavailable;lock(false);name.focus();return;}
          const target=collision.entry;let previous;
          if(target){
            previous=await this.readReviewedDefinition(target,categories,check);
            const approved=await this.decision(ROTATION_LABELS.OverwriteRotationHeading,target.name+'\n'+UI_LABELS.OverwriteRecoveryHelp,
              [[UI_LABELS.Cancel,'cancel'],[UI_LABELS.Overwrite,'overwrite','Primary']],previous);check();editor.reviewDialog=dialog;
            if(approved!=='overwrite'){lock(false);name.focus();return;}
            const fresh=(await this.readSaveCollision(normalized,original,categories,check)).entry;
            if(fresh?.id!==target.id||fresh.revision!==target.revision||fresh.category_id!==target.category_id||fresh.name!==target.name||fresh.private!==target.private)throw changed();
          }
          checkDraft();
          const args={identity:target?.id??original?.id??createUuid(),revision:target?.revision??original?.revision??'0',
            name:target?.name??normalized,category_id:target?.category_id??category.value};
          if(!target&&!categories.entries.some(row=>row.id===category.value))throw new Error('Rotation category changed.');
          const edit=original&&!target?rotationMetadataChange(original,args.name,args.category_id):null;
          let metadata=clean?edit:null,expectedArchive;
          const definition=metadata?null:structuredClone(editor.definition());
          if(!metadata&&args.revision!=='0'){
            previous??=await this.readReviewedDefinition(original,categories,check);
            expectedArchive=JSON.stringify(definitionIdentity(previous))!==JSON.stringify(definitionIdentity(definition));
            if(!expectedArchive)metadata=edit;
          }
          checkDraft();
          const privacy=original?.private===true||target?.private===true||copy?.private===true;
          const change=metadata??{command:'rotation_save',args:{...args,private:privacy,
            ...(copy&&args.revision==='0'?{tags:[...copy.tags]}:{}),definition}};
          editor.committingSaveDialog=dialog;
          const result=await writeRotation(editor.client??editor.owner.client,categories,checkDraft,change,
            {...(!metadata?{expectedArchive}:{}),...(refresh?{requestDelta:true}:{})});checkDraft();
          if(result.status!=='committed'){finish(false);return;}
          const [receipt]=result.references;
          if(!receipt||receipt.id!==args.identity||result.references.length>2||metadata&&(
            result.references.length!==1||receipt.revision!==String(BigInt(args.revision)+1n)))throw new Error('Rotation save not confirmed.');
          let projected=false;
          try{
            editor.copyMetadata=null;
            editor.saved={id:args.identity,revision:receipt.revision,category_id:args.category_id,
              private:privacy};
            editor.host.querySelector('[data-rotation-name]').value=args.name;
            const savedCategory=editor.host.querySelector('[data-rotation-category]');
            savedCategory.replaceChildren?.(...options(categories.entries).map(row=>new Option(row.label,row.id)));
            savedCategory.value=args.category_id;editor.markDraftClean();
            if(refresh)projected=await editor.applyRotationSaveReceipt(result,{categories,args,archive:expectedArchive,prior:metadata?original:null},check);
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
