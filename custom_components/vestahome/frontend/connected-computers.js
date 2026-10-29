import {CONNECTED_COMPUTER_TEXT as T} from './connected-computer-text.js';
import {dialogChrome} from './dialog-chrome.js';
import {boardFeedback} from './board-feedback.js';
import {validatedField,setFieldError} from './field-validation.js';

const ROLES=['User','Owner','Admin'],KINDS=['role','link','replace','approve','revoke'];
const id=value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value);
const uuid=value=>typeof value==='string'&&/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join()===keys.slice().sort().join();
const require=value=>{if(!value)throw Error(T.error);};
const REVIEW_KEYS=['revision','kind','source','target','source_group','target_group','role','shares_private_access','revokes_source'];
export function connectedComputerState(value){
  require(exact(value,['revision','restore_pending','computers'])&&typeof value.revision==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value.revision)&&BigInt(value.revision)<9223372036854775807n&&typeof value.restore_pending==='boolean'&&Array.isArray(value.computers)&&value.computers.length<=256);
  const clients=new Set(),groups=new Map();
  for(const row of value.computers){
    require(exact(row,['client','approved','group','role'])&&id(row.client)&&!clients.has(row.client)&&typeof row.approved==='boolean'&&uuid(row.group)&&ROLES.includes(row.role)&&(!groups.has(row.group)||groups.get(row.group)===row.role));
    clients.add(row.client);groups.set(row.group,row.role);Object.freeze(row);
  }
  Object.freeze(value.computers);return Object.freeze(value);
}
export function connectedComputerReview(value,request){
  require(exact(value,REVIEW_KEYS)&&Number.isSafeInteger(value.revision)&&value.revision>=0&&value.revision<Number.MAX_SAFE_INTEGER&&KINDS.includes(value.kind)&&id(value.source)&&id(value.target)&&uuid(value.source_group)&&uuid(value.target_group)&&ROLES.includes(value.role));
  require(value.kind===request.kind&&value.source===request.source&&value.target===request.target&&(request.role===undefined||value.role===request.role));
  require(value.shares_private_access===['link','replace'].includes(value.kind)&&value.revokes_source===['replace','revoke'].includes(value.kind));
  return Object.freeze({...value});
}
function original(value,pending){
  require(exact(value,['actor','fingerprint','revision','group','role','kind','review'])&&['actor','fingerprint'].every(key=>typeof value[key]==='string'&&/^[a-f0-9]{64}$/.test(value[key])));
  const review=connectedComputerReview(value.review,pending.review);
  require(REVIEW_KEYS.every(key=>review[key]===pending.review[key])&&value.revision===review.revision+1&&value.group===review.target_group&&value.role===review.role&&value.kind===review.kind);
  return value;
}
const element=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
const button=(text,action)=>{const node=element('button',text);node.type='button';node.onclick=action;return node;};

