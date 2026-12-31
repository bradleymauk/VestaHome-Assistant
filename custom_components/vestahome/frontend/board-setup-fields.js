import {boardDetailsEditor,validateBoardDetails,applyBoardDetailsErrors,setBoardFieldError} from './board-details-editor.js';
import {BOARD_TEXT as T} from './board-management-text.js';
import {boardFeedback} from './board-feedback.js';
import {chooseConfigurationFile,importConfigurationForm,configurationFile} from './board-configuration-file.js';

export function closeRoomReconciliation(actions){const review=actions.roomReview;actions.roomReview=null;review?.host.remove();}
export function reconcileImportedRoom(actions,area,changed,incoming){
  closeRoomReconciliation(actions);const parent=actions.dialog,generation=actions.generation,snapshot=actions.panel.snapshot;
  const help=document.createElement('p');help.className='text-secondary room-reconciliation';help.textContent=(incoming||T.noArea)+' · '+(snapshot?.areas?.length?T.reconcileRoomHelp:T.reconcileRoomEmpty);
  area.before(help);actions.roomReview={host:help,select:area};
  queueMicrotask(()=>{if(actions.dialog===parent&&actions.generation===generation&&actions.panel.snapshot===snapshot&&parent.open)area.parentElement?.querySelector('.area-trigger')?.focus();});
}

export const setupCredentialValid=value=>typeof value==='string'&&value.trim().length<=512&&/^[\x21-\x7e]+$/.test(value.trim());

// Backup only the entered or newly issued transient key. Never read a stored credential.
function keyBackupActions(actions,key,token,help){
  const commands=document.createElement('div'),copy=document.createElement('button'),download=document.createElement('button');commands.className='board-setup-key-actions';
  for(const [button,label,path]of [[copy,T.copyKey,'M8 8h12v12H8z M4 16H2V2h14v2'],[download,T.downloadKey,'M3 3h15l3 3v15H3z M7 3v6h10V3 M7 21v-8h10v8']]){button.type='button';button.title=label;button.setAttribute('aria-label',label);button.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;commands.append(button);}
  const current=()=>actions.dialog?.open&&actions.key===key&&key.value&&key.isConnected!==false&&!actions.busy;
  copy.onclick=async()=>{if(copy.disabled||!current())return;const captured=key.value.trim();try{await navigator.clipboard.writeText(captured);if(current()&&key.value.trim()===captured)help.textContent=T.keyCopied;}catch{if(current())help.textContent=T.keyCopyFailed;}};
  download.onclick=()=>{if(download.disabled||!current())return;let url;try{const text=configurationFile({...actions.configurationMetadata(),'Enablement Token':token.value.trim(),'Local API Key':key.value.trim()});url=URL.createObjectURL(new Blob([text],{type:'text/plain'}));const link=document.createElement('a');link.href=url;link.download='vestaboard.vestahome';link.click();}catch{if(current())help.textContent=T.keySaveFailed;}finally{if(url)URL.revokeObjectURL(url);}};
  const sync=()=>{for(const [button,available]of [[copy,key.readOnly?Boolean(key.value):setupCredentialValid(key.value)],[download,setupCredentialValid(token.value)&&setupCredentialValid(key.value)]]){button.disabled=actions.busy||!available;button.dataset.setupUnavailable=String(!available);button.title=available?button.getAttribute?.('aria-label')||button['aria-label']:button===copy?T.keyCopyUnavailable:T.keyBackupUnavailable;}};
  return {commands,sync};
}

// Creation, import and the native enablement reply share the same credential
// surface. The native flow remains the only owner of activation and validation.
function authenticationFields(actions,auth,activated=false){
  const existing=document.createElement('input'),token=document.createElement('input'),key=document.createElement('input');
  const modeLabel=document.createElement('label'),modeText=document.createElement('span');
  const tokenLabel=document.createElement('label'),keyLabel=document.createElement('label');
  const identity=document.createElement('div'),endpoint=document.createElement('p');
  const warning=document.createElement('p'),help=document.createElement('p');
  auth.className='board-setup-auth';identity.className='board-setup-identity';endpoint.className=help.className='muted';
  existing.type='checkbox';existing.checked=!activated&&actions.setupExisting===true;existing.disabled=activated;
  modeLabel.className='board-setup-check';modeText.textContent=T.existingKey;modeLabel.append(existing,modeText);
  for(const [control,label] of [[token,T.token],[key,T.key]]){
    control.type='password';control.autocomplete=activated?'off':'new-password';control.maxLength=512;
    control.title=T.credentialHelp;control.setAttribute('aria-label',label);control.setAttribute('aria-description',T.credentialHelp);
    control.readOnly=control.disabled=activated;
  }
  tokenLabel.className='board-setup-token-field';tokenLabel.textContent=T.token;tokenLabel.append(token);
  if(!activated){
    const request=document.createElement('a');
    request.dataset.setupTokenRequest='';request.title=T.requestToken;request.setAttribute('aria-label',T.requestToken);
    request.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 3h7v7 M21 3 10 14 M10 5H3v16h16v-7"/></svg>';
    request.href=T.tokenRequestUrl;request.target='_blank';request.rel='noopener noreferrer';tokenLabel.append(request);
  }
  const backup=keyBackupActions(actions,key,token,help),keyRow=document.createElement('span');
  keyLabel.className='board-setup-key-field';keyLabel.textContent=T.key;
  keyRow.className='board-setup-credential-row';keyRow.append(key,backup.commands);keyLabel.append(keyRow);
  warning.className='muted board-setup-backup-warning';warning.dataset.setupBackupWarning='';
  warning.textContent=T.keyBackupWarning;warning.hidden=!activated;
  auth.append(identity,endpoint,modeLabel,tokenLabel,keyLabel,warning,help);
  actions.secretFields=[token,key];
  return {existing,token,key,modeLabel,keyLabel,identity,endpoint,backup,warning,help};
}

