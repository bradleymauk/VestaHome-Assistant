// Explicit, page-local diagnostics only. Never include identities, content or errors.
const stages=new Set(['queue','prepare','execute-receipt','execute-wire','receipt-verify','response-decode','projection','render-dom','paint-ready','delete-prepare-wire','delete-execute-wire','delete-response','policy-wire','event-loop','items-wire','categories-wire','rotation-categories-wire','rotation-items-wire','board-details-wire','originals-wire','saved-load','deleted-load','boards-load','read-queue','usable-ready']);
for(const stage of ['policy-total','write-policy','execute-policy','validation-policy','settlement-policy','execute-admission','read-admission','read-backoff','bulk-validation','bulk-settlement'])stages.add(stage);
const readStages=Object.freeze({policy:'policy-wire',page_items:'items-wire',page_categories:'categories-wire',rotation_categories:'rotation-categories-wire',rotation_items:'rotation-items-wire',get_boards:'board-details-wire',deleted_originals:'originals-wire'});
for(const stage of ['rotation-navigation','rotation-browser','rotation-preview-wire','rotation-preview-dom','queue-notify','queue-action','queue-drained'])stages.add(stage);
for(const stage of ['rotation-controls','rotation-browser-controls','rotation-footer','rotation-target-preview','move-diagnostic','board-preview-paint'])stages.add(stage);
for(const stage of ['rotation-row-state','rotation-row-build','rotation-row-reconcile','rotation-row-focus'])stages.add(stage);
stages.add('peer-board-counts');
const enabled=()=>new URLSearchParams(globalThis.location?.search||'').get('vestahome_timing')==='1';
export function reportWorkspaceReadFailure(stage,error){
  if(!enabled()||!['startup','library','board-window'].includes(stage))return;
  const kind=['TypeError','ReferenceError','RangeError','SyntaxError'].includes(error?.name)?error.name:'read-failed';
  const frames=[...(typeof error?.stack==='string'?error.stack:'').matchAll(/\/vestahome-static\/[0-9a-f]{24}(?:-retry-\d+)?\/([a-z0-9-]+\.js:\d+:\d+)/g)]
    .slice(0,4).map(match=>match[1]).join(' ');
  console.warn('VestaHome read failure',stage,kind,frames);
}
export function beginLibraryTiming(stage){
  if(!stages.has(stage)||!enabled())return ()=>{};
  const started=performance.now();let ended=false;
  return ()=>{
    if(ended)return;ended=true;
    try{console.debug('VestaHome Library timing',stage,(performance.now()-started).toFixed(1));}catch{/* Diagnostics cannot fail an operation. */}
  };
}
export function beginLibraryReadTiming(operation){return beginLibraryTiming(readStages[operation]);}
export function beginLibraryPageRetry(view,reason){
  if(!enabled()||!['boards','saved','deleted'].includes(view)||!['initial','navigation','page','manual','background'].includes(reason))return ()=>{};
  const started=performance.now();
  return code=>{
    const outcome=code===null?'verified':['stale_page','stale_generation'].includes(code)?'still-stale':code==='connected_unauthorized'?'authority-changed'
      :code==='owned_cancelled'||code==='library_session_changed'?'retired':'failed';
    try{console.debug('VestaHome Library stale page retry',view,reason,outcome,(performance.now()-started).toFixed(1));}catch{/* Diagnostics cannot fail a read. */}
  };
}
// Core cannot observe browser paint. Emit one comparable, content-free row
// after the gesture settles, even if no count was visible to the operator.
export function beginSavedMoveTiming(kind,requested,submit=null){
  const browser=enabled();
  if((!browser&&!submit)||!['boards','rotations'].includes(kind)||!Number.isInteger(requested)||requested<2||requested>1000)return null;
  const started=performance.now();
  const elapsed=()=>Math.round((performance.now()-started)*10)/10;
  let verified=0,firstReceiptMs=null,lastReceiptMs=null;
  return {
    receipt(){
      lastReceiptMs=elapsed();firstReceiptMs??=lastReceiptMs;verified++;
    },
    finish(settled,countsVisible){
      const settledMs=elapsed();
      let reported=false,fallback;
      const report=countPaintMs=>{
        if(reported)return;reported=true;
        if(fallback!==undefined)clearTimeout(fallback);
        const summary={kind,requested,verified,outcome:settled&&verified===requested?'settled':'incomplete',
          firstReceiptMs,lastReceiptMs,settledMs,countPaintMs};
        if(browser)try{console.info('VestaHome Saved bulk move',JSON.stringify(summary));}catch{/* Diagnostics only. */}
        if(submit)Promise.resolve().then(()=>submit(summary)).catch(()=>{});
      };
      if(typeof requestAnimationFrame!=='function'||!countsVisible()){report(null);return;}
      fallback=setTimeout(()=>report(null),1000);
      requestAnimationFrame(()=>requestAnimationFrame(()=>report(countsVisible()?elapsed():null)));
    },
  };
}
export function measureLibraryWork(stage,action){const finish=beginLibraryTiming(stage);try{return action();}finally{finish();}}
export function beginLibraryReadyTiming(){
  if(!enabled())return ()=>{};const finish=beginLibraryTiming('usable-ready');
  return current=>{const done=()=>{if(current())finish();};if(typeof globalThis.requestAnimationFrame==='function')requestAnimationFrame(()=>requestAnimationFrame(done));else done();};
}
export function libraryPaintTiming(){
  if(!enabled()||typeof globalThis.requestAnimationFrame!=='function')return;
  const finish=beginLibraryTiming('paint-ready');
  requestAnimationFrame(()=>requestAnimationFrame(finish));
}
export function libraryTurnTiming(){
  if(!enabled())return;
  const finish=beginLibraryTiming('event-loop');
  setTimeout(finish,0);
}
