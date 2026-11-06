import {readRotationCategoryOrder} from './rotation-category-order.js';
import {scheduleId} from './schedule-panel.js';
import {UI_LABELS,ROTATION_LABELS} from './board-labels.js';

const owners=new WeakMap();
// One naming/creation owner for the rail, save picker and drop-to-create.
// Creating a category never adopts a definition or queues a subsequent write.
export class RotationCategoryCreation{
  constructor(editor){this.editor=editor;}
  name(parent=null){
    const editor=this.editor,review=editor.draftReview,dialog=review.dialog(UI_LABELS.AddLibraryCategoryHeading),label=document.createElement('label'),input=document.createElement('input'),error=document.createElement('p'),footer=document.createElement('footer'),cancel=review.button(UI_LABELS.Cancel),save=review.button(UI_LABELS.AddLibraryCategory,'Primary');
    label.textContent=UI_LABELS.CategoryName;input.maxLength=80;label.append(input);error.className='text-error';error.setAttribute('role','alert');cancel.dataset.close='';footer.append(cancel,save);dialog.append(label,error,footer);
    return new Promise(resolve=>{let done=false;const finish=value=>{if(done)return;done=true;editor.reviewDialogs?.delete(dialog);if(editor.reviewDialog===dialog)editor.reviewDialog=parent?.open?parent:null;dialog.close();dialog.remove();input.value='';resolve(value);};cancel.onclick=()=>finish(null);save.onclick=()=>{try{finish(editor.owner.names.normalize(input.value));}catch{error.textContent=ROTATION_LABELS.RotationNameRequired;input.focus();}};input.onkeydown=event=>{if(event.key==='Enter'&&!event.isComposing&&!event.repeat){event.preventDefault();save.click();}};dialog.oncancel=event=>{event.preventDefault();finish(null);};dialog.onclose=()=>finish(null);editor.reviewDialog=dialog;review.show(dialog,input);});
  }
  async create(check,{parent=null,prompt=()=>this.name(parent)}={}){
    const editor=this.editor,before=await readRotationCategoryOrder(editor.owner.client,check);check();
    const root=before.entries.find(row=>row.parent===null),name=await prompt();check();if(name===null)return null;
    const fresh=await readRotationCategoryOrder(editor.owner.client,check);check();
    const current=fresh.entries.find(row=>row.parent===null);
    if(before.collection!==fresh.collection||before.policyRevision!==fresh.policyRevision||current?.id!==root.id||current.revision!==root.revision)throw new Error('Rotation category changed.');
    const identity=scheduleId(),normalized=editor.owner.names.normalize(name),result=await editor.owner.client.mutate('rotation_add_category',{identity,name:normalized,parent:root.id},{expectedGeneration:fresh.generation,expectedCollection:fresh.collection,expectedPolicyRevision:fresh.policyRevision});check();
    if(result.status!=='committed')return null;
    if(result.references?.length!==1||result.references[0].id!==identity)throw new Error('Category creation was not confirmed.');
    const page=await readRotationCategoryOrder(editor.owner.client,check);check();
    const category=page.entries.find(row=>row.id===identity);
    if(page.collection!==fresh.collection||page.policyRevision!==fresh.policyRevision||!category||category.parent!==root.id||category.name!==normalized||category.revision!==result.references[0].revision)throw new Error('Created category changed.');
    return {...page,category};
  }
}
export function rotationCategoryCreation(editor){let owner=owners.get(editor);if(!owner){owner=new RotationCategoryCreation(editor);owners.set(editor,owner);}return owner;}
