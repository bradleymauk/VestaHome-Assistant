// Common name/date stack. Actor and action owners supply their own semantics;
// recurrence/state/ownership chips stay outside this identity geometry.
export function recordIdentity(title,description,{className='',nameClass='',dateClass='',dateTime=null,tooltip=null}={}){
  const label=document.createElement('span'),name=document.createElement('span'),date=document.createElement('time');
  label.className=('record-identity '+className).trim();name.className=('record-identity-name text-primary '+nameClass).trim();date.className=('record-identity-date text-secondary '+dateClass).trim();name.textContent=title;date.textContent=description;
  if(dateTime)date.dateTime=dateTime;if(tooltip)date.title=tooltip;label.append(name,date);return {label,name,date};
}
