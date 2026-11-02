import {TRANSITIONS,transitionLimit} from './editor.js';
import {integerStepper} from './integer-stepper.js';
import {UI_LABELS} from './board-labels.js';

export function transitionPicker(host,content,onChange,navigate){
  const strategy=document.createElement('input'),picker=document.createElement('details'),summary=document.createElement('summary'),list=document.createElement('div');
  strategy.type='hidden';strategy.dataset.strategy='';strategy.value=TRANSITIONS[0].value;
  picker.className='transition-picker';list.className='transition-options';list.setAttribute('role','group');list.setAttribute('aria-label','Transition choices');
  const set=value=>{
    const choice=TRANSITIONS.find(row=>row.value===value)||TRANSITIONS[0];strategy.value=choice.value;
    summary.replaceChildren(content(choice));summary.setAttribute('aria-label','Transition: '+choice.name);
    for(const option of list.children)option.setAttribute('aria-pressed',String(option.dataset.value===choice.value));
  };
  for(const choice of TRANSITIONS){
    const button=document.createElement('button');button.type='button';button.dataset.value=choice.value;button.append(content(choice));
    button.onclick=()=>{set(choice.value);picker.open=false;onChange();summary.focus();};list.append(button);
  }
  list.onkeydown=event=>{
    if(navigate)return navigate(event,list);
    const buttons=[...list.children],index=buttons.indexOf(event.target);let next=index;
    if(event.key==='ArrowDown'||event.key==='ArrowRight')next=(index+1)%buttons.length;
    else if(event.key==='ArrowUp'||event.key==='ArrowLeft')next=(index-1+buttons.length)%buttons.length;
    else if(event.key==='Home')next=0;else if(event.key==='End')next=buttons.length-1;else return;
    event.preventDefault();buttons[next].focus();
  };
  picker.onkeydown=event=>{if(event.key==='Escape'){event.preventDefault();picker.open=false;summary.focus();}};
  picker.onfocusout=event=>{if(!picker.contains(event.relatedTarget))picker.open=false;};
  const column=document.createElement('div'),label=document.createElement('span');column.className='transition-type';label.className='field-label';label.textContent=UI_LABELS.TransitionTypeLabel;
  picker.append(summary,list);column.append(label,picker);host.replaceWith(column,strategy);set(strategy.value);
  return {strategy,picker,set,setDisabled(value){picker.inert=value;picker.setAttribute('aria-disabled',String(value));if(value)picker.open=false;}};
}

export function wireTransitionTuning(inputs,onInput){
  for(const input of inputs){
    integerStepper(input);
    input.oninput=onInput;
  }
}

export function syncTransitionTuning(strategy,size,delay,disabled=false){
  size.max=String(transitionLimit(strategy.value));size.value=String(Math.min(Number(size.value)||1,Number(size.max)));
  size.disabled=delay.disabled=disabled||!strategy.value;
  for(const input of [size,delay])for(const button of input.parentElement.querySelectorAll('button'))button.disabled=input.disabled;
}
