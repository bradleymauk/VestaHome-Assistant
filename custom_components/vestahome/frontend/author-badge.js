// Missing attribution is visible without a tooltip. Never infer an author from content.
import {UI_LABELS} from './shared-labels.js';
export const ASSISTANT_AUTHOR=UI_LABELS.HomeAssistantApplicationName;
function accentText(accent){
  const channels=[1,3,5].map(index=>parseInt(accent.slice(index,index+2),16)/255).map(value=>value<=.04045?value/12.92:((value+.055)/1.055)**2.4);
  const luminance=channels[0]*.2126+channels[1]*.7152+channels[2]*.0722;
  return 1.05/(luminance+.05)>(luminance+.05)/.05?'#fff':'#000';
}
export function authorBadge(name,{date=null,installed=false,accent=null}={}){
  const known=typeof name==='string'&&name.trim().length>0;
  const badge=document.createElement('span');badge.className='author-badge'+(known?'':' author-unknown');
  badge.textContent=known?[...name.trim()][0].toLocaleUpperCase():'V';
  if(known&&typeof accent==='string'&&/^#[0-9a-fA-F]{6}$/.test(accent)){badge.style.setProperty('--vh-text-accent',accent);badge.style.setProperty('--vh-text-on-accent',accentText(accent));}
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
  const badge=authorBadge(entry?.author,{date,accent:entry?.author_accent});badge.className+=' author-preview';preview.append(badge);
}
