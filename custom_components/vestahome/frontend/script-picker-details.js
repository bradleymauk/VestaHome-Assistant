// Native HA registry metadata decorates the admitted script catalog. It never
// changes availability, assignment baselines or the registry identity saved.
export async function scriptPickerMetadata(hass,actions,current){
  const ids=actions.filter(row=>row.entity_id.startsWith('script.')).map(row=>row.entity_id),entities=new Map();
  const categories=await hass.callWS({type:'config/category_registry/list',scope:'script'});if(!current())return null;
  if(!Array.isArray(categories)||categories.length>4096)throw new Error('Script details unavailable.');
  for(let start=0;start<ids.length;start+=128){
    const values=await hass.callWS({type:'config/entity_registry/get_entries',entity_ids:ids.slice(start,start+128)});if(!current())return null;
    if(!values||typeof values!=='object'||Array.isArray(values))throw new Error('Script details unavailable.');
    for(const id of ids.slice(start,start+128)){const entry=values[id];if(entry&&entry.entity_id===id)entities.set(id,{icon:entry.icon,area_id:entry.area_id,device_id:entry.device_id,category:entry.categories?.script});}
  }
  return {entities,categories:categories.filter(row=>typeof row.category_id==='string'&&typeof row.name==='string').map(row=>({id:row.category_id,name:row.name,icon:row.icon}))};
}
export function scriptGroups(actions,hass,metadata,query){
  const groups=new Map((metadata?.categories||[]).map(row=>[row.id,{...row,rows:[]}])),ungrouped={id:'',name:'Scripts',icon:'mdi:script-text-outline',rows:[]};
  for(const action of actions){
    if(!action.entity_id.startsWith('script.'))continue;
    const entry=metadata?.entities.get(action.entity_id)||hass?.entities?.[action.entity_id]||{},areaId=entry.area_id||hass?.devices?.[entry.device_id]?.area_id,area=hass?.areas?.[areaId];
    const row={...action,area:area?.name||(areaId?'Area unavailable':'No Area'),icon:entry.icon||hass?.states?.[action.entity_id]?.attributes?.icon||'mdi:script-text-outline'};
    const group=groups.get(entry.category)||ungrouped;
    if(`${row.name} ${row.entity_id} ${row.area} ${group.name}`.toLocaleLowerCase().includes(query))group.rows.push(row);
  }
  return [...groups.values()].filter(group=>group.rows.length).sort((a,b)=>a.name.localeCompare(b.name)).concat(ungrouped.rows.length?[ungrouped]:[]);
}
