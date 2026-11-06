import test from 'node:test';
import assert from 'node:assert/strict';
import {installRefreshMenu,installReadRetry,installSettingsRefresh} from '../custom_components/vestahome/frontend/refresh-menu.js';
import {withRecordDom,recordNode} from './record-test-dom.mjs';

test('Refresh rehosts the existing read at the footer start, only for explicit recovery, without a menu',()=>withRecordDom(()=>{
  const footer=recordNode(),other=recordNode('button'),action=recordNode('button');footer.append(other);let reads=0,needed=false;action.onclick=()=>reads++;
  const presentation=installRefreshMenu(action,footer,{label:'Refresh Library',isNeeded:()=>needed});
  assert.equal(action.textContent,'Refresh Library');assert.equal(action.hidden,true);assert.equal(reads,0);assert.equal(footer.querySelector('summary'),null);
  needed=true;presentation.sync();assert.equal(action.hidden,false);assert.equal(footer.children[0].children[0],action);action.click();assert.equal(reads,1);
  action.disabled=true;action.click();assert.equal(reads,1);needed=false;presentation.sync();assert.equal(action.hidden,true);
}));

test('Inline Retry follows explicit read-failure state and delegates only to the existing read action',()=>withRecordDom(()=>{
  const parent=recordNode(),feedback=recordNode('p'),action=recordNode('button');parent.append(feedback);let failed=false,reads=0;feedback.textContent='Synthetic read failure';action.onclick=()=>reads++;
  const retry=installReadRetry(action,feedback,()=>failed);assert.equal(retry.button.hidden,true);assert.equal(feedback.textContent,'Synthetic read failure');
  failed=true;retry.sync();assert.equal(retry.button.hidden,false);retry.button.click();assert.equal(reads,1);
  action.disabled=true;retry.sync();assert.equal(retry.button.disabled,true);retry.button.click();assert.equal(reads,1);
  failed=false;retry.sync();assert.equal(retry.button.hidden,true);
}));

test('Settings keep the original refresh action outside feedback and show it only for owner recovery state',()=>withRecordDom(()=>{
  const footer=recordNode(),feedback=recordNode('p'),action=recordNode('button');let needed=false,reads=0;action.onclick=()=>reads++;
  footer.append(feedback);const presentation=installSettingsRefresh(action,footer,()=>needed);
  assert.equal(action.hidden,true);assert.equal(footer.children.at(-1),action);assert.equal(feedback.children.length,0);
  needed=true;presentation.sync();assert.equal(action.hidden,false);action.click();assert.equal(reads,1);
  needed=false;presentation.sync();assert.equal(action.hidden,true);assert.equal(reads,1);
}));
