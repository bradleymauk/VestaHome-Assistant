import {integerStepper} from './integer-stepper.js';
import {ROTATION_LABELS} from './board-labels.js';
import {transitionPicker,wireTransitionTuning,syncTransitionTuning} from './transition-controls.js';
import {validateMessage,TRANSITIONS,transitionOptions} from './editor.js';

export function validateRotation(value,values){
  const require=condition=>{if(!condition)throw new Error('Invalid rotation.');};
  require(value?.version===1&&Array.isArray(value.entries)&&value.entries.length<=120);
  require(Number.isInteger(value.frequency_minutes)&&[2,...Array.from({length:12},(_,i)=>(i+1)*5)].includes(value.frequency_minutes));
  require(Number.isInteger(value.duration_minutes)&&value.duration_minutes>=10&&value.duration_minutes<=240&&value.duration_minutes%5===0);
  if(new TextEncoder().encode(JSON.stringify(value)).length>245760)throw Object.assign(new Error(ROTATION_LABELS.RotationLimit),{code:'rotation_limit'});
  const ids=new Set(),uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
  for(const entry of value.entries){
    require(uuid.test(entry.id)&&uuid.test(entry.board)&&entry.id!=='00000000-0000-0000-0000-000000000000'&&entry.board!=='00000000-0000-0000-0000-000000000000'&&!ids.has(entry.id));ids.add(entry.id);validateMessage(entry.message,values);
    if(entry.transition!==null){const t=entry.transition;transitionOptions(t.strategy,t.step_size??1,t.step_interval_ms??0);}
  }
  return value;
}

// The same actual carousel renders editable drafts, schedules and acknowledged History.
export class RotationCarousel{
  constructor(host,paint,onSelect=()=>{}){
    this.host=host;this.paint=paint;this.onSelect=onSelect;host.classList.add('rotation-carousel');
    host.setAttribute('role','listbox');host.setAttribute('aria-label','Rotation boards');
  }
  render(entries,selected=null){
    this.host.replaceChildren(...entries.map((entry,index)=>{
      const button=document.createElement('button'),preview=document.createElement('span'),label=document.createElement('span');
      button.type='button';button.setAttribute('role','option');button.setAttribute('aria-selected',String(entry.id===selected));button.dataset.occurrence=entry.id;
      button.draggable=selected!==null;
      preview.className='board';const special=this.host.closest?.('[data-special-bit]')?.dataset.specialBit;if(special)preview.dataset.specialBit=special;this.paint(preview,entry.message);label.textContent=entry.name||('Board '+(index+1));
      const transition=entry.transition;button.title=(TRANSITIONS.find(option=>option.value===(transition?.strategy??''))?.name||'Classic')+(transition?' · step '+(transition.step_size??1)+' · '+(transition.step_interval_ms??0)+' ms':'');
      preview.setAttribute('aria-hidden','true');button.setAttribute('aria-label',label.textContent+' · '+button.title);
      button.append(preview,label);button.onclick=()=>this.onSelect(entry.id);return button;
    }));
  }
}

export function rotationStepper(input,values=null){
  integerStepper(input,{values,eventType:'change'});
}

export function rotationTransition(host,onChange,content=choice=>{const span=document.createElement('span');span.textContent=choice.name;return span;}){
  const placeholder=document.createElement('span'),size=document.createElement('input'),delay=document.createElement('input');host.append(placeholder);
  let control;
  const change=()=>{
    try{syncTransitionTuning(control.strategy,size,delay);const options=transitionOptions(control.strategy.value,size.valueAsNumber,delay.valueAsNumber);onChange(control.strategy.value?{strategy:options.strategy,step_size:options.step_size??null,step_interval_ms:options.step_interval_ms??null}:null);host.removeAttribute('aria-invalid');}
    catch{host.setAttribute('aria-invalid','true');}
  };
  control=transitionPicker(placeholder,content,change);
  for(const [input,label,min,max,step,value] of [[size,'Step',1,132,1,1],[delay,'Delay (ms)',0,10000,25,0]]){
    input.type='number';input.min=min;input.max=max;input.step=step;input.value=value;input.setAttribute('aria-label',label);
    const field=document.createElement('label');field.textContent=label;field.append(input);host.append(field);
  }
  wireTransitionTuning([size,delay],change);syncTransitionTuning(control.strategy,size,delay);
  return {show(value){control.set(value?.strategy??'');size.value=value?.step_size??1;delay.value=value?.step_interval_ms??0;syncTransitionTuning(control.strategy,size,delay);},setDisabled(value){control.setDisabled(value);syncTransitionTuning(control.strategy,size,delay,value);}};
}
