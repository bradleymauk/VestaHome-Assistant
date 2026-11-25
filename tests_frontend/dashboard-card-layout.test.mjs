import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

test('Dashboard card keeps compact compose before the refresh divider and omits redundant current label',()=>{
  const index=readFileSync(new URL('../custom_components/vestahome/frontend/index.js',import.meta.url),'utf8');
  const card=index.slice(index.indexOf('class VestaHomeCard extends'));
  assert.match(card,/class="card-board-actions"><a data-compose class="primary">compose<\/a><nav class="board-action-rail"/);
  assert.doesNotMatch(card,/>Current board</);
  const styles=readFileSync(new URL('../custom_components/vestahome/frontend/styles.js',import.meta.url),'utf8');
  assert.match(styles,/card-board-actions \[data-compose\][^}]*height:36px;min-height:36px/);
  assert.match(styles,/\.card-shell>\.foot\{align-items:center;min-block-size:36px;/);
  assert.match(styles,/\.card-shell>\.foot \[data-health\]\{font-size:12\.6px;/);
  assert.match(styles,/\.card-shell>\.foot \[data-compose\]\{font-size:14\.7px;/);
});
