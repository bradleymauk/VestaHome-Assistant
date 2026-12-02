import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {boardIdentity,boardRoom} from '../custom_components/vestahome/frontend/board-identity.js';
import {withRecordDom} from './record-test-dom.mjs';

test('Dashboard card keeps compact compose before the refresh divider and omits redundant current label',()=>{
  const index=readFileSync(new URL('../custom_components/vestahome/frontend/dashboard-card.js',import.meta.url),'utf8');
  const card=index.slice(index.indexOf('class VestaHomeCard extends'));
  assert.match(card,/class="card-board-actions"><a data-compose class="primary">compose<\/a><nav class="board-action-rail"/);
  assert.doesNotMatch(card,/>Current board</);
  const styles=readFileSync(new URL('../custom_components/vestahome/frontend/styles.js',import.meta.url),'utf8');
  assert.match(styles,/card-board-actions \[data-compose\][^}]*height:36px;min-height:36px/);
  assert.match(styles,/\.card-shell>\.foot\{align-items:center;min-block-size:36px;/);
  assert.match(styles,/\.card-shell>\.foot \[data-health\]\{font-size:12\.6px;/);
  assert.match(styles,/\.card-shell>\.foot \[data-compose\]\{font-size:14\.7px;/);
});

test('Card room and board identity share native icon/name metadata and preserve explicit No room',()=>withRecordDom(()=>{
  const board={entry_id:'one',name:'Board'},hass={devices:{one:{config_entries:['one'],area_id:'kitchen'}},areas:{kitchen:{name:'Kitchen',icon:'mdi:faucet'}}};
  const room=boardRoom(board,hass);assert.equal(room.children[0].getAttribute('icon'),'mdi:faucet');assert.equal(room.children[1].textContent,'Kitchen');
  assert.equal(boardIdentity(board,hass).querySelector('.board-identity-room').children[1].textContent,'Kitchen');
  const unassigned=boardRoom({...board,area_id:null},hass);assert.notEqual(unassigned.children[1].textContent,'Kitchen');assert.equal(unassigned.children[0].getAttribute('icon'),'mdi:map-marker-outline');
}));

test('Card room refresh uses current public area names/icons and text-only labels',()=>withRecordDom(()=>{
  const board={entry_id:'one',area_id:'room'},hass={areas:{room:{name:'Office',icon:'mdi:laptop'}}};
  assert.equal(boardRoom(board,hass).children[1].textContent,'Office');
  const next=boardRoom(board,{areas:{room:{name:'<Kitchen>',icon:'mdi:faucet'}}});
  assert.equal(next.children[1].textContent,'<Kitchen>');assert.equal(next.children[0].getAttribute('icon'),'mdi:faucet');assert.equal(next.children[0].getAttribute('aria-hidden'),'true');
}));
