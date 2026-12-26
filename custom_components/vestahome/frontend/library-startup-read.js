// Status polling only. Never retry a mutation, original lookup or failed store.
export async function waitForLibraryStartup(hass,current,signal,clock={set:(fn,ms)=>setTimeout(fn,ms),clear:id=>clearTimeout(id)}){
  const failed=()=>Error('Library startup read retired.');
  const boundary=(work,ms,timeout)=>new Promise((resolve,reject)=>{
    let done=false,timer;const finish=(value,error)=>{if(done)return;done=true;clock.clear(timer);signal?.removeEventListener('abort',abort);error?reject(error):resolve(value);};
    const abort=()=>finish(null,failed());timer=clock.set(()=>finish(null,timeout?failed():null),ms);signal?.addEventListener('abort',abort,{once:true});
    if(signal?.aborted||!current())abort();else if(work)Promise.resolve(work).then(value=>finish(value),error=>finish(null,error));
  });
  for(const delay of [250,500,1000,2000,4000,8000,8000,8000]){
    if(signal?.aborted||!current())throw failed();
    let value;
    try{value=await boundary(hass.callWS({type:'vestahome/library',action:'status'}),5000,true);}
    catch(error){if(error?.code!=='library_not_ready')throw error;value={state:'starting'};}
    if(signal?.aborted||!current())throw failed();
    if(value?.state==='ready')return value;
    if(!['new','starting'].includes(value?.state))throw failed();
    await boundary(null,delay,false);
  }
  throw failed();
}
