// Local presentation preferences only. HA owns board connections and credentials.
import {UI_LABELS} from './shared-labels.js';
import {dialogChrome} from './dialog-chrome.js';

const KEY='vestahome.presentation.v1';
const PREFERENCE_ERROR='Choose Black or White and an animation speed from 25 to 400 percent.';
const APPLY_ERROR='Settings could not be applied. Reopen Settings and try again.';
export const DEFAULT_PRESENTATION=Object.freeze({version:1,finish:'Black',animationSpeed:100});
export function presentationSettings(value){
  if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).sort().join(',')!=='animationSpeed,finish,version'||value.version!==1||!['Black','White'].includes(value.finish)||!Number.isInteger(value.animationSpeed)||value.animationSpeed<25||value.animationSpeed>400)throw new Error(PREFERENCE_ERROR);
  return Object.freeze({...value});
}
export function presentationPreference(storage=()=>globalThis.window?.localStorage){
  return {
    read(){try{const raw=storage()?.getItem(KEY);if(typeof raw==='string'&&raw.length<=256)return presentationSettings(JSON.parse(raw));}catch{/* Invalid or denied storage never blocks the editor. */}return DEFAULT_PRESENTATION;},
    write(value){const admitted=presentationSettings(value);try{const owner=storage();if(!owner)return false;owner.setItem(KEY,JSON.stringify(admitted));return true;}catch{return false;}}
  };
}
export class SettingsPanel {
  constructor(workspace){
    this.workspace=workspace;this.preference=presentationPreference();this.current=this.preference.read();
    this.button=workspace.shadowRoot.querySelector('[data-settings]');
    this.dialog=document.createElement('dialog');this.dialog.className='settings-panel';this.dialog.setAttribute('aria-label',UI_LABELS.Settings);
    this.dialog.innerHTML=`<h2>${UI_LABELS.Settings}</h2><p>${UI_LABELS.SettingsDescription}</p><div class="settings-layout"><nav role="tablist" aria-label="Settings pages" aria-orientation="vertical"><button role="tab" id="settings-tab-general" data-page="general" aria-controls="settings-general">${UI_LABELS.SettingsApplication}</button><button role="tab" id="settings-tab-boards" data-page="boards" aria-controls="settings-boards">${UI_LABELS.Boards}</button><button role="tab" id="settings-tab-scheduling" data-page="scheduling" aria-controls="settings-scheduling">Scheduling</button></nav><div class="settings-body"><section id="settings-general" role="tabpanel" aria-labelledby="settings-tab-general"><h3>${UI_LABELS.SettingsApplication}</h3><p>Local to this browser profile. These preferences are not synchronized with WPF and never change physical-board transition settings.</p><form><label>${UI_LABELS.BoardAppearanceLabel}<select data-finish><option value="Black">${UI_LABELS.ColorBlack}</option><option value="White">${UI_LABELS.ColorWhite}</option></select></label><label>Animation speed (%)<input data-speed type="number" inputmode="numeric" min="25" max="400" step="1" required></label><p>100% retains the current preview pace. Higher values animate faster. Automatic Live board animations respect reduced-motion preferences. Explicit Preview remains available.</p><p data-error class="error" role="alert"></p><footer><button type="button" data-cancel>${UI_LABELS.Cancel}</button><button class="primary" type="submit">${UI_LABELS.Save}</button></footer></form></section><section id="settings-boards" role="tabpanel" aria-labelledby="settings-tab-boards" hidden><h3>${UI_LABELS.Boards}</h3><div data-boards></div><p>Home Assistant owns board setup, names, connection verification and credentials. No credentials are displayed or copied here.</p><a href="/config/integrations/integration/vestahome">Manage boards in Home Assistant</a><p>Automatic reads use Home Assistant listeners with a 30-minute interval. Use the board entry’s Enable polling system option to turn automatic reads on or off. Manual Refresh and post-publish verification remain available. Playground has no polling. A custom polling interval is not exposed here.</p></section><section id="settings-scheduling" role="tabpanel" aria-labelledby="settings-tab-scheduling" hidden><h3>Scheduling</h3><p>Scheduling and quiet-hours settings will be revisited. Existing schedules are unchanged. Review them in Schedule / History; opening Settings does not publish or schedule anything.</p></section></div></div><p data-status role="status"></p><button data-close hidden>${UI_LABELS.Close}</button>`;
    workspace.shadowRoot.append(this.dialog);this.button.onclick=()=>this.open();
    this.q('[data-close]').onclick=()=>this.dialog.close();this.q('[data-cancel]').onclick=()=>this.dialog.close();
    this.q('form').onsubmit=event=>{event.preventDefault();this.save();};
    this.q('form').oninput=()=>this.clearFeedback();
    for(const button of this.dialog.querySelectorAll('[data-page]')){button.onclick=()=>this.page(button.dataset.page);button.onkeydown=event=>this.navigate(event,button);}
    this.dialog.oncancel=event=>{event.preventDefault();this.dialog.close();};this.dialog.onclose=()=>{this.q('[data-error]').textContent='';this.q('[data-status]').textContent='';this.q('[data-speed]').value='';this.q('[data-boards]').replaceChildren();if(workspace.isConnected)this.button.focus();};
    dialogChrome(this.dialog);this.apply(this.current);
  }
  q(selector){return this.dialog.querySelector(selector);}
  page(name){for(const button of this.dialog.querySelectorAll('[data-page]')){const active=button.dataset.page===name;button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;this.q('#settings-'+button.dataset.page).hidden=!active;}}
  navigate(event,button){const pages=['general','boards','scheduling'],index=pages.indexOf(button.dataset.page);const next=event.key==='Home'?0:event.key==='End'?2:event.key==='ArrowDown'||event.key==='ArrowRight'?(index+1)%3:event.key==='ArrowUp'||event.key==='ArrowLeft'?(index+2)%3:-1;if(next<0)return;event.preventDefault();this.page(pages[next]);this.q(`[data-page="${pages[next]}"]`).focus();}
  open(){if(this.dialog.open)return;this.q('[data-finish]').value=this.current.finish;this.q('[data-speed]').value=String(this.current.animationSpeed);const rows=this.workspace.capabilities?.boards||[];this.q('[data-boards]').replaceChildren(...rows.map(board=>{const row=document.createElement('p');row.textContent=board.name;return row;}));this.page('general');this.dialog.showModal();this.q('[data-page="general"]').focus();}
  apply(value){this.workspace.stopPreview?.();this.workspace.stopCurrentMotion();this.current=value;this.workspace.animationSpeed=value.animationSpeed;this.workspace.setAttribute('finish',value.finish);this.workspace.startCurrentMotion();this.workspace.update();this.workspace.renderPreview?.();}
  clearFeedback(){this.q('[data-error]').textContent='';this.q('[data-status]').textContent='';}
  save(){
    this.clearFeedback();let value;
    try{value=presentationSettings({version:1,finish:this.q('[data-finish]').value,animationSpeed:Number(this.q('[data-speed]').value)});}
    catch{this.q('[data-error]').textContent=PREFERENCE_ERROR;return;}
    try{this.apply(value);const stored=this.preference.write(value);this.q('[data-status]').textContent=stored?'Saved in this browser profile. Board content and physical settings are unchanged.':'Applied for this session only. Browser storage is unavailable; these preferences will not survive reload.';}
    catch{this.q('[data-error]').textContent=APPLY_ERROR;}
  }
  close(){this.dialog.close();}
}
