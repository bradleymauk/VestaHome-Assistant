import {buttonFamily} from './button-families.js';
import {authorBadge} from './author-badge.js';
import {CONNECTED_COMPUTER_TEXT} from './connected-computer-text.js';
import {LIBRARY_EXPANDER_ICON} from './library-icons.js';

const TEXT = {
  title: 'Library recovery',
  required: 'review required',
  pending: 'A pending Library merge is blocking Save and Add Category in the VestaHome desktop app.',
  computer: 'Computer',
  kind: 'Item type',
  receipt: 'Home Assistant',
  missing: 'No receipt found',
  details: 'Operation details',
  review: 'review closure',
  confirmTitle: 'Close pending merge?',
  effect: 'If Home Assistant still has no receipt, it will close the operation and prevent it from being applied later.',
  automatic: 'The VestaHome desktop app will check the result automatically.',
  settled: 'The VestaHome desktop app will check the result automatically. Save and Add Category will become available when Library recovery finishes.',
  cancel: 'cancel',
  confirm: 'close pending merge',
  closed: 'merge closed',
  committed: 'merge already applied',
  held: 'merge settled',
  error: 'The closure could not be confirmed. Reopen settings to check the current result.',
};
const RESOLVED_DISPLAY_MS = 10_000;
const uuid = value => typeof value === 'string' &&
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value);
const kinds = new Map([
  ['board', 'Board'], ['category', 'Category'], ['catalog', 'Catalog'], ['history', 'History'],
  ['schedule', 'Schedule'], ['rotation', 'Rotation'], ['rotation_category', 'Rotation category'],
  ['rotation_retired', 'Retired rotation'],
]);
const validUser = user => user == null || typeof user.name === 'string' &&
  user.name.trim().length > 0 && user.name.length <= 100 && /^#[0-9a-f]{6}$/i.test(user.accent);
function renderUser(container, profile) {
  container.querySelector('[data-recovery-user] strong').textContent =
    profile?.name || CONNECTED_COMPUTER_TEXT.userUnavailable;
  container.querySelector('[data-recovery-user]').prepend(authorBadge(profile?.name, {accent: profile?.accent}));
}

export class LibraryRecoveryPanel {
  constructor(owner) {
    this.owner = owner;
    this.generation = 0;
    this.dismissTimers = new Set();
    this.host = document.createElement('section');
    this.host.hidden = true;
    this.host.className = 'settings-library-recovery';
    this.host.setAttribute('aria-label', TEXT.title);
    this.host.innerHTML = `<h4>${TEXT.title}</h4><div data-recovery-items></div>`;
    owner.host.prepend(this.host);
  }

  close() {
    this.generation++;
    for (const timer of this.dismissTimers) clearTimeout(timer);
    this.dismissTimers.clear();
    this.dialog?.close();
    this.dialog?.remove();
    this.dialog = null;
    this.host.hidden = true;
    this.host.querySelector('[data-recovery-items]').replaceChildren();
  }

  async request(op, fields = {}) {
    const response = await this.owner.workspace.hass.callWS({
      type: 'vestahome/library', action: 'request',
      payload: JSON.stringify({version: 2, op, ...fields}),
    });
    const message = JSON.parse(response.payload);
    if (message?.version !== 2) throw Error(TEXT.error);
    return message.result;
  }

  async open() {
    this.close();
    const generation = this.generation;
    const connection = this.owner.workspace.hass?.connection;
    try {
      const {reviews} = await this.request('merge_legacy_reviews');
      if (!this.current(generation, connection)) return;
      if (!Array.isArray(reviews) || reviews.length > 64 || !reviews.every(row =>
        uuid(row?.review) && uuid(row.operation) && kinds.has(row.kind) && validUser(row.user) &&
        typeof row.computer === 'string' && row.computer.length > 0 && row.computer.length <= 128)) return;
      const items = this.host.querySelector('[data-recovery-items]');
      for (const row of reviews) items.append(this.card(row, generation, connection));
      this.host.hidden = reviews.length === 0;
    } catch {
      // Older or unavailable Assistants have no review surface.
    }
  }

  current(generation, connection) {
    return generation === this.generation && this.owner.active() &&
      connection === this.owner.workspace.hass?.connection;
  }

