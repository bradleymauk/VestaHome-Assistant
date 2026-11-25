// Extend the existing click action without owning navigation or requests.
export function installCarouselHold(button,move,clock=globalThis){
  let timer=null,pointer=null,repeated=false,suppressClick=false,observer=null,operation=null;
  const view=button.ownerDocument?.defaultView;
  const retired=()=>button.hidden||button.closest?.('[hidden]')||button.isConnected===false||button.closest?.('dialog')?.open===false;
  const unavailable=()=>button.disabled||retired();
  const stop=()=>{
    if(timer!==null)clock.clearTimeout(timer);timer=null;operation=null;
    if(pointer===null)return;
    const id=pointer;pointer=null;suppressClick||=repeated;
    observer?.disconnect();observer=null;view?.removeEventListener?.('blur',stop);
    button.closest?.('dialog')?.removeEventListener?.('close',stop);
    if(button.hasPointerCapture?.(id))button.releasePointerCapture?.(id);
  };
  const tick=()=>{
    timer=null;if(pointer===null||unavailable()){stop();return;}
    repeated=true;const current={};operation=current;
    const complete=()=>{if(operation!==current)return;operation=null;if(pointer!==null&&!unavailable())timer=clock.setTimeout(tick,25);else stop();};
    // Navigation temporarily disables its own arrow while awaiting verified
    // thumbnails. Retain this gesture until that exact action settles, with no
    // overlapping requests; real disabled endpoints still stop at completion.
    let result;try{result=move();}catch(error){stop();throw error;}
    if(result&&typeof result.then==='function')Promise.resolve(result).then(complete,()=>{if(operation===current)stop();});else complete();
  };
  const start=event=>{
    if(event.button!==0||event.isPrimary===false||unavailable())return;
    stop();suppressClick=false;repeated=false;pointer=event.pointerId;
    try{button.setPointerCapture?.(pointer);}catch(error){if(!['NotFoundError','InvalidStateError'].includes(error.name))throw error;pointer=null;return;}
    view?.addEventListener?.('blur',stop);
    button.closest?.('dialog')?.addEventListener?.('close',stop);
    const Observer=view?.MutationObserver??globalThis.MutationObserver;
    if(typeof Observer==='function'){observer=new Observer(()=>{if(retired()||button.disabled&&!operation)stop();});observer.observe(button.getRootNode?.()??button,{subtree:true,childList:true,attributes:true,attributeFilter:['disabled','hidden']});}
    timer=clock.setTimeout(tick,250);
  };
  const click=event=>{if(suppressClick&&event.detail!==0){event.preventDefault();event.stopImmediatePropagation();}suppressClick=false;};
  button.addEventListener('pointerdown',start);
  for(const event of ['pointerup','pointercancel','lostpointercapture'])button.addEventListener(event,stop);
  button.addEventListener('click',click,true);
  return {stop,dispose(){stop();button.removeEventListener('pointerdown',start);for(const event of ['pointerup','pointercancel','lostpointercapture'])button.removeEventListener(event,stop);button.removeEventListener('click',click,true);}};
}
