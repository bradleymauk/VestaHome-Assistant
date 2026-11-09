// Explicit maintenance over an already configured provider. No first-use, reset or replay.
const ERROR='Checkpoint action was not confirmed. Inspect again before another review. Nothing is automatically retried.';
const fields='checkpointRevision,confirmation,coordinator,digest,generation,history,identityRevision,operation,origin,pendingDigest,pendingGeneration,phase';
const enrollmentFields=fields.replace('digest,generation','digest,enrollmentPending,generation');
const id=value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value);
const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<=9223372036854775807n;
const hash=value=>typeof value==='string'&&/^[0-9a-f]{64}$/.test(value);
const labels={origin:'HA origin',coordinator:'Coordinator',history:'History',identityRevision:'Identity revision',checkpointRevision:'Checkpoint revision',generation:'Ledger generation',digest:'Confirmed SHA-256',pendingGeneration:'Prepared generation',pendingDigest:'Prepared SHA-256'};
export function checkpointState(value){
  const item=value?.checkpoint;
  if(!value||Object.keys(value).sort().join()!=='checkpoint,state'||value.state!=='checkpoint'||!item||![fields,enrollmentFields].includes(Object.keys(item).sort().join())||!['inspected','reviewed','recovered','active'].includes(item.phase)||typeof item.origin!=='string'||item.origin.length>2048||!id(item.coordinator)||!counter(item.checkpointRevision))throw Error(ERROR);
  if(Object.hasOwn(item,'enrollmentPending')&&typeof item.enrollmentPending!=='boolean')throw Error(ERROR);
  if(item.enrollmentPending&&(item.digest===null||['active','recovered'].includes(item.phase)||item.operation==='activate'))throw Error(ERROR);
  if(item.digest===null){if(item.phase!=='inspected'||item.checkpointRevision!=='0'||[item.history,item.identityRevision,item.generation,item.pendingGeneration,item.pendingDigest].some(value=>value!==null))throw Error(ERROR);}
  else if(item.checkpointRevision==='0'||!hash(item.digest)||!id(item.history)||!counter(item.identityRevision)||item.identityRevision==='0'||!counter(item.generation))throw Error(ERROR);
  if(item.pendingDigest!==null&&(!hash(item.pendingDigest)||!counter(item.pendingGeneration))||item.pendingDigest===null&&item.pendingGeneration!==null||item.operation!==null&&!['recover','activate'].includes(item.operation)||item.confirmation!==null&&!id(item.confirmation)||item.phase==='reviewed'&&item.operation===null)throw Error(ERROR);
  if(item.phase!=='reviewed'&&(item.operation!==null||item.confirmation!==null)||['active','recovered'].includes(item.phase)&&item.pendingDigest!==null||item.phase==='reviewed'&&item.operation==='activate'&&item.pendingDigest!==null)throw Error(ERROR);
  if(item.pendingDigest!==null&&BigInt(item.pendingGeneration)!==BigInt(item.generation)+1n)throw Error(ERROR);
  return item;
}
const same=(left,right)=>left&&right&&['origin','coordinator','history','identityRevision','checkpointRevision','generation','digest','pendingGeneration','pendingDigest','enrollmentPending'].every(key=>left[key]===right[key]);
const needsRecovery=item=>item.pendingDigest!==null||item.enrollmentPending===true;
const recovered=(before,after)=>{
  const steps=Number(before.pendingDigest!==null)+Number(before.enrollmentPending===true);
  return after.digest===(before.pendingDigest??before.digest)&&after.generation===(before.pendingGeneration??before.generation)
    &&BigInt(after.checkpointRevision)===BigInt(before.checkpointRevision)+BigInt(steps)&&!needsRecovery(after);
};
export class GatewayCheckpointPanel{
  constructor(parent){this.parent=parent;this.state=null;this.operation=null;}
  q(selector){return this.parent.q(selector);}
  close(){this.state=null;this.operation=null;this.q('[data-checkpoint-consent]').checked=false;this.draw();}
  lock(){
    const pending=this.parent.state?.pending,ready=!this.parent.busy&&!this.parent.unresolved&&this.parent.state?.state==='ready'&&(!pending||pending.state==='uncertain'),item=this.state;
    this.q('[data-checkpoint-inspect]').disabled=!ready;
    this.q('[data-checkpoint-inspect]').hidden=item?.phase==='inspected'||!!pending&&pending.state!=='uncertain';
    this.q('[data-checkpoint-inspect]').title=ready?'Inspect checkpoint and retire current admission.':'A configured provider and a refreshed management session are required.';
    for(const operation of ['recover','activate']){
      const button=this.q(`[data-checkpoint-${operation}]`);button.hidden=!item||item.phase!=='inspected'||item.digest===null||operation==='activate'&&needsRecovery(item);button.disabled=!ready||!this.q('[data-checkpoint-consent]').checked;button.title=button.disabled?'Review the exact checkpoint and select the consent checkbox first.':`Review checkpoint ${operation}.`;
    }
    const confirm=this.q('[data-checkpoint-confirm]');confirm.hidden=!item||item.phase!=='reviewed'||!item.confirmation;confirm.disabled=!ready;confirm.textContent=item?.operation==='recover'?'confirm recovery':'confirm activation';
    this.q('[data-checkpoint-consent-label]').hidden=!item||item.phase!=='inspected'||item.digest===null;this.q('[data-checkpoint-consent]').disabled=!ready;
  }
  draw(){
    const item=this.state,details=this.q('[data-checkpoint-details]');details.replaceChildren();
    for(const [key,value]of item?Object.entries(item).filter(([key])=>Object.hasOwn(labels,key)):[]){const term=document.createElement('dt'),description=document.createElement('dd');term.textContent=labels[key];description.textContent=value??'None';details.append(term,description);}
    if(item?.enrollmentPending){const term=document.createElement('dt'),description=document.createElement('dd');term.textContent='Computer policy';description.textContent='Pending recovery';details.append(term,description);}
    this.q('[data-checkpoint-status]').textContent=!item?'Inspection retires current admission. Recovery never replays approval; activation does not resume clients.':item.phase==='active'?'Checkpoint validated. Each client must explicitly Resume.':item.phase==='recovered'?'Checkpoint reconciled without activating clients. Inspect again before activation.':item.digest===null?'No trusted seeded checkpoint. First-use and migration are not available here.':item.phase==='reviewed'?'Review captured. Confirm only this exact checkpoint action.':'Inspect the complete checkpoint before choosing recovery or activation.';this.lock();
  }
  async run(action,operation=null){
    const parent=this.parent;if(parent.busy||parent.unresolved||!parent.active()||parent.state?.state!=='ready')return;
    const original=this.state,generation=parent.generation,connection=parent.workspace.hass?.connection;
    if(parent.state.pending&&parent.state.pending.state!=='uncertain')return;
    if(action==='review'&&(!original||original.phase!=='inspected'||!this.q('[data-checkpoint-consent]').checked))return;
    if(action==='review'&&(!['recover','activate'].includes(operation)||original.digest===null||operation==='activate'&&needsRecovery(original)))return;
    if(action==='confirm'&&(!original||original.phase!=='reviewed'||!original.confirmation))return;
    if(action==='confirm'&&original.operation!==operation)return;
    const payload={type:'vestahome/gateway/manage',action:`checkpoint-${action}`};if(action!=='inspect')payload.operation=operation;if(action==='confirm')payload.confirmation=original.confirmation;
    parent.busy=true;parent.q('[data-gateway-error]').textContent='';parent.lock();
    const valid=()=>generation===parent.generation&&parent.active()&&connection===parent.workspace.hass?.connection;
    try{
      const item=checkpointState(await parent.workspace.hass.callWS(payload));if(!valid())return;
      if(action==='inspect'&&item.phase!=='inspected'||action==='review'&&(!same(original,item)||item.phase!=='reviewed'||item.operation!==operation||!item.confirmation)||action==='confirm'&&(item.phase!==(operation==='recover'?'recovered':'active')||item.confirmation!==null||item.operation!==null||!['origin','coordinator','history','identityRevision'].every(key=>item[key]===original[key])||operation==='activate'&&!same(original,item)||operation==='recover'&&!recovered(original,item)))throw Error(ERROR);
      this.state=item;this.operation=item.operation;this.q('[data-checkpoint-consent]').checked=false;this.draw();
    }catch{if(valid()){this.state=null;parent.q('[data-gateway-error]').textContent=ERROR;this.draw();}}
    finally{parent.busy=false;if(valid())parent.lock();}
  }
}
