import {detachDeletedRotationDraft} from './rotation-draft-refresh.js';
import {permanentRotationDeletePrompt} from './board-labels.js';
import {libraryError} from './library-client.js';
import {VerifiedLibraryBatches} from './library-bulk-actions.js';
import {libraryRecordRotationPolicy} from './library-record-rotation-reader.js';
import {validRotationTarget,verifyRotationTargets,writeRotation} from './rotation-commands.js';

export function rotationRemovalReview(command,rows){
  if(command==='restore')return undefined;
  const help=command==='delete'?'Move the selected rotations to Deleted?':permanentRotationDeletePrompt(rows.length);
  return {names:rows.map(row=>row.name),help};
}

export async function verifyRotationSelection(records,scope,remaining,command,check,policyVerified=false){
  const {catalog,scope:admitted}=records,client=records.client??records.owner.client;
  if(!policyVerified)await libraryRecordRotationPolicy(client,scope,check);
  if(records.catalog!==catalog||records.scope!==admitted)throw libraryError('owned_cancelled');
  const rows=new Map((catalog?.entries||[]).map(row=>[row.id,row]));
  const reuse=catalog?.scope===admitted&&admitted?.collection===scope.collection
    &&admitted.policyRevision===scope.policyRevision&&admitted.generation===scope.generation
    &&rows.size===catalog.entries.length&&remaining.every(row=>validRotationTarget(rows.get(row.id),command!=='delete'));
  await verifyRotationTargets(client,scope,remaining,command,check,reuse?rows:null);
  if(!reuse)await libraryRecordRotationPolicy(client,scope,check);
}

export function rotationLifecycleBatches(records,command,check,{firstVerified,settle}){
  const client=records.client??records.owner.client;
  return new VerifiedLibraryBatches(client,{
    check,command:'rotation_'+command+'_selected',reviewed:command!=='restore',
    validate:(scope,remaining,current,first)=>first&&firstVerified?undefined
      :verifyRotationSelection(records,scope,remaining,command,current),
    write:(batch,scope)=>writeRotationLifecycle(client,command,batch,scope,check),
    settle:(batch,result,...rest)=>{
      if(command==='delete')settleRotationDeletion(records.owner.rotation,batch,result);
      return settle(batch,result,...rest);
    },
  });
}

// Browse consumes a single-record receipt. Saved and Deleted consume a
// selection receipt. Both fence dispatch to the reviewed scope.
function writeRotationLifecycle(client,command,rows,scope,check,{single=false}={}){
  const targets=rows.map(row=>({identity:row.id,revision:row.revision}));
  return writeRotation(client,scope,check,{
    command:'rotation_'+command+(single?'':'_selected'),args:single?targets[0]:{targets},
  },command==='purge'?{removalDelta:true}:{requestDelta:true});
}

export function settleRecoveredRotationDeletion(editor,client,result,check){
  const pending=client.pending,original=pending?.descriptor;
  if(!editor?.saved||editor.client&&editor.client!==client||pending?.phase!=='committed'||pending.outcome!==result)return;
  const args=original?.arguments;
  const targets=original?.command==='rotation_delete'?[args]:original?.command==='rotation_delete_selected'?args?.targets:null;
  // Reopened checkpoints may only know the receipt expectation. Never infer
  // a draft link from a count or a nearby revision.
  if(targets?.length&&targets.every(row=>row?.identity&&row.revision)){
    check();
    settleRotationDeletion(editor,targets.map(row=>({id:row.identity,revision:row.revision})),result);
  }
}

function settleRotationDeletion(editor,rows,result){
  if(result?.status!=='committed')return false;
  detachDeletedRotationDraft(editor,rows);
  return true;
}

export async function deleteSavedRotation(editor,row,scope,check){
  const client=editor.client??editor.owner.client;
  const result=await writeRotationLifecycle(client,'delete',[row],scope,check,{single:true});
  check();
  return settleRotationDeletion(editor,[row],result)?result:null;
}
