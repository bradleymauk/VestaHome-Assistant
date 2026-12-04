import assert from 'node:assert/strict';
import test from 'node:test';
import {attachNotePlayground,noteArrow,noteScheduleTarget,pasteNoteText} from '../custom_components/vestahome/frontend/note-playground.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

test('Note schedule targets admit only the verified visible Assistant Note', () => {
  const target_id = 'urn:vestahome:assistant-playground:note:v1';
  assert.equal(noteScheduleTarget({target_id, visible:true}), target_id);
  assert.equal(noteScheduleTarget({target_id, visible:false}), null);
  assert.equal(noteScheduleTarget({target_id, visible:'true'}), null);
  assert.equal(noteScheduleTarget({target_id:'flagship', visible:true}), null);
  assert.equal(noteScheduleTarget(undefined), null);
});

test('Note arrows are bounded and multiline paste is atomic', () => {
  assert.equal(noteArrow(14,'ArrowRight'),14);
  assert.equal(noteArrow(15,'ArrowLeft'),15);
  assert.equal(noteArrow(14,'ArrowDown'),29);
  assert.equal(noteArrow(29,'ArrowUp'),14);
  assert.equal(noteArrow(44,'ArrowDown'),44);
  const cells=Array(45).fill('Blank');
  const glyphs={a:'A',A:'A',B:'B','°':'Degree'};
  const changed=pasteNoteText(cells,13,'a♥\r\nB \n',glyphs);
  assert.deepEqual([changed[13],changed[14],changed[28],changed[29]],['A','Heart','B','Blank']);
  assert.equal(pasteNoteText(changed,14,'AB',glyphs),null);
  assert.equal(pasteNoteText(changed,30,'A\nB',glyphs),null);
  assert.equal(pasteNoteText(changed,0,'A°',glyphs),null);
  assert.equal(changed[0],'Blank');
  assert.equal(cells[13],'Blank');
});

