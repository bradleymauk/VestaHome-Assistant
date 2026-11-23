import {readRotationCategoryOrder} from './rotation-category-order.js';
import {scheduleId} from './schedule-panel.js';
import {UI_LABELS,ROTATION_LABELS} from './board-labels.js';

const owners=new WeakMap();

function verifiedCategory(result,base,identity,name,parent){
  const delta=result.delta,category=delta?.rotation_category;
  if(delta?.format!==1||Object.keys(delta).length!==8||delta.collection!==base.collection||delta.policy_revision!==base.policyRevision
    ||delta.base_generation!==base.generation||delta.generation!==result.generation
    ||result.generation!==String(BigInt(base.generation)+1n)
    ||!Array.isArray(delta.entries)||delta.entries.length!==0||delta.category_order!==null
    ||!category||Object.keys(category).length!==4||category.id!==identity||category.name!==name
    ||category.parent!==parent||category.revision!=='1'||base.entries.some(row=>row.id===identity))return null;
  return category;
}

// One naming/creation owner for the rail, save picker and drop-to-create.
// Creating a category never adopts a definition or queues a subsequent write.
export class RotationCategoryCreation{
  constructor(editor){this.editor=editor;}
  name(parent=null){
    const editor=this.editor,review=editor.draftReview,dialog=review.dialog(UI_LABELS.AddLibraryCategoryHeading),label=document.createElement('label'),input=document.createElement('input'),error=document.createElement('p'),footer=document.createElement('footer'),cancel=review.button(UI_LABELS.Cancel),save=review.button(UI_LABELS.AddLibraryCategory,'Primary');
    label.textContent=UI_LABELS.CategoryName;input.maxLength=80;label.append(input);error.className='text-error';error.setAttribute('role','alert');cancel.dataset.close='';footer.append(cancel,save);dialog.append(label,error,footer);
    return new Promise(resolve=>{let done=false;const finish=value=>{if(done)return;done=true;editor.reviewDialogs?.delete(dialog);if(editor.reviewDialog===dialog)editor.reviewDialog=parent?.open?parent:null;dialog.close();dialog.remove();input.value='';resolve(value);};cancel.onclick=()=>finish(null);save.onclick=()=>{try{finish(editor.owner.names.normalize(input.value));}catch{error.textContent=ROTATION_LABELS.RotationNameRequired;input.focus();}};input.onkeydown=event=>{if(event.key==='Enter'&&!event.isComposing&&!event.repeat){event.preventDefault();save.click();}};dialog.oncancel=event=>{event.preventDefault();finish(null);};dialog.onclose=()=>finish(null);editor.reviewDialog=dialog;review.show(dialog,input);});
  }
  async create(check,{parent=null,prompt=()=>this.name(parent),snapshot=null}={}){
    const editor=this.editor,before=snapshot??await readRotationCategoryOrder(editor.owner.client,check);check();
    const roots=before.entries.filter(row=>row.parent===null);
    if(roots.length!==1)throw new Error('Rotation category changed.');
    const root=roots[0],name=await prompt();check();if(name===null)return null;
    const fresh=await readRotationCategoryOrder(editor.owner.client,check);check();
    const current=fresh.entries.find(row=>row.parent===null);
    if(before.collection!==fresh.collection||before.policyRevision!==fresh.policyRevision||current?.id!==root.id||current.revision!==root.revision)throw new Error('Rotation category changed.');
    const client=editor.owner.client,identity=scheduleId(),normalized=editor.owner.names.normalize(name);
    const result=await client.mutate('rotation_add_category',{identity,name:normalized,parent:root.id},
      {expectedGeneration:fresh.generation,expectedCollection:fresh.collection,expectedPolicyRevision:fresh.policyRevision,requestDelta:true});check();
    if(result.status!=='committed')return null;
    if(result.affected!=='1'||result.references?.length!==0)throw new Error('Category creation was not confirmed.');
    const projected=verifiedCategory(result,fresh,identity,normalized,root.id);
    if(projected){
      const live=await client.ownedPolicy();check();
      if(live.collection===fresh.collection&&live.policy_revision===fresh.policyRevision&&live.generation===result.generation){
        return {...fresh,entries:[...fresh.entries,projected],generation:result.generation,category:projected,verifiedBaseGeneration:fresh.generation};
      }
    }
    const page=await readRotationCategoryOrder(client,check);check();
    const category=page.entries.find(row=>row.id===identity);
    if(page.collection!==fresh.collection||page.policyRevision!==fresh.policyRevision||!category||category.parent!==root.id||category.name!==normalized||category.revision!=='1')throw new Error('Created category changed.');
    return {...page,category};
  }
}
export function rotationCategoryCreation(editor){let owner=owners.get(editor);if(!owner){owner=new RotationCategoryCreation(editor);owners.set(editor,owner);}return owner;}
