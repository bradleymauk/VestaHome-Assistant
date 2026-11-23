// Common name/date stack. Actor and action owners supply their own semantics;
// recurrence/state/ownership chips stay outside this identity geometry.
export function recordTargetBit(target,renderer,values,display){
  const bit=document.createElement('span');
  bit.className='history-initial';
  const initial=target?[...target][0].toUpperCase():'QuestionMark';
  renderer(bit,[values.has(initial)?initial:'Blank'],display);
  bit.setAttribute('aria-hidden','true');
  return bit;
}

export function recordIdentity(title,description,{className='',nameClass='',dateClass='',dateTime=null,tooltip=null}={}){
  const label=document.createElement('span'),name=document.createElement('span'),date=document.createElement('time');
  label.className=('record-identity '+className).trim();name.className=('record-identity-name text-primary '+nameClass).trim();date.className=('record-identity-date text-secondary '+dateClass).trim();name.textContent=title;date.textContent=description;
  if(dateTime)date.dateTime=dateTime;if(tooltip)date.title=tooltip;label.append(name,date);return {label,name,date};
}