test('Note dialog wires grid movement, paste, schedule review and opener focus', () => withRecordDom(async document => {
  const root = recordNode(), launch = recordNode('button'), settings = recordNode('button');
  const dialog = recordNode('dialog'), draft = recordNode(), current = recordNode();
  const library = recordNode('button'), history = recordNode('button'), opened = [];
  const schedule = recordNode('details'), status = recordNode('p'), close = recordNode('button');
  const preview = recordNode(), capturedPreview = recordNode(), scheduleRows = recordNode('select');
  for (const grid of [draft, current, preview])
    Object.defineProperty(grid, 'childElementCount', {get:() => grid.children.length});
  const fields = new Map([
    ['[data-current]', current], ['[data-draft]', draft],
    ['[data-note-schedules]', schedule], [':scope > [role="status"]', status],
    ['[data-close]', close], ['[data-value]', recordNode('select')],
    ['[data-note-library]', library], ['[data-note-history]', history],
  ]);
  dialog.querySelector = selector => selector === ':scope > h2' ? null
    : fields.get(selector) ?? recordNode();
  const selectFields = ['[data-schedule-target]', '[data-schedule-rows]'];
  const scheduleFields = new Map([
    ['[data-schedule-rows]', scheduleRows], ['[data-captured-preview]', capturedPreview],
    ['[data-schedule-preview]', preview],
  ]);
  schedule.querySelector = selector => {
    if (!scheduleFields.has(selector))
      scheduleFields.set(selector, recordNode(selectFields.includes(selector) ? 'select' : 'div'));
    return scheduleFields.get(selector);
  };
  dialog.close = () => { dialog.open = false; dialog.listeners.get('close')(); };
  document.createElement = tag => tag === 'dialog' ? dialog : recordNode(tag);
  const calls = [];
  const previews = new Map();
  const target_id = 'urn:vestahome:assistant-playground:note:v1';
  const frame = value => ({version:1, rows:3, columns:15,
    bits:Array.from({length:3}, () => Array(15).fill(value))});
  let scheduleRevision = 10;
  let canAccess = true, holdCurrent = false, finishOldRead, finishOldWrite, currentBit = 'Blank';
  let holdWrite = false;
  const note = attachNotePlayground(root, launch, async command => {
    calls.push(command);
    if (command.type === 'vestahome/note_schedules') {
      if (command.row_id) return new Promise(resolve => previews.set(command.row_id, resolve));
      return {revision:scheduleRevision, entries:['first','second'].map(id => ({
        id, target:target_id, local:'2026-12-03T12:00', repeat:'daily', state:'active',
      }))};
    }
    if (command.type === 'vestahome/note_change_schedule') {
      if (holdWrite) return new Promise(resolve => { finishOldWrite = resolve; });
      throw {code:'stale_schedules'};
    }
    if (holdCurrent) return new Promise(resolve => { finishOldRead = resolve; });
    return {target_id, visible:true, frame:frame(currentBit)};
  }, {display:{A:'A'}, glyphs:{A:'A'}, logical_values:['Blank','A','Heart']}, () => canAccess, {
    openLibrary:trigger=>opened.push(['library',trigger===library]),
    openHistory:trigger=>opened.push(['history',trigger===history]),
    close:()=>opened.push(['close']),
  });

  await launch.click();
  library.click();history.click();
  assert.deepEqual(opened,[['library',true],['history',true]]);
  assert.equal(calls[0].type, 'vestahome/note_current');
  assert.equal(draft.children[0].tabIndex, 0);
  draft.onkeydown({key:'ArrowDown', preventDefault(){}});
  assert.equal(draft.children[15].focused, true);
  assert.equal(draft.children[15].tabIndex, 0);
  assert.equal(draft.children[0].tabIndex, -1);
  const paste = value => draft.onpaste({clipboardData:{getData:() => value}, preventDefault(){}});
  paste('♥');
  assert.equal(draft.children[15].dataset.color, 'Heart');
  paste('A'.repeat(16));
  assert.equal(draft.children[15].dataset.color, 'Heart');
  assert.match(status.textContent, /does not fit/);

  schedule.open = true;
  await schedule.ontoggle();
  scheduleRows.value = 'first';
  const first = scheduleRows.onchange();
  scheduleRows.value = 'second';
  const second = scheduleRows.onchange();
  previews.get('second')({row_id:'second', target_id, revision:10, frame:frame('A')});
  await second;
  previews.get('first')({row_id:'first', target_id, revision:10, frame:frame('Blank')});
  await first;
  assert.equal(capturedPreview.hidden, false);
  assert.equal(preview.children[0].dataset.color, 'A');
  assert.equal(draft.children[15].dataset.color, 'Heart');
  assert.equal(current.children[0].dataset.color, 'Blank');
  scheduleRevision = 11;
  await scheduleFields.get('[data-schedule-delete]').onclick();
  const writes = calls.filter(call => call.type === 'vestahome/note_change_schedule');
  assert.deepEqual(writes, [{type:'vestahome/note_change_schedule', revision:10, action:'delete', row_id:'second'}]);
  assert.match(scheduleFields.get('[data-schedule-status]').textContent, /Review the current schedules/);
  assert.equal(capturedPreview.hidden, true);
  schedule.open = false;
  schedule.ontoggle();

  close.click();
  assert.equal(launch.focused, true);
  await note.openSettings({currentTarget:settings});
  assert.equal(library.hidden,true);
  assert.equal(history.hidden,true);
  library.click();history.click();
  assert.deepEqual(opened.at(-1),['close']);
  close.click();
  assert.equal(settings.focused, true);

  holdCurrent = true;
  const oldRead = launch.click();
  assert.equal(draft.children[15].dataset.color, 'Heart');
  assert.equal(typeof finishOldRead, 'function');
  note.reset();
  assert.equal(dialog.open, false);
  assert.equal(draft.children[15].dataset.color, 'Blank');
  assert.equal(preview.children.length, 0);
  canAccess = false;
  const beforeDenied = calls.length;
  launch.click();
  note.openSettings({currentTarget:settings});
  assert.equal(dialog.open, false);
  assert.equal(calls.length, beforeDenied);

  canAccess = true;
  holdCurrent = false;
  currentBit = 'A';
  await launch.click();
  finishOldRead({target_id, visible:true, frame:frame('Heart')});
  await oldRead;
  assert.equal(current.children[0].dataset.color, 'A');
  assert.equal(draft.children[15].dataset.color, 'Blank');

  schedule.open = true;
  await schedule.ontoggle();
  scheduleRows.value = 'first';
  const pendingPreview = scheduleRows.onchange();
  holdWrite = true;
  const oldWrite = scheduleFields.get('[data-schedule-delete]').onclick();
  assert.equal(typeof finishOldWrite, 'function');
  note.reset();
  const beforeOldReplies = calls.length;
  finishOldWrite({});
  previews.get('first')({row_id:'first', target_id, revision:11, frame:frame('Heart')});
  await Promise.all([oldWrite, pendingPreview]);
  assert.equal(calls.length, beforeOldReplies);
  assert.equal(capturedPreview.hidden, true);
}));
