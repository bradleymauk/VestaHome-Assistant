// Code-native counterpart of the owned V/bit mark. Its frame follows HA's
// current accent; no fixed-color bitmap frame is layered inside the control.
export function brandMark(className=''){
  const mark=document.createElement('span');mark.className=('brand-mark '+className).trim();mark.setAttribute('aria-hidden','true');
  mark.innerHTML='<svg viewBox="0 0 256 256" aria-hidden="true" focusable="false"><rect class="brand-frame" x="18" y="18" width="220" height="220" rx="44"/><rect x="44" y="44" width="168" height="168" rx="18" fill="#272b2d"/><path d="M44 128h168" stroke="#101214" stroke-width="7"/><path d="M75 78l53 106 53-106" fill="none" stroke="#f3f0e8" stroke-width="28" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  return mark;
}
export const brandMarkStyles=`
  .brand-mark{display:inline-flex;width:40px;height:40px;flex:none;}
  .brand-mark>svg{display:block;width:100%;height:100%;}
  .brand-mark .brand-frame{fill:#15191b;stroke:var(--vh-accent-color);stroke-width:14px;}
`;
