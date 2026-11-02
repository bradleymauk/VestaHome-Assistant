import {UI_LABELS} from './board-labels.js';

// Both composers borrow the existing schedule editor and their owning publish
// action. This component owns presentation only, never a permit or execution.
export function publicationControls({now='data-now',schedule='data-schedule',send='data-send',help='data-schedule-help'}={}){
  return `<div><div class="publish-mode" aria-label="Publish mode"><button type="button" ${now} aria-pressed="true">${UI_LABELS.PublishNowOption}</button><button type="button" ${schedule}>${UI_LABELS.PublishScheduledOption}</button></div><small class="muted" ${help}>Schedules run on Home Assistant.</small></div><div class="publish-actions"><button type="button" ${send} class="primary">${UI_LABELS.PublishNow}</button></div>`;
}
