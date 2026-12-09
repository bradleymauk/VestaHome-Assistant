import test from 'node:test';
import assert from 'node:assert/strict';
import {computerPicker} from '../../custom_components/vestahome/frontend/computer-picker.js';
import {ConnectedComputers} from '../../custom_components/vestahome/frontend/connected-computers.js';
import {CONNECTED_COMPUTER_TEXT as T} from '../../custom_components/vestahome/frontend/connected-computer-text.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

test('Computer choices show the accent badge and two text rows, including the selected value',()=>withRecordDom(()=>{
  const select=recordNode('select');select.value='';
  const host=computerPicker(select,[{client:'opaque-id',group:'codex',label:'Codex Test Harness'}],{codex:{name:'Codex',accent:'#3B82F6'}});
  const [trigger,popup]=host.children,choices=popup.querySelectorAll('[role="option"]');
  const identity=choices[1].children[0],badge=identity.children[0],lines=identity.children[1];
  assert.equal(badge.textContent,'C');assert.equal(badge.style['--vh-author-accent'],'#3B82F6');assert.equal(badge.getAttribute('aria-hidden'),'true');
  assert.deepEqual(lines.children.map(node=>node.textContent),['Codex','Codex Test Harness']);
  assert.equal(trigger.children[0].textContent,T.choose);assert.equal(select.hidden,true);
  trigger.onclick();assert.equal(popup.style.width,'200px');assert.equal(popup.style.left,'8px');
  select.dispatchEvent=event=>{select.listeners.get(event.type)?.(event);return true;};
  choices[1].onclick();assert.equal(select.value,'opaque-id');
  assert.deepEqual(trigger.children[0].children[1].children.map(node=>node.textContent),['Codex','Codex Test Harness']);
  assert.equal(choices[1].getAttribute('aria-selected'),'true');assert.equal(badge.tabIndex,undefined);
  select.disposeAreaPicker();assert.equal(select.syncSelectionPicker,undefined);
}));

test('Missing computer attribution uses safe labels rather than enrollment identifiers',()=>withRecordDom(()=>{
  const select=recordNode('select');select.value='private-technical-id';
  const host=computerPicker(select,[{client:select.value,group:'unknown'}],{});
  const identity=host.children[0].children[0];assert.equal(identity.children[0].textContent,'V');
  assert.deepEqual(identity.children[1].children.map(node=>node.textContent),[T.userUnavailable,T.computerUnavailable]);
  select.disabled=true;select.syncSelectionPicker();assert.equal(host.children[0].disabled,true);
  select.disposeAreaPicker();
}));

test('Management locks and retirement synchronize and dispose the rich computer picker',()=>withRecordDom(()=>{
  const manager=new ConnectedComputers({busy:false,gateway:{busy:false}}),select=recordNode('select');select.value='peer';
  const host=computerPicker(select,[{client:'peer',group:'g',label:'PC'}],{g:{name:'User'}});
  manager.host=recordNode('section');manager.host.append(select,host);manager.state={restore_pending:false};manager.computerPickers=[select];
  manager.busy=true;manager.lock();assert.equal(host.children[0].disabled,true);
  manager.busy=false;manager.lock();assert.equal(host.children[0].disabled,false);
  manager.disposePickers();assert.equal(select.disposeAreaPicker,undefined);assert.deepEqual(manager.computerPickers,[]);
}));
