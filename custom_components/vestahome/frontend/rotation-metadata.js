import {ROTATION_LABELS} from './board-labels.js';
export const rotationCategoryDisplayName=row=>row.parent===null?ROTATION_LABELS.DefaultCategory:row.name;
export const rotationDisplayCategories=rows=>rows.map(row=>row.parent===null?{...row,name:rotationCategoryDisplayName(row)}:row);
// Metadata only: definitions remain point reads. Every page belongs to one
// captured generation; never adopt a partial tree after a concurrent edit.
export async function rotationMetadataPages(request,check,op,args={}){
  const validId=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
  const entries=[],ids=new Set();let cursor=null,generation=null,scope=null;
  do{
    check();const page=await request(op,{...args,limit:100,cursor});check();
    if(page?.format!==1||typeof page.generation!=='string'||!/^(0|[1-9][0-9]{0,18})$/.test(page.generation)||BigInt(page.generation)>=2n**63n||!Array.isArray(page.entries)||page.entries.length>100||generation!==null&&page.generation!==generation)throw new Error('Rotation Library changed.');
    generation=page.generation;
    for(const row of page.entries){if(!validId(row.id)||ids.has(row.id)||cursor&&row.id<=cursor.last)throw new Error('Rotation Library changed.');ids.add(row.id);entries.push(row);}
    const next=page.next;
    if(next!==null){if(!next||!page.entries.length||next.generation!==generation||!validId(next.collection)||typeof next.scope!=='string'||next.last!==page.entries.at(-1).id||cursor&&(next.collection!==cursor.collection||next.scope!==scope||next.last<=cursor.last))throw new Error('Rotation Library changed.');scope=next.scope;}
    cursor=next;
  }while(cursor!==null);
  return {entries,generation};
}

export function rotationCategoryOptions(categories){
  const byId=new Map(categories.map(row=>[row.id,row]));
  if(byId.size!==categories.length)throw new Error('Rotation category tree changed.');
  return categories.map(row=>{
    const names=[],seen=new Set();let current=row;
    while(current){if(seen.has(current.id)||typeof current.name!=='string'||!current.name.length)throw new Error('Rotation category tree changed.');seen.add(current.id);names.unshift(rotationCategoryDisplayName(current));if(current.parent!==null&&!byId.has(current.parent))throw new Error('Rotation category tree changed.');current=current.parent===null?null:byId.get(current.parent);}
    return {id:row.id,label:names.join(' / ')};
  }).sort((a,b)=>a.label.localeCompare(b.label)||a.id.localeCompare(b.id));
}