// This screen borrows the current HA browser connection and the existing v2
// reviewed operations. It never supplies an actor, role grant or ownership claim.
export class ConnectedComputers{
  constructor(panel){this.panel=panel;this.epoch=0;this.busy=false;this.state=null;this.pending=null;}
  active(){return this.panel.gateway.active()&&this.panel.roleMode;}
  close(){this.epoch++;this.busy=false;this.state=null;this.confirmation?.close();this.confirmation?.remove();this.confirmation=null;}
  adopt(value){this.state=connectedComputerState(value);this.draw();}
  async call(op,fields={}){
    const hass=this.panel.workspace.hass,connection=hass?.connection,epoch=this.epoch;
    require(this.active()&&hass?.callWS&&connection?.connected!==false);
    const reply=await hass.callWS({type:'vestahome/library',action:'request',payload:JSON.stringify({version:2,op,...fields})});
    require(this.active()&&epoch===this.epoch&&this.panel.workspace.hass===hass&&hass.connection===connection&&connection?.connected!==false);
    require(exact(reply,['payload'])&&typeof reply.payload==='string'&&new TextEncoder().encode(reply.payload).length<=256*1024);
    const decoded=JSON.parse(reply.payload);require(exact(decoded,['version','result'])&&decoded.version===2);return decoded.result;
  }
  lock(){if(this.host)for(const node of this.host.querySelectorAll('button,select'))node.disabled=this.busy||this.panel.busy||this.panel.gateway.busy||(!this.state&&node!==this.originalButton)||(Boolean(this.pending)&&node!==this.originalButton&&!(this.state?.restore_pending&&node===this.restoreButton))||(this.state?.restore_pending&&node!==this.restoreButton&&node!==this.originalButton);}
  async refresh(){this.adopt(await this.call('computer_status'));}
  async review(kind,source,target=source,role){
    if(this.busy||this.pending||!this.active()||!this.state||this.state.restore_pending)return;
    const request={kind,source,target,...(role===undefined?{}:{role})},state=this.state,epoch=this.epoch;
    this.busy=true;this.lock();boardFeedback(this.feedback);
    try{
      const proposal=connectedComputerReview(await this.call('computer_review',request),request);
      require(BigInt(proposal.revision)===BigInt(state.revision));
      if(this.state!==state)return;
      this.confirm(proposal,state);
    }catch{if(epoch===this.epoch)boardFeedback(this.feedback,T.error,'error');}
    finally{if(epoch===this.epoch){this.busy=false;this.lock();}}
  }
  confirm(proposal,state){
    const dialog=this.confirmation=element('dialog'),heading=element('h2',T.reviewTitle),body=element('div'),footer=element('footer');
    for(const [label,value]of [[T.source,proposal.source],[T.destination,proposal.target],[T.resultingRole,proposal.role]])body.append(element('p',`${label}: ${value}`));
    if(proposal.shares_private_access){const warning=element('p',T.privateWarning);warning.className='text-warning';body.append(warning);}
    if(proposal.revokes_source){const warning=element('p',T.replaceWarning);warning.className='text-warning';body.append(warning);}
    if(proposal.kind==='role')body.append(element('p',T.groupWarning));
    const cancel=button(T.cancel,()=>dialog.close()),apply=button(T.confirm,()=>{dialog.close();if(this.state===state)this.commit(proposal);});
    cancel.dataset.close='';apply.className='primary';footer.append(cancel,apply);dialog.append(heading,body,footer);this.panel.workspace.shadowRoot.append(dialog);dialogChrome(dialog);
    dialog.onclose=()=>{dialog.remove();if(this.confirmation===dialog)this.confirmation=null;};dialog.showModal();cancel.focus();
  }
  async commit(review){
    if(this.busy||this.panel.busy||this.panel.gateway.busy||this.pending||!this.active())return;
    const hass=this.panel.workspace.hass;
    this.pending={operation:crypto.randomUUID(),review,hass,connection:hass.connection};
    this.busy=true;this.lock();const epoch=this.epoch,pending=this.pending;
    try{original(await this.call('computer_commit',{operation:pending.operation,review,confirmed:true}),pending);this.pending=null;this.state=null;await this.refresh();boardFeedback(this.feedback,T.saved,'success');}
    catch{if(epoch===this.epoch)boardFeedback(this.feedback,this.pending?T.uncertain:T.error,'error');}
    finally{if(epoch===this.epoch){this.busy=false;this.draw();}}
  }
  async checkOriginal(){
    if(this.busy||!this.pending||!this.active())return;
    const pending=this.pending,hass=this.panel.workspace.hass;
    if(hass!==pending.hass||hass.connection!==pending.connection){boardFeedback(this.feedback,T.session,'error');return;}
    this.busy=true;this.lock();const epoch=this.epoch;
    try{
      const value=await this.call('computer_original',{operation:pending.operation});
      if(value===null){boardFeedback(this.feedback,T.originalMissing,'error');return;}
      original(value,pending);this.pending=null;this.state=null;await this.refresh();boardFeedback(this.feedback,T.saved,'success');
    }catch{if(epoch===this.epoch)boardFeedback(this.feedback,this.pending?T.uncertain:T.error,'error');}
    finally{if(epoch===this.epoch){this.busy=false;this.draw();}}
  }
  async releaseRestore(){
    if(this.busy||!this.state?.restore_pending||!this.active())return;
    const state=this.state;this.panel.confirm(T.releaseTitle,T.hold,async()=>{
      if(this.busy||this.state!==state||!this.active())return;
      this.busy=true;this.lock();const epoch=this.epoch;
      try{
        const value=await this.call('computer_restore_review',{revision:state.revision,confirmed:true});
        require(exact(value,['policy_revision','fresh_approval_required'])&&value.fresh_approval_required===true&&typeof value.policy_revision==='string'&&BigInt(value.policy_revision)===BigInt(state.revision)+1n);
        await this.refresh();boardFeedback(this.feedback,T.saved,'success');
      }catch{if(epoch===this.epoch){this.state=null;boardFeedback(this.feedback,T.error,'error');}}
      finally{if(epoch===this.epoch){this.busy=false;this.draw();}}
    });
  }
  draw(){
    if(!this.host){this.host=element('section');this.host.className='connected-computers';this.panel.q('[data-sharing-page="computers"]').append(this.host);}
    for(const node of this.host.parentElement.children)if(node!==this.host)node.hidden=true;
    const prior=this.feedback?.textContent||'',priorState=this.feedback?.className.includes('error')?'error':this.feedback?.className.includes('success')?'success':'idle',introduction=element('p',T.introduction),guide=element('p',T.guide);guide.className='muted';this.host.replaceChildren(introduction,guide);
    this.feedback=element('p');boardFeedback(this.feedback,prior,priorState);
    if(this.state){
      if(this.state.restore_pending){this.host.append(element('p',T.hold));this.restoreButton=button(T.release,()=>this.releaseRestore());this.host.append(this.restoreButton);}
      if(!this.state.computers.length)this.host.append(element('p',T.empty));
      for(const row of this.state.computers)this.host.append(this.row(row));
    }
    this.originalButton=button(T.checkOriginal,()=>this.checkOriginal());this.originalButton.hidden=!this.pending;this.host.append(this.feedback,this.originalButton);this.lock();
  }
  row(row){
    const root=element('section');root.className='computer-row';root.append(element('h4',row.client),element('p',row.approved?T.approved:T.revoked),element('p',`${T.group}: ${row.group}`));
    const role=element('select');for(const name of ROLES){const option=element('option',name);option.value=name;role.append(option);}role.value=row.role;root.append(validatedField(T.role,role));
    if(row.approved)root.append(button(T.changeRole,()=>this.review('role',row.client,row.client,role.value)));
    root.append(button(row.approved?T.revoke:T.approve,()=>this.review(row.approved?'revoke':'approve',row.client)));
    const peers=this.state.computers.filter(peer=>peer.approved&&peer.client!==row.client);
    if(peers.length){
      const target=element('select'),placeholder=element('option',T.choose);placeholder.value='';target.append(placeholder);
      for(const peer of peers){const option=element('option',peer.client);option.value=peer.client;target.append(option);}target.value='';root.append(validatedField(T.target,target));
      const selected=kind=>{if(target.value)this.review(kind,row.client,target.value);else setFieldError(target,T.choose);};
      if(row.approved)root.append(button(T.link,()=>selected('link')));
      root.append(button(T.replace,()=>selected('replace')));
    }
    return root;
  }
}
