// Reusable field error presentation. Callers supply safe messages, never raw exception text.
const states=new WeakMap();let nextField=0;

export function setFieldError(control,message=''){
  if(!control)return;
  control.setAttribute('aria-invalid',String(Boolean(message)));
  const state=states.get(control);
  const label=state?.label||control.labels?.[0]||control.closest?.('label');
  if(label)label.dataset.invalid=String(Boolean(message));
  if(state){state.message.textContent=message;state.message.hidden=!message;state.label.dataset.invalid=String(Boolean(message));}
}

export function validatedField(labelText,control){
  const label=document.createElement('label'),message=document.createElement('small'),previous=states.get(control);
  label.className=`setting-name validated-field${control.type==='checkbox'?' validated-check':''}`;
  if(control.type==='checkbox'){const caption=document.createElement('span');caption.textContent=labelText;label.append(control,caption);}
  else{label.textContent=labelText;label.append(control);}
  message.className='field-error';message.id=`field-error-${++nextField}`;message.setAttribute('role','alert');label.append(message);
  const described=control.getAttribute?.('aria-describedby')||'';
  const retained=described.split(/\s+/).filter(id=>id&&id!==previous?.message.id);
  control.setAttribute('aria-describedby',[...retained,message.id].join(' '));control.setAttribute('aria-label',labelText);
  states.set(control,{message,label});setFieldError(control,previous?.message.textContent||'');
  if(!previous)for(const event of ['input','change'])control.addEventListener(event,()=>setFieldError(control));
  return label;
}

export const fieldValidationStyles=`
  :host :is(input,select,textarea)[aria-invalid="true"]{border:1px solid var(--vh-text-error);outline-color:var(--vh-text-error);}
  :host :is(input,select,textarea)[aria-invalid="true"]:is(:focus,:focus-visible){border-color:var(--vh-text-error);outline:2px solid var(--vh-text-error);outline-offset:-2px;}
  :host label[data-invalid="true"]{color:var(--vh-text-error);font-weight:700;}
  :host label[data-invalid]>:is(input,select,textarea){color:var(--vh-text-primary);font-weight:400;}
  .validated-field>.field-error{color:var(--vh-text-error);font-size:12px;font-weight:700;white-space:normal;overflow-wrap:anywhere;}
  .validated-field>.field-error[hidden]{display:none;}
`;
