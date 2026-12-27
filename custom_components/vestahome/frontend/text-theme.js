// Semantic text roles match WPF's role names; typography is independent of color.
// Host themes supply the accent; fixed product surfaces still need legible text.
const pending=new WeakMap(),applied=new WeakMap();
const defaultAccent='#18bcf2';
const parse=value=>{
  if(/^#[0-9a-f]{3}$/i.test(value))return [...value.slice(1)].map(channel=>parseInt(channel+channel,16));
  if(/^#[0-9a-f]{6}$/i.test(value))return [1,3,5].map(index=>parseInt(value.slice(index,index+2),16));
  const match=/^rgb\(\s*(\d+)\s*[, ]\s*(\d+)\s*[, ]\s*(\d+)\s*\)$/.exec(value);
  return match&&match.slice(1).every(channel=>Number(channel)<=255)?match.slice(1).map(Number):null;
};
const luminance=rgb=>rgb.map(value=>value/255).map(value=>value<=.04045?value/12.92:((value+.055)/1.055)**2.4).reduce((sum,value,index)=>sum+value*[.2126,.7152,.0722][index],0);
const ratio=(a,b)=>(Math.max(luminance(a),luminance(b))+.05)/(Math.min(luminance(a),luminance(b))+.05);
const color=rgb=>'rgb('+rgb.join(', ')+')';
function resolvedAccent(host,value){
  if(parse(value))return value;
  // Let the browser resolve named/HSL colors; never interpret theme text as HTML.
  // Context-dependent or translucent values cannot define an opaque action fill.
  if(!value||/\b(?:currentcolor|inherit|initial|unset|revert|var)\b/i.test(value))return defaultAccent;
  const document=host.ownerDocument,probe=document?.createElement?.('span');
  if(!probe)return defaultAccent;
  probe.hidden=true;probe.style.color=value;
  if(!probe.style.color)return defaultAccent;
  // Unslotted light-DOM children of a custom element have no computed color.
  try{(host.shadowRoot||host).append(probe);const normalized=document.defaultView.getComputedStyle(probe).color;return parse(normalized)?normalized:defaultAccent;}
  finally{probe.remove();}
}
export function accentPalette(accent,surface='#1b1e21',additionalSurfaces=[]){
  const rgb=parse(accent)||parse(defaultAccent),backgrounds=[surface,...additionalSurfaces].map(value=>parse(value)||[27,30,33]);
  const minimumContrast=foreground=>Math.min(...backgrounds.map(background=>ratio(foreground,background)));
  const white=[255,255,255],dark=[23,26,29],black=[0,0,0],target=minimumContrast(white)>=minimumContrast(black)?255:0;
  let foreground=rgb;
  for(let step=1;step<=100&&minimumContrast(foreground)<4.5;step++)foreground=rgb.map(value=>Math.round(value+(target-value)*step/100));
  return {foreground:color(foreground),onAccent:ratio(rgb,dark)>=4.5?'#171a1d':ratio(rgb,white)>=4.5?'#ffffff':'#000000'};
}
export function scheduleAccentRefresh(host){
  if(pending.has(host))return;
  const view=host.ownerDocument?.defaultView;if(!view?.requestAnimationFrame)return;
  pending.set(host,view.requestAnimationFrame(()=>{
    pending.delete(host);if(!host.isConnected)return;
    const computed=view.getComputedStyle(host),accent=computed.getPropertyValue('--primary-color').trim();
    // One foreground is shared by headings, links and selected controls on these tiers.
    const surfaces=['card','window','inset','action'].map(tier=>computed.getPropertyValue('--vh-surface-'+tier).trim()),key=[accent,...surfaces].join('|');
    if(applied.get(host)===key)return;applied.set(host,key);
    const resolved=resolvedAccent(host,accent),palette=accentPalette(resolved,surfaces[0],surfaces.slice(1));
    host.style.setProperty('--vh-text-accent',palette.foreground);host.style.setProperty('--vh-text-title',palette.foreground);host.style.setProperty('--vh-text-on-accent',palette.onAccent);
    host.style.setProperty('--vh-accent-color',resolved);
  }));
}
export function cancelAccentRefresh(host){
  if(pending.has(host))host.ownerDocument.defaultView.cancelAnimationFrame(pending.get(host));
  pending.delete(host);applied.delete(host);
}
export const TEXT_ROLES=Object.freeze(['Title','Accent','Primary','Secondary','Error','Success','Warning','Disabled','OnAccent']);
export const textThemeStyles=`
  :host{--vh-accent-color:var(--primary-color,${defaultAccent});--vh-border-subtle:color-mix(in srgb,var(--vh-accent-color) 28%,var(--card-background-color,#1c2023));--divider-color:var(--vh-border-subtle);--vh-brand-orange:#f59e0b;--vh-error-color:#f04747;--vh-success-color:#22c55e;--vh-warning-color:#f59e0b;
    --vh-text-title:var(--vh-accent-color);--vh-text-accent:var(--vh-accent-color);--vh-text-primary:#f6f1e8;--vh-text-secondary:#a8a29a;
    --vh-text-error:var(--vh-error-color);--vh-text-success:var(--vh-success-color);--vh-text-warning:var(--vh-warning-color);--vh-text-disabled:#7d807f;--vh-text-on-accent:#171a1d;--vh-success-fill:#166534;}
  h1,h2,h3,.text-title,.dialog-titlebar>:is(h1,h2,h3),.settings-section-heading>:is(h2,h3){color:var(--vh-text-title);}
  button.danger,button.delete-button,button[data-button-family="Destructive"],[data-preview-active="true"]{--vh-text-on-accent:#171a1d;}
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
