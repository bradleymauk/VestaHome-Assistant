import {libraryRecordRotationMetadata,libraryRecordRotationPolicy,sortLibraryRotationRecords} from './library-record-rotation-reader.js';
import {captureBoardPage} from './library-move-projection.js';
import {advanceRotationWindow} from './rotation-metadata.js';

const fields=new Set(['format','collection','base_generation','generation','policy_revision','entries','category_order','rotations','definition_unchanged']);
const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
const follows=(next,prior)=>counter(next)&&counter(prior)&&BigInt(next)===BigInt(prior)+1n;
const same=(left,right)=>JSON.stringify(left)===JSON.stringify(right);

// The writer has already settled the operation. Only the optional single-command
// projection is under review here. Bulk receipts use affected counts instead.
function receiptRows(result,base,categories,count,deleting=false){
  const {delta,references}=result;
  if(!delta||delta.format!==1||delta.category_order!==null||!Array.isArray(delta.entries)||delta.entries.length
    ||Object.keys(delta).some(key=>!fields.has(key))||delta.collection!==base.collection
    ||delta.policy_revision!==base.policyRevision||delta.base_generation!==base.generation
    ||delta.generation!==result.generation||!follows(delta.generation,base.generation)
    ||result.affected!==null||!Array.isArray(references)||references.length!==count
    ||!Array.isArray(delta.rotations)||delta.rotations.length!==count)return null;
  for(const [index,row] of delta.rotations.entries()){
    const reference=references[index],trashed=deleting||index===1;
    try{libraryRecordRotationMetadata(row,trashed);}catch{return null;}
    if(row.kind!=='rotation'||!reference||row.id!==reference.id||row.revision!==reference.revision
      ||!categories.some(category=>category.id===row.category_id)
      ||typeof row.private!=='boolean'||row.ownership?.private!==row.private||typeof row.available!=='boolean'
      ||Object.hasOwn(row,'definition')||Object.hasOwn(row,'occurrences')
      ||(trashed?row.available||!row.deleted_utc:row.deleted_utc!==null))return null;
  }
  return delta.rotations;
}

export function committedRotationMetadata(result,base,categories,prior,destination,name=prior.name){
  const deleting=destination===null;
  const row=receiptRows(result,base,categories,1,deleting)?.[0];
  if(!row||row.id!==prior.id||!follows(row.revision,prior.revision)
    ||row.category_id!==(destination??prior.category_id)||row.name!==name||row.private!==prior.private
    ||row.created_utc!==prior.created_utc||!same(row.ownership,prior.ownership)||!same(row.tags,prior.tags)
    ||(deleting?Object.hasOwn(result.delta,'definition_unchanged'):result.delta.definition_unchanged!==true||!row.can_edit))return null;
  return row;
}

function committedSave(result,nav,saved,args,archive){
  const rows=receiptRows(result,nav,nav.categories,archive?2:1);
  if(!rows)return null;
  const [row,deleted]=rows,prior=nav.items.find(item=>item.id===args.identity);
  if(row.id!==args.identity||row.id!==saved?.id||row.revision!==saved.revision||!follows(row.revision,args.revision)
    ||row.category_id!==args.category_id||row.category_id!==saved.category_id||row.name!==args.name
    ||row.private!==saved.private||prior?.revision!==(args.revision==='0'?undefined:args.revision)
    ||(prior&&!archive?result.delta.definition_unchanged!==true:Object.hasOwn(result.delta,'definition_unchanged')))return null;
  if(prior&&(prior.private&&!row.private||row.created_utc!==prior.created_utc||!same(row.tags,prior.tags)
    ||!same(row.ownership,{...prior.ownership,private:row.private})))return null;
  if(deleted&&(!prior||deleted.id===row.id||deleted.revision!=='1'||nav.items.some(item=>item.id===deleted.id)
    ||deleted.category_id!==prior.category_id||deleted.name!==prior.name||deleted.private!==prior.private
    ||deleted.created_utc!==prior.created_utc||!same(deleted.ownership,prior.ownership)||!same(deleted.tags,prior.tags)))return null;
  return row;
}

export async function rotationReceiptPolicy(client,scope,check){
  try{return await libraryRecordRotationPolicy(client,scope,check);}
  catch(error){
    check();
    if(['stale_page','connected_unauthorized'].includes(error.code))return null;
    throw error;
  }
}

export async function adoptEditorRotationReceipt(editor,result,review,check){
  check();
  const {owner,navigation:nav,saved,sourceNavigationRevision}=editor;
  const {items,categories,window,selected,collection,policyRevision,generation}=nav;
  const {args,target,destination,name,archive}=review;
  if(!nav.loaded||!Array.isArray(items)||!Array.isArray(categories)||args&&window)return false;
  const prior=target&&items.find(item=>item.id===target.id);
  if(target&&(!prior||prior.revision!==target.revision||target.category_id!==undefined&&target.category_id!==prior.category_id))return false;
  const row=args?committedSave(result,nav,saved,args,archive)
    :committedRotationMetadata(result,nav,categories,prior,destination,name);
  if(!row)return false;
  const advance=captureBoardPage(owner,{collection,policyRevision,generation},{gallery:true});
  if(!advance)return false;
  const nextWindow=args?null:advanceRotationWindow(window,result.generation,[prior],destination);
  const next=args?sortLibraryRotationRecords([...items.filter(item=>item.id!==row.id),row],false)
    :row.trashed||nextWindow?.category&&nextWindow.category!==destination
      ?items.filter(item=>item.id!==row.id):items.map(item=>item.id===row.id?row:item);
  const client=editor.client??owner.client,selection=editor.savedSelect.value;
  const scope={collection,policyRevision,generation:result.generation};
  const policy=await rotationReceiptPolicy(client,scope,check);
  if(!policy)return false;
  if((editor.client??owner.client)!==client||editor.navigation!==nav||!nav.loaded||nav.items!==items
    ||nav.categories!==categories||nav.window!==window||nav.selected!==selected||nav.collection!==collection
    ||nav.policyRevision!==policyRevision||nav.generation!==generation||editor.saved!==saved
    ||editor.sourceNavigationRevision!==sourceNavigationRevision||editor.savedSelect.value!==selection
    ||!advance(result.generation))return false;
  nav.moveFloors=policy.moveFloors;
  if(prior)editor.browser.adoptMetadataChange(prior,row,result.delta);
  nav.update(categories,next,{...scope,window:nextWindow});
  if(args){editor.applyCategoryOrder(false);editor.render();}
  if(editor.rotationsNav.open){
    const queue=owner.carouselMutations;
    const deferBackfill=Boolean(prior&&!row.trashed&&queue?.active?.type==='rotation'&&queue.active.action==='move'&&queue.pending.length);
    await editor.browser.read(check,{reset:false,retainVerified:Boolean(prior),deferBackfill});
  }
  return true;
}