function activatedFields(actions,info,product,{title,content,form,auth,save,back,submit}){
  const {generated_key:generated,generated_token:issuedToken,configuration_name:name,configuration_endpoint:origin,
    configuration_board_id:boardId,configuration_location:location,configuration_color:appearance,configuration_bit:bit}=info??{};
  if(typeof generated!=='string'||!generated||generated.length>4096||/[^\x21-\x7e]/.test(generated)
    ||!setupCredentialValid(issuedToken))throw new Error(T.setupFailed);
  const {key,token,identity,endpoint,backup,modeLabel}=authenticationFields(actions,auth,true);
  actions.setupStage=content.dataset.setupStage='authentication';title.textContent=T.authentication;
  identity.append(actions.panel.thumbnail(appearance,{name,product}));endpoint.textContent=origin;
  modeLabel.title=T.activationHelp;
  token.value=issuedToken;key.value=generated;actions.key=key;
  const metadata={'Name':name,'Board ID':boardId,'Location':location,'Product':product,
    'Color':appearance,'Bit':bit||'Heart','API':'Local','Endpoint':origin};
  actions.configurationMetadata=()=>metadata;
  form.append(auth);actions.setupFocus=save;
  save.textContent=T.verify;save.title=T.activateHelp;
  actions.syncSetup=()=>{
    backup.sync();
    save.disabled=back.disabled=actions.busy;
  };
  actions.syncSetup();
  // The native flow already holds the returned credential. Verification and
  // Back acknowledge that exact flow without resubmitting either secret.
  const advance=leave=>{
    if(actions.busy||actions.key!==key||!actions.dialog?.open)return;
    if(leave){actions.setupStage='details';actions.setupExisting=true;}
    return submit({action:leave?'back':'verify'});
  };
  save.onclick=()=>advance(false);back.onclick=()=>advance(true);
  form.onsubmit=event=>{event.preventDefault();return advance(false);};
  return true;
}

function noteTypeThumbnail(actions){
  return actions.panel.thumbnail('Black',{product:'Note'},null,true);
}

export function boardTypeChoices(actions,content,submit,available,footer=null){
  const cards=document.createElement('div');cards.className='board-type-cards';content.className='board-setup-types';
  for(const [kind,label]of [['board',T.vestaboard],['note',T.note],['array',T.noteArray]]){
    const button=document.createElement('button'),heading=document.createElement('span'),help=document.createElement('small');button.type='button';button.dataset.setupType=kind;heading.textContent=label;
    let visual;
    if(kind==='array'){visual=document.createElement('div');visual.className='board-type-array';for(let index=0;index<4;index++)visual.append(noteTypeThumbnail(actions));}
    else visual=kind==='note'?noteTypeThumbnail(actions):actions.panel.thumbnail('Black');
    const preview=document.createElement('div');preview.className='board-type-preview';preview.append(visual);
    button.append(preview,heading,help);
    if(kind==='array'||!available.includes(kind)){button.disabled=true;button.dataset.setupUnavailable='true';button.title=help.textContent=T.unsupported;}
    else button.onclick=()=>submit({next_step_id:kind});
    cards.append(button);
  }
  content.append(cards);if(available.includes('playground')){const playground=document.createElement('button');playground.type='button';playground.className='board-type-playground';playground.textContent=T.usePlayground;playground.onclick=()=>submit({next_step_id:'playground'});content.append(playground);}
  if(available.includes('import_configuration'))chooseConfigurationFile(actions,content,submit,{initial:true,buttonHost:footer||content,before:footer?.children[0]||null});
}

