import test from 'node:test';
import assert from 'node:assert/strict';
import {installLibraryRecoverySurface} from '../../custom_components/vestahome/frontend/library-layout.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

function fixture(){
  const root=recordNode('dialog'),layout=recordNode(),footer=recordNode('footer'),error=recordNode('p'),status=recordNode('p'),outcome=recordNode(),original=recordNode('button'),target=recordNode('button'),scope={activeElement:null};
  error.dataset.error='';status.dataset.status='';outcome.className='outcome';outcome.hidden=true;original.dataset.reconcile='';outcome.append(original);footer.append(error,status);root.append(layout,footer,outcome);root.open=true;root.getRootNode=()=>scope;
  const surface=installLibraryRecoverySurface(root,layout,{label:'Library recovery',focusTarget:()=>target});surface.sync();
  return {root,layout,footer,error,status,outcome,original,target,scope,...surface};
}

test('Recovery rehosts the same live nodes in content, keeping handlers and an empty action footer',()=>withRecordDom(()=>{
  const value=fixture();let checks=0;value.original.onclick=()=>checks++;
  assert.equal(value.host.parentElement,value.layout);assert.equal(value.host.attributes.role,'region');assert.equal(value.host.attributes['aria-label'],'Library recovery');
  for(const node of [value.error,value.status,value.outcome])assert.equal(node.parentElement,value.host);
  assert.equal(value.footer.children.length,0);assert.equal(value.host.hidden,true);
  value.outcome.hidden=false;value.sync();assert.equal(value.host.hidden,false);assert.equal(checks,0);
  value.original.click();assert.equal(checks,1);
}));

test('Read failure and uncertain originals independently keep recovery reachable without executing or clearing it',()=>withRecordDom(()=>{
  const value=fixture(),pending={token:'synthetic original'},refresh=recordNode();refresh.className='screen-recovery-actions';refresh.hidden=true;value.host.append(refresh);
  value.error.textContent='Read unavailable';value.sync();assert.equal(value.host.hidden,false);
  value.error.textContent='';refresh.hidden=false;value.sync();assert.equal(value.host.hidden,false);
  refresh.hidden=true;value.outcome.hidden=false;value.original.pending=pending;value.sync();assert.equal(value.host.hidden,false);assert.equal(value.original.pending,pending);
  value.original.disabled=true;value.sync();assert.equal(value.host.hidden,false);
  value.outcome.hidden=true;value.sync();assert.equal(value.host.hidden,true);assert.equal(value.original.pending,pending);
}));

test('Active rotation uncertainty shares the same overlay; retired rotation feedback cannot leak into another tab',()=>withRecordDom(()=>{
  const value=fixture(),notice=recordNode(),status=recordNode('p'),original=recordNode('button');notice.className='rotation-notice';status.dataset.rotationStatus='';original.dataset.checkOriginalPublication='';notice.append(status,original);value.host.append(notice);
  notice.hidden=false;original.hidden=false;value.sync();assert.equal(value.host.hidden,false);
  original.hidden=true;status.textContent='Unknown publication';value.sync();assert.equal(value.host.hidden,false);
  notice.hidden=true;value.sync();assert.equal(value.host.hidden,true);assert.equal(status.textContent,'Unknown publication');
}));

test('Resolving feedback restores only focus that would otherwise be hidden, never steals newer focus or reopens closed Library',()=>withRecordDom(()=>{
  for(const mode of ['inside','outside','closed','disabled']){
    const value=fixture();value.outcome.hidden=false;value.sync();value.scope.activeElement=mode==='outside'?recordNode():value.original;
    if(mode==='closed')value.root.open=false;if(mode==='disabled')value.target.disabled=true;
    value.outcome.hidden=true;value.sync();assert.equal(Boolean(value.target.focused),mode==='inside');assert.equal(value.host.hidden,true);
  }
}));
