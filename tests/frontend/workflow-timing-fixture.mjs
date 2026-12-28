import assert from 'node:assert/strict';

export function timing(t,enabled=true,fakeClock=true){
  const old=['location','performance'].map(key=>[key,Object.getOwnPropertyDescriptor(globalThis,key)]);
  const info=console.info,lines=[];
  let now=10.25;
  Object.defineProperty(globalThis,'location',{configurable:true,value:{search:enabled?'?vestahome_timing=1':''}});
  if(fakeClock)Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>now}});
  console.info=(...args)=>{if(args[0]?.startsWith?.(prefix))lines.push(args);};
  t.after(()=>{
    console.info=info;
    for(const [key,value] of old)if(value)Object.defineProperty(globalThis,key,value);else delete globalThis[key];
  });
  const prefix='VestaHome workflow timing: ';
  return {advance:ms=>{now+=ms;},rows:()=>lines.map(([line,...rest])=>{
    assert.deepEqual(rest,[]);assert.ok(line.startsWith(prefix));return JSON.parse(line.slice(prefix.length));
  })};
}
