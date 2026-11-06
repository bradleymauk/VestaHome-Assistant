// Shared insertion semantics for both Settings category lists and Library rails.
export function categoryDropPosition(row,event,source,target,savedId,generation){
  if(!source||source.id===target||source.generation!==generation)return null;
  const bounds=row.getBoundingClientRect(),after=event.clientY>bounds.top+bounds.height/2;
  return target===savedId&&after?null:after?'after':'before';
}
