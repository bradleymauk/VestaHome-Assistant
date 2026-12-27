export function loseCommittedHistoryReply(element){
  // Observe the actual transport. Replacing hass alone misses calls from an
  // earlier render that still use the same HA connection.
  const connection=element._hass.connection,send=connection.sendMessagePromise.bind(connection);
  const requests=element.reviewHistoryDeletes=[];
  connection.sendMessagePromise=async(request,...args)=>{
    const mixed=request.type==='vestahome/library'&&request.action==='request';
    const payload=mixed||request.type==='vestahome/history'?JSON.parse(request.payload):null;
    if(payload?.op!==(mixed?'rotation_history_hide':'delete'))return send(request,...args);
    requests.push(payload);
    const result=await send(request,...args);
    const reply=JSON.parse(result.payload),page=mixed?reply.result:reply;
    if(requests.length===1&&!payload.original_only&&page.deletion?.operation_id===(mixed?payload.operation:payload.operation_id)
       &&page.deletion.deleted_count===payload.identities.length
       &&page.entries.every(row=>!payload.identities.includes(row.id))){
      element.reviewCommittedDelete=page.deletion.operation_id;
      throw new Error('Synthetic reply lost after committed deletion');
    }
    return result;
  };
}
