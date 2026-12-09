import {libraryError} from './library-client.js';

// The existing writer admits each exact target and retains its original.
// Both products advance the batch from the same verified receipt sequence.
export async function commitLibraryMoves(entries,destination,generation,{check,write,publish,yieldAfter}){
  for(const entry of entries){
    check();
    if(entry.category_id===destination)continue;
    const result=await write(entry,generation);
    check();
    if(result?.status!=='committed'||result.affected!==null||!result.references?.length||result.references.length>2||
      result.references[0].id!==entry.id||result.references[0].revision!==String(BigInt(entry.revision)+1n)||
      result.generation!==String(BigInt(generation)+1n))throw libraryError('library_action_pending');
    publish(entry,result,generation);
    generation=result.generation;
    if(yieldAfter)await yieldAfter();
  }
}
