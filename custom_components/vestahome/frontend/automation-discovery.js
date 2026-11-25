import {AUTOMATION_EVENTS} from './home-assistant-settings-text.js';
const known=new Set(AUTOMATION_EVENTS.map(([name])=>name));

export async function settingsReply(reply){
  let timer;
  try{return await Promise.race([reply,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('Home Assistant reply unavailable.')),8000);})]);}
  finally{clearTimeout(timer);}
}

// Inspect trigger declarations only; an event fired in an action is not a subscription.
export function automationReferences(config){
  const result=new Set();let incomplete=Boolean(config?.use_blueprint);
  let budget=4096;
  const visit=value=>{
    if(--budget<0){incomplete=true;return;}
    if(Array.isArray(value)){value.forEach(visit);return;}
    if(!value||typeof value!=='object')return;
    if(value.enabled===false)return;
    if(value.triggers){visit(value.triggers);return;}
    if((value.trigger??value.platform)==='event'){
      for(const event of Array.isArray(value.event_type)?value.event_type:[value.event_type]){
        if(typeof event==='string'&&known.has(event))result.add(event);
        else if(typeof event==='string'&&(/\{|__DYNAMIC__/.test(event)))incomplete=true;
      }
    }
  };
  visit(config?.triggers??config?.trigger);
  return {events:[...result],incomplete};
}

export async function discoverAutomations(hass,current){
  const ids=Object.keys(hass?.states||{}).filter(id=>id.startsWith('automation.'));
  if(ids.length>512)throw new Error('Automation limit.');
  const rows=[],deadline=Date.now()+15000;let incomplete=false,next=0;
  await Promise.all(Array.from({length:Math.min(4,ids.length)},async()=>{
    while(current()&&next<ids.length){
      if(Date.now()>=deadline){incomplete=true;return;}
      const id=ids[next++];
      try{
        const reply=await settingsReply(hass.callWS({type:'automation/config',entity_id:id}));
        if(!current())return;
        if(!reply?.config||typeof reply.config!=='object')throw new Error('Unavailable.');
        const found=automationReferences(reply.config);incomplete||=found.incomplete;
        const state=hass.states[id];
        if(found.events.length)rows.push({id,name:state?.attributes?.friendly_name||id,events:found.events,state:state?.state});
      }catch{incomplete=true;}
    }
  }));
  return current()?{rows:rows.sort((a,b)=>a.name.localeCompare(b.name)),incomplete}:null;
}
