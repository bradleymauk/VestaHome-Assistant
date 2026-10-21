import test from 'node:test';
import assert from 'node:assert/strict';
import {ManagePanel} from '../custom_components/vestahome/frontend/manage-panel.js';

function fixture(){
  const manager=Object.create(ManagePanel.prototype),events=[],tabs=['scheduled','history'].map(name=>({dataset:{manageTab:name},setAttribute(key,value){this[key]=value;}}));
  manager.dialog={open:false,querySelectorAll:()=>tabs,showModal(){this.open=true;events.push('window');},close(){this.open=false;}};
  for(const name of ['scheduled','history'])manager[name]={working:false,dialog:{open:false,close(){this.open=false;events.push('close '+name);}},q:()=>({click:()=>events.push('dismiss '+name)}),async open(...args){this.dialog.open=true;events.push({name,args});}};
  return {manager,events,tabs};
}
test('Combined manager opens exactly one existing owner and switches tabs without a new window',async()=>{
  const {manager,events,tabs}=fixture();await manager.open('history');assert.deepEqual(events,['window',{name:'history',args:[true]}]);assert.equal(tabs[1]['aria-selected'],'true');assert.equal(tabs[0].tabIndex,-1);assert(tabs.every(tab=>!tab.disabled));
  events.length=0;await manager.open('history');assert.deepEqual(events,[]);await manager.open('scheduled');assert.deepEqual(events,['close history',{name:'scheduled',args:[false,true]}]);assert.equal(tabs[0]['aria-selected'],'true');assert.equal(manager.history.dialog.open,false);assert.equal(manager.scheduled.dialog.open,true);
});
test('An admitted owner operation blocks tab changes; X delegates existing close ownership',async()=>{
  const {manager,events}=fixture();manager.history.working=true;await manager.open('scheduled');assert.deepEqual(events,[]);assert.equal(manager.dialog.open,false);
  manager.history.working=false;await manager.open('history');events.length=0;manager.dismiss();assert.deepEqual(events,['dismiss history']);
  manager.history.dialog.open=false;manager.dismiss();assert.equal(manager.dialog.open,false);
});
test('Failed opening releases tab controls without making a different owner active',async()=>{
  const {manager,tabs}=fixture();manager.history.open=async()=>{throw new Error('synthetic open');};await assert.rejects(manager.open('history'),/synthetic open/);assert(tabs.every(tab=>!tab.disabled));assert.equal(manager.scheduled.dialog.open,false);
});

test('Escape from a managed non-modal child delegates dismissal, respecting earlier consumers and composition',async()=>{
  const {manager,events}=fixture();await manager.open('history');events.length=0;let prevented=0,stopped=0;
  const event={key:'Escape',preventDefault(){prevented++;},stopPropagation(){stopped++;}};
  assert.equal(manager.cancelKey(event),true);assert.deepEqual(events,['dismiss history']);assert.equal(prevented,1);assert.equal(stopped,1);
  for(const extra of [{defaultPrevented:true},{isComposing:true},{key:'Enter'}])assert.equal(manager.cancelKey({...event,...extra}),false);
  assert.equal(events.length,1);
  manager.history.confirm={open:true,querySelector:()=>({click:()=>events.push('cancel confirmation')})};manager.dismiss();assert.equal(events.at(-1),'cancel confirmation');
  manager.history.confirm.open=false;manager.history.edit={open:true,querySelector:()=>({click:()=>events.push('cancel editor')})};manager.dismiss();assert.equal(events.at(-1),'cancel editor');
});
