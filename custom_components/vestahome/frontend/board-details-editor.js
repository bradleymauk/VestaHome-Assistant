import {validBoardName} from './note-board-settings.js';
import {BOARD_TEXT as T} from './board-management-text.js';
import {UI_LABELS} from './board-labels.js';
import {PLUG_ZAP_PATH} from './board-configuration-file.js';
import {specialBitChoices,choiceField} from './special-bit.js';
import {areaPicker,areaPickerStyles} from './area-picker.js';
import {validatedField,setFieldError} from './field-validation.js';
import {buttonFamily} from './button-families.js';
import {integerStepper} from './integer-stepper.js';
import {BOARD_POLL_INTERVAL,validBoardPollInterval} from './board-settings-client.js';

export const setBoardFieldError=setFieldError;

export function boardDetailField(labelText,control){
  const label=validatedField(labelText,control);
  label.className+=` board-detail-field${control.type==='checkbox'?' board-setup-check':''}`;
  return label;
}

export function validateBoardDetails(fields,{adding=false,physical=true}={}){
  let valid=true;
  const check=(control,condition,message)=>{setBoardFieldError(control,condition?'':message);valid=condition&&valid;};
  const name=fields.name.value.trim();check(fields.name,validBoardName(name),T.setupErrors.invalid_name);
  if(adding){fields.boardId.value=fields.boardId.value.trim().toUpperCase();check(fields.boardId,/^[A-Z0-9_-]{1,128}$/.test(fields.boardId.value),T.setupErrors.invalid_board_id);}
  if(physical&&fields.origin.required)check(fields.origin,Boolean(fields.origin.value.trim()),T.setupErrors.invalid_origin);
  if(physical&&fields.pollInterval)check(fields.pollInterval,validBoardPollInterval(Number(fields.pollInterval.value)),T.pollIntervalInvalid);
  return valid;
}

export function applyBoardDetailsErrors(fields,values={}){
  for(const [key,control]of Object.entries({board_id:fields.boardId,origin:fields.origin,name:fields.name,area_id:fields.area}))
    if(control&&values[key])setBoardFieldError(control,T.setupErrors[values[key]]||T.setupFailed);
}

export function boardDetailsEditor({fields,adding=false,physical=true,thumbnail,checkAddress,areas=[],hass=null,preferences=true,locationLabel=T.area,showSpecialBit=true}){
  const root=document.createElement('div');root.className='board-details-fields';root.dataset.mode=adding?'add':'edit';
  const field=(label,control)=>boardDetailField(label,control);
  fields.name.required=true;fields.name.maxLength=100;
  const name=field(T.boardName,fields.name);
  name.dataset.boardField='name';
  if(physical){
    const columns=document.createElement('div');columns.className='board-identity-columns';
    const address=field(T.origin,fields.origin),button=document.createElement('button');
    address.dataset.boardField='address';
    fields.origin.maxLength=2048;fields.origin.required=adding||Boolean(fields.origin.value);fields.origin.title=T.networkAddressHelp;
    buttonFamily(button,'Icon');button.type='button';button.title=T.checkAddress;button.setAttribute('aria-label',T.checkAddress);button.dataset.setupDiscover='';button.dataset.boardRowAction='';
    button.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${PLUG_ZAP_PATH}"/></svg>`;button.onclick=checkAddress;button.hidden=typeof checkAddress!=='function';address.append(button);
    if(adding){
      const id=field(T.boardId,fields.boardId);fields.boardId.required=true;fields.boardId.maxLength=128;fields.boardId.pattern='[A-Za-z0-9_-]{1,128}';fields.boardId.title=T.boardIdHelp;
      fields.boardId.addEventListener('input',()=>{fields.boardId.value=fields.boardId.value.toUpperCase();});columns.append(id,address);root.append(columns,name);
    }else{columns.append(address,name);root.append(columns);}
  }else root.append(name);
  const colors=document.createElement('div');colors.className='settings-board-colors';colors.setAttribute('role','group');colors.setAttribute('aria-label',T.color);
  const bits=showSpecialBit?specialBitChoices(fields.bit.value,value=>{if(!fields.appearance.disabled)fields.bit.value=value;},fields.appearance.value):null;
  for(const finish of ['Black','White']){
    const button=document.createElement('button');button.type='button';button.dataset.boardRowAction='';button.dataset.appearance=finish;button.setAttribute('aria-label',finish);button.setAttribute('aria-pressed',String(fields.appearance.value===finish));button.append(thumbnail(finish));
    button.onclick=()=>{if(fields.appearance.disabled)return;fields.appearance.value=finish;if(bits)bits.dataset.finish=finish;for(const choice of colors.children)choice.setAttribute('aria-pressed',String(choice===button));};colors.append(button);
  }
  fields.appearance.hidden=true;const color=choiceField(T.color,colors),pair=document.createElement('div');pair.className='board-color-bit';color.append(fields.appearance);pair.append(color);
  if(bits)pair.append(choiceField(UI_LABELS.SpecialBitLabel,bits));
  else pair.dataset.colorOnly='';
  root.append(pair);
  const area=field(locationLabel,fields.area);area.dataset.boardField='location';area.append(areaPicker(fields.area,{hass,areas,label:locationLabel}));
  if(physical&&fields.pollInterval){
    const row=document.createElement('div');row.className='board-location-polling';
    const interval=field(T.pollInterval,fields.pollInterval);interval.dataset.boardField='poll-interval';
    fields.pollInterval.setAttribute('aria-label',T.pollInterval);
    integerStepper(fields.pollInterval,{increment:BOARD_POLL_INTERVAL.increment});
    for(const button of interval.querySelectorAll('.integer-stepper-buttons button'))button.dataset.boardRowAction='';
    row.append(area,interval);root.append(row);
  }else root.append(area);
  if(physical&&preferences){const local=document.createElement('div');local.className='board-monitoring-row';local.append(field(T.polling,fields.polling));root.append(local);}
  return root;
}

