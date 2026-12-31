import {boardTransitionChoices,transitionLimit} from './editor.js';
import {integerStepper} from './integer-stepper.js';
import {UI_LABELS} from './board-labels.js';

export function transitionPicker(host,content,onChange,navigate){
  const strategy=document.createElement('input'),picker=document.createElement('details'),summary=document.createElement('summary'),list=document.createElement('div');
  strategy.type='hidden';strategy.dataset.strategy='';
  let choices=boardTransitionChoices();
  picker.className='transition-picker';list.className='transition-options';list.setAttribute('role','group');list.setAttribute('aria-label','Transition choices');
  const close=transitionPopup(picker,summary,list);
  const options=new Map();
  let selected;
  const set=value=>{
    const choice=choices.find(row=>row.value===value)||choices[0];strategy.value=choice.value;
    if(selected!==choice){
      selected=choice;
      summary.replaceChildren(content(choice));summary.setAttribute('aria-label','Transition: '+choice.name);
      summary.title=choice.description;
    }
    for(const option of list.children)option.setAttribute('aria-pressed',String(option.dataset.value===choice.value));
  };
  let product;
  const setProduct=(value,preferred=strategy.value)=>{
    if(product===value){set(preferred);return;}
    product=value;
    choices=boardTransitionChoices(product);
    close();
    list.replaceChildren(...choices.map(choice=>{
      if(options.has(choice))return options.get(choice);
      const button=document.createElement('button');button.type='button';button.dataset.value=choice.value;button.append(content(choice));
      button.onclick=()=>{set(choice.value);close();onChange();summary.focus();};
      options.set(choice,button);
      return button;
    }));
    set(preferred);
  };
  list.onkeydown=event=>{
    if(navigate)return navigate(event,list);
    const buttons=[...list.children],index=buttons.indexOf(event.target);let next=index;
    if(event.key==='ArrowDown'||event.key==='ArrowRight')next=(index+1)%buttons.length;
    else if(event.key==='ArrowUp'||event.key==='ArrowLeft')next=(index-1+buttons.length)%buttons.length;
    else if(event.key==='Home')next=0;else if(event.key==='End')next=buttons.length-1;else return;
    event.preventDefault();buttons[next].focus();
  };
  picker.onkeydown=event=>{if(event.key==='Escape'){event.preventDefault();event.stopPropagation?.();close();summary.focus();}};
  picker.onfocusout=event=>{if(!picker.contains(event.relatedTarget))close();};
  const column=document.createElement('div'),label=document.createElement('span');column.className='transition-type';label.className='field-label';label.textContent=UI_LABELS.TransitionTypeLabel;
  picker.append(summary,list);column.append(label,picker);host.replaceWith(column,strategy);setProduct("Flagship");
  return {strategy,picker,set,setProduct,setDisabled(value){picker.inert=value;picker.setAttribute('aria-disabled',String(value));if(value)close();}};
}

// The existing details owns selection/focus. Its list borrows the browser's top
// layer so scrolling carousels and modal overflow cannot paint over its rows.
function transitionPopup(picker,summary,list){
  list.setAttribute('popover','manual');let listeners=null;
  const close=()=>{if(typeof list.hidePopover==='function'&&list.matches(':popover-open'))list.hidePopover();picker.open=false;summary.setAttribute('aria-expanded','false');listeners?.abort();listeners=null;};
  list.ontoggle=event=>{if(event.newState==='closed')close();};
  picker.ontoggle=event=>{
    if(event.target!==picker)return;
    if(!picker.open||picker.inert){close();return;}
    const view=picker.ownerDocument?.defaultView||globalThis.window,rect=summary.getBoundingClientRect(),viewportWidth=view?.innerWidth||1200,viewportHeight=view?.innerHeight||800;
    const width=Math.min(Math.max(rect.width,360),viewportWidth-32),above=rect.top-12,below=viewportHeight-rect.bottom-12,up=above>=below;
    Object.assign(list.style,{width:`${width}px`,left:`${Math.max(8,Math.min(rect.left,viewportWidth-width-8))}px`,top:up?'auto':`${rect.bottom+4}px`,bottom:up?`${viewportHeight-rect.top+4}px`:'auto',maxHeight:`${Math.max(0,Math.min(260,up?above:below))}px`});
    if(typeof list.showPopover==='function'&&!list.matches(':popover-open'))list.showPopover();summary.setAttribute('aria-expanded','true');listeners?.abort();listeners=new AbortController();
    const options={capture:true,signal:listeners.signal};
    view?.addEventListener?.('pointerdown',event=>{if(!event.composedPath().includes(picker))close();},options);
    view?.addEventListener?.('scroll',event=>{if(event.target!==list&&!list.contains(event.target))close();},options);
    view?.addEventListener?.('resize',close,options);
  };
  return close;
}

export function wireTransitionTuning(inputs,onInput){
  for(const input of inputs){
    integerStepper(input);
    input.oninput=onInput;
  }
}

export function syncTransitionTuning(strategy,size,delay,disabled=false,product='Flagship'){
  size.max=String(transitionLimit(strategy.value,product));size.value=String(Math.min(Number(size.value)||1,Number(size.max)));
  size.disabled=delay.disabled=disabled||!strategy.value;
  for(const input of [size,delay])for(const button of input.parentElement.querySelectorAll('button'))button.disabled=input.disabled;
}
