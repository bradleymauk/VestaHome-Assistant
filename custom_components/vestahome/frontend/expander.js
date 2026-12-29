import {UI_LABELS,ROTATION_LABELS} from './board-labels.js';

// Match Shared.Wpf.Presentation's circled chevron in Theme.Inputs.
const icon='<svg class="settings-category-expander-icon" viewBox="0 0 18 18" aria-hidden="true"><circle cx="9" cy="9" r="8.5"/><path d="M7 5l4 4-4 4"/></svg>';

// Native details own their open state. Mutually exclusive panels supply a
// button and own aria-expanded, focus restoration and admission themselves.
export function expanderHeader(label,button){
  const header=button??document.createElement('summary');
  if(button)header.setAttribute('aria-expanded','false');
  else header.className='settings-expander-summary';
  const caption=document.createElement('span');
  caption.textContent=label;
  header.innerHTML=icon;
  header.append(caption);
  return header;
}

export function libraryExpander(section,button){
  const header=expanderHeader(section==='boards'?UI_LABELS.Boards:ROTATION_LABELS.Rotations,button);
  header.className='library-expander';
  header.dataset.librarySection=section;
  return header;
}