  dismissResolved(card, generation, connection) {
    const details = card.querySelector('details');
    const dismiss = () => {
      const items = card.parentElement;
      if (!items || !this.current(generation, connection) || details.open) return;
      card.remove();
      this.host.hidden = items.childElementCount === 0;
    };
    const timer = setTimeout(() => {
      this.dismissTimers.delete(timer);
      if (!this.current(generation, connection)) return;
      if (!card.matches(':focus-within') && !details.open) {
        dismiss();
        return;
      }
      card.addEventListener('focusout', event => {
        if (!card.contains(event.relatedTarget)) dismiss();
      });
      details.addEventListener('toggle', () => {
        if (!card.matches(':focus-within')) dismiss();
      });
    }, RESOLVED_DISPLAY_MS);
    this.dismissTimers.add(timer);
  }

  card(row, generation, connection) {
    const card = document.createElement('article');
    card.className = 'library-recovery-card';
    card.innerHTML = `<strong data-recovery-state class="error" role="status">${TEXT.required}</strong>
      <p>${TEXT.pending}</p><div class="library-recovery-identity">
      <div data-recovery-user><strong></strong></div>
      <dl class="settings-details"></dl>
      <details class="library-recovery-details"><summary>${LIBRARY_EXPANDER_ICON}<span>${TEXT.details}</span></summary><code></code></details></div>
      <p data-recovery-error class="error" role="alert"></p><div class="library-recovery-actions"></div>`;
    renderUser(card, row.user);
    const metadata = card.querySelector('dl');
    for (const [label, value] of [[TEXT.computer, row.computer], [TEXT.kind, kinds.get(row.kind)], [TEXT.receipt, TEXT.missing]]) {
      const term = document.createElement('dt');
      const description = document.createElement('dd');
      term.textContent = label;
      description.textContent = value;
      metadata.append(term, description);
    }
    card.querySelector('code').textContent = row.operation;
    const review = buttonFamily(document.createElement('button'), 'Primary');
    review.type = 'button';
    review.classList.add('primary');
    review.textContent = TEXT.review;
    review.onclick = () => this.confirm(row, card, review, generation, connection);
    card.querySelector('.library-recovery-actions').append(review);
    return card;
  }

  confirm(row, card, review, generation, connection) {
    if (this.dialog || !this.current(generation, connection)) return;
    const dialog = document.createElement('dialog');
    this.dialog = dialog;
    dialog.className = 'library-recovery-dialog';
    dialog.setAttribute('aria-label', TEXT.confirmTitle);
    dialog.innerHTML = `<h3>${TEXT.confirmTitle}</h3><div class="library-recovery-identity">
      <div data-recovery-user><strong></strong></div>
      <div data-recovery-computer><span>${TEXT.computer}</span> <strong></strong></div>
      </div><p data-item></p>
      <p>${TEXT.effect}</p><p>${TEXT.automatic}</p><div class="library-recovery-actions">
      <button type="button" autofocus>${TEXT.cancel}</button><button type="button" class="primary">${TEXT.confirm}</button></div>`;
    renderUser(dialog, row.user);
    dialog.querySelector('[data-recovery-computer] strong').textContent = row.computer;
    dialog.querySelector('[data-item]').textContent = TEXT.kind + ' · ' + kinds.get(row.kind);
    const [cancel, confirm] = dialog.querySelectorAll('button');
    buttonFamily(cancel, 'Secondary');
    buttonFamily(confirm, 'Primary');
    cancel.onclick = () => dialog.close();
    dialog.onclose = () => {
      dialog.remove();
      if (this.dialog === dialog) this.dialog = null;
      if (this.current(generation, connection)) review.focus();
    };
    confirm.onclick = async () => {
      if (confirm.disabled || !this.current(generation, connection)) return;
      confirm.disabled = true;
      review.disabled = true;
      dialog.close();
      try {
        const {state, closed} = await this.request('merge_legacy_confirm', {review: row.review});
        if (!this.current(generation, connection)) return;
        if (!['held', 'committed'].includes(state) || typeof closed !== 'boolean' || (closed && state !== 'held')) throw Error(TEXT.error);
        const status = card.querySelector('[data-recovery-state]');
        status.textContent = closed ? TEXT.closed : state === 'committed' ? TEXT.committed : TEXT.held;
        status.classList.remove('error');
        card.querySelector('p').textContent = TEXT.settled;
        card.querySelector('dd:last-child').textContent = closed ? 'Closure recorded' : 'Existing receipt found';
        review.hidden = true;
        this.dismissResolved(card, generation, connection);
      } catch {
        if (this.current(generation, connection)) card.querySelector('[data-recovery-error]').textContent = TEXT.error;
      }
    };
    this.owner.workspace.shadowRoot.append(dialog);
    dialog.showModal();
  }
}
