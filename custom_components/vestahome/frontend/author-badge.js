// Missing attribution is visible without a tooltip. Never infer an author from content.
import {UI_LABELS} from './shared-labels.js';
export const ASSISTANT_AUTHOR=UI_LABELS.HomeAssistantApplicationName;
export function authorBadge(name,{date=null,installed=false}={}){
  const known=typeof name==='string'&&name.trim().length>0;
  const badge=document.createElement('span');badge.className='author-badge'+(known?'':' author-unknown');
  badge.textContent=known?[...name.trim()][0].toLocaleUpperCase():'V';
  badge.setAttribute('aria-label',known?name:'Author unavailable');
  if(known){
    const formatted=date&&!Number.isNaN(Date.parse(date))?new Intl.DateTimeFormat(undefined,{month:'long',day:'numeric',year:'numeric'}).format(new Date(date)):'';
    if(installed||formatted){
      const tooltip=document.createElement('span'),initial=document.createElement('span'),text=document.createElement('span');tooltip.className='author-tooltip';tooltip.setAttribute('role','tooltip');initial.className='author-badge';initial.textContent=badge.textContent;text.textContent=installed?'installed':formatted;tooltip.append(initial,text);badge.append(tooltip);badge.tabIndex=0;badge.setAttribute('aria-description',text.textContent);
    }else badge.title=name;
  }
  return badge;
}
export function appendAuthorPreview(preview,entry,{date=null}={}){
  const badge=authorBadge(entry?.author,{date});badge.className+=' author-preview';preview.append(badge);
}
