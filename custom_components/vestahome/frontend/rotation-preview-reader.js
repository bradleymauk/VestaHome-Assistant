import {validateRotation} from './rotation-definition.js';

export const ROTATION_PREVIEW_BATCH_SIZE=20;

// Cached and newly read previews must belong to the same authorized row.
export function matchesRotationPreview(value,row,trashed=false){
  return value?.id===row.id&&value.revision===row.revision&&value.category_id===row.category_id
    &&value.trashed===trashed&&value.can_edit===row.can_edit;
}
export function validateRotationPreview(value,row,values,product,stale,trashed=false){
  if(!matchesRotationPreview(value,row,trashed))throw stale();
  validateRotation(value.definition,values,product);
}

// Each result is admitted against a row revision and policy in one read.
// A changed member is skipped so the rest of the visible window can paint.
export async function readVisibleRotationPreviews(request,policyRevision,entries,check,validate,paint,stale){
  let changed=false;
  for(const row of entries){
    check();
    const reply=await request('rotation_get',{identity:row.id,preview_revision:row.revision,policy_revision:policyRevision,presentation:true});check();
    if(reply?.policy_revision!==policyRevision||!Object.hasOwn(reply,'entry'))throw stale();
    if(reply.entry===null){changed=true;paint(row,null);continue;}
    validate(reply.entry,row);validateOccurrencePresentation(reply.entry,stale);
    paint(row,reply.entry);
  }
  return changed;
}

// Read ordered, byte-bounded prefixes. The owner validates each definition
// against its catalog and obtains live policy proof before publishing the page.
export async function readRotationPreviewPage(request,generation,entries,check,validate,stale){
  const payloads=new Map();
  let offset=0;
  while(offset<entries.length){
    check();
    const page=entries.slice(offset,offset+ROTATION_PREVIEW_BATCH_SIZE);
    if(page.length>1){
      const reply=await request('rotation_get_batch',{generation,identities:page.map(row=>row.id),presentation:true});check();
      if(reply?.generation!==generation||!Array.isArray(reply.entries)||reply.entries.length>page.length)throw stale();
      if(reply.entries.length){
        for(const [index,value] of reply.entries.entries()){
          validate(value,page[index]);validateOccurrencePresentation(value,stale);payloads.set(page[index].id,value);
        }
        offset+=reply.entries.length;
        continue;
      }
    }
    const row=entries[offset++],value=await request('rotation_get',{identity:row.id,presentation:true});check();
    validate(value,row);validateOccurrencePresentation(value,stale);payloads.set(row.id,value);
  }
  return payloads;
}

export function validateOccurrencePresentation(value,stale){
  const rows=value.occurrences;if(rows===undefined||rows===null)return;
  if(!Array.isArray(rows)||rows.length!==value.definition.entries.length)throw stale();
  for(const [index,row]of rows.entries()){
    const entry=value.definition.entries[index],saver=row?.last_saver;
    if(!row||row.id!==entry.id||row.board!==entry.board||typeof row.private!=='boolean'||typeof row.synced!=='boolean')throw stale();
    if(row.source_name!==undefined&&(typeof row.source_name!=='string'||!row.source_name.trim()||row.source_name.length>80))throw stale();
    if(saver!=null&&(!saver||typeof saver!=='object'||Array.isArray(saver)||(saver.name!==null&&(typeof saver.name!=='string'||!saver.name.trim()||saver.name.length>80))||(saver.accent!==null&&(typeof saver.accent!=='string'||!/^#[0-9a-fA-F]{6}$/.test(saver.accent)))||typeof saver.saved_utc!=='string'||!Number.isFinite(Date.parse(saver.saved_utc))))throw stale();
  }
}
