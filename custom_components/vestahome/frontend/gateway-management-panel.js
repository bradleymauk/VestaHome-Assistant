// HA browser-only review. No token values, automatic approval, retry or storage.
import {GatewayCheckpointPanel} from './gateway-checkpoint-panel.js';
import {LibraryRecoveryPanel} from './library-recovery-panel.js';
import {ComputerPanel} from './computer-panel.js';
import {CONNECTED_COMPUTER_TEXT as T} from './connected-computer-text.js';
import {authorBadge} from './author-badge.js';
import {buttonFamily} from './button-families.js';
const COMMAND='vestahome/gateway/manage';
const UNAVAILABLE='Computer connections are unavailable. Refresh after Home Assistant finishes starting. The HA Library remains available.';
const ERROR='Management was not confirmed. Refresh and review the original request. Nothing is automatically retried.';
const enrollmentId=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(value);
const id=value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value);
const list=(value,max)=>Array.isArray(value)&&value.length<=max&&value.every(id)&&new Set(value).size===value.length&&value.every((item,index)=>index===0||value[index-1]<item);
const sameRequest=(left,right)=>left&&right&&['id','operation','client','origin','coordinator','history'].every(key=>left[key]===right[key])&&['scopes','boards'].every(key=>JSON.stringify(left[key])===JSON.stringify(right[key]));
export function managementState(value){
  if(!value||typeof value!=='object'||Object.keys(value).sort().join()!=='pending,state'||!['unavailable','ready','committed','rejected'].includes(value.state))throw Error(ERROR);
  const pending=value.pending;
  if(pending===null)return value;
  if(value.state!=='ready'||!pending||Object.keys(pending).sort().join()!=='boards,client,confirmation,coordinator,history,id,operation,origin,scopes,state'||!id(pending.id)||!id(pending.client)||!id(pending.coordinator)||!id(pending.history)||!['pair','unpair'].includes(pending.operation)||!['requested','reviewed','committing','uncertain'].includes(pending.state)||typeof pending.origin!=='string'||pending.origin.length>1024||!list(pending.scopes,3)||!pending.scopes.length||!pending.scopes.every(scope=>['content','board-profile','credential'].includes(scope))||!list(pending.boards,1024)||pending.confirmation!==null&&!id(pending.confirmation))throw Error(ERROR);
  return value;
}
export function pairingContext(result){
  const value=result?.context,counter=(text,positive)=>typeof text==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(text)&&BigInt(text)>=BigInt(positive)&&BigInt(text)<=9223372036854775807n;
  if(!result||Object.keys(result).sort().join()!=='context,state'||result.state!=='context'||!value||typeof value!=='object'||Object.keys(value).sort().join()!=='coordinator,history,identityRevision,origin,registryRevision'||!id(value.coordinator)||!id(value.history)||value.coordinator===value.history||typeof value.origin!=='string'||value.origin.length>2048||!value.origin.startsWith('https://')||!counter(value.identityRevision,1)||!counter(value.registryRevision,0))throw Error(ERROR);
  return value;
}
export function enrollmentRequests(value){
  if(!value||Object.keys(value).sort().join()!=='requests,state'||value.state!=='enrollment-requests'||!Array.isArray(value.requests)||value.requests.length>64)throw Error(ERROR);
  const seen=new Set();
  for(const item of value.requests){
    const keys=['label','request',...(item?.profile===undefined?[]:['profile']),...(item?.approved===undefined?[]:['approved'])].sort().join();
    if(!item||Object.keys(item).sort().join()!==keys||item.approved!==undefined&&item.approved!==true||!enrollmentId(item.request)||seen.has(item.request)||typeof item.label!=='string'||!item.label||item.label.trim()!==item.label||new TextEncoder().encode(item.label).length>128||/\p{C}/u.test(item.label))throw Error(ERROR);
    if(item.profile!==undefined){const p=item.profile;if(!p||Object.keys(p).sort().join()!=='accent,name,preview'||typeof p.name!=='string'||!p.name.length||p.name.length>100||p.name.trim()!==p.name||/[^\p{L}\p{Nd} ]/u.test(p.name)||!/^#[0-9A-F]{6}$/.test(p.accent)||!['Simple','Realistic'].includes(p.preview))throw Error(ERROR);}
    seen.add(item.request);
  }
  return value.requests;
}
export class GatewayManagementPanel {
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.host=settings.q('[data-gateway-management]');this.generation=0;this.busy=false;this.state=null;this.unresolved=false;this.enrollments=[];
    this.host.innerHTML=`<p>Review client pairing requests in this Home Assistant administrator browser. Dedicated client tokens cannot approve themselves. This does not publish, schedule, or activate a client session.</p><section data-gateway-enrollment hidden aria-label="Computer pairing"><h4>${T.pairing}</h4><p>${T.pairingHelp}</p><ul data-gateway-enrollment-requests></ul></section><section aria-label="Installation identity"><h4>Installation identity</h4><p>Use inspect installation to compare this HA installation with the Windows pairing review.</p><dl class="settings-details" data-gateway-installation></dl></section><p data-gateway-summary role="status"></p><dl class="settings-details" data-gateway-details></dl><input type="checkbox" data-gateway-consent hidden><section aria-label="Checkpoint management"><h4>Checkpoint management</h4><p data-checkpoint-status role="status"></p><dl class="settings-details" data-checkpoint-details></dl><label data-checkpoint-consent-label class="settings-gateway-consent" hidden><input type="checkbox" data-checkpoint-consent>I reviewed this exact checkpoint. Recovery never trusts an old hash or replays approval; activation does not resume clients.</label></section><p data-gateway-error class="error" role="alert"></p><footer data-gateway-actions><button data-refresh data-gateway-refresh>refresh</button><button data-gateway-context>inspect installation</button><button data-gateway-reject hidden>reject</button><button data-gateway-review hidden>review request</button><button data-gateway-approve class="primary" hidden>approve pairing</button><button data-checkpoint-inspect>inspect checkpoint</button><button data-checkpoint-recover hidden>review recovery</button><button data-checkpoint-activate hidden>review activation</button><button data-checkpoint-confirm class="primary" hidden>confirm activation</button></footer>`;
    this.checkpoint=new GatewayCheckpointPanel(this);
    this.computers=new ComputerPanel(this);
    this.recovery=new LibraryRecoveryPanel(this);
    this.q('[data-gateway-context]').onclick=()=>this.inspectInstallation();
    this.q('[data-checkpoint-inspect]').onclick=()=>this.checkpoint.run('inspect');for(const operation of ['recover','activate'])this.q(`[data-checkpoint-${operation}]`).onclick=()=>this.checkpoint.run('review',operation);this.q('[data-checkpoint-confirm]').onclick=()=>this.checkpoint.run('confirm',this.checkpoint.operation);this.q('[data-checkpoint-consent]').onchange=()=>this.lock();this.checkpoint.draw();
    this.q('[data-gateway-refresh]').onclick=()=>this.open();this.q('[data-gateway-review]').onclick=()=>this.confirmReview();this.q('[data-gateway-approve]').onclick=()=>this.act('approve');this.q('[data-gateway-reject]').onclick=()=>this.act('reject');this.q('[data-gateway-consent]').onchange=()=>this.lock();this.draw();
  }
  q(selector){return this.host.querySelector(selector)||this.settings.q(selector);}
  active(){return this.settings.dialog.open&&this.settings.pageName==='vestahome'&&this.workspace.isConnected;}
  confirmReview(){
    const request=this.state?.pending,generation=this.generation,connection=this.workspace.hass?.connection;
    if(request?.state!=='requested'||!this.active()||this.busy||this.opening||this.unresolved)return;
    this.computers.confirm('Review request','Confirm the requested scopes and board grants shown above.',async()=>{
      if(generation!==this.generation||connection!==this.workspace.hass?.connection||connection?.connected===false||!sameRequest(request,this.state?.pending)||!this.active())return;
      const consent=this.q('[data-gateway-consent]');
      consent.checked=true;
      try{await this.act('review');}finally{consent.checked=false;}
    });
  }
  async readEnrollments(hass,state){
    return state.state==='ready'&&!state.pending
      ?enrollmentRequests(await hass.callWS({type:COMMAND,action:'enrollment-list'})):[];
  }
  async refreshPairing(){
    if(!this.active()||this.busy||this.opening||this.unresolved)return false;
    const generation=this.generation,hass=this.workspace.hass,connection=hass.connection,original=this.state,enrollments=this.enrollments;
    const current=()=>this.active()&&generation===this.generation&&connection===this.workspace.hass?.connection
      &&connection?.connected!==false&&!this.busy&&!this.opening&&!this.unresolved&&original===this.state&&enrollments===this.enrollments;
    try{
      const updated=managementState(await hass.callWS({type:COMMAND,action:'status'}));
      if(!current())return false;
      const refreshed=await this.readEnrollments(hass,updated);
      if(!current())return false;
      const previous=original?.pending,next=updated.pending;
      const samePending=(!previous&&!next)||sameRequest(previous,next)&&previous.state===next.state&&previous.confirmation===next.confirmation;
      if(samePending&&original?.state===updated.state&&enrollments.length===refreshed.length
        &&enrollments.every((entry,index)=>entry.request===refreshed[index].request&&entry.approved===refreshed[index].approved))return;
      this.state=updated;this.enrollments=refreshed;this.q('[data-gateway-consent]').checked=false;this.draw();
    }catch{
      // A quiet read failure leaves the last admitted status available for manual refresh.
    }
  }
  computerPair(client){
    const pending=this.state?.pending;
    if(pending?.operation!=='pair'||pending.scopes.length!==1||pending.scopes[0]!=='content'||pending.boards.length)return null;
    return this.computers.roles?.state?.computers.some(row=>row.client===pending.client&&(client===undefined||row.client===client))?pending:null;
  }
  async approveComputerPair(client){
    const request=this.computerPair(client),generation=this.generation,connection=this.workspace.hass?.connection;
    const current=()=>generation===this.generation&&connection===this.workspace.hass?.connection&&connection?.connected!==false&&sameRequest(request,this.computerPair(client))&&this.canReviewComputerRequest(this.state?.pending);
    if(!current())return;
    if(request.state==='requested')await this.act('review',true);
    if(current()&&this.state.pending.state==='reviewed')await this.act('approve');
  }
  computerUnpair(client){
    const pending=this.state?.pending;
    if(pending?.operation!=='unpair')return null;
    return this.computers.roles?.state?.computers.some(row=>row.client===pending.client&&(client===undefined||row.client===client))?pending:null;
  }
  reviewComputerUnpair(client,{deny=false}={}){
    const request=this.computerUnpair(client),generation=this.generation,connection=this.workspace.hass?.connection;
    if(!request||!this.canReviewComputerRequest(request))return;
    const current=()=>generation===this.generation&&connection===this.workspace.hass?.connection&&connection?.connected!==false&&sameRequest(request,this.computerUnpair(client))&&this.canReviewComputerRequest(this.state?.pending);
    if(deny){
      this.computers.confirm(T.denyUnpairTitle,T.denyUnpairHelp,()=>{if(current())return this.act('reject');},T.deny,{destructive:true});
      return;
    }
    this.computers.confirm(T.unpairTitle,T.unpairHelp,async()=>{
      if(!current())return;
      if(this.state.pending.state==='requested')await this.act('review',true);
      if(current()&&this.state.pending.state==='reviewed')await this.act('approve');
    },T.approveUnpair,{destructive:true});
  }
  canReviewComputerRequest(pending){
    return this.active()&&!this.busy&&!this.opening&&!this.unresolved&&['requested','reviewed'].includes(pending?.state);
  }
  close(){this.generation++;this.opening=false;this.recovery.close();this.computers.close();this.enrollments=[];this.q('[data-gateway-installation]').replaceChildren();this.state=null;this.checkpoint.close();this.q('[data-gateway-consent]').checked=false;this.q('[data-gateway-error]').textContent='';this.draw();}
  lock(){
    this.q('[data-gateway-context]').disabled=this.busy||this.opening===true;
    const pending=this.state?.pending,ready=!this.busy&&!this.opening&&!this.unresolved&&this.state?.state==='ready';
    this.q('[data-gateway-refresh]').disabled=this.busy||this.opening===true;
    this.readRetry?.sync();
    for(const action of ['review','approve','reject'])this.q(`[data-gateway-${action}]`).hidden=!pending||Boolean(this.computerUnpair()||(action!=='reject'&&this.computerPair()))||!['requested','reviewed'].includes(pending.state)||(action==='review'&&pending.state!=='requested')||(action==='approve'&&(pending.state!=='reviewed'||!pending.confirmation));
    this.q('[data-gateway-review]').disabled=!ready;
    this.q('[data-gateway-approve]').disabled=!ready;this.q('[data-gateway-reject]').disabled=!ready;
    this.q('[data-gateway-approve]').textContent=pending?.operation==='unpair'?'approve unpair':'approve pairing';
    this.q('[data-gateway-consent]').disabled=!ready;
    for(const button of this.host.querySelectorAll('[data-approve-enrollment],[data-deny-enrollment]'))button.disabled=this.busy;
    this.checkpoint.lock();this.computers?.lock();
  }
  draw(){
    const pending=this.state?.pending,details=this.q('[data-gateway-details]');details.replaceChildren();
    const rows=pending?[['Action',pending.operation],['Client',pending.client],['HA origin',pending.origin],['Coordinator',pending.coordinator],['History',pending.history],['Requested scopes',pending.scopes.join(', ')],['Requested board grants',pending.boards.join(', ')||'None']]:[];
    for(const [name,value]of rows){const term=document.createElement('dt'),description=document.createElement('dd');term.textContent=name;description.textContent=value;details.append(term,description);}
    this.q('[data-gateway-summary]').textContent=!this.state||this.state.state==='unavailable'?UNAVAILABLE:pending?.state==='uncertain'?'The original outcome is uncertain. Management reconciliation is required; approval cannot be replayed.':pending?.state==='committing'?'The original approval is finishing.':pending?.state==='reviewed'?'Review captured. Approve only if the installation and permissions above are correct.':pending?'A client request is awaiting independent review.':this.state.state==='committed'?'Pairing change saved. Client Resume remains explicit.':this.state.state==='rejected'?'Request rejected.':'No pending client request.';
    const enrollmentList=this.q('[data-gateway-enrollment-requests]');
    enrollmentList.replaceChildren();
    this.q('[data-gateway-enrollment]').hidden=this.enrollments.length===0;
    for(const entry of this.enrollments){
      const row=document.createElement('li'),label=document.createElement('span'),button=buttonFamily(document.createElement('button'),'Primary'),identity=document.createElement('div'),name=document.createElement('strong');
      row.className='connected-pairing-card';identity.className='connected-pairing-user';label.className='connected-pairing-computer';name.textContent=entry.profile?.name||T.userUnavailable;identity.title=T.suppliedProfile;
      identity.append(authorBadge(entry.profile?.name,{accent:entry.profile?.accent}),name);label.textContent=entry.label;button.textContent=T.approve;button.className='primary';
      button.dataset.approveEnrollment='';button.setAttribute('aria-label','Approve computer '+entry.label);
      button.onclick=()=>this.run('enrollment-approve',{request:entry.request,confirmed:true});
      button.hidden=entry.approved===true;
      const deny=buttonFamily(document.createElement('button'),'Secondary'),actions=document.createElement('div');
      deny.textContent=entry.approved?T.cancelPairing:T.deny;deny.dataset.denyEnrollment='';deny.setAttribute('aria-label',(entry.approved?'Cancel pairing for ':'Deny computer ')+entry.label);
      deny.onclick=()=>{
        if(!entry.approved)return this.run('enrollment-deny',{request:entry.request,confirmed:true});
        const generation=this.generation,connection=this.workspace.hass?.connection;
        this.computers.confirm(T.cancelPairingTitle,T.cancelPairingHelp,()=>{
          if(this.active()&&generation===this.generation&&connection===this.workspace.hass?.connection
            &&this.enrollments.includes(entry))return this.run('enrollment-deny',{request:entry.request,confirmed:true});
        },T.cancelPairing,{destructive:true});
      };
      if(entry.approved)label.textContent+=' · '+T.waitingForClient;
      actions.className='connected-pairing-actions';actions.append(deny,button);
      row.append(identity,label,actions);enrollmentList.append(row);
    }
    if(this.computers.roles?.state)this.computers.roles.draw();
    this.lock();this.computers.page(this.computers.pageName||'computers');
  }
  async run(action,payload={}){
    if(this.busy||!this.active())return;
    const generation=this.generation,connection=this.workspace.hass?.connection,original=this.state?.pending;this.busy=true;this.q('[data-gateway-error]').textContent='';this.lock();
    const valid=()=>generation===this.generation&&this.active()&&connection===this.workspace.hass?.connection;
    try{
      const result=await this.workspace.hass.callWS({type:COMMAND,action,...payload});
      if(!valid())return;
      if(action==='enrollment-approve'||action==='enrollment-deny'){
        if(!result||Object.keys(result).sort().join()!=='request,state'||result.state!==(action==='enrollment-approve'?'enrollment-approved':'enrollment-denied')||result.request!==payload.request)throw Error(ERROR);
        this.enrollments=this.enrollments.filter(entry=>entry.request!==payload.request);this.draw();return;
      }
      const admitted=managementState(result);
      if(action==='status'){
        const available=await this.readEnrollments(this.workspace.hass,admitted);
        if(!valid())return;
        this.enrollments=available;
      }
      if(action==='review'&&(!sameRequest(original,admitted.pending)||admitted.pending?.state!=='reviewed'||!admitted.pending.confirmation)||action==='approve'&&admitted.state!=='committed'||action==='reject'&&admitted.state!=='rejected'||action==='status'&&!['ready','unavailable'].includes(admitted.state))throw Error(ERROR);
      this.state=admitted;this.unresolved=false;if(action==='approve')this.computers.run('status');this.q('[data-gateway-consent]').checked=false;this.draw();
    }catch{if(valid()){this.q('[data-gateway-error]').textContent=ERROR;if(action!=='status')this.unresolved=true;this.enrollments=[];this.state=null;this.draw();}}
    finally{this.busy=false;if(valid())this.lock();}
  }
  async inspectInstallation(){
    if(this.busy||!this.active())return;
    const generation=this.generation,connection=this.workspace.hass?.connection,details=this.q('[data-gateway-installation]');
    this.busy=true;details.replaceChildren();this.q('[data-gateway-error]').textContent='';this.lock();
    const valid=()=>generation===this.generation&&this.active()&&connection===this.workspace.hass?.connection;
    try{
      const result=await this.workspace.hass.callWS({type:COMMAND,action:'context'});if(!valid())return;
      const value=pairingContext(result);
      for(const [label,key]of [['HA address','origin'],['Installation','coordinator'],['History','history'],['Identity revision','identityRevision'],['Approval revision','registryRevision']]){
        const term=document.createElement('dt'),description=document.createElement('dd');term.textContent=label;description.textContent=value[key];details.append(term,description);
      }
    }catch{if(valid())this.q('[data-gateway-error]').textContent=ERROR;}
    finally{this.busy=false;if(valid())this.lock();}
  }
  async open(){if(this.busy||this.opening)return;const generation=++this.generation,connection=this.workspace.hass?.connection;this.opening=true;this.state=null;this.q('[data-gateway-installation]').replaceChildren();this.checkpoint.close();this.q('[data-gateway-consent]').checked=false;this.lock();try{await this.computers.run('status');if(generation===this.generation&&this.active()&&connection===this.workspace.hass?.connection&&connection?.connected!==false){await this.recovery.open();await this.run('status');}}finally{if(generation===this.generation){this.opening=false;this.lock();}}}
  act(action,computerConfirmed=false){
    const pending=this.state?.pending;if(this.busy||this.unresolved||!pending)return;
    if(action==='review'&&(pending.state!=='requested'||!(computerConfirmed&&(this.computerUnpair(pending.client)||this.computerPair(pending.client)))&&!this.q('[data-gateway-consent]').checked))return;
    if(action==='approve'&&(pending.state!=='reviewed'||!pending.confirmation))return;
    if(!['requested','reviewed'].includes(pending.state))return;
    const payload={request:pending.id};if(action==='review'){payload.scopes=[...pending.scopes];payload.boards=[...pending.boards];}if(action==='approve'){payload.confirmation=pending.confirmation;this.unresolved=true;}
    return this.run(action,payload);
  }
}
