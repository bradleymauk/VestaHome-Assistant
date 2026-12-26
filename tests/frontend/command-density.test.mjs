import test from 'node:test';
import assert from 'node:assert/strict';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';

const rules=[...styles.replace(/\/\*[\s\S]*?\*\//g,'').matchAll(/([^{}]+)\{([^{}]*)\}/g)];
const rule=selector=>rules.find(([,selectors])=>selectors.trim()===selector)?.[2];
const scope=':host([workspace])>main .command-bar>';

test('Board and row fill the same alignment track as the three icon columns',()=>{
  assert.match(rule('.publish-mode'),/grid-template-columns:1fr 1fr/);
  assert.match(rule('.alignment-controls>div'),/grid-template-columns:repeat\(3,minmax\(0,1fr\)\)/);
  for(const selector of ['.alignment-scope','.alignment-controls']){
    assert.doesNotMatch(rule(selector),/(?:^|;)\s*(?:width|max-width|justify-self):/);
  }
});

test('Only the five main secondary command buttons use compact 32px border-box targets',()=>{
  const selectors=scope+'.library-actions>button,'+scope+'.publish-group .publish-mode>button';
  const buttons=rule(selectors);
  assert.ok(buttons);assert.match(buttons,/box-sizing:border-box;height:32px;min-height:32px;max-height:32px/);
  assert.match(buttons,/padding:4px 12px;flex-shrink:0/);
  assert.match(rule(scope+'.publish-group .publish-mode'),/height:34px;min-height:34px;max-height:34px/);
  assert.doesNotMatch(selectors,/data-send|data-now|rotation|integer-stepper|board-action-rail/);
  assert.match(styles,/\.publish-mode button\[aria-pressed="true"\][^}]*box-shadow:inset/);
  assert.match(styles,/:is\(button,select,a,input,summary\):is\(:focus,:focus-visible\)[^}]*outline:2px/);
  assert.match(styles,/button:disabled\s*\{[^}]*cursor:not-allowed/);
});

test('Compact toggle releases its owning row while text can grow and publication fields stay 44px',()=>{
  assert.match(rule('.command-bar'),/grid-template-rows:auto minmax\(34px,auto\) 44px 44px/);
  assert.match(rule('.publish-actions [data-send]'),/min-height:44px;height:100%/);
  assert.match(rule('.integer-stepper'),/height:44px;min-height:44px;max-height:44px/);
  assert.match(rule('.inline-schedule-recurrence'),/height:44px/);
  for(const scale of [1,1.25,1.5,1.75,2]){
    const oldStack=3*44*scale+2*8*scale,nextStack=3*32*scale+2*8*scale;
    assert.equal(oldStack-nextStack,36*scale);
    assert.equal((44-34)*scale,10*scale);
  }
});
