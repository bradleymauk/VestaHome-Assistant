import {boardDetailsEditor,validateBoardDetails,applyBoardDetailsErrors,setBoardFieldError} from './board-details-editor.js';
import {BOARD_TEXT as T} from './board-management-text.js';
import {chooseConfigurationFile,importConfigurationForm,configurationFile} from './board-configuration-file.js';
import {areaPicker} from './area-picker.js';
import {dialogChrome} from './dialog-chrome.js';

export function closeRoomReconciliation(actions){const review=actions.roomReview;actions.roomReview=null;if(review){review.select.disposeAreaPicker?.();review.dialog.close();review.dialog.remove();}}
export function reconcileImportedRoom(actions,area,changed,incoming){
  closeRoomReconciliation(actions);const parent=actions.dialog,generation=actions.generation,snapshot=actions.panel.snapshot;
  const dialog=document.createElement('dialog'),heading=document.createElement('h2'),help=document.createElement('p'),label=document.createElement('label'),select=document.createElement('select'),footer=document.createElement('footer'),cancel=document.createElement('button'),confirm=document.createElement('button');
  dialog.className='configuration-import-error room-reconciliation';dialog.dataset.roomReconciliation='';heading.textContent=T.reconcileRoom;help.textContent=snapshot?.areas?.length?T.reconcileRoomHelp:T.reconcileRoomEmpty;label.textContent=T.area;
  const source=document.createElement('p');source.className='text-secondary';source.textContent=T.incomingLocation+': '+(incoming||T.noArea);select.dataset.roomChoice='';
  select.append(new Option(T.noArea,''),...(snapshot?.areas||[]).map(row=>new Option(row.name,row.area_id)));select.value='';label.append(select);label.append(areaPicker(select,{hass:actions.panel.workspace.hass,areas:snapshot?.areas||[]}));
  cancel.type=confirm.type='button';cancel.textContent=T.cancelImport;cancel.dataset.cancel='';confirm.textContent=T.useRoom;confirm.className='primary';confirm.dataset.roomConfirm='';confirm.disabled=true;
  const current=()=>actions.roomReview?.dialog===dialog&&actions.dialog===parent&&actions.generation===generation&&actions.panel.snapshot===snapshot&&parent.open;
  select.addEventListener('change',()=>{confirm.disabled=!select.value;});cancel.onclick=()=>{if(current())actions.close();};dialog.oncancel=event=>{event.preventDefault();event.stopPropagation();if(current())actions.close();};
  confirm.onclick=()=>{if(!current()||!snapshot.areas.some(row=>row.area_id===select.value))return;area.value=select.value;closeRoomReconciliation(actions);changed();area.syncAreaPicker?.();};
  footer.append(cancel,confirm);dialog.append(heading,source,help,label,footer);actions.roomReview={dialog,select};actions.panel.workspace.shadowRoot.append(dialog);dialogChrome(dialog,'[data-cancel]');
  queueMicrotask(()=>{if(current()){dialog.showModal();dialog.querySelector('.area-trigger')?.focus();}else if(actions.roomReview?.dialog===dialog)closeRoomReconciliation(actions);});
}

export const setupCredentialValid=value=>typeof value==='string'&&value.trim().length<=512&&/^[\x21-\x7e]+$/.test(value.trim());

