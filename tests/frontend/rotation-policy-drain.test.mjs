import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPolicyWatch} from '../../custom_components/vestahome/frontend/library-policy-watch.js';

test('A foreground Library operation drains an already-started policy read before using the shared transport',async()=>{
  let finish,drained=false;const response=new Promise(resolve=>{finish=resolve;});
  const watcher=new LibraryPolicyWatch({read:()=>response,current:()=>true,blocked:()=>false,revoked:()=>assert.fail('Unchanged policy revoked')});
  const context={scope:{generation:'1'}};watcher.context=context;watcher.ticket=1;
  const polling=watcher.poll(1,context),drain=watcher.drain().then(()=>{drained=true;});
  await Promise.resolve();assert.equal(drained,false);finish({generation:'1'});await polling;await drain;watcher.cancel();
  assert.equal(drained,true);assert.equal(watcher.reading,null);
});
