import {BOARD_TEXT as T} from './board-management-text.js';
import {roomIcon} from './library-icons.js';

export function boardTypeChoices(actions,content,submit,available){
  const cards=document.createElement('div');cards.className='board-type-cards';content.className='board-setup-types';
  for(const [kind,label]of [['board',T.vestaboard],['note',T.note],['array',T.noteArray]]){
    const button=document.createElement('button'),heading=document.createElement('span'),help=document.createElement('small');button.type='button';button.dataset.setupType=kind;heading.textContent=label;
    let visual;
    if(kind==='array'){visual=document.createElement('div');visual.className='board-type-array';for(let index=0;index<4;index++){const board=actions.panel.thumbnail('Black');board.dataset.setupNote='';visual.append(board);}}
    else{visual=actions.panel.thumbnail('Black');if(kind==='note')visual.dataset.setupNote='';}
    button.append(visual,heading,help);if(kind!=='board'||!available.includes('board')){button.disabled=true;button.dataset.setupUnavailable='true';button.title=help.textContent=T.unsupported;}else button.onclick=()=>submit({next_step_id:'board'});cards.append(button);
  }
  content.append(cards);if(available.includes('playground')){const playground=document.createElement('button');playground.type='button';playground.className='board-type-playground';playground.textContent=T.usePlayground;playground.onclick=()=>submit({next_step_id:'playground'});content.append(playground);}
}

