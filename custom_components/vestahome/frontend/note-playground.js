import {dialogChrome} from './dialog-chrome.js';
import {SCHEDULE_CONFLICT_MESSAGE} from './board-labels.js';

const ROWS = 3;
const COLUMNS = 15;
const TARGET_ID = 'urn:vestahome:assistant-playground:note:v1';
export const NOTE_PLAYGROUND_TITLE = 'Playground Assistant Note';

export function noteScheduleTarget(snapshot) {
  return snapshot?.target_id === TARGET_ID && snapshot.visible === true ? TARGET_ID : null;
}

export function noteArrow(index, key) {
  const row = Math.floor(index / COLUMNS), column = index % COLUMNS;
  switch (key) {
    case 'ArrowLeft': return column > 0 ? index - 1 : index;
    case 'ArrowRight': return column < COLUMNS - 1 ? index + 1 : index;
    case 'ArrowUp': return row > 0 ? index - COLUMNS : index;
    case 'ArrowDown': return row < ROWS - 1 ? index + COLUMNS : index;
    default: return null;
  }
}

export function pasteNoteText(cells, index, text, glyphs) {
  if (text.length > ROWS * (COLUMNS + 2)) return null;
  const lines = text.replace(/\r\n?/g, '\n').replace(/\n$/, '').split('\n');
  const row = Math.floor(index / COLUMNS), column = index % COLUMNS;
  if (row + lines.length > ROWS || lines.some(line => Array.from(line).length + column > COLUMNS)) return null;
  const updated = cells.slice();
  for (const [line, content] of lines.entries()) {
    for (const [offset, glyph] of Array.from(content).entries()) {
      const bit = glyph === '♥' ? 'Heart' : glyph === ' ' ? 'Blank'
        : Object.hasOwn(glyphs, glyph) ? glyphs[glyph] : null;
      if (!bit || bit === 'Degree') return null;
      updated[(row + line) * COLUMNS + column + offset] = bit;
    }
  }
  return updated;
}

