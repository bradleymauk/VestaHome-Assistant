import {CONNECTED_COMPUTER_TEXT as T} from './connected-computer-text.js';
import {dialogChrome} from './dialog-chrome.js';
import {boardFeedback} from './board-feedback.js';
import {validatedField,setFieldError} from './field-validation.js';
import {authorBadge} from './author-badge.js';
import {watchRefresh} from './refresh-subscription.js';

const ROLES=['User','Owner','Admin'],KINDS=['role','link','replace','approve','revoke'];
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
    require(exact(row,['client','approved','group','role',...(Object.hasOwn(row||{},'app_version')?['app_version']:[]),...(Object.hasOwn(row||{},'label')?['label']:[])])&&id(row.client)&&!clients.has(row.client)&&typeof row.approved==='boolean'&&uuid(row.group)&&ROLES.includes(row.role)&&(!groups.has(row.group)||groups.get(row.group)===row.role));
    require(row.label===undefined||typeof row.label==='string'&&row.label.length>0&&row.label.trim()===row.label&&new TextEncoder().encode(row.label).length<=128&&!/\p{C}/u.test(row.label));
    require(row.app_version===undefined||row.app_version===null||(typeof row.app_version==='string'&&/^[0-9]{1,5}(?:\.[0-9]{1,5}){1,3}(?:[-+][A-Za-z0-9][A-Za-z0-9.+-]{0,47})?$/.test(row.app_version)));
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
  require(value.shares_private_access===['link','replace'].includes(value.kind)&&value.revokes_source===['replace','revoke'].includes(value.kind));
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
const button=(text,action)=>{const node=element('button',text);node.type='button';node.onclick=action;return node;};

