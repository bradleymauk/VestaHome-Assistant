import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom} from './record-test-dom.mjs';
import {refreshFixture} from './rotation-refresh-fixture.mjs';
import {recordNode} from './record-test-dom.mjs';
import {RotationComposerLayout} from '../../custom_components/vestahome/frontend/rotation-composer-layout.js';
import {canEditLocalLibraryDraft,canReadLibraryPresentation,canUseVerifiedLibraryContent,libraryWriteBlocked} from '../../custom_components/vestahome/frontend/record-read-scope.js';

test('Library control rules separate retained browse, verified selections, drafts and writes',()=>{
  const owner={working:true,client:{unresolved:false},canBrowseSavedMove:true};
  assert.equal(canReadLibraryPresentation(owner),true);
  assert.equal(canUseVerifiedLibraryContent(owner,true,true),true);
  assert.equal(canUseVerifiedLibraryContent(owner,false,true),false);
  assert.equal(canUseVerifiedLibraryContent(owner,true,false),false);
  assert.equal(canEditLocalLibraryDraft(owner,true),true);
  assert.equal(canEditLocalLibraryDraft(owner,false),false);
  assert.equal(libraryWriteBlocked(owner),true);
  owner.canBrowseSavedMove=false;
  owner.client.unresolved=true;
  assert.equal(canReadLibraryPresentation(owner),false);
  assert.equal(canUseVerifiedLibraryContent(owner,true,true),false);
  assert.equal(canEditLocalLibraryDraft(owner,true),false);
  assert.equal(libraryWriteBlocked(owner),true);
});

test('An editor control pass delegates footer layout once; standalone browser updates still refresh it',()=>withRecordDom(async()=>{
  const {editor}=await refreshFixture({browsing:true});let layouts=0;
  editor.layout={sync(){layouts++;},setAddSourceMode(){}};
  editor.sync();assert.equal(layouts,1);
  editor.browser.sync();assert.equal(layouts,2);
  editor.owner.client.pending={phase:'unknown'};editor.sync();assert.equal(layouts,3);
  assert.equal(editor.target.disabled,true);
}));

for(const kind of ['boards','rotations'])test(`Local draft controls stay usable during a Saved ${kind} move`,()=>withRecordDom(async()=>{
  const {editor,panel,client}=await refreshFixture();
  const footer=recordNode('footer');
  for(const key of ['frequency','duration','submit-rotation','mode-schedule','save'])footer.append(editor.host.querySelector('[data-'+key+']'));
  panel.library.append(footer);
  editor.layout=Object.assign(Object.create(RotationComposerLayout.prototype),{
    editor,footer,addSource:recordNode('button'),empty:recordNode('p'),emptyCarousel:recordNode(),clear:recordNode('button'),minimum:recordNode('p')
  });
  panel.working=true;panel.beginSavedMoveBrowsing(kind,[],'destination');
  editor.sync();
  assert.equal(editor.layout.clear.disabled,false);
  assert.equal(footer.querySelector('[data-frequency]').disabled,false);
  assert.equal(footer.querySelector('[data-duration]').disabled,false);
  assert.equal(footer.querySelector('[data-save]').disabled,true);
  assert.equal(footer.querySelector('[data-submit-rotation]').disabled,true);
  const occurrence=editor.entries[0].id;
  editor.moveOccurrence(occurrence,1);
  assert.equal(editor.entries[1].id,occurrence);
  editor.resetDraft();
  assert.equal(editor.entries.length,0);
  client.pending={phase:'unknown'};editor.sync();
  assert.equal(footer.querySelector('[data-duration]').disabled,true);
  panel.retireSavedMoveBrowsing();
}));
