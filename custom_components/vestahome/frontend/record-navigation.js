// Shared list navigation is presentation only; callers retain reads and mutations.
// Keyboard indices and range selection must use the same order as the DOM.
// Keep the admitted row objects and never reorder a reader's frozen response.
export function chronologicalPage(page,compare){
  const rows=page.entries;
  if(!rows?.some((row,i)=>i>0&&compare(rows[i-1],row)>0))return page;
  return {...page,entries:[...rows].sort(compare)};
}

export function recordSelectAllKey(event){
  return Boolean(event.ctrlKey)!==Boolean(event.metaKey)&&!event.altKey&&!event.shiftKey
    &&!event.isComposing&&!event.repeat&&event.key.toLowerCase()==='a';
}

export function recordSelection(entries,current,identity,{toggle=false,range=false,anchor=null,eligible=()=>true}={}){
  const ids=entries.map(entry=>entry.id),index=ids.indexOf(identity);
  if(index<0)return null;
  const available=new Set(entries.filter(eligible).map(entry=>entry.id));
  const selected=new Set([...current].filter(id=>available.has(id)));
  const start=ids.indexOf(anchor);
  if(range&&start>=0){
    if(!toggle)selected.clear();
    for(const id of ids.slice(Math.min(start,index),Math.max(start,index)+1))if(available.has(id))selected.add(id);
  }else{
    if(!toggle)selected.clear();
    if(selected.has(identity))selected.delete(identity);
    else if(available.has(identity))selected.add(identity);
    anchor=identity;
  }
  return {identities:ids.filter(id=>selected.has(id)),anchor};
}

export function recordNavigationIndex(key,index,count,pageSize=5){
  if(!count)return null;
  const next=key==='ArrowDown'?index+1:key==='ArrowUp'?index-1:key==='Home'?0:key==='End'?count-1:key==='PageDown'?index+pageSize:key==='PageUp'?index-pageSize:null;
  return next===null?null:Math.max(0,Math.min(count-1,next));
}
export function recordPageSize(host,row){
  const height=row?.getBoundingClientRect?.().height;
  return height>0&&host?.clientHeight>0?Math.max(1,Math.floor(host.clientHeight/height)):5;
}
