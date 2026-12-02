// Native links preserve the current editor, selection and receipt-recovery owner.
export function externalLink(label,url,help=null){
  const link=document.createElement('a');
  link.textContent=label;link.href=url;link.target='_blank';link.rel='noopener noreferrer';
  if(help)link.title=help;
  return link;
}