// The native flow owns admission and persistence; these are transient fields only.
export function boardSetupFields(actions,result,{title,content,footer,cancel,submit,feedback}){
  if(result.step_id==='import_configuration'){title.textContent=T.importConfiguration;importConfigurationForm(actions,result,content,submit);return true;}
  if(!['board','activated'].includes(result.step_id))return false;
  const product=result.description_placeholders?.configuration_product==='Note'?'Note':'Flagship';
  const isNote=product==='Note';
  actions.dialog.dataset.setupForm='';
  const form=document.createElement('form'),back=document.createElement('button'),save=document.createElement('button');
  back.type=save.type='button';back.textContent=T.back;save.className='primary';footer.insertBefore(back,cancel);footer.append(save);content.append(form);
  const auth=document.createElement('div');
  if(result.step_id==='activated')
    return activatedFields(actions,result.description_placeholders,product,{title,content,form,auth,save,back,submit});
  const defaults=Object.fromEntries((Array.isArray(result.data_schema)?result.data_schema:[]).map(row=>[row.name,row.default]));
  const options=document.createElement('div'),local=document.createElement('button'),cloud=document.createElement('button'),details=document.createElement('div');options.className='board-setup-options';local.type=cloud.type='button';local.textContent=T.localApi;cloud.textContent=T.cloudApi;const localHelp=document.createElement('small'),cloudHelp=document.createElement('small');localHelp.setAttribute('aria-hidden','true');cloudHelp.textContent=T.unsupported;local.append(localHelp);cloud.append(cloudHelp);cloud.disabled=true;cloud.dataset.setupUnavailable='true';options.append(local,cloud);content.append(options);
  const input=(type,value='')=>{const node=document.createElement('input');node.type=type;node.value=value;return node;};
  const boardId=input('text',(defaults.board_id||'').toUpperCase()),origin=input('text',defaults.origin||''),name=input('text',defaults.name||`Vestaboard ${product}`),appearance=input('hidden',defaults.appearance||'Black'),area=document.createElement('select'),polling=input('checkbox');
  const specialBit=input('hidden',defaults.special_bit||'Heart');
  polling.checked=defaults.polling!==false;
  const empty=document.createElement('option');empty.value='';empty.textContent=T.noArea;area.append(empty);
  for(const row of actions.panel.snapshot?.areas||[]){const option=document.createElement('option');option.value=row.area_id;option.textContent=row.name;area.append(option);}area.value=defaults.area_id||'';
  const sharedFields={boardId,origin,name,appearance,area,polling,bit:specialBit};
  const refreshIdentity=()=>identity.replaceChildren(actions.panel.thumbnail(appearance.value,{name:name.value,area_id:area.value||null,product}));
  const editor=boardDetailsEditor({fields:sharedFields,adding:true,showSpecialBit:!isNote,thumbnail:finish=>actions.panel.thumbnail(finish,isNote?{product}:null,finish,true),areas:actions.panel.snapshot?.areas||[],hass:actions.panel.workspace.hass,
    checkAddress:()=>checkAddress('test_address')});
  origin.addEventListener('input',()=>boardFeedback(feedback));
  // Both address actions are read-only. Keep the reviewed fields stable while
  // awaiting HA and restore them on failure without enabling a disabled field.
  async function checkAddress(action){
    if(actions.busy||actions.setupStage!=='details')return;
    boardFeedback(feedback);
    setBoardFieldError(origin);
    if(!origin.value.trim()){setBoardFieldError(origin,T.setupErrors.invalid_origin);return;}
    if(!origin.reportValidity())return;
    const controls=[...details.querySelectorAll('input'),...details.querySelectorAll('select')].filter(control=>!control.disabled);
    for(const control of controls)control.disabled=true;
    const address=origin.value;
    const current=()=>actions.setupStage==='details'&&origin.value===address&&form.isConnected!==false;
    let errors;
    try{
      const input=action==='test_address'?{board_id:'',origin:address}:draft();
      errors=await submit({...input,action},current);
    }
    finally{for(const control of controls)control.disabled=false;}
    if(errors&&current()){
      applyBoardDetailsErrors(sharedFields,errors);
      if(errors.origin)origin.focus();
    }
  }
  // Keep the name and address out of the credential form, including on Back.
  // Hidden password inputs can make Firefox treat a board name as a login.
  const authentication=document.createElement('form');
  details.append(editor);form.append(details);authentication.append(auth);
  const imported=result.description_placeholders?.import_ready==='true',locationField=[...editor.children].find(node=>node.dataset.boardField==='location'),importLocation=document.createElement('div');
  importLocation.className='board-details-fields';
  if(imported&&defaults.area_reviewed!==true&&!defaults.area_id){const name=result.description_placeholders.import_location||'',matches=(actions.panel.snapshot?.areas||[]).filter(row=>row.name.trim().toLowerCase()===name.trim().toLowerCase());area.value=matches.length===1?matches[0].area_id:defaults.area_id||'';}
  let importRoomChosen=defaults.area_reviewed===true;const locationMissing=()=>imported&&!area.value&&!importRoomChosen;
  const {existing,token,key,modeLabel,keyLabel,identity,endpoint,backup,warning,help}=authenticationFields(actions,auth);
  const sync=()=>{backup.sync();warning.hidden=!(existing.checked&&setupCredentialValid(token.value)&&setupCredentialValid(key.value));const unavailable=actions.setupStage==='authentication'&&(locationMissing()||!setupCredentialValid(token.value)||(existing.checked&&!setupCredentialValid(key.value)));save.disabled=unavailable;save.dataset.setupUnavailable=String(unavailable);save.title=T.activateHelp;};
  actions.syncSetup=sync;const mode=()=>{actions.setupExisting=existing.checked;key.value='';keyLabel.hidden=!existing.checked;help.textContent='';modeLabel.title=existing.checked?T.storageHelp:T.activationHelp;token.required=true;key.required=existing.checked;save.textContent=existing.checked?T.verify:T.enable;actions.key=existing.checked?key:token;sync();};existing.onchange=mode;token.oninput=key.oninput=()=>{help.textContent='';sync();};mode();
  // The native Note schema omits special_bit. Hiding its control alone still
  // sends an unsupported field to HA before the flow handler can run.
  const draft=()=>({board_id:boardId.value.trim(),origin:origin.value,name:name.value,appearance:appearance.value,...(isNote?{}:{special_bit:specialBit.value}),area_id:area.value,polling:polling.checked,...(imported?{area_reviewed:importRoomChosen}:{})});
  const stage=value=>{actions.setupStage=value;if(imported)(value==='authentication'?importLocation:editor).append(locationField);actions.setupFocus=value==='details'?boardId:value==='authentication'?token:null;content.dataset.setupStage=value;title.textContent=value==='api'?T.chooseApi:value==='details'?T.details:T.authentication;options.hidden=value!=='api';form.hidden=value==='api';content.replaceChildren(options,value==='authentication'?authentication:form);save.hidden=value==='api';save.textContent=value==='details'?T.next:existing.checked?T.verify:T.enable;token.value=key.value='';sync();if(value==='details')boardId.focus();if(value==='authentication'){refreshIdentity();endpoint.textContent=origin.value;token.focus();}};
  local.onclick=()=>stage('details');
  const advance=()=>{boardId.value=boardId.value.trim();if(actions.setupStage==='details'){if(validateBoardDetails(sharedFields,{adding:true})&&boardId.reportValidity()&&name.reportValidity()){return checkAddress('check_address');}return;}if(actions.setupStage==='authentication'&&!locationMissing()&&setupCredentialValid(token.value)&&token.reportValidity()&&(!existing.checked||(setupCredentialValid(key.value)&&key.reportValidity())))return submit({...draft(),enablement_token:token.value.trim(),...(existing.checked?{api_key:key.value.trim()}:{})});};
  save.onclick=advance;form.onsubmit=authentication.onsubmit=event=>{event.preventDefault();advance();};back.onclick=()=>{if(actions.setupStage==='authentication')stage('details');else if(actions.setupStage==='details')stage('api');else actions.begin();};
  applyBoardDetailsErrors(sharedFields,result.errors);
  const checked=result.description_placeholders?.address_checked_origin;
  if(result.description_placeholders?.import_ready==='true'){existing.checked=true;mode();}
  stage(['board_id','origin','name','area_id'].some(field=>result.errors?.[field])?'details':checked&&checked===defaults.origin?'authentication':actions.setupStage||'api');
  if(imported){
    token.value=defaults.enablement_token||'';key.value=defaults.api_key||'';auth.append(importLocation);
    const parent=actions.dialog,generation=actions.generation,snapshot=actions.panel.snapshot;
    const locationSync=event=>{if(actions.dialog!==parent||actions.generation!==generation||actions.panel.snapshot!==snapshot||event&&!parent.open)return;if(event)importRoomChosen=area.value==='';if(!locationMissing())closeRoomReconciliation(actions);setBoardFieldError(area,locationMissing()?'The imported location does not match a Home Assistant room. Select a room or No room to continue.':'');area.syncAreaPicker?.();refreshIdentity();sync();};
    area.addEventListener('change',locationSync);locationSync();if(locationMissing())reconcileImportedRoom(actions,area,locationSync,result.description_placeholders.import_location);
  }
  actions.configurationMetadata=()=>({'Name':name.value,'Board ID':boardId.value.trim(),'Location':actions.panel.snapshot?.areas?.find(row=>row.area_id===area.value)?.name||(importRoomChosen?'No Area':result.description_placeholders?.import_location||'No Area'),'Product':product,'Color':appearance.value,'Bit':specialBit.value,'API':'Local','Endpoint':origin.value});return true;
}
