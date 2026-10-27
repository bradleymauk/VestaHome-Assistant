import {BOARD_TEXT as T} from './board-management-text.js';
import {specialBitChoices,choiceField} from './special-bit.js';
import {roomIcon} from './library-icons.js';
import {chooseConfigurationFile,importConfigurationForm,configurationFile,PLUG_ZAP_PATH} from './board-configuration-file.js';

export const setupCredentialValid=value=>typeof value==='string'&&value.trim().length<=512&&/^[\x21-\x7e]+$/.test(value.trim());

// Backup only the explicitly entered transient key. Never read a stored credential.
function keyBackupActions(actions,key,token,help){
  const commands=document.createElement('div'),copy=document.createElement('button'),download=document.createElement('button');commands.className='board-setup-key-actions';
  for(const [button,label,path]of [[copy,T.copyKey,'M8 8h12v12H8z M4 16H2V2h14v2'],[download,T.downloadKey,'M3 3h15l3 3v15H3z M7 3v6h10V3 M7 21v-8h10v8']]){button.type='button';button.title=label;button.setAttribute('aria-label',label);button.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;commands.append(button);}
  const current=()=>actions.dialog?.open&&key.value&&key.isConnected!==false&&!actions.busy;
  copy.onclick=async()=>{if(copy.disabled||!current())return;const captured=key.value.trim();try{await navigator.clipboard.writeText(captured);if(current()&&key.value.trim()===captured)help.textContent=T.keyCopied;}catch{if(current())help.textContent=T.keyCopyFailed;}};
  download.onclick=()=>{if(download.disabled||!current())return;let url;try{const text=configurationFile({...actions.configurationMetadata(),'Enablement Token':token.value.trim(),'Local API Key':key.value.trim()});url=URL.createObjectURL(new Blob([text],{type:'text/plain'}));const link=document.createElement('a');link.href=url;link.download='vestaboard.vestahome';link.click();}catch{if(current())help.textContent=T.keySaveFailed;}finally{if(url)URL.revokeObjectURL(url);}};
  const sync=()=>{const available=!actions.busy&&setupCredentialValid(token.value)&&setupCredentialValid(key.value);for(const button of [copy,download]){button.disabled=!available;button.dataset.setupUnavailable=String(!available);button.title=available?button.getAttribute?.('aria-label')||button['aria-label']:T.keyBackupUnavailable;}};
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
  const field=(labelText,input)=>{const label=document.createElement('label');if(input.type==='checkbox'){const text=document.createElement('span');text.textContent=labelText;label.className='board-setup-check';label.append(input,text);}else{label.textContent=labelText;label.append(input);}form.append(label);return label;};
  if(result.step_id==='activated'){
    actions.setupExisting=true;
    title.textContent=T.authentication;const key=document.createElement('input'),help=document.createElement('p'),commands=document.createElement('div'),copy=document.createElement('button'),download=document.createElement('button'),confirm=document.createElement('input');
    const generated=result.description_placeholders?.generated_key;
    if(typeof generated!=='string'||!generated||generated.length>4096||/[^\x21-\x7e]/.test(generated))throw new Error(T.setupFailed);
    key.type='password';key.readOnly=true;key.value=generated;key.autocomplete='off';key.title=T.credentialHelp;actions.key=key;field(T.newKey,key);help.textContent=T.keyBackupWarning;help.title=T.activationHelp;form.append(help);
    copy.type=download.type='button';copy.textContent=T.copyKey;download.textContent=T.downloadKey;
    copy.onclick=async()=>{try{await navigator.clipboard.writeText(key.value);}catch{help.textContent=T.keyExportFailed;}};
    download.onclick=()=>{let url;try{const info=result.description_placeholders;const text=configurationFile({'Name':info.configuration_name,'Location':info.configuration_location,'Product':'Flagship','Color':info.configuration_color,'Bit':info.configuration_bit||'Heart','API':'Local','Endpoint':info.configuration_endpoint,'Enablement Token':info.generated_token,'Local API Key':key.value});url=URL.createObjectURL(new Blob([text],{type:'text/plain'}));const link=document.createElement('a');link.href=url;link.download='vestaboard.vestahome';link.click();}catch{help.textContent=T.keyExportFailed;}finally{if(url)URL.revokeObjectURL(url);}};
    commands.className='board-setup-key-actions';commands.append(copy,download);form.append(commands);confirm.type='checkbox';confirm.checked=false;field(T.keyBackedUp,confirm);save.textContent=T.verify;save.disabled=back.disabled=true;confirm.onchange=()=>{save.disabled=back.disabled=!confirm.checked;save.dataset.setupUnavailable=back.dataset.setupUnavailable=String(!confirm.checked);};save.dataset.setupUnavailable=back.dataset.setupUnavailable='true';
    save.onclick=()=>{if(confirm.checked)submit({confirm:true});};back.onclick=()=>{if(confirm.checked){actions.setupStage='details';actions.setupExisting=true;submit({action:'back',confirm:true});}};return true;
  }
  const defaults=Object.fromEntries((Array.isArray(result.data_schema)?result.data_schema:[]).map(row=>[row.name,row.default]));
  const options=document.createElement('div'),local=document.createElement('button'),cloud=document.createElement('button'),details=document.createElement('div'),auth=document.createElement('div');options.className='board-setup-options';local.type=cloud.type='button';local.textContent=T.localApi;cloud.textContent=T.cloudApi;const localHelp=document.createElement('small'),cloudHelp=document.createElement('small');localHelp.setAttribute('aria-hidden','true');cloudHelp.textContent=T.unsupported;local.append(localHelp);cloud.append(cloudHelp);cloud.disabled=true;cloud.dataset.setupUnavailable='true';options.append(local,cloud);content.append(options);
  const input=(type,value='')=>{const node=document.createElement('input');node.type=type;node.value=value;return node;};
  const origin=input('text',defaults.origin||''),name=input('text',defaults.name||'Vestaboard Flagship'),appearance=input('hidden',defaults.appearance||'Black'),area=document.createElement('select'),polling=input('checkbox'),discover=document.createElement('button');
  const specialBit=input('hidden',defaults.special_bit||'Heart');
  origin.required=name.required=true;origin.maxLength=2048;name.maxLength=256;polling.checked=defaults.polling!==false;
  const originLabel=field(T.origin,origin);origin.title=T.addressHelp;discover.type='button';discover.title=T.checkAddress;discover.setAttribute('aria-label',T.checkAddress);discover.dataset.setupDiscover='';discover.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${PLUG_ZAP_PATH}"/></svg>`;originLabel.append(discover);field(T.boardName,name);
  const colors=document.createElement('div');colors.className='settings-board-colors';
  for(const finish of ['Black','White']){const button=document.createElement('button');button.type='button';button.setAttribute('aria-label',finish);button.setAttribute('aria-pressed',String(appearance.value===finish));button.append(actions.panel.thumbnail(finish,null,finish,true));button.onclick=()=>{appearance.value=finish;bitChoices.dataset.finish=finish;for(const choice of colors.children)choice.setAttribute('aria-pressed',String(choice===button));};colors.append(button);}
  const colorLabel=choiceField(T.color,colors);form.append(colorLabel);colorLabel.append(appearance);const empty=document.createElement('option');empty.value='';empty.textContent=T.noArea;area.append(empty);for(const row of actions.panel.snapshot?.areas||[]){const option=document.createElement('option');option.value=row.area_id;option.textContent=row.name;area.append(option);}area.value=defaults.area_id||'';const areaLabel=field(T.area,area),areaIcon=document.createElement('span');areaIcon.className='board-setup-area-icon';areaIcon.setAttribute('aria-hidden','true');areaLabel.append(areaIcon);const drawArea=()=>{const room=actions.panel.snapshot?.areas?.find(row=>row.area_id===area.value);areaIcon.innerHTML=roomIcon(room?.name||'');};area.onchange=drawArea;drawArea();field(T.polling,polling);
  const bitChoices=specialBitChoices(specialBit.value,value=>specialBit.value=value,appearance.value),bitLabel=choiceField('Bit',bitChoices),pair=document.createElement('div');pair.className='board-color-bit';form.insertBefore(pair,colorLabel);pair.append(colorLabel,bitLabel);bitLabel.append(specialBit);
  // Keep the details and authentication sections in the same form: Back preserves
  // nonsecret input, while secrets are explicitly cleared on every transition.
  const detailNodes=[...form.children];for(const node of detailNodes)details.append(node);form.replaceChildren(details,auth);
  const existing=input('checkbox'),token=input('password'),key=input('password'),modeLabel=document.createElement('label'),tokenLabel=document.createElement('label'),keyLabel=document.createElement('label'),help=document.createElement('p'),request=document.createElement('a');
  existing.checked=actions.setupExisting===true;token.autocomplete=key.autocomplete='new-password';token.maxLength=key.maxLength=512;modeLabel.className='board-setup-check';const modeText=document.createElement('span');modeText.textContent=T.existingKey;modeLabel.append(existing,modeText);tokenLabel.textContent=T.token;tokenLabel.append(token,request);keyLabel.textContent=T.key;keyLabel.append(key);help.textContent=T.activationHelp;request.dataset.setupTokenRequest='';request.title=T.requestToken;request.setAttribute('aria-label',T.requestToken);request.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 3h7v7 M21 3 10 14 M10 5H3v16h16v-7"/></svg>';request.href=T.tokenRequestUrl;request.target='_blank';request.rel='noopener noreferrer';const identity=document.createElement('div'),endpoint=document.createElement('p');identity.className='board-setup-identity';endpoint.className='muted';auth.append(identity,endpoint,modeLabel,tokenLabel,keyLabel,help);
  token.setAttribute('aria-label',T.token);key.setAttribute('aria-label',T.key);const backup=keyBackupActions(actions,key,token,help);keyLabel.className='board-setup-key-field';keyLabel.append(backup.commands);
  for(const control of [modeLabel,tokenLabel,keyLabel,token,key]){control.title=T.credentialHelp;control.setAttribute('aria-description',T.credentialHelp);}
  const warning=document.createElement('p');warning.className='muted board-setup-backup-warning';warning.dataset.setupBackupWarning='';warning.textContent=T.keyBackupWarning;warning.hidden=true;auth.insertBefore(warning,help);help.className='muted';help.textContent='';
  const sync=()=>{backup.sync();warning.hidden=!(existing.checked&&setupCredentialValid(token.value)&&setupCredentialValid(key.value));const unavailable=actions.setupStage==='authentication'&&(!setupCredentialValid(token.value)||(existing.checked&&!setupCredentialValid(key.value)));save.disabled=unavailable;save.dataset.setupUnavailable=String(unavailable);save.title=T.activateHelp;};
  actions.secretFields=[token,key];const mode=()=>{actions.setupExisting=existing.checked;key.value='';keyLabel.hidden=!existing.checked;help.textContent='';auth.title=existing.checked?T.storageHelp:T.activationHelp;token.required=true;key.required=existing.checked;save.textContent=existing.checked?T.verify:T.enable;actions.key=existing.checked?key:token;sync();};existing.onchange=mode;token.oninput=key.oninput=()=>{help.textContent='';sync();};mode();
  const draft=()=>({origin:origin.value,name:name.value,appearance:appearance.value,special_bit:specialBit.value,area_id:area.value,polling:polling.checked});
  const stage=value=>{actions.setupStage=value;content.dataset.setupStage=value;title.textContent=value==='api'?T.chooseApi:value==='details'?T.details:T.authentication;options.hidden=value!=='api';form.hidden=value==='api';details.hidden=value!=='details';auth.hidden=value!=='authentication';save.hidden=value==='api';save.textContent=value==='details'?T.next:existing.checked?T.verify:T.enable;token.value=key.value='';sync();if(value==='details')origin.focus();if(value==='authentication'){identity.replaceChildren(actions.panel.thumbnail(appearance.value,{name:name.value,area_id:area.value||null}));endpoint.textContent=origin.value;token.focus();}};
  local.onclick=()=>stage('details');discover.onclick=()=>{if(origin.reportValidity()){actions.setupStage='details';submit({...draft(),action:'discover'});}};
  const advance=()=>{if(actions.setupStage==='details'){if(origin.reportValidity()&&name.reportValidity()){for(const control of [...details.querySelectorAll('input'),...details.querySelectorAll('select')])control.disabled=true;return submit({...draft(),action:'check_address'});}return;}if(actions.setupStage==='authentication'&&setupCredentialValid(token.value)&&token.reportValidity()&&(!existing.checked||(setupCredentialValid(key.value)&&key.reportValidity())))return submit({...draft(),enablement_token:token.value.trim(),...(existing.checked?{api_key:key.value.trim()}:{})});};
  save.onclick=advance;form.onsubmit=event=>{event.preventDefault();advance();};back.onclick=()=>{if(actions.setupStage==='authentication')stage('details');else if(actions.setupStage==='details')stage('api');else actions.begin();};
  for(const [fieldName,control]of Object.entries({origin,name,area_id:area}))if(result.errors?.[fieldName])control.setAttribute('aria-invalid','true');
  const checked=result.description_placeholders?.address_checked_origin;
  if(result.description_placeholders?.import_ready==='true'){existing.checked=true;mode();}
  stage(['origin','name','area_id'].some(field=>result.errors?.[field])?'details':checked&&checked===defaults.origin?'authentication':actions.setupStage||'api');
  if(result.description_placeholders?.import_ready==='true'){token.value=defaults.enablement_token||'';key.value=defaults.api_key||'';const location=document.createElement('p');location.className='muted';location.textContent=`Location from file: ${result.description_placeholders.import_location||''}${area.value?'':' · no matching Home Assistant Area. Go back to Details to choose an Area.'}`;auth.append(location);sync();}
  actions.configurationMetadata=()=>({'Name':name.value,'Location':actions.panel.snapshot?.areas?.find(row=>row.area_id===area.value)?.name||result.description_placeholders?.import_location||'No Area','Product':'Flagship','Color':appearance.value,'Bit':specialBit.value,'API':'Local','Endpoint':origin.value});return true;
}
