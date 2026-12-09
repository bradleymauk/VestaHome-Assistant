import test from 'node:test';
import assert from 'node:assert/strict';
import {installCarouselHold} from '../../custom_components/vestahome/frontend/carousel-hold.js';
import {LibraryNavigation} from '../../custom_components/vestahome/frontend/library-navigation.js';

function fixture(move){
  const handlers=new Map(),windowHandlers=new Map(),pending=new Map();let now=0,sequence=0,moves=0,observe;
  const clock={setTimeout(action,delay){const id=++sequence;pending.set(id,{action,at:now+delay});return id;},clearTimeout(id){pending.delete(id);}};
  const button={isConnected:true,disabled:false,ownerDocument:{defaultView:{MutationObserver:class{constructor(action){observe=action;}observe(){}disconnect(){observe=null;}},addEventListener:(name,action)=>windowHandlers.set(name,action),removeEventListener:name=>windowHandlers.delete(name)}},addEventListener:(name,action)=>handlers.set(name,action),removeEventListener:name=>handlers.delete(name)};
  const hold=installCarouselHold(button,()=>{moves++;return move?.(button);},clock);
  const fire=(name,extra={})=>handlers.get(name)?.({button:0,pointerId:1,...extra});
  const advance=elapsed=>{const end=now+elapsed;for(;;){const next=[...pending].sort((a,b)=>a[1].at-b[1].at)[0];if(!next||next[1].at>end)break;now=next[1].at;pending.delete(next[0]);next[1].action();}now=end;};
  return {button,handlers,windowHandlers,pending,hold,fire,advance,observe:()=>observe?.(),moves:()=>moves};
}
test('Held carousel arrows wait 250ms then repeat every 25ms and suppress only the trailing pointer click',()=>{
  const f=fixture();f.fire('pointerdown');f.advance(249);assert.equal(f.moves(),0);f.advance(1);assert.equal(f.moves(),1);f.advance(24);assert.equal(f.moves(),1);f.advance(1);assert.equal(f.moves(),2);f.advance(125);assert.equal(f.moves(),7);assert.equal(f.pending.size,1);
  f.fire('pointerup');assert.equal(f.pending.size,0);let prevented=false,stopped=false;f.fire('click',{detail:1,preventDefault(){prevented=true;},stopImmediatePropagation(){stopped=true;}});assert.equal(prevented,true);assert.equal(stopped,true);
  f.fire('click',{detail:0,preventDefault(){assert.fail('Keyboard click suppressed');},stopImmediatePropagation(){assert.fail('Keyboard click stopped');}});f.hold.dispose();assert.equal(f.handlers.size,0);
});
test('Held Library navigation survives its own async busy disabling without overlapping requests',async()=>{
  let release,active=0,maximum=0;const category={value:''},list={scrollLeft:0,scrollWidth:400,clientWidth:400,querySelectorAll:()=>[]},previous={disabled:false};
  const api={working:false,unresolved:false,dragging:false,view:'boards',galleryReady:true,galleryOffset:0,entries:Array.from({length:16},()=>({})),pageScope:{category_id:null},epoch:1,session:1,cancelHover(){},
    surface:{querySelector:key=>key==='[data-items]'?list:key==='[data-category]'?category:key==='[data-carousel-prev]'?previous:key==='[data-carousel-next]'?f.button:{},querySelectorAll:()=>[]},
    drawItems:()=>new Promise(resolve=>{release=resolve;}),
    run:async action=>{api.working=true;active++;maximum=Math.max(maximum,active);nav.syncCarouselButtons();try{await action(()=>{});}finally{active--;api.working=false;nav.syncCarouselButtons();}}};
  const nav=new LibraryNavigation(api),f=fixture(()=>nav.navigateLibraryCarousel(1));
  f.fire('pointerdown');f.advance(250);assert.equal(api.galleryOffset,4);assert.equal(f.button.disabled,true);f.observe();f.advance(1000);assert.equal(f.moves(),1);assert.equal(maximum,1);
  release();for(let i=0;i<5;i++)await Promise.resolve();assert.equal(f.button.disabled,false);assert.equal(f.pending.size,1);
  f.advance(25);assert.equal(api.galleryOffset,8);assert.equal(f.moves(),2);assert.equal(maximum,1);f.fire('pointerup');release();for(let i=0;i<5;i++)await Promise.resolve();assert.equal(f.pending.size,0);f.hold.dispose();
});
test('Retired async hold completions cannot restart a released or replacement gesture',async()=>{
  let release;const f=fixture(()=>new Promise(resolve=>{release=resolve;}));f.fire('pointerdown');f.advance(250);f.fire('pointerup');f.fire('pointerdown');release();await Promise.resolve();await Promise.resolve();assert.equal(f.pending.size,1);f.advance(249);assert.equal(f.moves(),1);f.hold.dispose();assert.equal(f.pending.size,0);
});
test('Hidden controls retire an in-flight hold and disabled settled endpoints do not repeat',async()=>{
  for(const mode of ['hidden','disabled']){let release;const f=fixture(()=>new Promise(resolve=>{release=resolve;}));f.fire('pointerdown');f.advance(250);f.button[mode]=true;f.observe();release();for(let i=0;i<3;i++)await Promise.resolve();f.advance(1000);assert.equal(f.moves(),1);assert.equal(f.pending.size,0);assert.equal(f.windowHandlers.size,0);f.hold.dispose();}
});
test('One short pointer click and cancellation, blur, disable, unmount and teardown leave no repeat work',()=>{
  for(const mode of ['short','pointercancel','lostpointercapture','blur','disabled','unmount','dispose']){
    const f=fixture();f.fire('pointerdown');
    if(mode==='short')f.fire('pointerup');else if(mode==='blur')f.windowHandlers.get('blur')();else if(mode==='disabled')f.button.disabled=true;else if(mode==='unmount')f.button.isConnected=false;else if(mode==='dispose')f.hold.dispose();else f.fire(mode);
    f.advance(1000);assert.equal(f.moves(),0,mode);assert.equal(f.pending.size,0,mode);f.hold.dispose();assert.equal(f.windowHandlers.size,0,mode);
  }
});
