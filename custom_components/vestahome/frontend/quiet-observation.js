// Lifecycle only: each screen owns its snapshot, authority and failure policy.
// The actual read remains retained when a foreground action replaces workDrain.
export function observeQuietly(owner,{read,current,apply,failed}){
  if(owner.observation)return owner.observation;
  const task=(async()=>{
    try{const value=await read();if(current()){apply(value);return true;}return false;}
    catch(error){if(current()){failed(error);return true;}return false;}
  })().finally(()=>{if(owner.observation===task)owner.observation=null;if(owner.workDrain===task)owner.workDrain=null;});
  owner.observation=task;owner.workDrain=task;return task;
}
