// Missing attribution is visible without a tooltip. Never infer an author from content.
import {UI_LABELS} from './shared-labels.js';
import {themedTooltip} from './themed-tooltip.js';
export const ASSISTANT_AUTHOR=UI_LABELS.HomeAssistantApplicationName;
function accentText(accent){
  const channels=[1,3,5].map(index=>parseInt(accent.slice(index,index+2),16)/255).map(value=>value<=.04045?value/12.92:((value+.055)/1.055)**2.4);
  const luminance=channels[0]*.2126+channels[1]*.7152+channels[2]*.0722;
  return 1.05/(luminance+.05)>(luminance+.05)/.05?'#fff':'#000';
}
export function authorBadge(name,{date=null,dateTimeZone,installed=false,accent=null,dateForUnknown=false,showTooltip=true}={}){
  const known=typeof name==='string'&&name.trim().length>0;
  const badge=document.createElement('span');badge.className='author-badge'+(known?'':' author-unknown');
  badge.textContent=known?[...name.trim()][0].toLocaleUpperCase():'V';
  if(known&&typeof accent==='string'&&/^#[0-9a-fA-F]{6}$/.test(accent)){badge.style.setProperty('--vh-author-accent',accent);badge.style.setProperty('--vh-text-on-accent',accentText(accent));}
  badge.setAttribute('aria-label',known?name:UI_LABELS.UnknownAuthor);
  const formatted=date&&!Number.isNaN(Date.parse(date))?new Intl.DateTimeFormat(undefined,{month:'long',day:'numeric',year:'numeric',timeZone:dateTimeZone}).format(new Date(date)):'';
  if(showTooltip&&(known||dateForUnknown&&formatted)){
    const tooltip=document.createElement('span'),initial=document.createElement('span'),text=document.createElement('span');tooltip.className='author-tooltip';initial.className='author-badge';initial.textContent=badge.textContent;text.textContent=installed?'bundled':formatted||name;tooltip.append(initial,text);themedTooltip(badge,tooltip);badge.tabIndex=0;badge.setAttribute('aria-description',text.textContent);
  }
  return badge;
}
export function appendAuthorPreview(preview,entry,{date=null,dateTimeZone,dateForUnknown=false}={}){
  const badge=authorBadge(entry?.author,{date,dateTimeZone,accent:entry?.author_accent,dateForUnknown});badge.className+=' author-preview';preview.append(badge);
}
