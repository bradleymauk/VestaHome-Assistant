import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationNavigation} from '../../custom_components/vestahome/frontend/rotation-navigation.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

const categories=[{id:'root',name:'Rotations',parent:null},{id:'a',name:'Alpha',parent:'root'},{id:'b',name:'Beta',parent:'root'}];
const rows=[{id:'first',name:'First',category_id:'a'},{id:'second',name:'Second',category_id:'b'}];

test('Verified rotation moves update counts without detaching category targets or rebuilding unchanged options',()=>withRecordDom(()=>{
  const host=recordNode(),selector=recordNode('select'),nav=new RotationNavigation(host,selector,()=>{});
  nav.update(categories,rows,{collection:'one',generation:'1',policyRevision:'1'});
  const buttons=[...host.children],options=[...selector.children],focused=buttons[1];
  const root={activeElement:focused};host.getRootNode=()=>root;
  host.scrollTop=89;host.scrollLeft=12;selector.value='first';
  host.replaceChildren=()=>assert.fail('Unchanged category identities must remain attached');
  selector.replaceChildren=()=>assert.fail('Unchanged option identities must remain attached');
  nav.update(categories,rows.map(row=>({...row,category_id:'b'})),{collection:'one',generation:'2',policyRevision:'1'});
  assert.deepEqual(host.children,buttons);assert.deepEqual(selector.children,options);
  assert.equal(root.activeElement,focused);assert.equal(host.scrollTop,89);assert.equal(host.scrollLeft,12);
  assert.equal(selector.value,'first');assert.equal(buttons[1].children[1].textContent,0);
  assert.equal(buttons[2].children[1].textContent,2);
  assert.equal(buttons[2].getAttribute('aria-label'),'Saved / Beta (2)');
  assert.equal(categories[0].name,'Rotations');
}));

test('Retained navigation choices adopt fresh names, selection and membership; authority clear discards them',()=>withRecordDom(()=>{
  const host=recordNode(),selector=recordNode('select'),selected=[],nav=new RotationNavigation(host,selector,id=>selected.push(id));
  nav.update(categories,rows);const alpha=host.children[1],option=selector.children[1];
  nav.update(categories.map(row=>row.id==='a'?{...row,name:'A renamed'}:row),rows.map(row=>row.id==='first'?{...row,name:'Renamed rotation'}:row));
  assert.equal(host.children[1],alpha);assert.equal(alpha.children[0].textContent,'A renamed');
  assert.equal(selector.children[1],option);assert.equal(option.text,'Renamed rotation');
  alpha.onclick();assert.equal(nav.selected,'a');assert.equal(alpha.getAttribute('aria-pressed'),'true');
  assert.deepEqual(selected,['a']);assert.equal(selector.children.length,2);
  nav.clear();assert.equal(host.children.length,0);assert.equal(selector.children.length,0);
  nav.update(categories,rows,{collection:'replacement',generation:'1',policyRevision:'2'});
  assert.notEqual(host.children[1],alpha);assert.ok(!selector.children.includes(option));
}));

test('Board-only generations advance the Rotation proof without repainting its category rail',()=>withRecordDom(()=>{
  const host=recordNode(),selector=recordNode('select'),nav=new RotationNavigation(host,selector,()=>{});
  nav.update(categories,rows,{collection:'one',generation:'1',policyRevision:'1'});
  nav.beforeRender=()=>assert.fail('Unchanged category and Rotation metadata should not repaint');
  for(let generation=2;generation<=74;generation++)
    nav.update(structuredClone(categories),structuredClone(rows),{collection:'one',generation:String(generation),policyRevision:'1'});
  assert.equal(nav.generation,'74');
}));
