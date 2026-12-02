import {operationUuid} from './operation-uuid.js';
import {CONNECTED_COMPUTER_TEXT as T} from './connected-computer-text.js';
import {dialogChrome,confirmDialogOnEnter} from './dialog-chrome.js';
import {boardFeedback} from './board-feedback.js';
import {validatedField,setFieldError} from './field-validation.js';
import {authorBadge} from './author-badge.js';
import {watchRefresh} from './refresh-subscription.js';
import {ROLE_GUIDE} from './role-guide-data.js';
import {LIBRARY_EXPANDER_ICON} from './library-icons.js';
import {computerPicker} from './computer-picker.js';

const ROLES=['User','Owner','Admin'],KINDS=['role','link','replace','approve','revoke','forget'];
const id=value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value);
const uuid=value=>typeof value==='string'&&/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join()===keys.slice().sort().join();
const require=value=>{if(!value)throw Error(T.error);};
const autoOriginal=(value,pending)=>{require(exact(value,['actor','revision','enabled'])&&typeof value.actor==='string'&&/^[a-f0-9]{64}$/.test(value.actor)&&Number.isSafeInteger(value.revision)&&BigInt(value.revision)===BigInt(pending.revision)+1n&&value.enabled===pending.enabled);return value;};
const REVIEW_KEYS=['revision','kind','source','target','source_group','target_group','role','shares_private_access','revokes_source'];
export function connectedComputerState(value){
  require(exact(value,['revision','auto_approve','restore_pending','computers',...(Object.hasOwn(value||{},'group_customizations')?['group_customizations']:[])])&&typeof value.revision==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value.revision)&&BigInt(value.revision)<9223372036854775807n&&typeof value.auto_approve==='boolean'&&typeof value.restore_pending==='boolean'&&Array.isArray(value.computers)&&value.computers.length<=256);
  const clients=new Set(),groups=new Map();
  for(const row of value.computers){
    const optionalFields=['app_version','label','platform'].filter(field=>Object.hasOwn(row||{},field));
    require(exact(row,['client','approved','group','role',...optionalFields])&&id(row.client)&&!clients.has(row.client)&&typeof row.approved==='boolean'&&uuid(row.group)&&ROLES.includes(row.role)&&(!groups.has(row.group)||groups.get(row.group)===row.role));
    require(row.label===undefined||typeof row.label==='string'&&row.label.length>0&&row.label.trim()===row.label&&new TextEncoder().encode(row.label).length<=128&&!/\p{C}/u.test(row.label));
    require(row.app_version===undefined||row.app_version===null||(typeof row.app_version==='string'&&/^[0-9]{1,5}(?:\.[0-9]{1,5}){1,3}(?:[-+][A-Za-z0-9][A-Za-z0-9.+-]{0,47})?$/.test(row.app_version)));
    require(row.platform===undefined||row.platform===null||row.platform==='Windows'||row.platform==='macOS');
    clients.add(row.client);groups.set(row.group,row.role);Object.freeze(row);
  }
  if(value.group_customizations!==undefined){
    require(value.group_customizations&&typeof value.group_customizations==='object'&&!Array.isArray(value.group_customizations)&&Object.keys(value.group_customizations).length<=256);
    for(const [group,profile]of Object.entries(value.group_customizations)){require(groups.has(group)&&exact(profile,['name','accent'])&&typeof profile.name==='string'&&profile.name.trim()===profile.name&&profile.name.length>0&&profile.name.length<=100&&!/[\u0000-\u001f\u007f]/.test(profile.name)&&/^#[0-9a-fA-F]{6}$/.test(profile.accent));Object.freeze(profile);}
    Object.freeze(value.group_customizations);
  }
  Object.freeze(value.computers);return Object.freeze(value);
}
export function connectedComputerReview(value,request){
  require(exact(value,[...REVIEW_KEYS,...(Object.hasOwn(value||{},'primary_group')?['primary_group']:[])])&&Number.isSafeInteger(value.revision)&&value.revision>=0&&value.revision<Number.MAX_SAFE_INTEGER&&KINDS.includes(value.kind)&&id(value.source)&&id(value.target)&&uuid(value.source_group)&&uuid(value.target_group)&&ROLES.includes(value.role));
  require(value.kind===request.kind&&value.source===request.source&&value.target===request.target&&(request.role===undefined||value.role===request.role));
  require(value.shares_private_access===['link','replace'].includes(value.kind)&&value.revokes_source===['replace','revoke','forget'].includes(value.kind));
  const primary=request.primary??request.primary_group;require(primary===undefined||value.primary_group===primary);
  require(value.primary_group===undefined||(value.shares_private_access&&[value.source_group,value.target_group].includes(value.primary_group)));
  return Object.freeze({...value});
}
function original(value,pending){
  require(exact(value,['actor','fingerprint','revision','group','role','kind','review'])&&['actor','fingerprint'].every(key=>typeof value[key]==='string'&&/^[a-f0-9]{64}$/.test(value[key])));
  const review=connectedComputerReview(value.review,pending.review);
  require([...REVIEW_KEYS,'primary_group'].every(key=>review[key]===pending.review[key])&&value.revision===review.revision+1&&value.group===review.target_group&&value.role===review.role&&value.kind===review.kind);
  return value;
}
const element=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
function computerTable(rows){
  const table=element('table'),body=element('tbody');table.className='connected-technical-table';
  for(const [label,value]of rows){const entry=element('tr'),heading=element('th',label);heading.scope='row';entry.append(heading,element('td',value));body.append(entry);}
  table.append(body);return table;
}
const button=(text,action)=>{const node=element('button',text);node.type='button';node.onclick=action;return node;};
function permissionMark(allowed){
  const mark=element('span',allowed?'✓':'✕');
  mark.className=allowed?'text-success':'text-error';mark.setAttribute('role','img');
  mark.setAttribute('aria-label',allowed?ROLE_GUIDE.allowed:ROLE_GUIDE.denied);return mark;
}
function expanderSummary(label){
  const summary=element('summary');summary.className='settings-expander-summary';
  summary.innerHTML=LIBRARY_EXPANDER_ICON;summary.append(element('span',label));return summary;
}
function renderRolePermissions(matrix,role){
  matrix.replaceChildren();
  for(const section of ROLE_GUIDE.sections){
    const group=element('section'),list=element('ul');group.append(element('h4',section.heading),list);
    for(const row of section.rows){
      const item=element('li');
      item.append(permissionMark(row.allowed.includes(role)),element('span',row.text));list.append(item);
    }
    matrix.append(group);
  }
}
function rolePermissionsTable(){
  const table=element('table'),head=element('thead'),columns=element('tr');
  table.className='connected-role-matrix connected-permission-table';
  for(const label of [T.permission,...ROLES]){
    const cell=element('th',label);cell.scope='col';columns.append(cell);
  }
  head.append(columns);table.append(head);
  for(const section of ROLE_GUIDE.sections){
    const body=element('tbody'),title=element('tr'),heading=element('th',section.heading);
    heading.colSpan=ROLES.length+1;heading.scope='rowgroup';title.append(heading);body.append(title);
    for(const row of section.rows){
      const entry=element('tr'),label=element('th',row.text);label.scope='row';entry.append(label);
      for(const role of ROLES){
        const cell=element('td');cell.append(permissionMark(row.allowed.includes(role)));entry.append(cell);
      }
      body.append(entry);
    }
    table.append(body);
  }
  return table;
}

// This screen borrows the current HA browser connection and the existing v2
// reviewed operations. It never supplies an actor, role grant or ownership claim.
export class ConnectedComputers{
  constructor(panel){this.panel=panel;this.epoch=0;this.busy=false;this.state=null;this.pending=null;}
  active(){return this.panel.gateway.active();}
  get needsReadRetry(){return !this.state&&!this.pending&&this.feedback?.className.includes('error');}
  close(){this.disposePickers();this.refreshWatch?.stop();this.refreshWatch=null;this.epoch++;this.busy=false;this.state=null;this.selected=null;this.updateHeader(null);this.confirmation?.close();this.confirmation?.remove();this.confirmation=null;const permissions=this.permissions;this.permissions=null;permissions?.close();permissions?.remove();}
  disposePickers(){for(const select of this.computerPickers||[])select.disposeAreaPicker?.();this.computerPickers=[];}
  adopt(value){const state=connectedComputerState(value);if(this.needsReadRetry)boardFeedback(this.feedback);this.state=state;this.draw();}
  watch(){
    if(this.refreshWatch){this.refreshWatch.resume();return;}let epoch=this.epoch;
    this.refreshWatch=watchRefresh(this.panel.workspace,{scope:'computers',
      blocked:()=>epoch!==this.epoch||!this.active()||this.busy||this.panel.busy||this.panel.gateway.busy||this.panel.gateway.opening||!!this.pending||!!this.panel.confirmation?.open||!!this.confirmation?.open||!!this.permissions?.open,
      read:async()=>{
        const state=this.state,readEpoch=epoch,value=connectedComputerState(await this.call('computer_status'));
        if(readEpoch!==this.epoch||!this.active()||state!==this.state||this.busy||this.panel.busy)return false;
        if(state)require(BigInt(value.revision)>=BigInt(state.revision));
        if(!state||value.revision!==state.revision)this.adopt(value);
        return this.panel.gateway.refreshPairing?.();
      },
      closed:()=>{if(epoch===this.epoch&&this.active()){const watch=this.refreshWatch;this.refreshWatch=null;this.close();this.panel.confirmation?.close();this.refreshWatch=watch;epoch=this.epoch;this.draw();}}});
  }
  async call(op,fields={}){
    const hass=this.panel.workspace.hass,connection=hass?.connection,epoch=this.epoch;
    if(op!=='computer_status'&&this.refreshWatch)await this.refreshWatch.drain();
    const current=()=>epoch===this.epoch&&this.active()&&this.panel.workspace.hass?.connection===connection&&connection?.connected!==false;
    require(current()&&hass?.callWS);
    const reply=await hass.callWS({type:'vestahome/library',action:'request',payload:JSON.stringify({version:2,op,...fields})});
    require(current());
    require(exact(reply,['payload'])&&typeof reply.payload==='string'&&new TextEncoder().encode(reply.payload).length<=256*1024);
    const decoded=JSON.parse(reply.payload);require(exact(decoded,['version','result'])&&decoded.version===2);return decoded.result;
  }
  lock(){if(this.host)for(const node of this.host.querySelectorAll('button,select,input'))node.disabled=node.dataset.unavailable==='true'||this.busy||this.panel.busy||this.panel.gateway.busy||(!this.state&&node!==this.originalButton)||(Boolean(this.pending)&&node!==this.originalButton&&!(this.state?.restore_pending&&node===this.restoreButton))||(this.state?.restore_pending&&node!==this.restoreButton&&node!==this.originalButton);for(const select of this.computerPickers||[])select.syncSelectionPicker?.();this.refreshWatch?.poke();}
  reviewAuto(enabled){
    if(this.busy||this.panel.busy||this.panel.gateway.busy||this.pending||!this.active()||!this.state||this.state.restore_pending||enabled===this.state.auto_approve)return;
    const state=this.state,epoch=this.epoch;
    this.panel.confirm(enabled?T.autoEnable:T.autoDisable,enabled?T.autoWarning:T.autoDisableWarning,()=>{
      if(epoch===this.epoch&&this.state===state)return this.commitAuto(enabled,state.revision);
    });
  }
  async commitAuto(enabled,revision){
    if(this.busy||this.panel.busy||this.panel.gateway.busy||this.pending||!this.active()||!this.state||this.state.restore_pending||this.state.revision!==revision||this.state.auto_approve===enabled)return;
    const hass=this.panel.workspace.hass,epoch=this.epoch;
    this.pending={auto:true,operation:operationUuid(),revision,enabled,connection:hass.connection};
    const pending=this.pending;this.busy=true;this.lock();
    try{autoOriginal(await this.call('computer_auto',{operation:pending.operation,revision,enabled,confirmed:true}),pending);this.pending=null;this.state=null;await this.refresh();boardFeedback(this.feedback);}
    catch{if(epoch===this.epoch)boardFeedback(this.feedback,this.pending?T.uncertain:T.error,'error');}
    finally{if(epoch===this.epoch){this.busy=false;this.draw();}}
  }
  async refresh(){this.adopt(await this.call('computer_status'));}
  async refreshAfterCommit(receipt){
    const value=connectedComputerState(await this.call('computer_status'));
    const revision=BigInt(value.revision), committed=BigInt(receipt.revision);
    require(revision>=committed);
    if(revision===committed&&receipt.kind==='approve')
      require(value.computers.some(row=>row.client===receipt.review.source&&row.approved));
    if(revision===committed&&receipt.kind==='forget')
      require(!value.computers.some(row=>row.client===receipt.review.source));
    if(receipt.kind==='forget'&&this.selected===receipt.review.source)this.selected=null;
    this.adopt(value);
  }
  async review(kind,source,target=source,role){
    if(this.busy||this.pending||!this.active()||!this.state||this.state.restore_pending)return;
    if(kind==='approve'&&this.panel.gateway.computerPair?.(source)){
      await this.panel.gateway.approveComputerPair(source);return;
    }
    const request={kind,source,target,...(role===undefined?{}:{role})},state=this.state,epoch=this.epoch;
    if(['link','replace'].includes(kind)&&state.group_customizations)request.primary=state.computers.find(row=>row.client===target)?.group;
    this.busy=true;this.lock();boardFeedback(this.feedback);
    let approval;
    try{
      const proposal=connectedComputerReview(await this.call('computer_review',request),request);
      require(BigInt(proposal.revision)===BigInt(state.revision));
      if(this.state!==state)return;
      if(kind==='approve')approval=proposal;
      else this.confirm(proposal,state);
    }catch{if(epoch===this.epoch)boardFeedback(this.feedback,T.error,'error');}
    finally{if(epoch===this.epoch){this.busy=false;this.lock();}}
    if(approval&&epoch===this.epoch&&this.state===state)await this.commit(approval);
  }
  confirm(proposal,state){
    const forget=proposal.kind==='forget',destructive=forget||proposal.kind==='revoke';
    const dialog=this.confirmation=element('dialog'),heading=element('h2',forget?T.forgetTitle:proposal.kind==='revoke'?T.revokeTitle:T.reviewTitle),body=element('div'),footer=element('footer');
    if(destructive)dialog.className='computer-removal-confirmation';
    body.className='connected-access-review';
    if(proposal.kind==='role'){
      body.className+=' connected-role-review';const result=element('p'),value=element('strong',proposal.role);value.className='connected-new-role';result.append(element('span',`${T.newRole}: `),value);body.append(element('p',T.groupWarning),result);
      const members=element('ul'),profile=state.group_customizations?.[proposal.source_group];
      members.setAttribute('role','list');
      for(const row of state.computers.filter(row=>row.group===proposal.source_group)){
        const member=element('li');
        member.append(authorBadge(profile?.name||row.label,{accent:profile?.accent,showTooltip:false}),
          element('span',row.label||T.computerUnavailable));
        members.append(member);
      }
      body.append(members);
    }else if(!destructive){
      const identities=element('dl');identities.className='connected-review-identities';
      for(const [label,value]of [[T.source,proposal.source],[T.destination,proposal.target],[T.resultingRole,proposal.role]])identities.append(element('dt',`${label}:`),element('dd',value));body.append(identities);
    }
    let primary;
    if(proposal.primary_group!==undefined){primary=element('select');for(const group of new Set([proposal.source_group,proposal.target_group])){const option=element('option',state.group_customizations?.[group]?.name||T.userUnavailable);option.value=group;primary.append(option);}primary.value=proposal.primary_group;const field=validatedField(T.primaryUser,primary);field.className+=' connected-primary-user';body.append(field);}
    if(proposal.shares_private_access){const warning=element('p',T.privateWarning);warning.className='text-warning';body.append(warning);}
    if(forget){
      const row=state.computers.find(value=>value.client===proposal.source),profile=state.group_customizations?.[proposal.source_group],identity=element('p');
      identity.append(authorBadge(profile?.name||row?.label,{accent:profile?.accent,showTooltip:false}),element('span',row?.label||T.computerUnavailable));
      body.append(identity,element('p',T.forgetWarning));
    }else if(proposal.revokes_source){const warning=element('p',T.replaceWarning);warning.className=proposal.kind==='revoke'?'text-primary':'text-warning';body.append(warning);}
    const cancel=button(T.cancel,()=>dialog.close()),apply=button(forget?T.confirmForget:proposal.kind==='revoke'?T.confirmRevoke:T.confirm,()=>{dialog.close();if(this.state===state){if(primary&&primary.value!==proposal.primary_group)this.commitPrimary(proposal,state,primary.value);else this.commit(proposal);}});
    cancel.dataset.close='';if(destructive)apply.dataset.buttonFamily='Destructive';else apply.className='primary';footer.append(cancel,apply);dialog.append(heading,body,footer);this.panel.workspace.shadowRoot.append(dialog);dialogChrome(dialog);confirmDialogOnEnter(dialog,apply);
    dialog.onclose=()=>{dialog.remove();if(this.confirmation===dialog)this.confirmation=null;this.refreshWatch?.poke();};dialog.showModal();cancel.focus();
  }
  async commitPrimary(proposal,state,primary){
    if(this.busy||this.pending||this.state!==state||!this.active())return;
    const epoch=this.epoch,request={kind:proposal.kind,source:proposal.source,target:proposal.target,role:proposal.role,primary};this.busy=true;this.lock();let reviewed;
    try{reviewed=connectedComputerReview(await this.call('computer_review',request),request);require(REVIEW_KEYS.every(key=>reviewed[key]===proposal[key]));}
    catch{if(epoch===this.epoch)boardFeedback(this.feedback,T.error,'error');}
    finally{if(epoch===this.epoch){this.busy=false;this.lock();}}
    if(reviewed&&epoch===this.epoch&&this.state===state)await this.commit(reviewed);
  }
  async commit(review){
    if(this.busy||this.panel.busy||this.panel.gateway.busy||this.pending||!this.active())return;
    const hass=this.panel.workspace.hass;
    this.pending={operation:operationUuid(),review,connection:hass.connection};
    this.busy=true;this.lock();const epoch=this.epoch,pending=this.pending;
    try{const receipt=original(await this.call('computer_commit',{operation:pending.operation,review,confirmed:true}),pending);this.pending=null;this.state=null;await this.refreshAfterCommit(receipt);boardFeedback(this.feedback);}
    catch{if(epoch===this.epoch)boardFeedback(this.feedback,this.pending?T.uncertain:T.error,'error');}
    finally{if(epoch===this.epoch){this.busy=false;this.draw();}}
  }
  async checkOriginal(){
    if(this.busy||!this.pending||!this.active())return;
    const pending=this.pending,hass=this.panel.workspace.hass;
    if(hass?.connection!==pending.connection||pending.connection?.connected===false){boardFeedback(this.feedback,T.session,'error');return;}
    this.busy=true;this.lock();const epoch=this.epoch;
    try{
      const value=await this.call(pending.auto?'computer_auto_original':'computer_original',{operation:pending.operation});
      if(value===null){boardFeedback(this.feedback,T.originalMissing,'error');return;}
      if(pending.auto)autoOriginal(value,pending);else original(value,pending);
      this.pending=null;this.state=null;
      if(pending.auto)await this.refresh();else await this.refreshAfterCommit(value);
      boardFeedback(this.feedback);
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
        await this.refresh();boardFeedback(this.feedback);
      }catch{if(epoch===this.epoch){this.state=null;boardFeedback(this.feedback,T.error,'error');}}
      finally{if(epoch===this.epoch){this.busy=false;this.draw();}}
    });
  }
  draw(){
    this.disposePickers();
    if(!this.host){this.host=element('section');this.host.className='connected-computers';this.panel.q('[data-sharing-page="computers"]').append(this.host);}
    for(const node of this.host.parentElement.children)if(node!==this.host)node.hidden=true;
    const prior=this.feedback?.textContent||'',priorState=this.feedback?.className.includes('error')?'error':'idle';
    this.host.replaceChildren();this.restoreButton=null;
    this.feedback=element('p');boardFeedback(this.feedback,prior,priorState);
    const selected=this.state?.computers.find(row=>row.client===this.selected);
    if(!selected)this.selected=null;
    this.updateHeader(selected);
    if(this.state){
      if(this.state.restore_pending){const hold=element('section');hold.className='connected-access-hold';hold.append(element('p',T.hold));this.restoreButton=button(T.release,()=>this.releaseRestore());hold.append(this.restoreButton);this.host.append(hold);}
      if(selected){if(!this.profileHeader)this.host.append(this.detailHeader(selected));this.host.append(this.row(selected));}
      else this.overview();
    }else this.host.append(element('p',T.unavailable));
    this.originalButton=button(T.checkOriginal,()=>this.checkOriginal());this.originalButton.hidden=!this.pending;this.host.append(this.feedback,this.originalButton);this.lock();
    this.panel.gateway.readRetry?.sync();
  }
  navigate(client){this.selected=client;this.draw();const heading=this.profileHeader?.querySelector('h3')||this.host.querySelector('h3');if(heading){heading.tabIndex=-1;heading.focus();}}
  hasUnpairRequest(row){
    const pending=this.panel.gateway.computerUnpair?.(row.client);
    return ['requested','reviewed'].includes(pending?.state);
  }
  unpairAction(row){
    if(!this.hasUnpairRequest(row))return null;
    const action=button(T.reviewUnpair,()=>this.navigate(row.client));
    action.dataset.buttonFamily='Destructive';
    return action;
  }
  identity(group){
    const profile=this.state?.group_customizations?.[group],identity=element('div');identity.className='connected-user-identity';
    identity.append(authorBadge(profile?.name,{accent:profile?.accent}),element('h4',profile?.name||T.userUnavailable));return identity;
  }
  detailHeader(row){
    const header=element('div'),back=button('',()=>this.navigate(null));header.className='connected-profile-header';back.className='connected-back';back.dataset.buttonFamily='Icon';back.setAttribute('aria-label','Back to VestaHome Users');back.title='Back to VestaHome Users';back.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 12H5m7 7-7-7 7-7"/></svg>';header.append(back,this.identity(row.group));return header;
  }
  updateHeader(selected){
    this.profileHeader?.remove();this.profileHeader=null;
    const header=this.panel.gateway.settings?.q?.('#settings-vestahome>.settings-page-header');
    if(!header?.querySelector)return;
    const subtitle=header.querySelector('.settings-subtitle');if(subtitle)subtitle.hidden=Boolean(selected);
    if(!this.state)return;
    if(!selected)return;
    this.profileHeader=element('div');this.profileHeader.append(this.detailHeader(selected),this.computerHeading(selected));
    header.append(this.profileHeader);
  }
  computerHeading(row){
    const heading=element('header'),status=this.computerStatus(row,{heading:true,tag:'span'});
    heading.className='connected-computer-heading';
    heading.append(this.computerName(row,'h3'),status);return heading;
  }
  computerStatus(row,{heading=false,tag='small'}={}){
    const pair=this.panel.gateway.computerPair?.(row.client),unpair=this.hasUnpairRequest(row);
    const status=element(tag,unpair?(heading?T.reviewUnpair:T.unpairPending):pair?T.pairPending:row.approved?T.approved:T.revoked);
    status.className='connected-role '+(unpair?'error':pair?'text-warning':row.approved?'text-success':'text-warning');
    return status;
  }
  computerName(row,tag){
    const name=element(tag,row.label||T.computerUnavailable),accent=this.state?.group_customizations?.[row.group]?.accent;
    if(accent)name.style.color=accent;
    return name;
  }
  overviewHeader(){const heading=element('header');heading.className='connected-section-heading';heading.append(element('h3',T.computers));return heading;}
  overview(){
    const label=element('label'),toggle=element('input'),before=element('hr'),after=element('hr');
    before.className=after.className='connected-overview-divider';
    label.className='settings-gateway-consent connected-overview-consent';label.title=T.autoHelp;
    toggle.type='checkbox';toggle.checked=this.state.auto_approve;toggle.setAttribute('aria-description',T.autoHelp);
    toggle.onchange=()=>{const enabled=toggle.checked;toggle.checked=this.state.auto_approve;this.reviewAuto(enabled);};
    label.append(toggle,element('span',T.autoApprove));this.host.append(before,label,after,this.overviewHeader());
    if(!this.state.computers.length){const empty=element('p',T.empty);empty.className='muted connected-empty';this.host.append(empty);}
    const groups=new Map();
    for(const row of this.state.computers){if(!groups.has(row.group))groups.set(row.group,[]);groups.get(row.group).push(row);}
    for(const members of groups.values()){
      const group=element('section'),header=element('header'),role=element('span',members[0].role);group.className='connected-group';header.className='connected-group-heading';role.className='connected-role';role.title=T.roleHelp[members[0].role];header.append(this.identity(members[0].group),role);group.append(header);
      for(const row of members){
        const pair=this.panel.gateway.computerPair?.(row.client),unpair=this.unpairAction(row);
        const summary=element('div'),name=this.computerName(row,'strong'),status=this.computerStatus(row),details=button(T.details,()=>this.navigate(row.client));summary.className='connected-computer-summary';details.dataset.buttonFamily='Secondary';details.setAttribute('aria-label',`${T.details} — ${row.label||T.computerUnavailable}`);summary.append(name,status);
        summary.append(unpair||details);
        group.append(summary);
      }
      this.host.append(group);
    }
    const guide=element('details');guide.className='connected-role-guide';guide.append(expanderSummary(T.aboutRoles));
    const picker=element('select'),matrix=element('div');picker.setAttribute('aria-label',T.role);matrix.className='connected-role-matrix';
    for(const role of ROLES){const option=element('option',role);option.value=role;picker.append(option);}
    picker.value=ROLES[0];
    const render=()=>renderRolePermissions(matrix,picker.value);
    picker.onchange=render;render();guide.append(picker,matrix);
    const divider=element('hr');divider.className='connected-overview-divider';this.host.append(divider,guide);
  }
  showRolePermissions(trigger){
    if(this.permissions?.open||!this.active())return;
    const dialog=element('dialog'),close=button(T.close,()=>dialog.close());
    dialog.className='connected-role-permissions';dialog.setAttribute('aria-label',T.rolePermissions);
    close.dataset.close='';
    dialog.append(element('h2',T.rolePermissions),rolePermissionsTable(),close);
    this.permissions=dialog;this.panel.workspace.shadowRoot.append(dialog);dialogChrome(dialog);
    dialog.onclose=()=>{
      dialog.remove();
      if(this.permissions!==dialog)return;
      this.permissions=null;if(trigger.isConnected)trigger.focus();this.refreshWatch?.poke();
    };
    dialog.showModal();close.focus();
  }
  row(row){
    const root=element('section');root.className='connected-computer-detail';if(!this.profileHeader)root.append(this.computerHeading(row));
    const members=this.state.computers.filter(peer=>peer.group===row.group),roles=element('section');roles.className='connected-detail-block';roles.append(element('h4',members.length>1?T.sharedRole:T.computerRole));
    if(members.length>1)roles.append(element('p',T.groupWarning));
    const pair=this.panel.gateway.computerPair?.(row.client),unpair=this.hasUnpairRequest(row);
    let role;
    if(row.approved||!pair){
      role=element('select');role.setAttribute('aria-label',T.role);
      for(const name of ROLES){
        const option=element('option',name);option.value=name;option.title=T.roleHelp[name];role.append(option);
      }
      role.value=row.role;
      const controls=element('div'),info=button('',()=>this.showRolePermissions(info));
      controls.className='connected-role-controls';
      info.className='connected-role-info';info.dataset.buttonFamily='Icon';info.title=T.rolePermissions;
      info.setAttribute('aria-label',T.rolePermissions);info.setAttribute('aria-haspopup','dialog');
      info.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/></svg>';
      controls.append(role,info);
      if(row.approved){
        const change=button(T.changeRole,()=>this.review('role',row.client,row.client,role.value));
        controls.append(change);
        role.onchange=()=>{
          role.setAttribute('aria-description',T.roleHelp[role.value]);
          change.dataset.unavailable=String(role.value===row.role);
          change.disabled=role.value===row.role;
          this.lock();
        };
      }else role.onchange=()=>role.setAttribute('aria-description',T.roleHelp[role.value]);
      role.onchange();roles.append(controls);
    }else roles.append(element('p',`${T.role}: ${row.role}`));
    root.append(roles);
    const access=element('section'),accessActions=element('div');
    const accessAction=unpair?button(T.approveUnpair,()=>this.panel.gateway.reviewComputerUnpair(row.client))
      :pair?button(T.approvePair,()=>this.panel.gateway.approveComputerPair(row.client))
      :button(row.approved?T.revoke:T.approve,()=>this.review(row.approved?'revoke':'approve',row.client,row.client,row.approved?undefined:role.value));
    access.className='connected-detail-block';accessActions.className='connected-access-actions';
    if(pair)accessAction.dataset.unavailable=String(!['requested','reviewed'].includes(pair.state));
    accessAction.dataset.buttonFamily=unpair||row.approved&&!pair?'Destructive':'Primary';
    if(unpair){
      const deny=button(T.denyUnpair,()=>this.panel.gateway.reviewComputerUnpair(row.client,{deny:true}));
      deny.dataset.buttonFamily='Secondary';accessActions.append(deny);
    }
    if(!row.approved&&!pair&&!unpair){
      const forget=button(T.forget,()=>this.review('forget',row.client));
      forget.dataset.buttonFamily='Destructive';accessActions.append(forget);
    }
    accessActions.append(accessAction);
    access.append(element('h4',unpair?T.reviewUnpair:pair?T.pairPending:T.access),element('p',unpair?T.unpairHelp:pair?T.pairingHelp:T.accessHelp),accessActions);root.append(access);
    const linked=element('section');linked.className='connected-detail-block';linked.append(element('h4',T.linked),element('p',T.linkedHelp));
    const others=members.filter(peer=>peer.client!==row.client);
    if(others.length){const list=element('ul');list.className='connected-linked-computers';for(const peer of others){const member=element('li');member.append(element('span',peer.label||T.computerUnavailable),this.computerStatus(peer));list.append(member);}linked.append(list);}else linked.append(element('p',T.notLinked));
    const peers=this.state.computers.filter(peer=>peer.approved&&peer.client!==row.client);
    if(peers.length){
      const target=element('select'),placeholder=element('option',T.choose);placeholder.value='';target.append(placeholder);
      const controls=element('div');controls.className='connected-link-controls';for(const peer of peers){const profile=this.state.group_customizations?.[peer.group],option=element('option',`${profile?.name||T.userUnavailable} · ${peer.label||T.computerUnavailable}`);option.value=peer.client;target.append(option);}target.value='';const field=validatedField(T.target,target);field.append(computerPicker(target,peers,this.state.group_customizations));controls.append(field);(this.computerPickers??=[]).push(target);
      const selected=kind=>{if(target.value)this.review(kind,row.client,target.value);else setFieldError(target,T.choose);};
      if(row.approved)controls.append(button(T.link,()=>selected('link')));
      controls.append(button(T.replace,()=>selected('replace')));
      const actions=[...controls.children].filter(node=>node.tagName?.toLowerCase()==='button');
      const targetChanged=()=>{for(const action of actions){action.dataset.unavailable=String(!target.value);action.disabled=!target.value;}this.lock();};target.onchange=targetChanged;targetChanged();linked.append(controls);
    }
    root.append(linked);
    root.append(computerTable([[T.platform,row.platform??T.platformUnknown],[T.version,row.app_version||T.versionUnavailable]]));
    const technical=element('details');
    technical.append(expanderSummary(T.technical),computerTable([[T.enrollment,row.client],[T.group,row.group]]));root.append(technical);
    return root;
  }
}
