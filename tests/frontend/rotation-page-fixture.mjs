import {libraryError} from '../../custom_components/vestahome/frontend/library-client.js';

// Synthetic carrier for the recent SQL cursor and its count supplement.
export function rotationPage(request,state,rows,folders){
  if(request.sort!=='recent')throw Error('The aggregate metadata fixture is unavailable');
  const generation=String(state.generation),collection=state.collection;
  const scope=JSON.stringify([request.product??'Flagship',request.category_id,request.trashed,request.sort,state.revision]);
  const visible=rows.filter(row=>row.trashed===request.trashed);
  const ticks=row=>{
    const stamp=request.trashed?row.deleted_utc:row.created_utc;
    if(!stamp)return -1n;
    return BigInt(Date.parse(stamp))*10000n+BigInt((/\.(\d+)/.exec(stamp)?.[1]??'').padEnd(7,'0').slice(3));
  };
  const key=row=>String(ticks(row))+':'+row.id;
  const all=visible.filter(row=>!request.category_id||request.category_id===row.category_id)
    .sort((a,b)=>ticks(a)===ticks(b)?a.id.localeCompare(b.id):ticks(a)>ticks(b)?-1:1);
  const cursor=request.cursor;
  if(cursor&&(cursor.generation!==generation||cursor.collection!==collection||cursor.scope!==scope))throw libraryError('stale_page');
  const [boundary,identity]=cursor?cursor.last.split(':'):[];
  const start=cursor?all.findIndex(row=>ticks(row)<BigInt(boundary)||ticks(row)===BigInt(boundary)&&row.id>identity):0;
  if(start<0)throw libraryError('stale_page');
  const entries=all.slice(start,start+Math.min(request.limit,state.pageLimit??request.limit)).map(({definition,...row})=>row);
  const next=start+entries.length<all.length?{collection,generation,scope,last:key(entries.at(-1))}:null;
  const result={format:1,generation,entries,next};
  if(request.observation_policy_revision!==undefined){
    if(cursor||request.observation_policy_revision!==state.revision)throw libraryError('connected_unauthorized');
    result.observation_policy_revision=state.revision;
    if(state.moveFloors)result.move_floors=state.moveFloors;
    const field=request.trashed?'deleted_count':'active_count';
    const categories=folders.map(row=>next||request.category_id?{...row,[field]:visible.filter(item=>item.category_id===row.id).length}:row);
    result.categories={format:1,generation,entries:categories.sort((a,b)=>a.id.localeCompare(b.id)),next:null};
  }
  state.pageReply?.(result,request);
  return result;
}
