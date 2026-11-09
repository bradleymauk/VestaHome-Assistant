// Shared tab presentation; owning panels retain only container/layout rules.
export const tabThemeStyles = `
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
