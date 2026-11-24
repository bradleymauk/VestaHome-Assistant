import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {refreshFixture} from './rotation-refresh-fixture.mjs';

test('An editor control pass delegates footer layout once; standalone browser updates still refresh it',()=>withRecordDom(async()=>{
  const {editor}=await refreshFixture({browsing:true});let layouts=0;
  editor.layout={sync(){layouts++;}};
  editor.sync();assert.equal(layouts,1);
  editor.browser.sync();assert.equal(layouts,2);
  editor.owner.client.pending={phase:'unknown'};editor.sync();assert.equal(layouts,3);
  assert.equal(editor.target.disabled,true);
}));
