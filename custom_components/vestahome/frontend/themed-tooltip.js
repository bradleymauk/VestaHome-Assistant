let sequence=0;
// A tooltip is presentation only. Its temporary listeners retire with its open
// popover, including pointer-only use where keyboard focus is outside the view.
export function themedTooltip(anchor,tooltip){
  tooltip.className+=' themed-tooltip';tooltip.id=`vh-tooltip-${++sequence}`;tooltip.setAttribute('role','tooltip');anchor.setAttribute('aria-describedby',tooltip.id);anchor.append(tooltip);
  if(typeof tooltip.showPopover!=='function')return tooltip;
  tooltip.setAttribute('popover','manual');let listeners=null;
  const hide=()=>{if(tooltip.matches(':popover-open'))tooltip.hidePopover();listeners?.abort();listeners=null;};
  const escape=event=>{if(event.key==='Escape'&&tooltip.matches(':popover-open')){event.preventDefault();event.stopPropagation();hide();}};
  const show=()=>{
    if(!anchor.isConnected)return;hide();tooltip.showPopover();
    const box=anchor.getBoundingClientRect(),bounds=tooltip.getBoundingClientRect(),view=anchor.ownerDocument.defaultView;
    tooltip.style.left=`${Math.max(8,Math.min(box.left,view.innerWidth-bounds.width-8))}px`;tooltip.style.top=`${box.bottom+bounds.height+8<=view.innerHeight?box.bottom+6:Math.max(8,box.top-bounds.height-6)}px`;
    listeners=new AbortController();const options={signal:listeners.signal};view.addEventListener('resize',hide,options);anchor.ownerDocument.addEventListener('keydown',escape,{...options,capture:true});anchor.closest('dialog')?.addEventListener('scroll',hide,{...options,capture:true});anchor.closest('dialog')?.addEventListener('close',hide,options);
  };
  anchor.onpointerenter=show;anchor.onpointerleave=hide;anchor.onfocus=show;anchor.onblur=hide;
  tooltip.ontoggle=event=>{if(event.newState==='closed'&&!tooltip.matches(':popover-open')){listeners?.abort();listeners=null;}};
  return tooltip;
}
export const themedTooltipStyles=`
  .themed-tooltip{display:none;position:absolute;bottom:calc(100% + 6px);right:0;z-index:100;align-items:center;gap:10px;white-space:nowrap;padding:8px 12px;border:1px solid var(--vh-accent-color);border-radius:6px;background:var(--vh-surface-window);color:var(--vh-text-primary);font-size:13px;font-weight:400;pointer-events:none;}
  .themed-tooltip[popover]{position:fixed;inset:auto;margin:0;max-width:calc(100vw - 16px);white-space:normal;}
  .themed-tooltip:popover-open{display:flex;}
  :is(.author-badge,.script-state-badge):is(:hover,:focus-visible)>.themed-tooltip:not([popover]){display:flex;}
`;

// Existing title owners keep their text/admission logic. This view-scoped
// adapter replaces only browser rendering, then restores the latest title.
export class ThemedTitles{
  constructor(root){this.root=root;this.tooltip=document.createElement('span');this.tooltip.id=`vh-title-tooltip-${++sequence}`;this.tooltip.className='themed-tooltip';this.tooltip.setAttribute('role','tooltip');this.tooltip.setAttribute('popover','manual');root.append(this.tooltip);this.connect();}
  connect(){
    if(this.events)return;this.events=new AbortController();const options={signal:this.events.signal,capture:true};
    this.root.addEventListener('pointerover',event=>this.enter(event),options);this.root.addEventListener('focusin',event=>this.enter(event,true),options);
    this.root.addEventListener('pointerout',event=>{if(this.anchor&&!this.anchor.contains(event.relatedTarget))this.hide();},options);
    this.root.addEventListener('focusout',()=>this.hide(),options);
  }
  enter(event,immediate=false){
    const path=event.composedPath();if(path.some(node=>node.classList?.contains('author-badge')||node.classList?.contains('script-state-badge'))){this.hide();return;}if(this.anchor&&path.includes(this.anchor))return;
    const anchor=path.find(node=>node?.tagName!=='DIALOG'&&node?.getAttribute?.('title'));
    if(!anchor||anchor===this.anchor)return;if(typeof this.tooltip.showPopover!=='function')return;
    this.hide();this.anchor=anchor;this.title=anchor.getAttribute('title');anchor.removeAttribute('title');anchor.setAttribute('aria-describedby',[anchor.getAttribute('aria-describedby'),this.tooltip.id].filter(Boolean).join(' '));
    this.observer=new MutationObserver(()=>{const updated=anchor.getAttribute('title');if(updated!==null){this.title=updated;anchor.removeAttribute('title');if(this.tooltip.matches(':popover-open'))this.tooltip.textContent=updated;}});this.observer.observe(anchor,{attributes:true,attributeFilter:['title']});
    if(immediate)this.show();else this.timer=setTimeout(()=>this.show(),400);
  }
  show(){
    clearTimeout(this.timer);if(!this.anchor?.isConnected||!this.title)return this.hide();
    this.tooltip.textContent=this.title;this.tooltip.showPopover();const box=this.anchor.getBoundingClientRect(),bounds=this.tooltip.getBoundingClientRect(),view=this.anchor.ownerDocument.defaultView;
    this.tooltip.style.left=`${Math.max(8,Math.min(box.left,view.innerWidth-bounds.width-8))}px`;this.tooltip.style.top=`${box.bottom+bounds.height+8<=view.innerHeight?box.bottom+6:Math.max(8,box.top-bounds.height-6)}px`;
    this.openEvents?.abort();this.openEvents=new AbortController();const options={signal:this.openEvents.signal,capture:true};
    this.anchor.ownerDocument.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();event.stopPropagation();this.hide();}},options);view.addEventListener('resize',()=>this.hide(),options);this.root.addEventListener('scroll',()=>this.hide(),options);this.anchor.closest('dialog')?.addEventListener('close',()=>this.hide(),options);
  }
  hide(){
    clearTimeout(this.timer);this.timer=null;this.observer?.disconnect();this.observer=null;this.openEvents?.abort();this.openEvents=null;
    if(this.tooltip.matches?.(':popover-open'))this.tooltip.hidePopover();
    if(this.anchor){if(this.anchor.getAttribute('title')===null)this.anchor.setAttribute('title',this.title||'');const ids=(this.anchor.getAttribute('aria-describedby')||'').split(/\s+/).filter(id=>id&&id!==this.tooltip.id);if(ids.length)this.anchor.setAttribute('aria-describedby',ids.join(' '));else this.anchor.removeAttribute('aria-describedby');}this.anchor=null;this.title=null;
  }
  disconnect(){this.hide();this.events?.abort();this.events=null;}
}
