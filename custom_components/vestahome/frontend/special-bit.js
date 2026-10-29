import {UI_LABELS} from './shared-labels.js';
// One physical flap, two portable aliases. Selection never rewrites saved content.
export const SPECIAL_BIT_HELP=UI_LABELS.SpecialBitHelp;
export function specialBitValue(value,variant='Heart'){
  return ['Heart','Degree'].includes(value)?variant:value;
}
export function choiceField(label,control){
  const root=document.createElement('div'),caption=document.createElement('span');root.className='board-choice-field';root.setAttribute('role','group');root.setAttribute('aria-label',label);caption.className='setting-name';caption.textContent=label;root.append(caption,control);return root;
}
export function specialBitChoices(value,change,appearance='Black'){
  const root=document.createElement('div');root.className='special-bit-choices';root.dataset.finish=appearance;root.setAttribute('role','group');root.setAttribute('aria-label','Bit');root.title=SPECIAL_BIT_HELP;
  for(const bit of ['Heart','Degree']){
    const button=document.createElement('button'),preview=document.createElement('span');button.type='button';button.dataset.specialBit=bit;button.setAttribute('aria-label',bit);button.setAttribute('aria-pressed',String(bit===value));preview.className='cell';preview.textContent=bit==='Heart'?'♥':'°';button.append(preview);
    preview.dataset.color=bit;
    button.dataset.boardRowAction='';
    button.onclick=()=>{change(bit);for(const choice of root.children)choice.setAttribute('aria-pressed',String(choice===button));};root.append(button);
  }
  return root;
}