// Backup only the explicitly entered transient key. Never read a stored credential.
function keyBackupActions(actions,key,token,help){
  const commands=document.createElement('div'),copy=document.createElement('button'),download=document.createElement('button');commands.className='board-setup-key-actions';
  for(const [button,label,path]of [[copy,T.copyKey,'M8 8h12v12H8z M4 16H2V2h14v2'],[download,T.downloadKey,'M3 3h15l3 3v15H3z M7 3v6h10V3 M7 21v-8h10v8']]){button.type='button';button.title=label;button.setAttribute('aria-label',label);button.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;commands.append(button);}
  const current=()=>actions.dialog?.open&&key.value&&key.isConnected!==false&&!actions.busy;
  copy.onclick=async()=>{if(copy.disabled||!current())return;const captured=key.value.trim();try{await navigator.clipboard.writeText(captured);if(current()&&key.value.trim()===captured)help.textContent=T.keyCopied;}catch{if(current())help.textContent=T.keyCopyFailed;}};
  download.onclick=()=>{if(download.disabled||!current())return;let url;try{const text=configurationFile({...actions.configurationMetadata(),'Enablement Token':token.value.trim(),'Local API Key':key.value.trim()});url=URL.createObjectURL(new Blob([text],{type:'text/plain'}));const link=document.createElement('a');link.href=url;link.download='vestaboard.vestahome';link.click();}catch{if(current())help.textContent=T.keySaveFailed;}finally{if(url)URL.revokeObjectURL(url);}};
  const sync=()=>{for(const [button,available]of [[copy,setupCredentialValid(key.value)],[download,setupCredentialValid(token.value)&&setupCredentialValid(key.value)]]){button.disabled=actions.busy||!available;button.dataset.setupUnavailable=String(!available);button.title=available?button.getAttribute?.('aria-label')||button['aria-label']:button===copy?T.keyCopyUnavailable:T.keyBackupUnavailable;}};
  return {commands,sync};
}

export function boardTypeChoices(actions,content,submit,available,footer=null){
  const cards=document.createElement('div');cards.className='board-type-cards';content.className='board-setup-types';
  for(const [kind,label]of [['board',T.vestaboard],['note',T.note],['array',T.noteArray]]){
    const button=document.createElement('button'),heading=document.createElement('span'),help=document.createElement('small');button.type='button';button.dataset.setupType=kind;heading.textContent=label;
    let visual;
    if(kind==='array'){visual=document.createElement('div');visual.className='board-type-array';for(let index=0;index<4;index++){const board=actions.panel.thumbnail('Black');board.dataset.setupNote='';visual.append(board);}}
    else{visual=actions.panel.thumbnail('Black');if(kind==='note')visual.dataset.setupNote='';}
    button.append(visual,heading,help);if(kind!=='board'||!available.includes('board')){button.disabled=true;button.dataset.setupUnavailable='true';button.title=help.textContent=T.unsupported;}else button.onclick=()=>submit({next_step_id:'board'});cards.append(button);
  }
  content.append(cards);if(available.includes('playground')){const playground=document.createElement('button');playground.type='button';playground.className='board-type-playground';playground.textContent=T.usePlayground;playground.onclick=()=>submit({next_step_id:'playground'});content.append(playground);}
  if(available.includes('import_configuration'))chooseConfigurationFile(actions,content,submit,{initial:true,buttonHost:footer||content,before:footer?.children[0]||null});
}