// This screen borrows the current HA browser connection and the existing v2
// reviewed operations. It never supplies an actor, role grant or ownership claim.
export class ConnectedComputers{
  constructor(panel){this.panel=panel;this.epoch=0;this.busy=false;this.state=null;this.pending=null;}
  active(){return this.panel.gateway.active();}
  close(){this.refreshWatch?.stop();this.refreshWatch=null;this.epoch++;this.busy=false;this.state=null;this.selected=null;this.updateHeader(null);this.confirmation?.close();this.confirmation?.remove();this.confirmation=null;}
  adopt(value){this.state=connectedComputerState(value);this.draw();}
  watch(){
    if(this.refreshWatch){this.refreshWatch.resume();return;}let epoch=this.epoch;
    this.refreshWatch=watchRefresh(this.panel.workspace,{scope:'computers',
      blocked:()=>epoch!==this.epoch||!this.active()||this.busy||this.panel.busy||!!this.pending||!!this.panel.confirmation?.open||!!this.confirmation?.open,
      read:async()=>{const state=this.state,readEpoch=epoch,value=connectedComputerState(await this.call('computer_status'));if(readEpoch!==this.epoch||!this.active()||state!==this.state||this.busy||this.panel.busy)return false;if(state)require(BigInt(value.revision)>=BigInt(state.revision));if(!state||value.revision!==state.revision)this.adopt(value);},
      closed:()=>{if(epoch===this.epoch&&this.active()){const watch=this.refreshWatch;this.refreshWatch=null;this.close();this.panel.confirmation?.close();this.refreshWatch=watch;epoch=this.epoch;this.draw();}}});
  }
  async call(op,fields={}){
    const hass=this.panel.workspace.hass,connection=hass?.connection,epoch=this.epoch;
    if(op!=='computer_status'&&this.refreshWatch)await this.refreshWatch.drain();
    require(epoch===this.epoch&&this.active()&&hass?.callWS&&connection?.connected!==false);
    const reply=await hass.callWS({type:'vestahome/library',action:'request',payload:JSON.stringify({version:2,op,...fields})});
    require(this.active()&&epoch===this.epoch&&this.panel.workspace.hass===hass&&hass.connection===connection&&connection?.connected!==false);
    require(exact(reply,['payload'])&&typeof reply.payload==='string'&&new TextEncoder().encode(reply.payload).length<=256*1024);
    const decoded=JSON.parse(reply.payload);require(exact(decoded,['version','result'])&&decoded.version===2);return decoded.result;
  }
  lock(){if(this.host)for(const node of this.host.querySelectorAll('button,select,input'))node.disabled=node.dataset.unavailable==='true'||this.busy||this.panel.busy||this.panel.gateway.busy||(!this.state&&node!==this.originalButton)||(Boolean(this.pending)&&node!==this.originalButton&&!(this.state?.restore_pending&&node===this.restoreButton))||(this.state?.restore_pending&&node!==this.restoreButton&&node!==this.originalButton);this.refreshWatch?.poke();}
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
    this.pending={auto:true,operation:crypto.randomUUID(),revision,enabled,hass,connection:hass.connection};
    const pending=this.pending;this.busy=true;this.lock();
    try{autoOriginal(await this.call('computer_auto',{operation:pending.operation,revision,enabled,confirmed:true}),pending);this.pending=null;this.state=null;await this.refresh();boardFeedback(this.feedback,T.saved,'success');}
    catch{if(epoch===this.epoch)boardFeedback(this.feedback,this.pending?T.uncertain:T.error,'error');}
    finally{if(epoch===this.epoch){this.busy=false;this.draw();}}
  }
  async refresh(){this.adopt(await this.call('computer_status'));}
  async review(kind,source,target=source,role){
    if(this.busy||this.pending||!this.active()||!this.state||this.state.restore_pending)return;
    const request={kind,source,target,...(role===undefined?{}:{role})},state=this.state,epoch=this.epoch;
    if(['link','replace'].includes(kind)&&state.group_customizations)request.primary=state.computers.find(row=>row.client===target)?.group;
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
    body.className='connected-access-review';
    if(proposal.kind==='role'){
      body.className+=' connected-role-review';const result=element('p'),value=element('strong',proposal.role);value.className='connected-new-role';result.append(element('span',`${T.newRole}: `),value);body.append(element('p',T.groupWarning),result);
      const members=element('ul');for(const row of state.computers.filter(row=>row.group===proposal.source_group))members.append(element('li',row.client));body.append(members);
    }else{
      const identities=element('dl');identities.className='connected-review-identities';
      for(const [label,value]of [[T.source,proposal.source],[T.destination,proposal.target],[T.resultingRole,proposal.role]])identities.append(element('dt',`${label}:`),element('dd',value));body.append(identities);
    }
    let primary;
    if(proposal.primary_group!==undefined){primary=element('select');for(const group of new Set([proposal.source_group,proposal.target_group])){const option=element('option',state.group_customizations?.[group]?.name||T.userUnavailable);option.value=group;primary.append(option);}primary.value=proposal.primary_group;const field=validatedField(T.primaryUser,primary);field.className+=' connected-primary-user';body.append(field);}
    if(proposal.shares_private_access){const warning=element('p',T.privateWarning);warning.className='text-warning';body.append(warning);}
    if(proposal.revokes_source){const warning=element('p',T.replaceWarning);warning.className='text-warning';body.append(warning);}
    const cancel=button(T.cancel,()=>dialog.close()),apply=button(T.confirm,()=>{dialog.close();if(this.state===state){if(primary&&primary.value!==proposal.primary_group)this.commitPrimary(proposal,state,primary.value);else this.commit(proposal);}});
    cancel.dataset.close='';apply.className='primary';footer.append(cancel,apply);dialog.append(heading,body,footer);this.panel.workspace.shadowRoot.append(dialog);dialogChrome(dialog);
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
      const value=await this.call(pending.auto?'computer_auto_original':'computer_original',{operation:pending.operation});
      if(value===null){boardFeedback(this.feedback,T.originalMissing,'error');return;}
      if(pending.auto)autoOriginal(value,pending);else original(value,pending);this.pending=null;this.state=null;await this.refresh();boardFeedback(this.feedback,T.saved,'success');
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
    const prior=this.feedback?.textContent||'',priorState=this.feedback?.className.includes('error')?'error':this.feedback?.className.includes('success')?'success':'idle';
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
  }
  navigate(client){this.selected=client;this.draw();const heading=this.profileHeader?.querySelector('h3')||this.host.querySelector('h3');if(heading){heading.tabIndex=-1;heading.focus();}}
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
  computerHeading(row){const heading=element('header'),status=element('span',row.approved?T.approved:T.revoked);heading.className='connected-computer-heading';status.className=row.approved?'connected-role text-success':'connected-role';heading.append(element('h3',row.label||T.computerUnavailable),status);return heading;}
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
        const summary=element('div'),identity=element('div'),status=element('small',row.approved?T.approved:T.revoked),details=button(T.details,()=>this.navigate(row.client));summary.className='connected-computer-summary';status.className=row.approved?'text-success':'muted';identity.append(element('strong',row.label||T.computerUnavailable),status);details.dataset.buttonFamily='Secondary';details.setAttribute('aria-label',`${T.details} — ${row.label||T.computerUnavailable}`);summary.append(identity,details);group.append(summary);
      }
      this.host.append(group);
    }
    const guide=element('details');guide.className='connected-role-guide';guide.append(element('summary','About roles'));
    for(const role of ROLES){const paragraph=element('p');paragraph.append(element('strong',role),element('br'),element('span',T.roleHelp[role]));guide.append(paragraph);}
    const divider=element('hr');divider.className='connected-overview-divider';
    guide.append(element('p',T.guideCommon));this.host.append(divider,guide);
  }
  row(row){
    const root=element('section');root.className='connected-computer-detail';if(!this.profileHeader)root.append(this.computerHeading(row));
    const members=this.state.computers.filter(peer=>peer.group===row.group),roles=element('section');roles.className='connected-detail-block';roles.append(element('h4',members.length>1?T.sharedRole:T.computerRole));
    if(members.length>1)roles.append(element('p',T.groupWarning));
    if(row.approved){const role=element('select'),controls=element('div'),change=button(T.changeRole,()=>this.review('role',row.client,row.client,role.value));controls.className='connected-role-controls';role.setAttribute('aria-label',T.role);for(const name of ROLES){const option=element('option',name);option.value=name;option.title=T.roleHelp[name];role.append(option);}role.value=row.role;role.onchange=()=>{role.setAttribute('aria-description',T.roleHelp[role.value]);change.dataset.unavailable=String(role.value===row.role);change.disabled=role.value===row.role;this.lock();};role.onchange();controls.append(role,change);roles.append(controls);}
    else roles.append(element('p',`${T.role}: ${row.role}`));root.append(roles);
    const access=element('section'),accessActions=element('div'),accessAction=button(row.approved?T.revoke:T.approve,()=>this.review(row.approved?'revoke':'approve',row.client));access.className='connected-detail-block';accessActions.className='connected-access-actions';accessAction.dataset.buttonFamily=row.approved?'Destructive':'Primary';accessActions.append(accessAction);access.append(element('h4',T.access),element('p',T.accessHelp),accessActions);root.append(access);
    const linked=element('section');linked.className='connected-detail-block';linked.append(element('h4',T.linked),element('p',T.linkedHelp));
    const others=members.filter(peer=>peer.client!==row.client);
    if(others.length){const list=element('ul');for(const peer of others)list.append(element('li',`${peer.client} · ${peer.approved?T.approved:T.revoked}`));linked.append(list);}else linked.append(element('p',T.notLinked));
    const peers=this.state.computers.filter(peer=>peer.approved&&peer.client!==row.client);
    if(peers.length){
      const target=element('select'),placeholder=element('option',T.choose);placeholder.value='';target.append(placeholder);
      const controls=element('div');controls.className='connected-link-controls';for(const peer of peers){const option=element('option',peer.client);option.value=peer.client;target.append(option);}target.value='';controls.append(validatedField(T.target,target));
      const selected=kind=>{if(target.value)this.review(kind,row.client,target.value);else setFieldError(target,T.choose);};
      if(row.approved)controls.append(button(T.link,()=>selected('link')));
      controls.append(button(T.replace,()=>selected('replace')));
      const targetChanged=()=>{for(const action of controls.querySelectorAll('button')){action.dataset.unavailable=String(!target.value);action.disabled=!target.value;}this.lock();};target.onchange=targetChanged;targetChanged();linked.append(controls);
    }
    root.append(linked);
    const version=element('p',`${T.version}: ${row.app_version||T.versionUnavailable}`);version.className='connected-version';root.append(version);
    const technical=element('details'),table=element('table'),body=element('tbody');table.className='connected-technical-table';
    for(const [label,value]of [[T.enrollment,row.client],[T.group,row.group]]){const entry=element('tr'),heading=element('th',label);heading.scope='row';entry.append(heading,element('td',value));body.append(entry);}
    table.append(body);technical.append(element('summary',T.technical),table);root.append(technical);
    return root;
  }
}
