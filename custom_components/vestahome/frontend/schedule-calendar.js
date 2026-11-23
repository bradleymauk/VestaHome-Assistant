import {selectionPicker} from './area-picker.js';

function weekStart(locale, preference) {
  if (preference === 'monday') return 1;
  if (preference === 'saturday') return 6;
  if (preference === 'sunday') return 0;
  const region = new Intl.Locale(locale);
  return ((region.getWeekInfo?.() ?? region.weekInfo)?.firstDay ?? 1) % 7;
}

function scheduleTimeFormat(settings, browserLanguage) {
  const language = settings?.language || browserLanguage;
  const preference = settings?.time_format;
  const hour12 = preference === '12' || (preference !== '24' &&
    new Intl.DateTimeFormat(preference === 'system' ? browserLanguage : language, {
      hour:'numeric',
    }).resolvedOptions().hour12);
  return {language, hour12};
}

export function scheduleCalendar(input, getLocale, getDefault) {
  const doc = input.ownerDocument;
  const field = doc.createElement('div');
  field.className = 'schedule-calendar-field';
  const button = doc.createElement('button');
  button.type = 'button';
  button.setAttribute('aria-label', 'Choose schedule date and time');
  button.setAttribute('aria-expanded', 'false');
  button.innerHTML = '<span></span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16v15H4zM4 10h16M8 3v5m8-5v5"/></svg>';
  const caption = button.querySelector('span');
  const timeFormat = () => scheduleTimeFormat(getLocale(), doc.defaultView.navigator.language);
  const sync = () => {
    const {language, hour12} = timeFormat();
    caption.textContent = input.value ? new Intl.DateTimeFormat(language, {
      dateStyle:'short', timeStyle:'short', timeZone:'UTC', hour12,
    }).format(new Date(input.value + 'Z')) : 'Choose date and time';
    button.setAttribute('aria-label', 'Choose schedule date and time: ' + caption.textContent);
  };
  const popup = doc.createElement('div');
  popup.className = 'schedule-calendar';
  popup.setAttribute('popover', 'auto');
  popup.setAttribute('role', 'group');
  popup.setAttribute('aria-label', 'Schedule calendar');
  input.before(field);
  input.hidden = true;
  field.append(input, button, popup);
  let month;
  let selected;
  const footer = doc.createElement('div');
  footer.className = 'schedule-calendar-time';
  const timeLabel = doc.createElement('div');
  timeLabel.className = 'schedule-calendar-time-fields';
  timeLabel.textContent = 'Time';
  const timeOptions = doc.createElement('div');
  timeOptions.className = 'schedule-calendar-time-options';
  timeLabel.append(timeOptions);
  function timePicker(container, count, label, formatLabel = value => value) {
    const select = doc.createElement('select');
    const choices = Array.from({length:count}, (_, index) => {
      const value = String(index).padStart(2, '0');
      return {id:value, name:formatLabel(value, index)};
    });
    select.append(...choices.map(choice => new Option(choice.name, choice.id)));
    container.append(select);
    container.append(selectionPicker(select, {groups:[{areas:choices}], label,
      renderItem:choice=>doc.createTextNode(choice.name)}));
    return select;
  }
  const hourOptions = doc.createElement('div');
  hourOptions.className = 'schedule-calendar-hour';
  timeOptions.append(hourOptions);
  const minutes = timePicker(timeOptions, 60, 'Minute');
  let hours;
  let hourFormatKey;
  function refreshHours() {
    const {language, hour12} = timeFormat();
    const key = language + ':' + hour12;
    if (key === hourFormatKey) return;
    hours?.disposeAreaPicker();
    hourOptions.replaceChildren();
    const formatter = hour12 && new Intl.DateTimeFormat(language, {
      hour:'numeric', hour12:true, timeZone:'UTC',
    });
    hours = timePicker(hourOptions, 24, 'Hour',
      (value, hour) => formatter ? formatter.format(Date.UTC(2026, 0, 1, hour)) : value);
    hourFormatKey = key;
  }
  const apply = doc.createElement('button');
  apply.type = 'button';
  apply.className = 'primary';
  apply.textContent = 'Apply';
  apply.onclick = () => {
    input.value = selected + 'T' + hours.value + ':' + minutes.value;
    sync();
    input.dispatchEvent(new Event('input', {bubbles:true}));
    input.dispatchEvent(new Event('change', {bubbles:true}));
    popup.hidePopover();
    button.focus();
  };
  footer.append(timeLabel, apply);

  function render(focus) {
    const locale = doc.documentElement.lang || 'en-US';
    const settings = getLocale();
    const language = settings?.language || doc.defaultView.navigator.language || locale;
    const first = weekStart(doc.defaultView.navigator.language || language, settings?.first_weekday);
    const monthLabel = new Intl.DateTimeFormat(language, {month:'long', year:'numeric', timeZone:'UTC'});
    const weekdayLabel = new Intl.DateTimeFormat(language, {weekday:'short', timeZone:'UTC'});
    const dateLabel = new Intl.DateTimeFormat(language, {dateStyle:'full', timeZone:'UTC'});
    const header = doc.createElement('div');
    header.className = 'schedule-calendar-header';
    const title = doc.createElement('strong');
    title.textContent = monthLabel.format(month);
    title.setAttribute('aria-live', 'polite');
    const monthButton = (offset, glyph, label) => {
      const control = doc.createElement('button');
      control.type = 'button';
      control.textContent = glyph;
      control.setAttribute('aria-label', label);
      control.onclick = () => {
        month.setUTCMonth(month.getUTCMonth() + offset);
        render(offset < 0 ? 'previous' : 'next');
      };
      return control;
    };
    const previous = monthButton(-1, '‹', 'Previous month');
    const next = monthButton(1, '›', 'Next month');
    header.append(previous, title, next);
    const days = doc.createElement('div');
    days.className = 'schedule-calendar-days';
    for (let i = 0; i < 7; i++) {
      const name = doc.createElement('span');
      name.textContent = weekdayLabel.format(Date.UTC(2026, 0, 4 + (first + i) % 7));
      days.append(name);
    }
    const inset = (month.getUTCDay() - first + 7) % 7;
    for (let i = 0; i < inset; i++) days.append(doc.createElement('span'));
    const count = new Date(Date.UTC(month.getUTCFullYear(), month.getUTCMonth() + 1, 0)).getUTCDate();
    let initial;
    for (let day = 1; day <= count; day++) {
      const date = new Date(Date.UTC(month.getUTCFullYear(), month.getUTCMonth(), day));
      const iso = date.toISOString().slice(0, 10);
      const choice = doc.createElement('button');
      choice.type = 'button';
      choice.textContent = String(day);
      choice.setAttribute('aria-label', dateLabel.format(date));
      choice.setAttribute('aria-pressed', String(iso === selected));
      if (!initial || iso === selected) initial = choice;
      choice.onclick = () => {
        selected = iso;
        for (const dayButton of days.querySelectorAll('button'))
          dayButton.setAttribute('aria-pressed', String(dayButton === choice));
      };
      days.append(choice);
    }
    popup.replaceChildren(header, days, footer);
    if (focus === 'previous') previous.focus();
    else if (focus === 'next') next.focus();
    return initial;
  }

  button.onclick = () => {
    if (popup.matches(':popover-open')) { popup.hidePopover(); return; }
    const value = input.value || getDefault();
    selected = value.slice(0, 10);
    refreshHours();
    hours.value = value.slice(11, 13);
    minutes.value = value.slice(14, 16);
    hours.syncSelectionPicker();
    minutes.syncSelectionPicker();
    month = new Date(selected.slice(0, 7) + '-01T00:00:00Z');
    const initial = render();
    popup.showPopover();
    const anchor = button.getBoundingClientRect();
    const bounds = popup.getBoundingClientRect();
    const view = doc.defaultView;
    popup.style.left = Math.max(8, Math.min(anchor.right - bounds.width, view.innerWidth - bounds.width - 8)) + 'px';
    popup.style.top = (anchor.bottom + bounds.height + 8 <= view.innerHeight
      ? anchor.bottom + 4 : Math.max(8, anchor.top - bounds.height - 4)) + 'px';
    initial?.focus();
  };
  popup.addEventListener('toggle', event => button.setAttribute('aria-expanded', String(event.newState === 'open')));
  field.closest('dialog')?.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || !popup.matches(':popover-open')) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const timeMenu = popup.querySelector('.area-options:popover-open');
    if (timeMenu) {
      timeMenu.hidePopover();
      timeMenu.parentElement.querySelector('.area-trigger').focus();
    } else {
      popup.hidePopover();
      button.focus();
    }
  }, {capture:true});
  sync();
  return {sync, button};
}
