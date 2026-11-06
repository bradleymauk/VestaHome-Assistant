// Synthetic transport only. The preview mounts the normal product workspace,
// LibraryPanel and LibraryClient; there is no alternate Library interface/model.
export function reviewLibraryTransport({origin,token,send=globalThis.fetch}) {
  let allowed=false,queued=0;
  try {const url=new URL(origin);allowed=url.protocol==='http:'&&url.hostname==='127.0.0.1'&&!!url.port&&url.origin===origin;}catch{}
  return async command=>{
    if(!allowed||typeof token!=='string'||!/^[A-Za-z0-9_-]{43}$/.test(token)||!['vestahome/source_preview','vestahome/library','vestahome/templates','vestahome/history','vestahome/schedules','vestahome/current','vestahome/refresh','vestahome/send','vestahome/board_settings','vestahome/publish_actions','vestahome/board_management','vestahome/review_native_api','vestahome/profile','vestahome/computers','vestahome/gateway/manage','vestahome/gateway/provision'].includes(command?.type))throw Object.assign(new Error('library_unavailable'),{code:'library_unavailable'});
    if(command.type==='vestahome/send'&&(typeof command.message!=='string'||command.entry_id!=='demo-living'))throw Object.assign(new Error('library_unavailable'),{code:'library_unavailable'});
    // Match native concurrent transport admission. A review-only serial queue
    // would hide collisions between production tabs and background policy reads.
    if(queued>=16)throw Object.assign(new Error('library_busy'),{code:'library_busy'});
    const body=JSON.stringify(command);queued++;
    try{
      const response=await send(origin+'/__review/library',{method:'POST',credentials:'omit',cache:'no-store',headers:{'Content-Type':'application/json','X-VestaHome-Review':token},body});
      const reply=await response.json();
      if(!response.ok)throw Object.assign(new Error('library_unavailable'),{code:typeof reply?.error==='string'?reply.error:'library_unavailable'});
      return reply;
    }finally{queued--;}
  };
}