export const boardDetailsStyles=`
  ${areaPickerStyles}
  .board-details-fields{--board-field-inset:30px;--board-field-end:12px;--board-field-gap:18px;--board-caption-height:36px;--board-header-action-size:36px;display:grid;gap:var(--board-field-gap);min-width:0;padding-inline-end:var(--board-field-end);}
  .board-details-fields label.board-detail-field{position:relative;display:grid;gap:8px;min-width:0;margin:0;color:var(--vh-text-primary);}
  .board-details-fields .board-detail-field>:is(input:not([type="checkbox"]),select){box-sizing:border-box;width:calc(100% - var(--board-field-inset));max-width:none;margin:0 0 0 var(--board-field-inset);}
  .board-details-fields .board-detail-field>.field-error{margin-inline-start:var(--board-field-inset);}
  .board-details-fields .board-identity-columns{gap:16px;}
  .board-details-fields .board-identity-columns>label{grid-template-rows:var(--board-caption-height) auto;}
  .board-details-fields[data-mode="edit"] [data-board-field="name"]{grid-column:1;grid-row:1;}
  .board-details-fields[data-mode="edit"] [data-board-field="address"]{grid-column:2;grid-row:1;}
  .board-details-fields .board-choice-field{margin:0;}
  .board-details-fields .board-color-bit[data-color-only]{grid-template-columns:minmax(0,1fr);}
  .board-details-fields .board-choice-field>.settings-board-colors{width:calc(100% - var(--board-field-inset));margin:0 0 0 var(--board-field-inset);}
  .board-details-fields .settings-board-colors{gap:12px;}
  .board-details-fields .settings-board-colors button,.board-details-fields .special-bit-choices button{padding:6px;}
  .board-details-fields .board-detail-field>button[data-setup-discover]{position:absolute;display:flex;align-items:center;justify-content:center;box-sizing:border-box;right:0;top:calc(var(--board-caption-height) + 8px - var(--board-header-action-size)/2);width:var(--board-header-action-size);height:var(--board-header-action-size);min-width:var(--board-header-action-size);min-height:var(--board-header-action-size);padding:6px;overflow:visible;transform:none;}
  .board-details-fields [data-setup-discover] svg{display:block;flex:none;width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.7;}
  .board-details-fields .board-detail-field:has([data-setup-discover])>input{width:calc(100% - var(--board-field-inset));margin-inline-end:0;}
  .board-details-fields .board-setup-area-icon{left:40px;top:36px;bottom:auto;}
  .board-details-fields .board-detail-field>select{padding-inline-start:42px;}
  .board-details-fields .board-location-polling{display:grid;grid-template-columns:minmax(0,1fr) minmax(145px,26%);gap:16px;align-items:start;}
  .board-details-fields [data-board-field="poll-interval"]>.integer-stepper{margin-inline-start:var(--board-field-inset);}
  .board-details-fields [data-board-field="poll-interval"]>.integer-stepper>input{min-width:0;margin:0;}
  .board-details-fields .board-monitoring-row{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;}
  .board-details-fields .board-monitoring-row>label.board-detail-field{display:flex;flex-wrap:wrap;gap:8px;margin:0 var(--board-field-inset);}
  .board-details-fields .board-monitoring-row .field-error{flex-basis:100%;margin:0;}
  @media(max-width:600px){
    .board-details-fields .board-identity-columns,.board-details-fields .board-color-bit,.board-details-fields .board-monitoring-row{grid-template-columns:minmax(0,1fr);}
    .board-details-fields[data-mode="edit"] [data-board-field="name"],.board-details-fields[data-mode="edit"] [data-board-field="address"]{grid-column:1;grid-row:auto;}
    .board-details-fields .special-bit-choices{width:160px;max-width:calc(100% - var(--board-field-inset));margin-inline-start:var(--board-field-inset);}
    .board-details-fields .settings-board-colors button{min-width:0;}
  }
`;
