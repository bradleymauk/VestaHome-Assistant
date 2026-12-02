import {integerStepper} from './integer-stepper.js';
import {installCarouselHold} from './carousel-hold.js';
import {ROTATION_LABELS,UI_LABELS} from './board-labels.js';
import {libraryChevron,bundledMark,boardStatusBadge} from './library-icons.js';
import {appendAuthorPreview} from './author-badge.js';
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
  constructor(host,paint,onSelect=()=>{},{deferOffscreen=false}={}){
    this.host=host;this.paint=paint;this.onSelect=onSelect;this.deferOffscreen=deferOffscreen;this.records=new Map();this.entries=[];this.paintEpoch=0;host.classList.add('rotation-carousel');
    host.setAttribute('role','group');host.setAttribute('aria-label','Rotation boards');
    this.items=document.createElement('div');this.items.className='rotation-carousel-items';this.items.setAttribute('role','listbox');this.items.setAttribute('aria-label','Rotation boards');
    const arrow=(direction,label)=>{const button=buttonFamily(document.createElement('button'),'Icon');button.type='button';button.dataset.rotationCarouselNav=String(direction);button.innerHTML=libraryChevron(direction);button.setAttribute('aria-label',label);button.title=label;button.onclick=()=>this.move(direction);button.ondblclick=event=>event.stopPropagation();return button;};
    this.previous=arrow(-1,UI_LABELS.PreviousCarouselItem);this.next=arrow(1,UI_LABELS.NextCarouselItem);
    this.holds=[installCarouselHold(this.previous,()=>this.move(-1)),installCarouselHold(this.next,()=>this.move(1))];
    this.items.onscroll=()=>this.sync();host.onpointerenter=()=>this.sync();host.onfocusin=event=>this.sync(event.target);
  }
  sync(focused=null){if(this.disposed)return;const maximum=Math.max(0,(this.items.scrollWidth||0)-(this.items.clientWidth||0)),left=this.items.scrollLeft||0,previous=Boolean(this.disabled)||left<=1,next=Boolean(this.disabled)||left>=maximum-1;if(this.previous.disabled!==previous)this.previous.disabled=previous;if(this.next.disabled!==next)this.next.disabled=next;if(this.windowed)this.paintWindow(focused);}
  setDisabled(value){if(this.disabled===value)return;this.disabled=value;if(value)for(const hold of this.holds)hold.stop();for(const option of this.items.querySelectorAll?.('[data-occurrence]')||[])if(option.disabled!==value)option.disabled=value;this.sync();}
  move(direction){if(this.disabled)return;const reduced=this.host.ownerDocument?.defaultView?.matchMedia?.('(prefers-reduced-motion: reduce)').matches;this.items.scrollBy?.({left:direction*238,behavior:reduced?'instant':'smooth'});this.sync();}
  cancelFrame(){this.host.ownerDocument?.defaultView?.cancelAnimationFrame?.(this.frame);this.frameOwner=null;this.frame=null;}
  dispose(){this.disposed=true;for(const hold of this.holds)hold.dispose();this.cancelFrame();this.resizeOwner=null;this.resizeObserver?.disconnect();this.resizeObserver=null;this.records.clear();this.entries=[];this.items.replaceChildren();this.host.replaceChildren();}
  watchSize(){
    if(!this.windowed){this.resizeOwner=null;this.resizeObserver?.disconnect();this.resizeObserver=null;return;}if(this.resizeObserver)return;const Observer=this.host.ownerDocument?.defaultView?.ResizeObserver??globalThis.ResizeObserver;
    if(typeof Observer!=='function')return;
    const ticket={};this.resizeOwner=ticket;this.resizeObserver=new Observer(()=>{if(this.resizeOwner===ticket&&!this.disposed&&this.host.isConnected)this.sync();});this.resizeObserver.observe(this.items);
  }
  afterLayout(){
    const view=this.host.ownerDocument?.defaultView;if(!view?.requestAnimationFrame||this.frameOwner)return;
    const ticket={};this.frameOwner=ticket;this.frame=view.requestAnimationFrame(()=>{if(this.frameOwner!==ticket)return;this.frameOwner=null;this.frame=null;if(this.host.isConnected)this.sync();});
  }
  paintRecord(record){
    const special=this.host.closest?.('[data-special-bit]')?.dataset.specialBit;
    if(special)record.preview.dataset.specialBit=special;else delete record.preview.dataset.specialBit;
    this.paint(record.preview,record.entry.message,record.entry);if(record.bundled)record.preview.append(bundledMark());
    if(record.native&&!record.bundled&&record.entry.board!==ROTATION_BLANK_ID){const saver=record.presentation?.last_saver;appendAuthorPreview(record.preview,{author:saver?.name,author_accent:saver?.accent},{date:saver?.saved_utc});const badge=record.preview.querySelector('.author-preview');if(badge)badge.tabIndex=-1;}
    record.paintedEpoch=this.paintEpoch;
  }
  clearRecord(record){record.preview.replaceChildren(...(record.bundled?[bundledMark()]:[]));record.preview.removeAttribute('aria-label');record.paintedEpoch=null;}
  paintWindow(focused){
    const count=this.entries.length;if(!count)return;
    const width=this.items.clientWidth,left=this.items.scrollLeft||0,first=this.records.get(this.entries[0].id)?.button,second=this.records.get(this.entries[1]?.id)?.button;
    const frame=this.items.getBoundingClientRect?.(),a=first?.getBoundingClientRect?.(),b=second?.getBoundingClientRect?.();
    const pitch=Number.isFinite(b?.left-a?.left)&&b.left>a.left?b.left-a.left:((a?.width>0?a.width:230)+8);
    const origin=Number.isFinite(a?.left-frame?.left)?a.left-frame.left+left:0;
    const start=width>0?Math.max(0,Math.floor((left-origin)/pitch)-1):0,end=width>0?Math.min(count,Math.ceil((left+width-origin)/pitch)+1):Math.min(count,2);
    const active=focused||this.items.getRootNode?.().activeElement||this.host.ownerDocument?.activeElement,focusId=this.items.contains(active)?active?.closest?.('[data-occurrence]')?.dataset.occurrence:null;
    for(const [index,entry]of this.entries.entries()){
      const record=this.records.get(entry.id),wanted=index>=start&&index<end||entry.id===this.selected||entry.id===focusId;
      if(wanted){if(record.paintedEpoch!==this.paintEpoch)this.paintRecord(record);}
      else if(record.paintedEpoch!==null)this.clearRecord(record);
    }
  }
  render(entries,selected=null,{offset=0,occurrences=null,synced=false,showEmpty=false}={}){
    this.disposed=false;this.entries=entries;this.selected=selected;this.paintEpoch++;this.windowed=this.deferOffscreen&&entries.length>2;
    if(!entries.length){
      this.cancelFrame();this.resizeOwner=null;this.resizeObserver?.disconnect();this.resizeObserver=null;this.records.clear();this.items.replaceChildren();
      if(showEmpty){
        const empty=document.createElement('p');
        empty.className='rotation-empty text-secondary';
        empty.textContent=ROTATION_LABELS.RotationRecordEmpty;
        this.host.replaceChildren(empty);
      }else this.host.replaceChildren();
      this.sync();return;
    }
    const retained=new Map([...this.items.children].map(button=>[button.dataset.occurrence,button]));
    const previous=this.records;this.records=new Map();
    const rows=entries.map((entry,index)=>{
      const button=retained.get(entry.id)||document.createElement('button'),old=previous.get(entry.id),record=old?.button===button?old:{button,preview:document.createElement('span'),label:document.createElement('span'),paintedEpoch:null};
      const {preview,label}=record,bundled=isBundledSource(entry.board);record.entry=entry;record.native=synced;record.presentation=occurrences?.[index]??null;this.records.set(entry.id,record);
      if(this.deferOffscreen&&record.bundled!==bundled){record.bundled=bundled;this.clearRecord(record);}else record.bundled=bundled;
      button.type='button';button.setAttribute('role','option');button.setAttribute('aria-selected',String(entry.id===selected));button.dataset.occurrence=entry.id;
      button.draggable=selected!==null;
      button.disabled=Boolean(this.disabled);
      preview.className='board';preview.dataset.thumbnail='';preview.dataset.retainBoardCells='true';if(!this.windowed)this.paintRecord(record);label.textContent=rotationOccurrenceCaption(entry,offset+index+1);
      button.title=label.textContent+(entry.name?' · '+entry.name:'');
      preview.setAttribute('aria-hidden','true');button.setAttribute('aria-label',button.title);
      if(synced){const saver=record.presentation?.last_saver;button.setAttribute('aria-label',button.title+' · '+(bundled?'bundled':saver?.name||UI_LABELS.UnknownAuthor)+(record.presentation?.private?' · private':''));}
      if(synced){const status=record.status??=document.createElement('span'),privateBadge=!!record.presentation?.private,syncBadge=entry.board!==ROTATION_BLANK_ID&&record.presentation?.synced!==false,key=privateBadge+':'+syncBadge;status.className='rotation-occurrence-status';if(record.statusKey!==key){status.replaceChildren(...(privateBadge?[boardStatusBadge('private')]:[]),...(syncBadge?[boardStatusBadge('synced')]:[]));record.statusKey=key;}if(button.children[0]!==preview||button.children[1]!==label||button.children[2]!==status)button.replaceChildren(preview,label,status);}
      else if(button.children[0]!==preview||button.children[1]!==label||button.children.length!==2)button.replaceChildren(preview,label);
      button.onclick=event=>this.onSelect(entry.id,event);return button;
    });
    reconcileCategoryRows(this.items,rows,{horizontal:true});
    reconcileCategoryRows(this.host,[this.previous,this.items,this.next],{animate:false});this.watchSize();this.sync();this.afterLayout();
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
