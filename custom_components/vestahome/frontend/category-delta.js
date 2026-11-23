import {rotationCategoryOptions} from './rotation-metadata.js';

const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
const next=value=>counter(value)&&BigInt(value)<2n**63n-1n?String(BigInt(value)+1n):null;
const exact=(row,keys)=>row&&typeof row==='object'&&!Array.isArray(row)&&Object.keys(row).length===keys.length&&keys.every(key=>Object.hasOwn(row,key));
const fields=['format','collection','base_generation','generation','policy_revision','entries','category_order'];

export function categoryDelta(result,scope,extra=null){
  const delta=result?.delta;
  if(result?.status!=='committed'||!exact(delta,extra?[...fields,extra]:fields)||delta.format!==1
    ||delta.collection!==scope.collection||delta.policy_revision!==scope.policyRevision||delta.base_generation!==scope.generation
    ||delta.generation!==result.generation||delta.generation!==next(scope.generation)
    ||!Array.isArray(delta.entries)||delta.entries.length||!Array.isArray(result.references))return null;
  return delta;
}

export function boardCategoryProjection(result,scope,categories,command,args){
  const rename=command==='rename_category',delta=categoryDelta(result,scope,rename?'category':null);
  if(!delta||result.affected!==null)return null;
  if(rename){
    const index=categories.findIndex(row=>row.id===args.identity),prior=categories[index],row=delta.category,[reference]=result.references;
    if(!prior||prior.revision!==args.revision||!exact(row,['id','name','revision','position'])||row.id!==prior.id
      ||row.name!==args.name||row.revision!==next(prior.revision)||row.position!==index||delta.category_order!==null
      ||result.references.length!==1||reference.id!==row.id||reference.revision!==row.revision)return null;
    return categories.map(item=>item===prior?{...item,name:row.name,revision:row.revision}:item);
  }
  const order=delta.category_order,byId=new Map(categories.map(row=>[row.id,row]));
  if(result.references.length||byId.size!==categories.length||!Array.isArray(order)
    ||order.length!==categories.length||order.length!==args.identities.length||new Set(order).size!==order.length
    ||order.some((id,index)=>id!==args.identities[index]||!byId.has(id)))return null;
  return order.map(id=>byId.get(id));
}

export function rotationCategoryProjection(result,scope,categories,items,command,args){
  const remove=command==='rotation_delete_category',delta=categoryDelta(result,scope,remove?'rotation_category_counts':'rotation_category');
  const prior=categories.find(row=>row.id===args.identity);
  if(!delta||delta.category_order!==null||result.affected!=='1'||result.references.length||!prior?.parent||prior.revision!==args.revision)return null;
  let revisedCategories,revisedItems=items,moved=[];
  if(remove){
    const counts=delta.rotation_category_counts,children=categories.filter(row=>row.parent===prior.id),members=items.filter(row=>row.category_id===prior.id);
    if(!exact(counts,['folders','rotations'])||counts.folders!==children.length||counts.rotations!==members.length
      ||children.length+members.length>32||[...children,...members].some(row=>next(row.revision)===null))return null;
    revisedCategories=categories.filter(row=>row!==prior).map(row=>row.parent===prior.id?{...row,parent:prior.parent,revision:next(row.revision)}:row);
    revisedItems=items.map(row=>{if(row.category_id!==prior.id)return row;const changed={...row,category_id:prior.parent,revision:next(row.revision)};moved.push([row,changed]);return changed;});
  }else{
    const row=delta.rotation_category;
    if(!exact(row,['id','name','revision','parent'])||row.id!==prior.id||row.name!==args.name||row.parent!==args.parent||row.revision!==next(prior.revision))return null;
    revisedCategories=categories.map(item=>item===prior?row:item);
  }
  try{rotationCategoryOptions(revisedCategories);}catch{return null;}
  return {categories:revisedCategories,items:revisedItems,moved};
}
