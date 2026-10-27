import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {ProfilePanel,PROFILE_TEXT} from '../custom_components/vestahome/frontend/profile-panel.js';
import {ASSISTANT_AUTHOR} from '../custom_components/vestahome/frontend/author-badge.js';

test('HA identity is fixed and offers no profile mutation or first-run prompt',()=>{
  assert.equal(ASSISTANT_AUTHOR,'VestaHome Assistant');
  assert.equal(PROFILE_TEXT.name,ASSISTANT_AUTHOR);
  assert.equal(ProfilePanel.prototype.save,undefined);
  assert.equal(ProfilePanel.prototype.prompt,undefined);
  const source=readFileSync(new URL('../custom_components/vestahome/frontend/profile-panel.js',import.meta.url),'utf8');
  assert.ok(!source.includes('callWS'));
  assert.ok(source.includes('authorBadge(this.name)'));
  assert.doesNotThrow(()=>Object.create(ProfilePanel.prototype).disconnect());
});
