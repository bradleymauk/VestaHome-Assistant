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
export function beginSavedMoveTiming(kind,requested,product,submit=null){
  const browser=enabled();
  if((!browser&&!submit)||!['boards','rotations'].includes(kind)||!['Note','Flagship'].includes(product)||
    !Number.isInteger(requested)||requested<2||requested>1000)return null;
  const started=performance.now();
  const elapsed=()=>Math.round((performance.now()-started)*10)/10;
  let verified=0,withDelta=0,firstReceiptMs=null,lastReceiptMs=null,finished=false;
  return {
    receipt(hasDelta){
      if(finished||verified>=requested)return;
      lastReceiptMs=elapsed();firstReceiptMs??=lastReceiptMs;verified++;
      if(hasDelta===true)withDelta++;
    },
    finish(settled,countsVisible){
      if(finished)return;
      finished=true;
      const settledMs=elapsed(),outcome=settled&&verified===requested?'settled':'incomplete';
      let reported=false,fallback;
      const report=countPaintMs=>{
        if(reported)return;reported=true;
        if(fallback!==undefined)clearTimeout(fallback);
        const summary={v:1,client:'HA',side:'writer',product,kind,requested,verified,withDelta,outcome,
          firstReceiptMs,lastReceiptMs,settledMs,countPaintMs};
        if(browser)try{console.info('VestaHome Saved bulk move',JSON.stringify(summary));}catch{/* Diagnostics only. */}
        if(submit)Promise.resolve().then(()=>submit(summary)).catch(()=>{});
      };
      // The rail can retire between settlement and layout. Never delay cleanup or reuse an old view.
      const visible=()=>{try{return countsVisible()===true;}catch{return false;}};
      if(outcome!=='settled'||typeof requestAnimationFrame!=='function'){report(null);return;}
      fallback=setTimeout(()=>report(null),1000);
      requestAnimationFrame(()=>requestAnimationFrame(()=>{if(!reported)report(visible()?elapsed():null);}));
    },
  };
}

// Keep the starting totals local to this drop. Never report a stale or off-screen rail as painted.
export function captureSavedMoveCounts(root,kind,moving,destination){
  const selector=kind==='boards'?'[data-category-id]':'[data-deleted-rotation-category]';
  const changes=new Map([[destination,moving.length]]);
  for(const row of moving)changes.set(row.category_id,(changes.get(row.category_id)??0)-1);
  const labels=()=>{
    const result=new Map();
    for(const button of root.querySelectorAll(selector)){
      const key=button.dataset.categoryId??button.dataset.deletedRotationCategory;
      if(!changes.has(key))continue;
      if(result.has(key)||!button.children?.[1])return null;
      result.set(key,button.children[1]);
    }
    return result.size===changes.size?result:null;
  };
  const baseline=labels();
  if(!baseline)return ()=>false;
  const expected=new Map();
  for(const [key,label] of baseline){
    const initial=label.textContent;
    if(!/^\d+$/.test(initial))return ()=>false;
    const count=Number(initial)+changes.get(key);
    if(!Number.isSafeInteger(count)||count<0)return ()=>false;
    expected.set(key,String(count));
  }
  return ()=>{
    const current=labels();
    if(!current)return false;
    for(const [key,label] of current){
      if(label.textContent!==expected.get(key)||!label.isConnected||label.checkVisibility?.()===false)return false;
      const rect=label.getBoundingClientRect();
      if(!rect.width||!rect.height||rect.top>=globalThis.innerHeight||rect.bottom<=0||
        rect.left>=globalThis.innerWidth||rect.right<=0)return false;
      // A scrolled-out button retains a positive layout box.
      if(root.getRootNode().elementFromPoint(rect.x+rect.width/2,rect.y+rect.height/2)?.closest(selector)!==label.parentElement)return false;
    }
    return true;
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
