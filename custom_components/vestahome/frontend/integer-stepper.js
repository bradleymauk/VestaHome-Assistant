// One presentation owner for button, keyboard and integer input behavior.
// Callers retain validation, disabled state and the event used to commit a draft.
export function integerStepper(input,{values=null,increment=null,eventType='input',buttons=null}={}){
  const choices=values?Object.freeze([...values]):null;
  if(!buttons){
    const wrapper=document.createElement('span'),arrows=document.createElement('span');wrapper.className='integer-stepper';arrows.className='integer-stepper-buttons';input.before(wrapper);wrapper.append(input,arrows);
    buttons=[1,-1].map(direction=>{const button=document.createElement('button');button.type='button';button.textContent=direction>0?'+':'−';arrows.append(button);return button;});
  }
  const notify=()=>input.dispatchEvent(new Event(eventType,{bubbles:true}));
  const change=direction=>{
    if(input.disabled)return;
    if(choices){const value=Number(input.value),available=choices.filter(item=>direction>0?item>value:item<value);input.value=String((direction>0?available[0]:available.at(-1))??value);}
    else if(increment!==null){
      const value=input.value===''?NaN:Number(input.value);
      const current=Number.isInteger(value)?value:Number(input.defaultValue);
      input.value=String(Math.max(Number(input.min),Math.min(Number(input.max),current+direction*increment)));
    }else input.stepUp(direction);
    notify();
  };
  for(const [index,button] of buttons.entries()){
    const label=button.getAttribute?.('aria-label')||(index===0?'Increase ':'Decrease ')+(input.getAttribute('aria-label')||'minutes');button.setAttribute('aria-label',label);button.title=label;button.onclick=()=>change(index===0?1:-1);
  }
  input.onbeforeinput=event=>{if(event.data&&!/^\d+$/.test(event.data))event.preventDefault();};
  input.onpaste=event=>{if(!/^\d+$/.test(event.clipboardData.getData('text/plain')))event.preventDefault();};
  input.onkeydown=event=>{
    if(['ArrowUp','ArrowDown'].includes(event.key)){event.preventDefault();change(event.key==='ArrowUp'?1:-1);}
    else if(['e','E','+','-','.'].includes(event.key)&&!event.ctrlKey&&!event.metaKey)event.preventDefault();
  };
  if(choices)input.onblur=()=>{
    if(input.disabled)return;
    const value=Number(input.value),nearest=choices.reduce((best,item)=>Math.abs(item-value)<=Math.abs(best-value)?item:best,choices[0]);
    if(!choices.includes(value)){input.value=String(nearest);notify();}
  };
}
