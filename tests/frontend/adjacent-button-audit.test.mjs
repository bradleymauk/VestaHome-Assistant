import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';
import {roomIcon} from '../../custom_components/vestahome/frontend/library-icons.js';

// Source regressions complement rendered review; they do not prove browser paint or focus.
const source=name=>readFileSync(new URL('../../custom_components/vestahome/frontend/'+name,import.meta.url),'utf8');

test('Rotation Publish occupies the same stable date/recurrence area as inline Schedule',()=>{
  assert.match(styles,/\.desktop-library \.rotation-draft-footer \.rotation-publication\{grid-template-rows:44px 44px 44px;gap:8px;/);
  assert.match(styles,/\.rotation-publication\[data-schedule-mode="false"\]>\.publish-actions\{grid-row:2\/4;grid-template-columns:minmax\(0,1fr\);/);
  assert.match(source('rotation-composer-layout.js'),/inlineScheduleControls\(footer.querySelector/);
  assert.match(styles,/\.rotation-draft-footer \.rotation-publication>div\{grid-column:1;align-self:stretch;/);
  assert.match(styles,/\.rotation-draft-footer \.rotation-publication>\.publish-actions>\[data-submit-rotation\]\{height:100%;min-height:44px;max-height:none;width:100%;/);
  assert.match(styles,/\.desktop-library \.rotation-draft-footer\{--rotation-target-width:265px;[^}]*align-items:start/);
  assert.match(styles,/\.rotation-live-container\{[^}]*max-width:var\(--rotation-target-width\)/);
});

test('Deleted Boards bulk Restore uses the primary family and footer class',()=>{
  assert.match(source('library-panel.js'),/<button class="primary" data-button-family="Primary" data-restore-selected hidden>/);
});

test('Settings cards keep location at the header edge and counts right aligned without success chatter',()=>{
  assert.match(styles,/\.settings-board-identity\{[^}]*justify-content:space-between/);
  assert.match(styles,/\.settings-category-row>\.muted\{[^}]*text-align:right;[^}]*tabular-nums/);
  assert.ok(!source('category-settings-panel.js').includes('Categories loaded.'));
  assert.ok(roomIcon(' Kitchen ').includes('M3,2 L3,8 Q3,11'));
  assert.equal(roomIcon('<unsafe>'),roomIcon('Living room'));
  assert.ok(!roomIcon('<unsafe>').includes('<unsafe>'));
});

test('Saved row focus includes its category, edit mode suppresses group outlines and Add looks like a button',()=>{
  const layout=source('library-layout.js');
  assert.match(layout,/saved-row-selection:has\(>\[data-item\]:focus\)\{outline:none\}/);
  assert.match(styles,/\[data-record-list-row\]:focus-within,[^{]+{\s*outline:2px solid/);
  assert.match(layout,/saved-row-selection:has\(\[data-saved-editor\]\)\{display:block;padding:0;box-shadow:none;outline:none\}/);
  assert.match(styles,/option\[data-category-add\]\{display:block;text-align:center;[^}]*border-radius:6px/);
  assert.match(styles,/settings-board-editor>:is\(p,\.settings-board-editor-fields\)\{margin-inline:25px/);
});

test('Board editing uses a bounded vertical modal and two accessible appearance previews',()=>{
  const panel=source('board-settings-panel.js');
  assert.match(panel,/editor=document.createElement\('dialog'\)/);
  const fields=source('board-details-editor.js');
  assert.match(panel,/boardDetailsEditor\(/);
  assert.match(fields,/button.setAttribute\('aria-pressed',String\(fields.appearance.value===finish\)\)/);
  assert.match(fields,/button.append\(thumbnail\(finish\)\)/);
  assert.match(styles,/dialog\.settings-board-editor\[open\]\{[^}]*flex-direction:column;align-items:stretch/);
  assert.match(styles,/\.settings-board-editor-fields\{[^}]*grid-template-columns:minmax\(0,1fr\)/);
});

test('Adjacent filled action families retain their own fill through the unfocused border',()=>{
  const rules=styles.match(/[^{}]+\{[^{}]*\}/g);
  const rule=rules.find(value=>value.includes('.settings-board-editor button:not(.primary):not(.delete-button)')&&value.includes('border:1px solid var(--vh-surface-action);background:var(--vh-surface-action);'));
  assert.ok(rule);
  for(const family of ['dialog footer','.saved-board-actions','.history-actions','.settings-category-actions','.settings-footer-actions','.settings-board-actions','.settings-board-editor','.settings-section-heading','.board-action-rail','.action-rail','.library-actions','.alignment-controls','.transition-controls'])assert.ok(rule.includes(family),family);
  assert.match(styles,/button\.primary\{border:1px solid var\(--vh-text-accent\);\}/);
  const library=source('library-layout.js');
  assert.match(library,/\.saved-inline-editor \[data-inline-cancel\]\{background:var\(--vh-surface-inset\);border:1px solid var\(--vh-text-accent\)/);
  assert.match(library,/\.carousel-inline-editor \[data-inline-cancel\]\{background:var\(--vh-surface-window\);border:1px solid var\(--vh-text-secondary\)/);
});

test('Selected Library record icon and secondary actions have contrast without hover or focus',()=>{
  const rule=styles.match(/[^{}]+\{[^{}]*\}/g).find(value=>value.includes('[data-record-list-row]:is([data-selected="true"]')&&value.includes('>[data-record-list-actions]>button'));
  assert.ok(rule);
  const selector=rule.split('{')[0];
  assert.match(selector,/\[data-record-list-choice\]:is\(\[aria-pressed="true"\],\[aria-selected="true"\]\)/);
  assert.match(selector,/button:is\(\[data-button-family="Icon"\],\[data-button-family="Secondary"\]\)/);
  assert.doesNotMatch(selector,/:hover|:focus/);
  assert.match(rule,/border-color:var\(--vh-text-accent\);background:var\(--vh-surface-window\)/);
});

test('Destructive controls have a full-height default and compact action rows explicitly override it',()=>{
  assert.match(styles,/button\.delete-button\{height:var\(--vh-action-height\);\}/);
  assert.match(styles,/\.saved-board-actions button,\.history-actions button,\.settings-category-actions button\{[^}]*height:36px;min-height:36px;max-height:36px;[^}]*padding-block:6px/);
  assert.ok(styles.indexOf('button.delete-button{height:')<styles.indexOf('.saved-board-actions button,.history-actions button,.settings-category-actions button{'));
});

test('Deleted name never paints a separate hover rectangle inside the grouped bundled focus target',()=>{
  const layout=source('library-layout.js');
  assert.match(layout,/deleted-row-selection>\[data-item\]\{[^}]*box-shadow:none/);
  assert.match(layout,/deleted-row-selection:hover\{box-shadow:none\}/);
  assert.match(layout,/saved-board-row:hover[^}]*\{box-shadow:inset 0 0 0 1px var\(--vh-accent-color\)\}/);
  assert.match(layout,/deleted-row-selection:has\(>\[data-item\]:focus\)\{outline:none\}/);
  assert.match(layout,/saved-row-selection\{[^}]*grid-template-columns:minmax\(0,1fr\) var\(--library-record-category-width\)/);
});

test('Alignment glyphs fit WPF geometry bounds rather than a padded icon canvas',()=>{
  const index=source('index.js');
  assert.match(index,/extent=16\*22\/\(22-1\.4\),centerX=axis==='vertical'\?12:11,centerY=axis==='vertical'\?12:11\.5/);
  assert.match(styles,/\.alignment-controls svg \{ width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1\.4;stroke-linecap:round/);
  assert.match(styles,/\.alignment-controls path \{ vector-effect:non-scaling-stroke; \}/);
});

test('Schedule tabs use the Library pill, inset selection and underline treatment',()=>{
  assert.match(styles,/\.manage-panel \.manage-header\{[^}]*min-height:44px;[^}]*background:var\(--vh-surface-card\);border:1px solid var\(--divider-color\);border-radius:24px;padding:0 12px/);
  assert.match(styles,/\.manage-calendar-link\{margin-inline-start:auto;flex:none;/);
  assert.match(styles,/\.manage-panel \.manage-tabs>button\{border:0;border-radius:0;color:var\(--vh-text-primary\);border-bottom:3px solid transparent/);
  assert.match(styles,/\.manage-panel \.manage-tabs>button\[aria-selected="true"\]\{background:var\(--vh-surface-inset\);border-bottom-color:var\(--vh-text-accent\)/);
});