// The native flow owns admission and persistence; these are transient fields only.
export function boardSetupFields(actions,result,{title,content,footer,cancel,submit}){
  if(result.step_id==='import_configuration'){title.textContent=T.importConfiguration;importConfigurationForm(actions,result,content,submit);return true;}
  if(!['board','activated'].includes(result.step_id))return false;
  actions.dialog.dataset.setupForm='';
  const form=document.createElement('form'),back=document.createElement('button'),save=document.createElement('button');
  back.type=save.type='button';back.textContent=T.back;save.className='primary';footer.insertBefore(back,cancel);footer.append(save);content.append(form);
  const field=(labelText,input)=>{const label=document.createElement('label');label.className='setting-name';if(input.type==='checkbox'){const text=document.createElement('span');text.textContent=labelText;label.className='board-setup-check setting-name';label.append(input,text);}else{label.textContent=labelText;label.append(input);}form.append(label);return label;};
  if(result.step_id==='activated'){
    actions.setupExisting=true;
    title.textContent=T.authentication;const key=document.createElement('input'),help=document.createElement('p'),commands=document.createElement('div'),copy=document.createElement('button'),download=document.createElement('button'),confirm=document.createElement('input');
    const generated=result.description_placeholders?.generated_key;
    if(typeof generated!=='string'||!generated||generated.length>4096||/[^\x21-\x7e]/.test(generated))throw new Error(T.setupFailed);
    key.type='password';key.readOnly=true;key.value=generated;key.autocomplete='off';key.title=T.credentialHelp;actions.key=key;field(T.newKey,key);help.textContent=T.keyBackupWarning;help.title=T.activationHelp;form.append(help);
    copy.type=download.type='button';copy.textContent=T.copyKey;download.textContent=T.downloadKey;
    copy.onclick=async()=>{try{await navigator.clipboard.writeText(key.value);}catch{help.textContent=T.keyExportFailed;}};
    download.onclick=()=>{let url;try{const info=result.description_placeholders;const text=configurationFile({'Name':info.configuration_name,'Board ID':info.configuration_board_id,'Location':info.configuration_location,'Product':'Flagship','Color':info.configuration_color,'Bit':info.configuration_bit||'Heart','API':'Local','Endpoint':info.configuration_endpoint,'Enablement Token':info.generated_token,'Local API Key':key.value});url=URL.createObjectURL(new Blob([text],{type:'text/plain'}));const link=document.createElement('a');link.href=url;link.download='vestaboard.vestahome';link.click();}catch{help.textContent=T.keyExportFailed;}finally{if(url)URL.revokeObjectURL(url);}};
    commands.className='board-setup-key-actions';commands.append(copy,download);form.append(commands);confirm.type='checkbox';confirm.checked=false;field(T.keyBackedUp,confirm);save.textContent=T.verify;save.disabled=back.disabled=true;confirm.onchange=()=>{save.disabled=back.disabled=!confirm.checked;save.dataset.setupUnavailable=back.dataset.setupUnavailable=String(!confirm.checked);};save.dataset.setupUnavailable=back.dataset.setupUnavailable='true';
    save.onclick=()=>{if(confirm.checked)submit({confirm:true});};back.onclick=()=>{if(confirm.checked){actions.setupStage='details';actions.setupExisting=true;submit({action:'back',confirm:true});}};return true;
  }
  const defaults=Object.fromEntries((Array.isArray(result.data_schema)?result.data_schema:[]).map(row=>[row.name,row.default]));
  const options=document.createElement('div'),local=document.createElement('button'),cloud=document.createElement('button'),details=document.createElement('div'),auth=document.createElement('div');options.className='board-setup-options';local.type=cloud.type='button';local.textContent=T.localApi;cloud.textContent=T.cloudApi;const localHelp=document.createElement('small'),cloudHelp=document.createElement('small');localHelp.setAttribute('aria-hidden','true');cloudHelp.textContent=T.unsupported;local.append(localHelp);cloud.append(cloudHelp);cloud.disabled=true;cloud.dataset.setupUnavailable='true';options.append(local,cloud);content.append(options);
  const input=(type,value='')=>{const node=document.createElement('input');node.type=type;node.value=value;return node;};
  const boardId=input('text',(defaults.board_id||'').toUpperCase()),origin=input('text',defaults.origin||''),name=input('text',defaults.name||'Vestaboard Flagship'),appearance=input('hidden',defaults.appearance||'Black'),area=document.createElement('select'),polling=input('checkbox'),subscribe=input('checkbox');
  const specialBit=input('hidden',defaults.special_bit||'Heart');
  polling.checked=defaults.polling!==false;subscribe.checked=defaults.subscribe_to_updates!==false;
  const empty=document.createElement('option');empty.value='';empty.textContent=T.noArea;area.append(empty);
  for(const row of actions.panel.snapshot?.areas||[]){const option=document.createElement('option');option.value=row.area_id;option.textContent=row.name;area.append(option);}area.value=defaults.area_id||'';
  const sharedFields={boardId,origin,name,appearance,area,polling,subscribe,bit:specialBit};
  const editor=boardDetailsEditor({fields:sharedFields,adding:true,thumbnail:finish=>actions.panel.thumbnail(finish,null,finish,true),areas:actions.panel.snapshot?.areas||[],hass:actions.panel.workspace.hass,
    checkAddress:()=>{if(!origin.value.trim()){setBoardFieldError(origin,T.setupErrors.invalid_origin);return;}if(origin.reportValidity()){actions.setupStage='details';submit({...draft(),action:'discover'});}}});
  auth.className='board-setup-auth';details.append(editor);form.replaceChildren(details,auth);
  const imported=result.description_placeholders?.import_ready==='true',locationField=[...editor.children].find(node=>node.dataset.boardField==='location'),importLocation=document.createElement('div');
  importLocation.className='board-details-fields';
  if(imported){const name=result.description_placeholders.import_location||'',matches=(actions.panel.snapshot?.areas||[]).filter(row=>row.name.trim().toLowerCase()===name.trim().toLowerCase());area.value=matches.length===1?matches[0].area_id:defaults.area_id||'';}
  const locationMissing=()=>imported&&!area.value;
  const existing=input('checkbox'),token=input('password'),key=input('password'),modeLabel=document.createElement('label'),tokenLabel=document.createElement('label'),keyLabel=document.createElement('label'),help=document.createElement('p'),request=document.createElement('a');
  existing.checked=actions.setupExisting===true;token.autocomplete=key.autocomplete='new-password';token.maxLength=key.maxLength=512;modeLabel.className='board-setup-check';const modeText=document.createElement('span');modeText.textContent=T.existingKey;modeLabel.append(existing,modeText);tokenLabel.textContent=T.token;tokenLabel.append(token,request);keyLabel.textContent=T.key;keyLabel.append(key);help.textContent=T.activationHelp;request.dataset.setupTokenRequest='';request.title=T.requestToken;request.setAttribute('aria-label',T.requestToken);request.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 3h7v7 M21 3 10 14 M10 5H3v16h16v-7"/></svg>';request.href=T.tokenRequestUrl;request.target='_blank';request.rel='noopener noreferrer';const identity=document.createElement('div'),endpoint=document.createElement('p');identity.className='board-setup-identity';endpoint.className='muted';auth.append(identity,endpoint,modeLabel,tokenLabel,keyLabel,help);
  token.setAttribute('aria-label',T.token);key.setAttribute('aria-label',T.key);const backup=keyBackupActions(actions,key,token,help);keyLabel.className='board-setup-key-field';const keyRow=document.createElement('span');keyRow.className='board-setup-credential-row';keyRow.append(key,backup.commands);keyLabel.append(keyRow);tokenLabel.className='board-setup-token-field';
  for(const control of [token,key]){control.title=T.credentialHelp;control.setAttribute('aria-description',T.credentialHelp);}
  const warning=document.createElement('p');warning.className='muted board-setup-backup-warning';warning.dataset.setupBackupWarning='';warning.textContent=T.keyBackupWarning;warning.hidden=true;auth.insertBefore(warning,help);help.className='muted';help.textContent='';
  const sync=()=>{backup.sync();warning.hidden=!(existing.checked&&setupCredentialValid(token.value)&&setupCredentialValid(key.value));const unavailable=actions.setupStage==='authentication'&&(locationMissing()||!setupCredentialValid(token.value)||(existing.checked&&!setupCredentialValid(key.value)));save.disabled=unavailable;save.dataset.setupUnavailable=String(unavailable);save.title=T.activateHelp;};
  actions.secretFields=[token,key];actions.syncSetup=sync;const mode=()=>{actions.setupExisting=existing.checked;key.value='';keyLabel.hidden=!existing.checked;help.textContent='';modeLabel.title=existing.checked?T.storageHelp:T.activationHelp;token.required=true;key.required=existing.checked;save.textContent=existing.checked?T.verify:T.enable;actions.key=existing.checked?key:token;sync();};existing.onchange=mode;token.oninput=key.oninput=()=>{help.textContent='';sync();};mode();
  polling.onchange=()=>{subscribe.disabled=!polling.checked;};polling.onchange();
  const draft=()=>({board_id:boardId.value.trim(),origin:origin.value,name:name.value,appearance:appearance.value,special_bit:specialBit.value,area_id:area.value,polling:polling.checked,subscribe_to_updates:subscribe.checked});
  const stage=value=>{actions.setupStage=value;if(imported)(value==='authentication'?importLocation:editor).append(locationField);actions.setupFocus=value==='details'?boardId:value==='authentication'?token:null;content.dataset.setupStage=value;title.textContent=value==='api'?T.chooseApi:value==='details'?T.details:T.authentication;options.hidden=value!=='api';form.hidden=value==='api';details.hidden=value!=='details';auth.hidden=value!=='authentication';save.hidden=value==='api';save.textContent=value==='details'?T.next:existing.checked?T.verify:T.enable;token.value=key.value='';sync();if(value==='details')boardId.focus();if(value==='authentication'){identity.replaceChildren(actions.panel.thumbnail(appearance.value,{name:name.value,area_id:area.value||null}));endpoint.textContent=origin.value;token.focus();}};
  local.onclick=()=>stage('details');
  const advance=()=>{boardId.value=boardId.value.trim();if(actions.setupStage==='details'){if(validateBoardDetails(sharedFields,{adding:true})&&boardId.reportValidity()&&origin.reportValidity()&&name.reportValidity()){for(const control of [...details.querySelectorAll('input'),...details.querySelectorAll('select')])control.disabled=true;return submit({...draft(),action:'check_address'});}return;}if(actions.setupStage==='authentication'&&!locationMissing()&&setupCredentialValid(token.value)&&token.reportValidity()&&(!existing.checked||(setupCredentialValid(key.value)&&key.reportValidity())))return submit({...draft(),enablement_token:token.value.trim(),...(existing.checked?{api_key:key.value.trim()}:{})});};
  save.onclick=advance;form.onsubmit=event=>{event.preventDefault();advance();};back.onclick=()=>{if(actions.setupStage==='authentication')stage('details');else if(actions.setupStage==='details')stage('api');else actions.begin();};
  applyBoardDetailsErrors(sharedFields,result.errors);
  const checked=result.description_placeholders?.address_checked_origin;
  if(result.description_placeholders?.import_ready==='true'){existing.checked=true;mode();}
  stage(['board_id','origin','name','area_id'].some(field=>result.errors?.[field])?'details':checked&&checked===defaults.origin?'authentication':actions.setupStage||'api');
  if(imported){
    token.value=defaults.enablement_token||'';key.value=defaults.api_key||'';auth.append(importLocation);
    const locationSync=()=>{setBoardFieldError(area,locationMissing()?'The imported location does not match a Home Assistant room. Select a room to continue.':'');area.syncAreaPicker?.();identity.replaceChildren(actions.panel.thumbnail(appearance.value,{name:name.value,area_id:area.value||null}));sync();};
    area.addEventListener('change',locationSync);locationSync();if(locationMissing())reconcileImportedRoom(actions,area,locationSync,result.description_placeholders.import_location);
  }
  actions.configurationMetadata=()=>({'Name':name.value,'Board ID':boardId.value.trim(),'Location':actions.panel.snapshot?.areas?.find(row=>row.area_id===area.value)?.name||result.description_placeholders?.import_location||'No Area','Product':'Flagship','Color':appearance.value,'Bit':specialBit.value,'API':'Local','Endpoint':origin.value});return true;
}
