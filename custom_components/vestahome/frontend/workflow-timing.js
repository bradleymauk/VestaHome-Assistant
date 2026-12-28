// Installed clients compare durations, never timestamps. The channel is local
// to this page and accepts only closed dimensions, never identities or errors.
const products=new Set(['all','Flagship','Note']);
const operations=new Set(['startup','reconnect','history','schedule','peerRefresh','preview']);
const outcomes=new Set(['ready','failed','cancelled','superseded']);
const disabled=()=>{};

export function beginWorkflowTiming(operation,product='all',kind){
  let start;
  try{
    if(!operations.has(operation)||!products.has(product)||
      new URLSearchParams(globalThis.location?.search||'').get('vestahome_timing')!=='1')return disabled;
    if(operation==='peerRefresh'||operation==='preview'){
      if(!['boards','rotations'].includes(kind))return disabled;
    }else if(kind!==undefined)return disabled;
    start=performance.now();
  }catch{return disabled;}
  let finished=false;
  return (outcome,adoptedProduct=product,milestone)=>{
    if(finished)return;
    finished=true;
    try{
      if(!outcomes.has(outcome)||!products.has(adoptedProduct))return;
      const elapsedMs=Math.round((performance.now()-start)*10)/10;
      if(!Number.isFinite(elapsedMs)||elapsedMs<0)return;
      if(operation==='startup'||operation==='reconnect'){
        if(milestone==='transport'){
          if(operation!=='reconnect'||adoptedProduct!=='all')return;
        }else if(milestone!==(adoptedProduct==='all'?'workspace':'current'))return;
      }else if(milestone!==undefined)return;
      const summary={v:1,client:'HA',operation,product:adoptedProduct,kind,milestone,outcome,elapsedMs};
      console.info('VestaHome workflow timing: '+JSON.stringify(summary));
    }catch{/* No diagnostic failure may change adoption or admission. */}
  };
}