// The native flow owns admission and persistence; these are transient fields only.
export function boardSetupFields(actions,result,{title,content,footer,cancel,submit}){
  if(!['board','activated'].includes(result.step_id))return false;
  const form=document.createElement('form'),back=document.createElement('button'),save=document.createElement('button');
  back.type=save.type='button';back.textContent=T.back;save.className='primary';footer.insertBefore(back,cancel);footer.append(save);content.append(form);
  const field=(labelText,input)=>{const label=document.createElement('label');if(input.type==='checkbox'){const text=document.createElement('span');text.textContent=labelText;label.className='board-setup-check';label.append(input,text);}else{label.textContent=labelText;label.append(input);}form.append(label);return label;};
  if(result.step_id==='activated'){
    actions.setupExisting=true;
    title.textContent=T.authentication;const key=document.createElement('input'),help=document.createElement('p'),commands=document.createElement('div'),copy=document.createElement('button'),download=document.createElement('button'),confirm=document.createElement('input');
    const generated=result.description_placeholders?.generated_key;
    if(typeof generated!=='string'||!generated||generated.length>4096||/[^\x21-\x7e]/.test(generated))throw new Error(T.setupFailed);
    key.type='password';key.readOnly=true;key.value=generated;key.autocomplete='off';actions.key=key;field(T.newKey,key);help.textContent=T.activationHelp;form.append(help);
    copy.type=download.type='button';copy.textContent=T.copyKey;download.textContent=T.downloadKey;
    copy.onclick=async()=>{try{await navigator.clipboard.writeText(key.value);}catch{help.textContent=T.keyExportFailed;}};
    download.onclick=()=>{let url;try{url=URL.createObjectURL(new Blob([key.value+'\n'],{type:'text/plain'}));const link=document.createElement('a');link.href=url;link.download='vestaboard-local-api-key.txt';link.click();}catch{help.textContent=T.keyExportFailed;}finally{if(url)URL.revokeObjectURL(url);}};
    commands.className='board-setup-key-actions';commands.append(copy,download);form.append(commands);confirm.type='checkbox';confirm.checked=false;field(T.keyBackedUp,confirm);save.textContent=T.verify;save.disabled=back.disabled=true;confirm.onchange=()=>{save.disabled=back.disabled=!confirm.checked;save.dataset.setupUnavailable=back.dataset.setupUnavailable=String(!confirm.checked);};save.dataset.setupUnavailable=back.dataset.setupUnavailable='true';
    save.onclick=()=>{if(confirm.checked)submit({confirm:true});};back.onclick=()=>{if(confirm.checked){actions.setupStage='details';actions.setupExisting=true;submit({action:'back',confirm:true});}};return true;
  }
  const defaults=Object.fromEntries((Array.isArray(result.data_schema)?result.data_schema:[]).map(row=>[row.name,row.default]));
  const options=document.createElement('div'),local=document.createElement('button'),cloud=document.createElement('button'),details=document.createElement('div'),auth=document.createElement('div');options.className='board-setup-options';local.type=cloud.type='button';local.textContent=T.localApi;cloud.textContent=T.cloudApi+' · '+T.unsupported;cloud.disabled=true;cloud.dataset.setupUnavailable='true';options.append(local,cloud);content.append(options);
  const input=(type,value='')=>{const node=document.createElement('input');node.type=type;node.value=value;return node;};
  const origin=input('url',defaults.origin||''),name=input('text',defaults.name||'Vestaboard Flagship'),appearance=input('hidden',defaults.appearance||'Black'),area=document.createElement('select'),polling=input('checkbox'),discover=document.createElement('button');
  origin.required=name.required=true;origin.maxLength=2048;name.maxLength=256;polling.checked=defaults.polling!==false;
  const originLabel=field(T.origin,origin);discover.type='button';discover.title=T.discover;discover.setAttribute('aria-label',T.discover);discover.dataset.setupDiscover='';discover.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/></svg>';originLabel.append(discover);field(T.boardName,name);
  const colors=document.createElement('div');colors.className='settings-board-colors';
  for(const finish of ['Black','White']){const button=document.createElement('button');button.type='button';button.setAttribute('aria-label',finish);button.setAttribute('aria-pressed',String(appearance.value===finish));button.append(actions.panel.thumbnail(finish,null,finish,true));button.onclick=()=>{appearance.value=finish;for(const choice of colors.children)choice.setAttribute('aria-pressed',String(choice===button));};colors.append(button);}
  field(T.color,colors).append(appearance);const empty=document.createElement('option');empty.value='';empty.textContent=T.noArea;area.append(empty);for(const row of actions.panel.snapshot?.areas||[]){const option=document.createElement('option');option.value=row.area_id;option.textContent=row.name;area.append(option);}area.value=defaults.area_id||'';const areaLabel=field(T.area,area),areaIcon=document.createElement('span');areaIcon.className='board-setup-area-icon';areaIcon.setAttribute('aria-hidden','true');areaLabel.append(areaIcon);const drawArea=()=>{const room=actions.panel.snapshot?.areas?.find(row=>row.area_id===area.value);areaIcon.innerHTML=roomIcon(room?.name||'');};area.onchange=drawArea;drawArea();field(T.polling,polling);
  // Keep the details and authentication sections in the same form: Back preserves
  // nonsecret input, while secrets are explicitly cleared on every transition.
  const detailNodes=[...form.children];for(const node of detailNodes)details.append(node);form.replaceChildren(details,auth);
  const existing=input('checkbox'),token=input('password'),key=input('password'),modeLabel=document.createElement('label'),tokenLabel=document.createElement('label'),keyLabel=document.createElement('label'),help=document.createElement('p'),request=document.createElement('a');
  existing.checked=actions.setupExisting===true;token.autocomplete=key.autocomplete='new-password';token.maxLength=key.maxLength=4096;modeLabel.className='board-setup-check';const modeText=document.createElement('span');modeText.textContent=T.existingKey;modeLabel.append(existing,modeText);tokenLabel.textContent=T.token;tokenLabel.append(token);keyLabel.textContent=T.key;keyLabel.append(key);help.textContent=T.activationHelp;request.textContent=T.requestToken;request.href=T.tokenRequestUrl;request.target='_blank';request.rel='noopener noreferrer';const identity=document.createElement('div'),endpoint=document.createElement('p');identity.className='board-setup-identity';endpoint.className='muted';auth.append(identity,endpoint,modeLabel,tokenLabel,request,keyLabel,help);
  actions.secretFields=[token,key];const mode=()=>{actions.setupExisting=existing.checked;key.value=token.value='';keyLabel.hidden=!existing.checked;tokenLabel.hidden=existing.checked;key.required=existing.checked;token.required=!existing.checked;save.textContent=existing.checked?T.verify:T.enable;actions.key=existing.checked?key:token;};existing.onchange=mode;mode();
  const draft=()=>({origin:origin.value,name:name.value,appearance:appearance.value,area_id:area.value,polling:polling.checked});
  const stage=value=>{actions.setupStage=value;title.textContent=value==='api'?T.chooseApi:value==='details'?T.details:T.authentication;options.hidden=value!=='api';form.hidden=value==='api';details.hidden=value!=='details';auth.hidden=value!=='authentication';save.hidden=value==='api';save.textContent=value==='details'?T.next:existing.checked?T.verify:T.enable;token.value=key.value='';if(value==='details')origin.focus();if(value==='authentication'){identity.replaceChildren(actions.panel.thumbnail(appearance.value,{name:name.value,area_id:area.value||null}));endpoint.textContent=origin.value;actions.key.focus();}};
  local.onclick=()=>stage('details');discover.onclick=()=>{if(origin.reportValidity()){actions.setupStage='details';submit({...draft(),action:'discover'});}};
  const advance=()=>{if(actions.setupStage==='details'){if(origin.reportValidity()&&name.reportValidity())stage('authentication');return;}if(actions.setupStage==='authentication'&&actions.key.reportValidity())submit({...draft(),...(existing.checked?{api_key:key.value}:{enablement_token:token.value})});};
  save.onclick=advance;form.onsubmit=event=>{event.preventDefault();advance();};back.onclick=()=>{if(actions.setupStage==='authentication')stage('details');else if(actions.setupStage==='details')stage('api');else actions.begin();};
  for(const [fieldName,control]of Object.entries({origin,name,area_id:area}))if(result.errors?.[fieldName])control.setAttribute('aria-invalid','true');
  stage(['origin','name','area_id'].some(field=>result.errors?.[field])?'details':actions.setupStage||'api');return true;
}
