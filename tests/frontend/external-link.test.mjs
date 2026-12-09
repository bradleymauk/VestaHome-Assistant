import test from 'node:test';
import assert from 'node:assert/strict';
import {externalLink} from '../../custom_components/vestahome/frontend/external-link.js';
import {withRecordDom} from './record-test-dom.mjs';

test('External page links use native separate-tab navigation without replacing the current workspace',()=>withRecordDom(()=>{
  const link=externalLink('view calendars','/calendar');
  assert.equal(link.tag,'a');assert.equal(link.textContent,'view calendars');assert.equal(link.href,'/calendar');
  assert.equal(link.target,'_blank');assert.equal(link.rel,'noopener noreferrer');
  assert.equal(link.onclick,undefined);assert.equal(link.getAttribute('role'),null);
}));

test('Shared link construction retains plain captions, optional help and the supplied trusted destination',()=>withRecordDom(()=>{
  const link=externalLink('<b>reference</b>','https://docs.example.invalid/guide','Reference help');
  assert.equal(link.textContent,'<b>reference</b>');assert.equal(link.children.length,0);
  assert.equal(link.href,'https://docs.example.invalid/guide');assert.equal(link.title,'Reference help');
  assert.equal(link.target,'_blank');assert.equal(link.rel,'noopener noreferrer');
}));
