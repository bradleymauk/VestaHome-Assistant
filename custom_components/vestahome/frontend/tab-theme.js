// Manual activation keeps keyboard exploration from starting reads or retiring drafts.
let tabGroupSequence=0;
export function installTabNavigation(root,selector,selected,label,panelFor=null,{orientation='horizontal',activate=null}={}){
  const identity=`vh-tabs-${++tabGroupSequence}`;
  root.setAttribute('role','tablist');root.setAttribute('aria-label',label);
  root.setAttribute('aria-orientation',orientation);
  let focused=null;
  const tabs=()=>[...root.querySelectorAll(selector)].filter(tab=>!tab.hidden&&!tab.disabled&&tab.getAttribute('aria-disabled')!=='true');
  if(activate)for(const tab of root.querySelectorAll(selector))tab.onclick=()=>activate(tab,selected(tab));
  const sync=()=>{
    const available=tabs(),active=[...root.querySelectorAll(selector)].find(tab=>!tab.hidden&&selected(tab))||available[0];
    if(!available.includes(focused))focused=active;
    let index=0;
    for(const tab of root.querySelectorAll(selector)){
      const value=String(tab===active);
      if(tab.getAttribute('role')!=='tab')tab.setAttribute('role','tab');
      if(tab.getAttribute('aria-selected')!==value)tab.setAttribute('aria-selected',value);
      if(activate&&tab.getAttribute('aria-pressed')!==value)tab.setAttribute('aria-pressed',value);
      if(!tab.id)tab.id=`${identity}-tab-${index}`;
      const panel=panelFor?.(tab);
      if(panel){
        if(!panel.id)panel.id=`${identity}-panel-${index}`;
        panel.setAttribute('role','tabpanel');tab.setAttribute('aria-controls',panel.id);
        if(tab===active)panel.setAttribute('aria-labelledby',tab.id);
      }
      tab.tabIndex=available.includes(tab)&&tab===focused?0:-1;
      index++;
    }
  };
  root.addEventListener('focusin',event=>{if(tabs().includes(event.target)){focused=event.target;sync();}});
  root.addEventListener('keydown',event=>{
    if(event.defaultPrevented||event.isComposing||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
    const available=tabs(),index=available.indexOf(event.target);if(index<0)return;
    const next=event.key==='Home'?0:event.key==='End'?available.length-1:event.key===(orientation==='vertical'?'ArrowDown':'ArrowRight')?(index+1)%available.length:event.key===(orientation==='vertical'?'ArrowUp':'ArrowLeft')?(index+available.length-1)%available.length:-1;
    if(next<0)return;
    event.preventDefault();event.stopPropagation();focused=available[next];sync();focused.focus();
  });
  sync();return {sync};
}

// Shared tab presentation; owning panels retain only container/layout rules.
export const tabThemeStyles = `
  :host{--vh-tab-content-gap:10px;}
  .settings-layout [data-board-tabs]{margin-block-end:var(--vh-tab-content-gap);}
  .sharing-tabs>button{border:0;border-bottom:2px solid transparent;background:transparent;color:var(--vh-text-secondary);padding:10px 0;}
  .sharing-tabs>button[aria-selected="true"]{border-bottom-color:var(--vh-text-accent);color:var(--vh-text-accent);}
  .guide-tabs button{width:100%;min-height:36px;justify-content:flex-start;text-align:left;font-size:12px;padding:8px 12px;border:1px solid transparent;border-radius:6px;color:var(--vh-text-primary);background:transparent}
  .guide-tabs [aria-selected="true"]{border-color:var(--vh-text-accent);background:var(--divider-color)}
  .manage-tabs button{border-radius:6px 6px 0 0;border-bottom:2px solid transparent}
  .manage-tabs [aria-selected="true"]{border-bottom-color:var(--vh-text-accent);background:var(--secondary-background-color)}
  .advanced-workbench .advanced-modes{justify-content:start;align-items:center;min-height:44px;background:var(--vh-surface-card);border:1px solid var(--divider-color);border-radius:24px;padding:0 12px;}
  .advanced-workbench .advanced-modes>button,
  .manage-panel .manage-tabs>button{border:0;border-radius:0;color:var(--vh-text-primary);border-bottom:3px solid transparent;}
  .advanced-workbench .advanced-modes>button[aria-selected="true"],
  .manage-panel .manage-tabs>button[aria-selected="true"]{background:var(--vh-surface-inset);border-bottom-color:var(--vh-text-accent);}
  .advanced-workbench .advanced-modes>button:focus:not(:focus-visible){outline:none;}
  .settings-layout [role=tab]{justify-content:flex-start;text-align:left;border:1px solid transparent;border-radius:6px;min-height:36px}
  :host :is(.desktop-library,.settings-layout) .library-tab-strip{display:flex;flex:none;flex-wrap:wrap;justify-content:start;min-height:44px;background:var(--vh-surface-card);border:1px solid var(--divider-color);border-radius:24px;gap:0;padding:0 12px;}
  :host :is(.desktop-library,.settings-layout) .library-tab-strip>[role="tab"]{border:0;border-radius:0;color:var(--vh-text-primary);border-bottom:3px solid transparent;}
  :host :is(.desktop-library,.settings-layout) .library-tab-strip>[role="tab"]:is([aria-pressed="true"],[aria-selected="true"]){background:var(--vh-surface-inset);border-bottom-color:var(--vh-text-accent);}
  :host :is(.desktop-library,.settings-layout) .library-tab-strip>[role="tab"]:not(:focus-visible){outline:none;}
  .settings-layout [aria-selected=true]{border-color:var(--vh-text-accent);background:var(--divider-color)}
  .settings-layout [aria-selected=true],.guide-tabs [aria-selected="true"],.manage-tabs [aria-selected="true"]{background:var(--vh-surface-selected);}
  .settings-panel .sharing-tabs>button{border:0;border-bottom:2px solid transparent;background:transparent;border-radius:0;box-shadow:none;color:var(--vh-text-secondary);}
  .settings-panel .sharing-tabs>button[aria-selected="true"]{border-bottom-color:var(--vh-text-accent);color:var(--vh-text-accent);}
  :host :is([role="tab"],.library-tabs [data-view]){color:var(--vh-text-primary);}
  :host :is([role="tab"],.library-tabs [data-view]):not([aria-selected="true"]):not([aria-pressed="true"]){background:transparent;color:var(--vh-text-primary);}
  :host .library-tabs [data-view][aria-pressed="true"]{background:var(--vh-surface-selected);border-bottom-color:var(--vh-text-accent);}
  :host .library-tabs [role="tab"][aria-selected="true"]{background:var(--vh-surface-selected);border-bottom-color:var(--vh-text-accent);}
  :host :is([role="tab"],.library-tabs [data-view]):focus-visible{outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  :host .settings-panel #settings-tab-home-assistant{background:var(--vh-accent-color);border-color:var(--vh-accent-color);color:var(--vh-text-on-accent);}
  :host .settings-panel #settings-tab-vestahome{background:var(--vestahome-accent);border-color:var(--vestahome-accent);color:var(--vestahome-accent-text);}
  :host .settings-panel #settings-tab-home-assistant:focus-visible{outline-color:var(--vh-accent-color);}
  :host .settings-panel #settings-tab-vestahome:focus-visible{outline-color:var(--vestahome-accent);}
`;
