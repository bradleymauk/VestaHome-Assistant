// Semantic text roles match WPF's role names; typography is independent of color.
export const TEXT_ROLES=Object.freeze(['Title','Accent','Primary','Secondary','Error','Success','Warning','Disabled','OnAccent']);
export const textThemeStyles=`
  :host{--vh-accent-color:var(--primary-color,#18bcf2);--vh-border-subtle:color-mix(in srgb,var(--vh-accent-color) 28%,var(--card-background-color,#1c2023));--divider-color:var(--vh-border-subtle);--vh-brand-orange:#f59e0b;--vh-error-color:#f04747;--vh-success-color:#22c55e;--vh-warning-color:#f59e0b;
    --vh-text-title:var(--vh-accent-color);--vh-text-accent:var(--vh-accent-color);--vh-text-primary:#f6f1e8;--vh-text-secondary:#a8a29a;
    --vh-text-error:var(--vh-error-color);--vh-text-success:var(--vh-success-color);--vh-text-warning:var(--vh-warning-color);--vh-text-disabled:#7d807f;--vh-text-on-accent:#171a1d;--vh-success-fill:#166534;}
  h1,h2,h3,.text-title,.dialog-titlebar>:is(h1,h2,h3),.settings-section-heading>:is(h2,h3){color:var(--vh-text-title);}
  label,.setting-name,.text-primary{color:var(--vh-text-primary);}
  .muted,.text-secondary,.command-group>label{color:var(--vh-text-secondary);}
  .command-group h3{color:var(--vh-text-primary);}
  .accent,.text-accent{color:var(--vh-text-accent);}
  .error,.text-error{color:var(--vh-text-error);font-weight:700;}
  .success,.text-success{color:var(--vh-text-success);}
  .warning,.text-warning{color:var(--vh-text-warning);}
  .text-disabled{color:var(--vh-text-disabled);}
  .text-on-accent{color:var(--vh-text-on-accent);}
  .settings-panel{--vestahome-accent:var(--vh-brand-orange);}
  .settings-panel [data-gateway-enrollment]{--vh-text-accent:var(--vh-accent-color);}
  #settings-vestahome>.settings-page-header h3{color:var(--vh-brand-orange);}
`;
