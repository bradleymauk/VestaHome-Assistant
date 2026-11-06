// Shared list navigation is presentation only; callers retain reads and mutations.
export function recordNavigationIndex(key,index,count,pageSize=5){
  if(!count)return null;
  const next=key==='ArrowDown'?index+1:key==='ArrowUp'?index-1:key==='Home'?0:key==='End'?count-1:key==='PageDown'?index+pageSize:key==='PageUp'?index-pageSize:null;
  return next===null?null:Math.max(0,Math.min(count-1,next));
}
export function recordPageSize(host,row){
  const height=row?.getBoundingClientRect?.().height;
  return height>0&&host?.clientHeight>0?Math.max(1,Math.floor(host.clientHeight/height)):5;
}
