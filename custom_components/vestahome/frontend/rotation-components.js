import {integerStepper} from './integer-stepper.js';
import {ROTATION_LABELS,UI_LABELS} from './board-labels.js';
import {libraryChevron,bundledMark} from './library-icons.js';
import {isBundledSource} from './bundled-source-identities.js';
import {reconcileCategoryRows} from './library-layout.js';
import {buttonFamily} from './button-families.js';
import {transitionPicker,wireTransitionTuning,syncTransitionTuning} from './transition-controls.js';
import {validateMessage,TRANSITIONS,transitionOptions} from './editor.js';
import {ROTATION_BLANK_ID} from './rotation-blank-source.js';

export function validateRotation(value,values){
  const require=condition=>{if(!condition)throw new Error('Invalid rotation.');};
  require(value?.version===1&&Array.isArray(value.entries)&&value.entries.length<=120);
  require(Number.isInteger(value.frequency_minutes)&&[2,...Array.from({length:12},(_,i)=>(i+1)*5)].includes(value.frequency_minutes));
  require(Number.isInteger(value.duration_minutes)&&value.duration_minutes>=10&&value.duration_minutes<=240&&value.duration_minutes%5===0);
  if(new TextEncoder().encode(JSON.stringify(value)).length>245760)throw Object.assign(new Error(ROTATION_LABELS.RotationLimit),{code:'rotation_limit'});
  const ids=new Set(),uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
  for(const entry of value.entries){
    require(uuid.test(entry.id)&&uuid.test(entry.board)&&entry.id!=='00000000-0000-0000-0000-000000000000'&&entry.board!=='00000000-0000-0000-0000-000000000000'&&!ids.has(entry.id));ids.add(entry.id);validateMessage(entry.message,values);
    if(entry.board===ROTATION_BLANK_ID)require(entry.message.bits.every(row=>row.every(bit=>bit==='Blank')));
    if(entry.transition!==null){const t=entry.transition;transitionOptions(t.strategy,t.step_size??1,t.step_interval_ms??0);}
  }
  return value;
}

// The same actual carousel renders editable drafts, schedules and acknowledged History.
export function rotationOccurrenceCaption(entry,ordinal){
  const transition=entry.transition,name=TRANSITIONS.find(option=>option.value===(transition?.strategy??''))?.name||'Classic';
  return `${ordinal} · ${name} · step ${transition?.step_size??1} · ${transition?.step_interval_ms??0} ms`;
}
export function rotationTimingCaption(definition){return `Every ${definition.frequency_minutes} minutes · ${definition.duration_minutes} minutes total`;}
export class RotationCarousel{
  constructor(host,paint,onSelect=()=>{}){
    this.host=host;this.paint=paint;this.onSelect=onSelect;host.classList.add('rotation-carousel');
    host.setAttribute('role','group');host.setAttribute('aria-label','Rotation boards');
    this.items=document.createElement('div');this.items.className='rotation-carousel-items';this.items.setAttribute('role','listbox');this.items.setAttribute('aria-label','Rotation boards');
    const arrow=(direction,label)=>{const button=buttonFamily(document.createElement('button'),'Icon');button.type='button';button.dataset.rotationCarouselNav=String(direction);button.innerHTML=libraryChevron(direction);button.setAttribute('aria-label',label);button.title=label;button.onclick=()=>this.move(direction);button.ondblclick=event=>event.stopPropagation();return button;};
    this.previous=arrow(-1,UI_LABELS.PreviousGraphics);this.next=arrow(1,UI_LABELS.NextGraphics);
    this.items.onscroll=()=>this.sync();host.onpointerenter=host.onfocusin=()=>this.sync();
  }
  sync(){const maximum=Math.max(0,(this.items.scrollWidth||0)-(this.items.clientWidth||0)),left=this.items.scrollLeft||0;this.previous.disabled=Boolean(this.disabled)||left<=1;this.next.disabled=Boolean(this.disabled)||left>=maximum-1;}
  setDisabled(value){this.disabled=value;for(const option of this.items.querySelectorAll?.('[data-occurrence]')||[])option.disabled=value;this.sync();}
  move(direction){if(this.disabled)return;const reduced=this.host.ownerDocument?.defaultView?.matchMedia?.('(prefers-reduced-motion: reduce)').matches;this.items.scrollBy?.({left:direction*238,behavior:reduced?'instant':'smooth'});this.sync();}
  render(entries,selected=null,{offset=0}={}){
    if(!entries.length){this.items.replaceChildren();this.host.replaceChildren();this.sync();return;}
    const retained=new Map([...this.items.children].map(button=>[button.dataset.occurrence,button]));
    const rows=entries.map((entry,index)=>{
      const button=retained.get(entry.id)||document.createElement('button'),preview=document.createElement('span'),label=document.createElement('span');
      button.type='button';button.setAttribute('role','option');button.setAttribute('aria-selected',String(entry.id===selected));button.dataset.occurrence=entry.id;
      button.draggable=selected!==null;
      button.disabled=Boolean(this.disabled);
      preview.className='board';preview.dataset.thumbnail='';const special=this.host.closest?.('[data-special-bit]')?.dataset.specialBit;if(special)preview.dataset.specialBit=special;this.paint(preview,entry.message,entry);label.textContent=rotationOccurrenceCaption(entry,offset+index+1);
      if(isBundledSource(entry.board))preview.append(bundledMark());
      button.title=label.textContent+(entry.name?' · '+entry.name:'');
      preview.setAttribute('aria-hidden','true');button.setAttribute('aria-label',button.title);
      button.replaceChildren(preview,label);button.onclick=()=>this.onSelect(entry.id);return button;
    });
    reconcileCategoryRows(this.items,rows,{horizontal:true});
    this.host.replaceChildren(this.previous,this.items,this.next);this.sync();
    this.host.ownerDocument?.defaultView?.requestAnimationFrame?.(()=>{if(this.host.isConnected)this.sync();});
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
