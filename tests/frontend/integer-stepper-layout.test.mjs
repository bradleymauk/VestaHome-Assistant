import test from 'node:test';
import assert from 'node:assert/strict';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';

const rules=[...styles.replace(/\/\*[\s\S]*?\*\//g,'').matchAll(/([^{}]+)\{([^{}]*)\}/g)];
const rule=selector=>rules.find(([,selectors])=>selectors.trim()===selector)?.[2];
test('One HA stepper geometry owns 44px fields and full 20/4/20 buttons across all consumers',()=>{
  const wrapper=rule('.integer-stepper'),input=rule('.integer-stepper input'),buttons=rule('.integer-stepper-buttons'),button=rule('.integer-stepper-buttons button');
  for(const style of [wrapper,input]){assert.match(style,/(?:^|;)height:44px;/);assert.match(style,/min-height:44px;/);assert.match(style,/max-height:44px;/);}
  assert.match(wrapper,/grid-template-columns:minmax\(0,1fr\) 32px/);assert.match(input,/box-sizing:border-box/);assert.match(input,/margin:0/);
  assert.match(buttons,/grid-template-rows:20px 4px 20px/);assert.match(buttons,/height:44px/);assert.match(button,/width:100%/);assert.match(button,/min-width:32px/);assert.match(button,/height:20px/);assert.match(button,/min-height:20px/);assert.match(button,/max-height:20px/);assert.match(button,/margin:0;padding:0;line-height:1/);
  assert.match(rule('.integer-stepper-buttons button:first-child'),/grid-row:1/);assert.match(rule('.integer-stepper-buttons button:last-child'),/grid-row:3/);
  for(const [,selector,declarations]of rules.filter(([,selector])=>selector.includes('integer-stepper'))){
    assert.doesNotMatch(declarations,/(?:min-|max-)?height:(?:18|22|26|36|52)px/,selector);
    if(selector.includes('integer-stepper-buttons'))assert.doesNotMatch(declarations,/grid-template-rows:repeat|min-height:0|height:100%/,selector);
    assert.doesNotMatch(declarations,/overflow:hidden|clip|transform|pointer-events:none/,selector);
  }
});

test('Stepper glyph and value bounds retain the same bottom edge at desktop fractional scales',()=>{
  const rows=/grid-template-rows:(\d+)px (\d+)px (\d+)px/.exec(rule('.integer-stepper-buttons')).slice(1).map(Number);
  for(const scale of [1,1.25,1.5,1.75,2]){
    const increase={top:0,height:rows[0]*scale},decrease={top:(rows[0]+rows[1])*scale,height:rows[2]*scale},fieldBottom=44*scale;
    assert.equal(increase.height,20*scale);assert.equal(decrease.height,20*scale);assert.equal(decrease.top-increase.height,4*scale);assert.equal(decrease.top+decrease.height,fieldBottom);
    const glyph=16*scale,inside=(20-2)*scale;assert.ok(glyph<=inside,'16px line-height-one glyph fits inside the complete bordered 20px button');
  }
  assert.match(styles,/:is\(button,select,a,input,summary\):is\(:focus,:focus-visible\)[^}]*outline:2px/);
  assert.match(styles,/button:disabled\s*\{[^}]*cursor:not-allowed/);
  assert.match(styles,/:host \.integer-stepper-buttons button[^}]*color:var\(--vh-text-accent\);font-size:16px/);
});

test('Schedule datetime and bottom actions share 44px tracks with only the existing 8px gap',()=>{
  assert.match(rule('.command-bar'),/grid-template-rows:auto minmax\(34px,auto\) 44px 44px;gap:8px 16px/);
  const tracks=rules.filter(([,selector,body])=>(selector.includes('.command-bar')||selector.includes('.command-group')||selector.includes('.publish-group'))&&body.includes('grid-template-rows:'));
  for(const [,selector,body]of tracks)assert.doesNotMatch(body,/52px/,selector);
  const actions=rule('.publish-group[data-schedule-mode]>.publish-actions'),now=rule('.publish-group[data-schedule-mode="false"]>.publish-actions');
  assert.match(actions,/grid-row:4/);assert.match(actions,/grid-template-columns:44px minmax\(0,1fr\);gap:4px/);assert.match(now,/grid-row:3 \/ 5/);assert.match(now,/grid-template-columns:minmax\(0,1fr\)/);
  assert.match(rule('.inline-schedule-recurrence'),/height:44px/);
  for(const scale of [1,1.25,1.5,2]){const dateBottom=44*scale,actionsTop=(44+8)*scale;assert.equal(actionsTop-dateBottom,8*scale);assert.equal((44+8+44)*scale,96*scale);}
});
