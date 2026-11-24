// Explicit, page-local diagnostics only. Never include identities, content or errors.
const stages=new Set(['queue','prepare','execute-receipt','execute-wire','receipt-verify','response-decode','projection','render-dom','paint-ready','delete-prepare-wire','delete-execute-wire','delete-response','policy-wire','event-loop','items-wire','categories-wire','rotation-categories-wire','rotation-items-wire','board-details-wire','originals-wire','saved-load','deleted-load','boards-load','read-queue','usable-ready']);
for(const stage of ['policy-total','write-policy','execute-policy','validation-policy','settlement-policy','execute-admission','read-admission','read-backoff','bulk-validation','bulk-settlement'])stages.add(stage);
const readStages=Object.freeze({policy:'policy-wire',page_items:'items-wire',page_categories:'categories-wire',rotation_categories:'rotation-categories-wire',rotation_items:'rotation-items-wire',get_boards:'board-details-wire',deleted_originals:'originals-wire'});
for(const stage of ['rotation-navigation','rotation-browser','rotation-preview-wire','rotation-preview-dom','queue-notify','queue-action','queue-drained'])stages.add(stage);
for(const stage of ['rotation-controls','rotation-browser-controls','rotation-footer','rotation-target-preview','move-diagnostic','board-preview-paint'])stages.add(stage);
for(const stage of ['rotation-row-state','rotation-row-build','rotation-row-reconcile','rotation-row-focus'])stages.add(stage);
const enabled=()=>new URLSearchParams(globalThis.location?.search||'').get('vestahome_timing')==='1';
export function beginLibraryTiming(stage){
  if(!stages.has(stage)||!enabled())return ()=>{};
  const started=performance.now();let ended=false;
  return ()=>{
    if(ended)return;ended=true;
    try{console.debug('VestaHome Library timing',stage,(performance.now()-started).toFixed(1));}catch{/* Diagnostics cannot fail an operation. */}
  };
}
export function beginLibraryReadTiming(operation){return beginLibraryTiming(readStages[operation]);}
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
