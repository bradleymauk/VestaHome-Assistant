// Local presentation preferences only. HA owns board connections and credentials.
import {UI_LABELS} from './shared-labels.js';
import {dialogChrome} from './dialog-chrome.js';
import {BoardSettingsPanel} from './board-settings-panel.js';
import {CategorySettingsPanel} from './category-settings-panel.js';
import {SettingsInformation} from './settings-information.js';
import {presentationSettings,presentationPreference,PREFERENCE_ERROR} from './presentation-settings.js';
export {DEFAULT_PRESENTATION,presentationSettings,presentationPreference} from './presentation-settings.js';

const APPLY_ERROR='Settings could not be applied. Reopen Settings and try again.';
export class SettingsPanel {
  constructor(workspace){
    this.workspace=workspace;this.preference=presentationPreference();this.current=this.preference.read();
    this.button=workspace.shadowRoot.querySelector('[data-settings]');
    this.dialog=document.createElement('dialog');this.dialog.className='settings-panel';this.dialog.setAttribute('aria-label',UI_LABELS.Settings);
    this.dialog.innerHTML=`<h2>${UI_LABELS.Settings}</h2><p>${UI_LABELS.SettingsDescription}</p>
      <div class="settings-layout"><nav role="tablist" aria-label="Settings pages" aria-orientation="vertical">
        <button role="tab" id="settings-tab-boards" data-page="boards" aria-controls="settings-boards">${UI_LABELS.Boards}</button>
        <button role="tab" id="settings-tab-categories" data-page="categories" aria-controls="settings-categories">${UI_LABELS.LibraryCategoriesHeading}</button>
        <button role="tab" id="settings-tab-general" data-page="general" aria-controls="settings-general">${UI_LABELS.SettingsApplication}</button>
        <button role="tab" id="settings-tab-diagnostics" data-page="diagnostics" aria-controls="settings-diagnostics">${UI_LABELS.Diagnostics}</button>
        <button role="tab" id="settings-tab-about" data-page="about" aria-controls="settings-about">${UI_LABELS.About}</button>
        <button role="tab" id="settings-tab-scheduling" data-page="scheduling" aria-controls="settings-scheduling">Scheduling</button>
      </nav><div class="settings-body">
        <section id="settings-general" role="tabpanel" aria-labelledby="settings-tab-general"><h3>${UI_LABELS.SettingsApplication}</h3>
          <p>Local to this browser profile. These preferences are not synchronized with WPF and never change physical-board transition settings.</p>
          <form><label class="settings-animation"><input data-enabled type="checkbox">${UI_LABELS.UseFlapAnimationLabel}</label>
            <label for="settings-animation-speed">${UI_LABELS.FlapAnimationSpeedLabel}</label>
            <span class="integer-stepper settings-speed"><input id="settings-animation-speed" data-speed type="number" inputmode="numeric" min="1" max="5" step="1" required aria-describedby="settings-animation-help">
              <span class="integer-stepper-buttons"><button type="button" data-speed-step="1" aria-label="Increase ${UI_LABELS.FlapAnimationSpeedLabel}">▲</button><button type="button" data-speed-step="-1" aria-label="Decrease ${UI_LABELS.FlapAnimationSpeedLabel}">▼</button></span>
            </span>
            <p id="settings-animation-help">1 is slowest; 5 is fastest. Turning flap animation off keeps transition preview available without cycling through intermediate tiles. Automatic Live board animations respect reduced-motion preferences. Explicit Preview remains available.</p>
            <p>Board appearance belongs to each board, not Application settings.</p>
            <p data-error class="error" role="alert"></p><footer><button type="button" data-cancel>${UI_LABELS.Cancel}</button><button class="primary" type="submit">${UI_LABELS.Save}</button></footer>
          </form>
        </section>
        <section id="settings-categories" role="tabpanel" aria-labelledby="settings-tab-categories" hidden><h3>${UI_LABELS.LibraryCategoriesHeading}</h3><div data-category-settings></div></section>
        <section id="settings-diagnostics" role="tabpanel" aria-labelledby="settings-tab-diagnostics" hidden><h3>${UI_LABELS.DiagnosticsHeading}</h3>
          <p>Read-only status from this frontend session and the HA-owned Library. No messages, drafts, board names, addresses, keys, raw errors or log files are displayed or exported. Refresh does not read or publish to a physical board.</p>
          <dl data-diagnostics-rows class="settings-details"></dl><button data-diagnostics-refresh>${UI_LABELS.DiagnosticsRefresh}</button><p data-diagnostics-status role="status"></p>
          <a href="/config/integrations/integration/vestahome">Manage integration in Home Assistant</a>
        </section>
        <section id="settings-about" role="tabpanel" aria-labelledby="settings-tab-about" hidden><h3>${UI_LABELS.About}</h3><p>Compose and preview Vestaboard messages in Home Assistant.</p>
          <dl data-about-info class="settings-details"></dl><div data-about-links class="settings-links"></div><p data-about-disclaimer></p>
        </section>
        <section id="settings-boards" role="tabpanel" aria-labelledby="settings-tab-boards" hidden><h3>${UI_LABELS.Boards}</h3><div data-board-settings></div>
          <p>Home Assistant owns board setup, names, connection verification and credentials. No credentials are displayed or copied here.</p>
          <a href="/config/integrations/integration/vestahome">Manage boards in Home Assistant</a>
          <p>Automatic reads use Home Assistant listeners with a 30-minute interval. Use the board entry’s Enable polling system option to turn automatic reads on or off. Manual Refresh and post-publish verification remain available. Playground has no polling. A custom polling interval is not exposed here.</p>
        </section>
        <section id="settings-scheduling" role="tabpanel" aria-labelledby="settings-tab-scheduling" hidden><h3>Scheduling</h3><p>Scheduling and quiet-hours settings will be revisited. Existing schedules are unchanged. Review them in Schedule / History; opening Settings does not publish or schedule anything.</p></section>
      </div></div><p data-status role="status"></p><button data-close hidden>${UI_LABELS.Close}</button>`;
    workspace.shadowRoot.append(this.dialog);this.boards=new BoardSettingsPanel(this);this.categories=new CategorySettingsPanel(this);this.information=new SettingsInformation(this);this.button.onclick=()=>this.open();
    this.q('[data-close]').onclick=()=>this.dialog.close();this.q('[data-cancel]').onclick=()=>this.dialog.close();
    this.q('form').onsubmit=event=>{event.preventDefault();this.save();};
    this.q('form').oninput=()=>{this.clearFeedback();this.syncEnabled();};
    for(const button of this.dialog.querySelectorAll('[data-speed-step]'))button.onclick=()=>{const input=this.q('[data-speed]');if(input.disabled)return;input.stepUp(Number(button.dataset.speedStep));this.clearFeedback();};
    for(const button of this.dialog.querySelectorAll('[data-page]')){button.onclick=()=>this.page(button.dataset.page);button.onkeydown=event=>this.navigate(event,button);}
    this.dialog.oncancel=event=>{event.preventDefault();this.dialog.close();};this.dialog.onclose=()=>{this.boards.close();this.categories.close();this.information.close();this.clearFeedback();this.q('[data-speed]').value='';this.q('[data-enabled]').checked=this.current.animationEnabled;if(workspace.isConnected)this.button.focus();};
    dialogChrome(this.dialog);this.apply(this.current);
  }
  q(selector){return this.dialog.querySelector(selector);}
  page(name){if(this.pageName==='categories'&&name!=='categories')this.categories?.close();if(this.pageName==='diagnostics'&&name!=='diagnostics')this.information?.close();const changed=this.pageName!==name;this.pageName=name;for(const button of this.dialog.querySelectorAll('[data-page]')){const active=button.dataset.page===name;button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;this.q('#settings-'+button.dataset.page).hidden=!active;}if(changed&&this.dialog.open){if(name==='categories')this.categories?.open();if(name==='diagnostics')this.information?.open();}}
  navigate(event,button){const pages=[...this.dialog.querySelectorAll('[data-page]')].map(tab=>tab.dataset.page),index=pages.indexOf(button.dataset.page);const next=event.key==='Home'?0:event.key==='End'?pages.length-1:event.key==='ArrowDown'||event.key==='ArrowRight'?(index+1)%pages.length:event.key==='ArrowUp'||event.key==='ArrowLeft'?(index+pages.length-1)%pages.length:-1;if(next<0)return;event.preventDefault();this.page(pages[next]);this.q(`[data-page="${pages[next]}"]`).focus();}
  open(){if(this.dialog.open)return;this.clearFeedback();this.q('[data-enabled]').checked=this.current.animationEnabled;this.q('[data-speed]').value=String(this.current.animationSpeed);this.syncEnabled();this.page('boards');this.dialog.showModal();this.q('[data-page="boards"]').focus();this.boards.open();}
  syncEnabled(){const disabled=!this.q('[data-enabled]').checked;this.q('[data-speed]').disabled=disabled;for(const button of this.dialog.querySelectorAll('[data-speed-step]'))button.disabled=disabled;}
  apply(value){
    const previous=this.current,workspace=this.workspace;
    workspace.stopPreview?.();workspace.stopCurrentMotion();
    const render=preferences=>{workspace.animationSpeed=preferences.animationSpeed;workspace.animationEnabled=preferences.animationEnabled;workspace.legacyFinish=preferences.finish;if(workspace.applyBoardAppearance)workspace.applyBoardAppearance();else workspace.setAttribute('finish',preferences.finish);workspace.startCurrentMotion();workspace.update();workspace.renderPreview?.();};
    try{render(value);this.current=value;}
    catch(error){try{render(previous);}catch{/* Keep the last committed preference even if rendering cannot recover. */}this.current=previous;throw error;}
  }
  clearFeedback(){this.q('[data-error]').textContent='';this.q('[data-status]').textContent='';}
  save(){
    this.clearFeedback();let value;
    try{value=presentationSettings({...this.current,animationEnabled:this.q('[data-enabled]').checked,animationSpeed:Number(this.q('[data-speed]').value)});}
    catch{this.q('[data-error]').textContent=PREFERENCE_ERROR;return;}
    try{this.apply(value);const stored=this.preference.write(value);this.q('[data-status]').textContent=stored?'Saved in this browser profile. Board content and physical settings are unchanged.':'Applied for this session only. Browser storage is unavailable; these preferences will not survive reload.';}
    catch{this.q('[data-error]').textContent=APPLY_ERROR;}
  }
  close(){this.dialog.close();}
  disconnect(){this.boards.close();this.categories.close();this.information.close();this.dialog.close();}
}
