import {COLOR_VALUES} from './editor.js';
import {dismissDialogOnEscape} from './dialog-chrome.js';
import {specialBitValue} from './special-bit.js';

export function installBoardColors(host,{input,board,draft,specialBit,edit,active}) {
  const dialog=document.createElement('dialog'),choices=document.createElement('div');
  dialog.className='color-picker';
  dialog.setAttribute('aria-label','Bit color');
  choices.className='color-choices';
  const buttons=[...COLOR_VALUES.filter(value=>value!=='Blank'),'Heart'].map(value=>{
    const button=document.createElement('button');
    button.type='button';
    button.setAttribute('aria-label',value);
    button.dataset.bitChoice=value;
    const swatch=document.createElement('span'),label=document.createElement('span');
    swatch.className='cell color-swatch';
    swatch.setAttribute('aria-hidden','true');
    swatch.dataset.color=value;
    if(value==='Heart')swatch.textContent='♥';
    label.textContent=value;
    button.append(swatch,label);
    button.onclick=()=>{
      if(!active()||value==='Heart'&&specialBit()!=='Heart')return;
      edit(()=>value==='Heart'?draft().fill(value):draft().paint(value));
      dialog.close();
    };
    return button;
  });
  choices.append(...buttons);
  const available=()=>buttons.filter(button=>!button.hidden);
  choices.onkeydown=event=>{
    const visible=available(),index=visible.indexOf(event.target);
    if(index<0)return;
    const offsets={ArrowLeft:-1,ArrowRight:1,ArrowUp:-3,ArrowDown:3,Tab:event.shiftKey?-1:1};
    const next=event.key==='Home'?0:event.key==='End'?visible.length-1:
      Object.hasOwn(offsets,event.key)?(index+offsets[event.key]+visible.length)%visible.length:-1;
    if(next<0)return;
    event.preventDefault();
    visible[next].focus();
  };
  dialog.append(choices);
  dialog.onclose=()=>{if(active())input().focus();};
  dialog.onclick=event=>{
    if(event.target!==dialog)return;
    const {left,right,top,bottom}=dialog.getBoundingClientRect();
    if(event.clientX<left||event.clientX>right||event.clientY<top||event.clientY>bottom)dialog.close();
  };
  host.append(dialog);
  dismissDialogOnEscape(dialog);
  return {dialog,open(event){
    if(dialog.open||!active())return;
    const variant=specialBit();
    for(const button of buttons)button.hidden=button.dataset.bitChoice==='Heart'&&variant!=='Heart';
    dialog.showModal();
    const model=draft(),index=Math.min(model.caret,model.cellCount-1);
    const bit=board().children[index].getBoundingClientRect(),rect=dialog.getBoundingClientRect();
    dialog.style.left=Math.max(12,Math.min(event?.clientX||bit.left,innerWidth-rect.width-12))+'px';
    dialog.style.top=Math.max(12,Math.min(event?.clientY||bit.bottom,innerHeight-rect.height-12))+'px';
    const visible=available(),value=specialBitValue(model.cells[index],variant);
    (event?visible.find(button=>button.dataset.bitChoice===value)||visible[0]:visible[0]).focus();
  }};
}
