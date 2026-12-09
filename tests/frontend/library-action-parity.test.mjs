import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';

test('Single, bulk, original and bundled lifecycle restore actions share the pinned restore caption',()=>{
  assert.equal(UI_LABELS.RestoreMessage,'restore');
  const source=name=>readFileSync(new URL('../../custom_components/vestahome/frontend/'+name,import.meta.url),'utf8');
  for(const file of ['library-panel.js','library-record-rotations.js','library-recovery.js','template-panel.js']){
    const code=source(file);assert.match(code,/UI_LABELS\.RestoreMessage/);
    assert.doesNotMatch(code,/textContent\s*=\s*UI_LABELS\.(?:RestoreSelectedDeletedItems|RestoreAllBundled)/);
  }
});
test('Category move targets use an accent outline without changing selection fill or text colors',()=>{
  for(const selector of ['.rotation-category-dragging .rotation-categories>button[data-rotation-drop]','.rotation-category-dragging [data-rotation-add-category][data-rotation-drop]']){
    const rule=styles.slice(styles.indexOf(selector)+selector.length).split('}')[0];
    assert.match(rule,/outline:2px solid var\(--vh-text-accent\)/);assert.match(rule,/outline-offset:-2px/);assert.match(rule,/border-radius:4px/);assert.doesNotMatch(rule,/background:|;color:/);
  }
});