export function attachNotePlayground(root, launch, call, {display, glyphs, logical_values: values}, canAccess = () => true, panels) {
  const dialog = document.createElement('dialog');
  dialog.className = 'note-playground';
  dialog.setAttribute('aria-label', NOTE_PLAYGROUND_TITLE);
  dialog.innerHTML = `<h2>${NOTE_PLAYGROUND_TITLE}</h2>
    <div class="note-grid" data-current role="img" aria-label="Published Note"></div>
    <div data-note-editor><h3>Draft</h3>
      <div class="note-grid" data-draft aria-label="Note draft"></div>
      <label>Selected bit <select data-value></select></label>
    </div>
    <p role="status"></p>
    <p data-preference-status hidden>This Note is hidden.</p>
    <div class="note-preferences"><button data-visibility>Hide Note</button> <button data-favorite>Favorite</button></div>
    <details data-note-schedules><summary>Note schedules</summary>
      <label>Note target <select data-schedule-target></select></label>
      <p data-no-schedule-target hidden>No visible Note target is available.</p>
      <label>Local time <input type="datetime-local" data-schedule-time></label>
      <label>Repeat <select data-schedule-repeat><option value="once">Once</option><option value="daily">Daily</option><option value="weekly">Weekly</option></select></label>
      <button data-schedule-add>Schedule draft</button>
      <label>Schedule <select data-schedule-rows></select></label>
      <p data-captured-target hidden>Captured target · Playground Assistant Note</p>
      <section data-captured-preview hidden>
        <h3>Captured Note preview</h3>
        <div class="note-grid" data-schedule-preview role="img" aria-label="Captured Note preview"></div>
      </section>
      <p role="status" data-preview-status></p>
      <button data-schedule-edit>Save selected schedule</button>
      <button data-schedule-resume>Resume selected</button> <button data-schedule-delete>Remove selected</button>
      <p role="status" data-schedule-status></p>
    </details>
    <footer><button data-note-library>Library</button><button data-note-history>History</button>
    <button data-close>Close</button><button data-copy>Copy current to draft</button>
    <button class="primary" data-publish>Publish</button></footer>`;
  dialogChrome(dialog);
  root.append(dialog);
  const current = dialog.querySelector('[data-current]');
  const draft = dialog.querySelector('[data-draft]');
  const selector = dialog.querySelector('[data-value]');
  const copy = dialog.querySelector('[data-copy]');
  const publish = dialog.querySelector('[data-publish]');
  const visibility = dialog.querySelector('[data-visibility]');
  const favorite = dialog.querySelector('[data-favorite]');
  const preferenceStatus = dialog.querySelector('[data-preference-status]');
  const editor = dialog.querySelector('[data-note-editor]');
  const status = dialog.querySelector(':scope > [role="status"]');
  const scheduleDetails = dialog.querySelector('[data-note-schedules]');
  const scheduleTime = scheduleDetails.querySelector('[data-schedule-time]');
  const scheduleRepeat = scheduleDetails.querySelector('[data-schedule-repeat]');
  const scheduleRows = scheduleDetails.querySelector('[data-schedule-rows]');
  const scheduleTarget = scheduleDetails.querySelector('[data-schedule-target]');
  const noScheduleTarget = scheduleDetails.querySelector('[data-no-schedule-target]');
  const capturedTarget = scheduleDetails.querySelector('[data-captured-target]');
  const capturedPreview = scheduleDetails.querySelector('[data-captured-preview]');
  const schedulePreview = scheduleDetails.querySelector('[data-schedule-preview]');
  const previewStatus = scheduleDetails.querySelector('[data-preview-status]');
  const scheduleAdd = scheduleDetails.querySelector('[data-schedule-add]');
  const scheduleResume = scheduleDetails.querySelector('[data-schedule-resume]');
  const scheduleEdit = scheduleDetails.querySelector('[data-schedule-edit]');
  const scheduleDelete = scheduleDetails.querySelector('[data-schedule-delete]');
  const scheduleStatus = scheduleDetails.querySelector('[data-schedule-status]');
  const vocabulary = values.filter(value => value !== 'Degree');
  const glyph = value => value === 'Heart' ? '♥' : display[value] || '';
  selector.replaceChildren(...vocabulary.map(value => new Option(glyph(value) || value, value)));
  const cells = Array(ROWS * COLUMNS).fill('Blank');
  let snapshot, selected = 0, pending = false;
  let schedules = [];
  let scheduleRevision, previewRequest = 0;
  let opener, authorityGeneration = 0;
  const selectedSchedule = () => schedules.find(row => row.id === scheduleRows.value);
  const draftFrame = () => ({version:1, rows:ROWS, columns:COLUMNS,
    bits:Array.from({length:ROWS}, (_, row) => cells.slice(row * COLUMNS, (row + 1) * COLUMNS))});

  async function exchange(command, owner) {
    if (owner !== authorityGeneration || !canAccess()) throw new Error('Note authority changed');
    const reply = await call(command);
    if (owner !== authorityGeneration || !canAccess()) throw new Error('Note authority changed');
    return reply;
  }

  function updateGrid(grid, bits, editable) {
    if (!grid.childElementCount) {
      grid.replaceChildren(...bits.map((_, index) => {
        const tile = document.createElement(editable ? 'button' : 'span');
        tile.className = 'cell';
        if (editable) {
          tile.onclick = () => { selected = index; paint(); selector.focus(); };
          tile.onfocus = () => { if (selected !== index) { selected = index; paint(); } };
        }
        return tile;
      }));
    }
    bits.forEach((value, index) => {
      const tile = grid.children[index];
      tile.dataset.color = value;
      tile.textContent = glyph(value);
      if (editable) {
        tile.setAttribute('aria-label', `Row ${Math.floor(index / COLUMNS) + 1}, bit ${index % COLUMNS + 1}, ${value}`);
        tile.setAttribute('aria-pressed', String(selected === index));
        tile.tabIndex = selected === index ? 0 : -1;
      }
    });
  }

  function paint() {
    updateGrid(current, snapshot?.frame.bits.flat() || cells.map(() => 'Blank'), false);
    updateGrid(draft, cells, true);
    selector.value = cells[selected];
    copy.disabled = visibility.disabled = pending || !snapshot;
    publish.disabled = favorite.disabled = pending || !snapshot?.visible;
    visibility.textContent = snapshot?.visible === false ? 'Show Note' : 'Hide Note';
    favorite.textContent = snapshot?.favorite ? 'Remove favorite' : 'Favorite';
    preferenceStatus.hidden = snapshot?.visible !== false;
    const eligibleTarget = noteScheduleTarget(snapshot);
    if (eligibleTarget && !scheduleTarget.options.length)
      scheduleTarget.replaceChildren(new Option(NOTE_PLAYGROUND_TITLE, eligibleTarget));
    else if (!eligibleTarget && scheduleTarget.options.length) scheduleTarget.replaceChildren();
    scheduleTarget.disabled = pending || !eligibleTarget;
    scheduleTime.disabled = scheduleRepeat.disabled = scheduleTarget.disabled;
    noScheduleTarget.hidden = snapshot?.visible !== false;
    capturedTarget.hidden = selectedSchedule()?.target !== TARGET_ID;
    const scheduleReady = !pending && Number.isSafeInteger(scheduleRevision);
    scheduleAdd.disabled = !scheduleReady || scheduleTarget.value !== TARGET_ID || !scheduleTime.value;
    scheduleResume.disabled = !scheduleReady || scheduleTarget.value !== TARGET_ID || selectedSchedule()?.state !== 'paused';
    scheduleEdit.disabled = scheduleAdd.disabled || selectedSchedule()?.target !== TARGET_ID
      || selectedSchedule()?.state === 'missed';
    scheduleDelete.disabled = !scheduleReady || !selectedSchedule();
  }

  async function request(type, parameters) {
    const owner = authorityGeneration;
    pending = true;
    status.textContent = '';
    paint();
    try {
      const result = await exchange({type:`vestahome/${type}`, ...parameters}, owner);
      if (result.target_id !== TARGET_ID) throw new Error('Unexpected Note target');
      snapshot = result;
      if (result.committed === false) status.textContent = 'The current Note changed. Your draft is still here.';
      if (result.committed === true && type === 'note_publish') status.textContent = 'Published to Playground Assistant Note.';
      if (scheduleDetails.open && !scheduleDetails.hidden) await readSchedules(owner);
    } catch {
      if (owner !== authorityGeneration) return;
      snapshot = undefined;
      status.textContent = 'Current Note could not be verified. Close and reopen to check it.';
    } finally {
      if (owner === authorityGeneration) { pending = false; paint(); }
    }
  }

  async function readSchedules(owner) {
    clearPreview();
    scheduleRevision = undefined;
    const {entries, revision} = await exchange({type:'vestahome/note_schedules'}, owner);
    const previous = scheduleRows.value;
    schedules = entries;
    scheduleRevision = revision;
    scheduleRows.replaceChildren(new Option('Select a schedule', ''), ...entries.map(row => {
      const local = new Date(`${row.local}Z`).toLocaleString(undefined, {
        dateStyle:'medium', timeStyle:'short', timeZone:'UTC',
      });
      const state = row.clock_gap ? 'missed (local time did not occur)'
        : row.schedule_conflict ? `Missed: ${SCHEDULE_CONFLICT_MESSAGE}` : row.state;
      return new Option(`${local} · ${row.repeat} · ${state}`, row.id);
    }));
    if (entries.some(row => row.id === previous)) scheduleRows.value = previous;
    void readSchedulePreview();
  }

  function clearPreview() {
    previewRequest++;
    capturedPreview.hidden = true;
    previewStatus.textContent = '';
  }

  async function readSchedulePreview() {
    clearPreview();
    const row = selectedSchedule(), revision = scheduleRevision, requestId = previewRequest;
    if (row?.target !== TARGET_ID || !Number.isSafeInteger(revision) ||
        !dialog.open || !scheduleDetails.open || scheduleDetails.hidden) return;
    try {
      const reply = await exchange({type:'vestahome/note_schedules', row_id:row.id, revision}, authorityGeneration);
      if (requestId !== previewRequest) return;
      const bits = reply.frame?.bits;
      if (reply.row_id !== row.id || reply.revision !== revision || reply.target_id !== TARGET_ID ||
          reply.frame?.version !== 1 || reply.frame.rows !== ROWS || reply.frame.columns !== COLUMNS ||
          !Array.isArray(bits) || bits.length !== ROWS || bits.some(line =>
            !Array.isArray(line) || line.length !== COLUMNS || line.some(bit => !vocabulary.includes(bit))))
        throw new Error('Invalid Note preview');
      updateGrid(schedulePreview, bits.flat(), false);
      capturedPreview.hidden = false;
    } catch {
      if (requestId === previewRequest) previewStatus.textContent = 'The captured preview could not be verified.';
    }
  }

  async function runSchedule(action, fields) {
    const owner = authorityGeneration;
    pending = true;
    scheduleStatus.textContent = '';
    paint();
    try {
      if (action) {
        await exchange({type:'vestahome/note_change_schedule', revision:scheduleRevision, action, ...fields}, owner);
      }
      snapshot = await exchange({type:'vestahome/note_current'}, owner);
      await readSchedules(owner);
    } catch (error) {
      if (owner !== authorityGeneration) return;
      if (error?.code === 'stale_schedules') {
        scheduleStatus.textContent = 'The Note schedule changed. Review the current schedules before trying again.';
        try { await readSchedules(owner); setClockFromSelection(); } catch {
          if (owner === authorityGeneration) clearPreview();
        }
      } else scheduleStatus.textContent = error?.code === 'note_schedule_future_required'
        ? 'Choose a new future time before resuming.' : 'The schedule could not be verified. Reopen Note schedules to check.';
    } finally {
      if (owner === authorityGeneration) { pending = false; paint(); }
    }
  }

  draft.onkeydown = event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.isComposing) return;
    const next = noteArrow(selected, event.key);
    if (next === null) return;
    event.preventDefault();
    selected = next;
    paint();
    draft.children[next].focus();
  };
  draft.onpaste = event => {
    const text = event.clipboardData?.getData('text/plain');
    if (!text) return;
    event.preventDefault();
    const updated = pasteNoteText(cells, selected, text, glyphs);
    status.textContent = updated ? '' : 'The text does not fit or contains a character the Note cannot display.';
    if (updated) { cells.splice(0, cells.length, ...updated); paint(); }
  };
  selector.onchange = () => { cells[selected] = selector.value; paint(); };
  copy.onclick = () => { cells.splice(0, cells.length, ...snapshot.frame.bits.flat()); paint(); };
  visibility.onclick = () => request('note_preferences', {revision:snapshot.revision, visible:!snapshot.visible});
  favorite.onclick = () => request('note_preferences', {revision:snapshot.revision, favorite:!snapshot.favorite});
  publish.onclick = () => request('note_publish', {
    revision: snapshot.revision,
    frame: draftFrame(),
  });
  scheduleDetails.ontoggle = () => {
    if (!scheduleDetails.open) clearPreview();
    else if (!pending) return runSchedule();
  };
  scheduleTime.oninput = () => paint();
  function setClockFromSelection() {
    const row = selectedSchedule();
    if (row) {scheduleTime.value = row.local; scheduleRepeat.value = row.repeat;}
  }
  scheduleRows.onchange = () => {
    setClockFromSelection();
    paint();
    return readSchedulePreview();
  };
  scheduleAdd.onclick = () => runSchedule('create', {
    local:scheduleTime.value, repeat:scheduleRepeat.value, frame:draftFrame(),
  });
  scheduleResume.onclick = () => {
    const row = selectedSchedule();
    if (row) runSchedule('resume', {row_id:row.id, ...(row.repeat === 'once' && scheduleTime.value ? {local:scheduleTime.value} : {})});
  };
  scheduleEdit.onclick = () => {
    const row = selectedSchedule();
    if (row) runSchedule('edit', {row_id:row.id, local:scheduleTime.value, repeat:scheduleRepeat.value});
  };
  scheduleDelete.onclick = () => {
    const row = selectedSchedule();
    if (row) return runSchedule('delete', {row_id:row.id});
  };
  dialog.querySelector('[data-close]').onclick = () => dialog.close();
  const library = dialog.querySelector('[data-note-library]'), history = dialog.querySelector('[data-note-history]');
  library.onclick = () => { if (dialog.open && !library.hidden && canAccess()) return panels?.openLibrary(library,draftFrame); };
  history.onclick = () => {
    if (!dialog.open || history.hidden || !canAccess()) return;
    const owner = authorityGeneration;
    return panels?.openHistory(history, frame => {
      if (owner !== authorityGeneration || !dialog.open || pending || !canAccess()) return false;
      cells.splice(0, cells.length, ...frame.bits.flat());
      paint();
      return true;
    });
  };
  dialog.addEventListener('close', () => { if(dialog.open)return; panels?.close(); clearPreview(); if (opener?.isConnected) opener.focus(); });
  function open(settingsOnly, trigger) {
    if (!canAccess()) return;
    opener = trigger;
    editor.hidden = copy.hidden = publish.hidden = scheduleDetails.hidden = settingsOnly;
    library.hidden = history.hidden = settingsOnly || !panels;
    dialog.showModal();
    if (!pending) return request('note_current');
  }
  function reset() {
    authorityGeneration++;
    panels?.close();
    opener = snapshot = scheduleRevision = undefined;
    pending = false;
    cells.fill('Blank');
    selected = 0;
    schedules = [];
    scheduleRows.replaceChildren();
    schedulePreview.replaceChildren();
    scheduleTime.value = '';
    scheduleRepeat.value = 'once';
    scheduleDetails.open = false;
    status.textContent = scheduleStatus.textContent = '';
    clearPreview();
    if (dialog.open) dialog.close();
    paint();
  }
  launch.onclick = () => open(false, launch);
  return {openSettings: event => open(true, event.currentTarget), reset};
}
