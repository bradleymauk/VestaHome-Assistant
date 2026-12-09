import test from 'node:test';
import assert from 'node:assert/strict';
import {AdvancedPanel} from '../../custom_components/vestahome/frontend/advanced-panel.js';
import {recordNode} from './record-test-dom.mjs';

test('Library creates only the Advanced tab until its content is requested',()=>{
  const previous=globalThis.document,created=[],tabs=[];
  globalThis.document={createElement:tag=>{created.push(tag);return recordNode();}};
  try{
    const owner={workspace:{},library:{querySelector:selector=>{assert.equal(selector,'[data-view="deleted"]');return {before:button=>tabs.push(button)};}},board(){assert.fail('A hidden Advanced editor must not paint a board.');}};
    const panel=new AdvancedPanel(owner);panel.sync();panel.retire();
    assert.deepEqual(created,['button']);assert.equal(tabs.length,1);assert.equal(panel.host,undefined);assert.equal(panel.session,undefined);
  }finally{globalThis.document=previous;}
});
