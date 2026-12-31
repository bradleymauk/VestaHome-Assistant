import {LibraryClient,libraryError} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryRecovery} from '../../custom_components/vestahome/frontend/library-recovery.js';
import {recordNode} from './record-test-dom.mjs';
import {browserUser} from './library-session.mjs';

export const bulkId=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
// Only the authenticated transport and DOM boundary are fake. The metadata
// reader, continuation, LibraryClient and receipt-owning writer are production.
export async function bulkBoardFixture(count,{dropAt=0,action='delete',projection=false,deleteDeltaAfter=null,product=null,admin}={}){
  const collection=bulkId(10000),category=bulkId(10001),state={generation:1,revision:'1',frames:[],executes:0,afterCommit:null,dropAt,receipts:new Map()},client=new LibraryClient(new Set(['Blank']),product);
  const entries=Array.from({length:count+1},(_,i)=>({id:bulkId(i+1),name:'Synthetic board '+i,revision:'1',category_id:category,category_name:'Synthetic category',captured_utc:'2026-11-20T12:00:00.000001Z',deleted_utc:action==='delete'?null:'2026-11-20T12:00:00.000001Z',is_original:false,ownership:{owner_group:null,creator_computer:null,private:false,lineage:bulkId(i+1)},can_delete:action==='delete',can_restore:action!=='delete',can_purge:action!=='delete'}));
  for(const entry of entries)Object.assign(entry,{category_name:'Saved',captured_utc:'2026-11-20T12:00:00.000001Z'});
  if(action==='delete')for(const entry of entries)delete entry.deleted_utc;
  state.entries=entries;let sequence=0;
  client.connect({user:browserUser(admin),connection:{connected:true},async callWS(frame){
    if(frame.action!=='request')return {state:'ready',error:null,catalog:true,connected:true};
    const request=JSON.parse(frame.payload);state.frames.push(request);let result;
    if(request.op==='policy')result={collection,generation:String(state.generation),policy_revision:state.revision,group:null,role:null,aliases:{}};
    else if(request.op==='items'){
      const all=state.entries.filter(row=>(row.deleted_utc!=null)===request.trashed),start=request.cursor?all.findIndex(row=>row.id===request.cursor.identity)+1:0,rows=all.slice(start,start+request.limit);
      const note=product==='Note',kind=(note?!request.include_originals:request.users_only)?'catalog-user-items':'catalog-items';
      const scope=[kind+(request.recent?'-recent':''),category,request.trashed,product??'Flagship'];
      result={generation:String(state.generation),entries:note?rows.map(({ownership,...entry})=>({...entry,private:ownership.private})):rows,...(note?{product,policy_revision:state.revision}:{}),
        next_cursor:start+rows.length<all.length?{collection_id:collection,generation:String(state.generation),position:String(start+rows.length),identity:rows.at(-1).id,scope}:null};
      if(request.include_categories)result.category_page=null;
      if(deleteDeltaAfter!==null&&!request.include_permissions)result.entries=rows.map(({can_delete,can_restore,can_purge,...row})=>row);
    }else if(request.op==='prepare'){
      if(request.generation!==String(state.generation))throw libraryError('stale_generation');
      const rows=request.arguments.identities.map(id=>state.entries.find(row=>row.id===id));
      if(rows.some(row=>!row||!row['can_'+action]))throw libraryError('connected_unauthorized');
      result={token:{collection_id:collection,sequence:String(++sequence),nonce:bulkId(20000+sequence)},confirmation_required:action==='purge'};
    }else if(request.op==='execute'){
      state.executes++;const ids=new Set(request.arguments.identities),rows=state.entries.filter(row=>ids.has(row.id));
      if(rows.some(row=>!row['can_'+action])||request.generation!==String(state.generation))throw libraryError('stale_generation');
      for(const row of rows){row.revision=String(Number(row.revision)+1);row.deleted_utc=action==='delete'?'2026-11-20T13:00:00.000001Z':null;row.can_delete=action==='restore';row.can_restore=row.can_purge=action==='delete';}
      if(action==='purge')state.entries=state.entries.filter(row=>!ids.has(row.id));
      state.generation++;result={generation:String(state.generation),references:[],affected:rows.length};state.receipts.set(request.token.nonce,result);
      if(request.delta&&deleteDeltaAfter!==null&&state.executes>deleteDeltaAfter){
        result={...result,delta:{format:1,collection,base_generation:request.generation,generation:result.generation,policy_revision:state.revision,category_order:null,
          entries:rows.map((row,position)=>({id:row.id,revision:row.revision,position,deleted_utc:row.deleted_utc}))}};
      }
      await state.afterCommit?.(request);
      if(state.executes===state.dropAt)throw libraryError('library_unavailable');
    }else if(request.op==='reconcile')result=state.receipts.get(request.token.nonce)??null;
    else throw Error('Unexpected synthetic frame '+request.op);
    return {payload:JSON.stringify({version:2,result})};
  }});await client.status();
  const library=recordNode('dialog');library.open=true;const error=recordNode('p');error.dataset.error='';library.append(error);
  const purge=recordNode('dialog');purge.open=true;const visible=new Set(entries.map(row=>row.id)),settled=[];
  const capture={command:action+'_selected',generation:'1',scope:{collection,policyRevision:'1',generation:'1'},filters:{category_id:category,trashed:action!=='delete',recent:true,...(action==='delete'?{users_only:true}:{})},entries:structuredClone(entries.slice(0,count))};
  const api={client,library,purge,bulkSequence:null,async mutation(command,args,valid,options){const result=await client.mutate(command,args,options);valid();return result;},
    async finishBulkDeletion(result,valid,part){valid();for(const row of part.entries)visible.delete(row.id);settled.push({result,part});},
    async finishBulkRecovery(...args){return this.finishBulkDeletion(...args);},async finishBulkPurge(...args){return this.finishBulkDeletion(...args);}};
  const recovery=new LibraryRecovery(api);client.confirmOwnedChange=async descriptor=>api.bulkSequence?.confirms(descriptor)===true;
  // A projection-boundary sink, not a substitute for production delta tests.
  if(projection){
    api.pageEntries=structuredClone(entries);
    api.pageScope={...capture.filters,generation:'1',authority:{collection,policy_revision:'1'}};
    const settle=api.finishBulkDeletion;
    api.finishBulkDeletion=async function(result,valid,part){
      await settle.call(this,result,valid,part);
      this.pageEntries=this.pageEntries.filter(row=>!part.entries.some(target=>target.id===row.id));
      this.pageScope={...this.pageScope,generation:result.generation};
    };
  }
  return {client,state,capture,recovery,api,visible,settled};
}
