import {SETTINGS_TEXT as S,DIAGNOSTIC_TEXT as D} from './settings-text.js';
// Local presentation preferences only. HA owns board connections and credentials.
import {UI_LABELS} from './board-labels.js';
import {installTabNavigation} from './tab-theme.js';
import {integerStepper} from './integer-stepper.js';
import {PublishActionsPanel,ACTION_TEXT} from './publish-actions-panel.js';
import {HomeAssistantSettings} from './home-assistant-settings.js';
import {ProfilePanel,PROFILE_TEXT} from './profile-panel.js';
import {dialogChrome,savedFeedback} from './dialog-chrome.js';
import {installSettingsRefresh} from './recovery-refresh.js';
import {BoardSettingsPanel} from './board-settings-panel.js';
import {ApplicationCategorySettings} from './application-category-settings.js';
import {SettingsInformation} from './settings-information.js';
import {GatewayManagementPanel} from './gateway-management-panel.js';
import {SharedQuietHoursPanel} from './shared-quiet-hours-panel.js';
import {presentationSettings,presentationPreference,PREFERENCE_ERROR} from './presentation-settings.js';
export {DEFAULT_PRESENTATION,presentationSettings,presentationPreference} from './presentation-settings.js';

const APPLY_ERROR=S.settingsCouldNotBeAppliedReopenSettings;
const VESTAHOME_NAME=S.vestahome;

// Keep page identity outside the independently scrolling content, retaining the
// actual controls and their listeners rather than reconstructing page markup.
export function installSettingsHeaders(dialog){
  for(const section of dialog.querySelectorAll('.settings-body>section')){
    const heading=section.querySelector('.settings-section-heading,.settings-about-header'),subtitle=section.id==='settings-home-assistant'?null:section.querySelector('.settings-subtitle'),tabs=section.querySelector('.sharing-tabs,.ha-settings-tabs,.diagnostics-tabs');
    const header=document.createElement('div'),body=document.createElement('div');header.className='settings-page-header';body.className='settings-page-content';
    if(heading)header.append(heading);if(subtitle)header.append(subtitle);if(tabs)header.append(tabs);
    body.append(...section.childNodes);section.append(header,body);
  }
}

// Rehost existing controls, retaining listeners, live regions and native form ownership.
export function installSettingsFooter(dialog){
  const footer=document.createElement('div');footer.className='settings-footer';const pages=[];
  for(const name of ['boards','categories','scheduling','general','customization','diagnostics','home-assistant','vestahome','about']){
    const section=dialog.querySelector('#settings-'+name),page=document.createElement('div'),feedback=document.createElement('div'),actions=document.createElement('div');
    page.dataset.settingsFooterPage=name;page.className='settings-footer-page';page.hidden=true;
    feedback.className='settings-footer-feedback';actions.className='settings-footer-actions';page.append(feedback,actions);footer.append(page);pages.push(page);
    const move=(selector,target,root=section)=>{const node=root?.querySelector(selector);if(node)target.append(node);};
    const fields={boards:['[data-board-error]','[data-board-status]'],general:['[data-error]'],customization:['[data-customization-error]'],scheduling:['[data-quiet-feedback]'],'home-assistant':['[data-action-feedback]'],vestahome:['[data-gateway-error]']}[name]||[];
    for(const selector of fields)move(selector,feedback);
    if(name==='general')move(':scope > [data-status]',feedback,dialog);
    const form=section?.querySelector('form'),buttons=section?.querySelector('footer');
    if(form&&buttons){form.id='settings-'+name+'-form';for(const button of buttons.querySelectorAll('button'))if(button.type==='submit')button.setAttribute('form',form.id);actions.append(buttons);}
    if(name==='categories')for(const group of section.querySelectorAll('[data-category-footer]'))actions.append(group);
    if(name==='vestahome')move('[data-gateway-actions]',actions);
  }
  dialog.append(footer);
  return {show(name){for(const page of pages)page.hidden=page.dataset.settingsFooterPage!==name;}};
}

export class SettingsPanel {
  constructor(workspace){
    this.workspace=workspace;this.preference=presentationPreference();this.current=this.preference.read();
    this.button=workspace.shadowRoot.querySelector('[data-settings]');
    this.dialog=document.createElement('dialog');this.dialog.className='settings-panel';this.dialog.setAttribute('aria-label',UI_LABELS.Settings);
    this.dialog.innerHTML=`<h2>${UI_LABELS.Settings}</h2>
      <div class="settings-layout"><nav role="tablist" aria-label="Settings pages" aria-orientation="vertical">
        <button role="tab" id="settings-tab-boards" data-page="boards" aria-controls="settings-boards">${UI_LABELS.SettingsVestaboards}</button>
        <button role="tab" id="settings-tab-categories" data-page="categories" aria-controls="settings-categories">${UI_LABELS.LibraryCategoriesHeading}</button>
        <button role="tab" id="settings-tab-scheduling" data-page="scheduling" aria-controls="settings-scheduling">${S.scheduling}</button>
        <button role="tab" id="settings-tab-general" data-page="general" aria-controls="settings-general">${UI_LABELS.SettingsApplication}</button>
        <button role="tab" id="settings-tab-customization" data-page="customization" aria-controls="settings-customization">${PROFILE_TEXT.title}</button>
        <button role="tab" id="settings-tab-diagnostics" data-page="diagnostics" aria-controls="settings-diagnostics">${UI_LABELS.Diagnostics}</button>
        <hr class="settings-navigation-divider" role="presentation">
        <button role="tab" id="settings-tab-home-assistant" data-page="home-assistant" aria-controls="settings-home-assistant" class="settings-ha-tab">Home Assistant</button>
        <hr class="settings-navigation-divider" role="presentation">
        <button role="tab" id="settings-tab-vestahome" data-page="vestahome" aria-controls="settings-vestahome" class="settings-vestahome-tab">${VESTAHOME_NAME}</button>
        <hr class="settings-navigation-divider" role="presentation">
        <button role="tab" id="settings-tab-about" data-page="about" aria-controls="settings-about">${UI_LABELS.About}</button>
      </nav><div class="settings-body">
        <section id="settings-general" role="tabpanel" aria-labelledby="settings-tab-general"><div class="settings-section-heading"><h3>${UI_LABELS.SettingsApplication}</h3></div>
          <p class="settings-subtitle">${S.previewPreferencesHelp}</p>
          <form class="settings-application-controls"><div class="settings-application-options"><label class="settings-animation" title="Local to this browser profile. These preferences are not synchronized with WPF and never change physical-board transition settings."><input data-enabled type="checkbox">${UI_LABELS.UseFlapAnimationLabel}</label>
            <div class="settings-nested-controls"><label for="settings-animation-speed">${UI_LABELS.FlapAnimationSpeedLabel}</label>
            <span class="integer-stepper settings-speed"><input id="settings-animation-speed" data-speed type="number" inputmode="numeric" min="1" max="5" step="1" required aria-describedby="settings-animation-help">
              <span class="integer-stepper-buttons"><button type="button" data-speed-step="1" aria-label="Increase ${UI_LABELS.FlapAnimationSpeedLabel}">+</button><button type="button" data-speed-step="-1" aria-label="Decrease ${UI_LABELS.FlapAnimationSpeedLabel}">−</button></span>
            </span>
            <p id="settings-animation-help" class="settings-accessible-help">${S.help1IsSlowest5IsFastestTurning}</p></div></div>
            <p data-error class="error" role="alert"></p><footer><button type="button" data-cancel>${UI_LABELS.Cancel}</button><button data-save class="primary" type="submit">${UI_LABELS.Save}</button></footer>
          </form>
        </section>
        <section id="settings-customization" role="tabpanel" aria-labelledby="settings-tab-customization" hidden><div class="settings-section-heading"><h3>${PROFILE_TEXT.title}</h3></div><div data-customization></div></section>
        <section id="settings-categories" role="tabpanel" aria-labelledby="settings-tab-categories" hidden><div class="settings-section-heading"><h3>${UI_LABELS.LibraryCategoriesHeading}</h3><div data-category-toolbar></div></div><div data-category-settings></div></section>
        <section id="settings-diagnostics" role="tabpanel" aria-labelledby="settings-tab-diagnostics" hidden><div class="settings-section-heading"><h3>${UI_LABELS.DiagnosticsHeading}</h3></div>
          <p class="settings-subtitle">${S.readOnlyStatusFromThisFrontendSession}</p>
          <div class="library-tabs diagnostics-tabs">
            <button type="button" data-diagnostics-tab="connection">${D.connectionTab}</button>
            <button type="button" data-diagnostics-tab="activity">${D.activityTab}</button>
            <button type="button" data-diagnostics-tab="library">${D.library}</button>
            <button type="button" data-diagnostics-tab="data" hidden>${D.dataTab}</button>
            <button type="button" data-diagnostics-tab="schema" hidden>${D.schemaTab}</button>
          </div>
          <div class="settings-diagnostics-content">
            <div data-diagnostics-panel="connection" hidden>
              <div class="diagnostics-toolbar"><button type="button" data-diagnostics-session-refresh>${UI_LABELS.DiagnosticsRefresh}</button></div>
              <dl data-diagnostics-connection class="settings-details"></dl>
              <a href="/config/integrations/integration/vestahome">${S.manageIntegrationInHomeAssistant}</a>
            </div>
            <div data-diagnostics-panel="activity" hidden>
              <div class="diagnostics-toolbar"><button type="button" data-diagnostics-session-refresh>${UI_LABELS.DiagnosticsRefresh}</button></div>
              <dl data-diagnostics-activity class="settings-details"></dl>
            </div>
            <div data-diagnostics-panel="library" hidden>
              <div class="diagnostics-toolbar"><button type="button" data-diagnostics-refresh>${UI_LABELS.DiagnosticsRefresh}</button></div>
              <dl data-diagnostics-rows class="settings-details"></dl><p data-diagnostics-status role="status"></p>
            </div>
            <div class="diagnostics-toolbar" data-storage-toolbar hidden><p data-diagnostics-captured role="status"></p><button type="button" data-diagnostics-data-refresh>${UI_LABELS.DiagnosticsRefresh}</button></div>
            <div data-diagnostics-panel="data" hidden>
              <div class="diagnostics-capacity"><h4>${D.attributionCapacity}</h4><p>${D.attributionHelp}</p>
                <div class="diagnostics-capacity-counts"><p data-diagnostics-capacity></p><p data-diagnostics-remaining></p></div>
                <meter data-diagnostics-meter aria-label="${D.attributionCapacity}" hidden></meter>
              </div>
              <div class="diagnostics-tables">
                <section><h4>${D.diskUsage}</h4><table class="diagnostics-table"><tbody data-diagnostics-stores></tbody><tfoot data-diagnostics-total></tfoot></table></section>
                <section><h4>${D.libraryRecords}</h4><table class="diagnostics-table"><thead><tr><th scope="col">${D.recordType}</th><th scope="col">${D.activeRecords}</th><th scope="col">${D.recoverableRecords}</th></tr></thead><tbody data-diagnostics-records></tbody></table></section>
              </div>
            </div>
            <div data-diagnostics-panel="schema" hidden>
              <table class="diagnostics-table"><thead><tr><th scope="col">${D.database}</th><th scope="col">${D.schemaVersion}</th></tr></thead><tbody data-diagnostics-schema></tbody></table>
            </div>
          </div>
        </section>
        <section id="settings-about" role="tabpanel" aria-labelledby="settings-tab-about" hidden><div class="settings-about-content"><div class="settings-about-header"><div class="board settings-about-board" data-about-board role="img" aria-label="ABOUT"></div><p>${S.composeAndPreviewVestaboardMessagesInHome}</p></div><hr class="settings-about-divider">
          <dl data-about-info class="settings-details"></dl><div data-about-links class="settings-links"></div><p data-about-disclaimer></p></div>
        </section>
        <section id="settings-boards" role="tabpanel" aria-labelledby="settings-tab-boards" hidden><div class="settings-section-heading"><h3>${UI_LABELS.SettingsVestaboards}</h3><button type="button" data-board-add>${S.addBoard}</button></div><div data-board-settings></div>
          <p class="settings-accessible-help">${S.automaticReadsUseHomeAssistantListenersWith}</p>
        </section>
        <section id="settings-scheduling" role="tabpanel" aria-labelledby="settings-tab-scheduling" hidden><div class="settings-section-heading"><h3>${S.scheduling}</h3></div><div data-shared-quiet></div></section>
        <section id="settings-home-assistant" role="tabpanel" aria-labelledby="settings-tab-home-assistant" hidden><div class="settings-section-heading"><h3>Home Assistant</h3></div><p class="settings-subtitle">${ACTION_TEXT.help}</p><hr class="settings-section-divider"><div data-publish-actions></div></section>
        <section id="settings-vestahome" role="tabpanel" aria-labelledby="settings-tab-vestahome" hidden><div class="settings-section-heading"><h3>${VESTAHOME_NAME}</h3></div><div data-gateway-management></div></section>
      </div></div><p data-status role="status"></p><button data-close hidden>${UI_LABELS.Close}</button>`;
    workspace.shadowRoot.append(this.dialog);this.boards=new BoardSettingsPanel(this);this.categories=new ApplicationCategorySettings(this);this.information=new SettingsInformation(this);this.gateway=new GatewayManagementPanel(this);this.quiet=new SharedQuietHoursPanel(this);this.actions=new PublishActionsPanel(this);this.button.onclick=()=>this.open();
    this.homeAssistant=new HomeAssistantSettings(this);
    this.q('[data-close]').onclick=()=>this.dialog.close();this.q('[data-cancel]').onclick=()=>this.dialog.close();
    this.q('form').onsubmit=event=>{event.preventDefault();this.save();};
    this.q('form').oninput=()=>{this.clearFeedback();this.syncEnabled();};
    integerStepper(this.q('[data-speed]'),{buttons:[...this.dialog.querySelectorAll('[data-speed-step]')]});
    for(const button of this.dialog.querySelectorAll('[data-page]'))button.onclick=()=>this.page(button.dataset.page);
    this.tabNavigation=installTabNavigation(this.dialog.querySelector('nav'),'[data-page]',tab=>tab.dataset.page===this.pageName,'Settings pages',tab=>this.q('#settings-'+tab.dataset.page),{orientation:'vertical'});
    this.dialog.oncancel=event=>{event.preventDefault();this.dialog.close();};this.dialog.onclose=()=>{if(this.dialog.open)return;this.homeAssistant.close();this.actions.close();this.boards.close();this.categories.close();this.information.close();this.gateway.close();this.quiet.close();this.clearFeedback();this.q('[data-speed]').value='';this.q('[data-enabled]').checked=this.current.animationEnabled;if(workspace.isConnected)this.button.focus();};
    this.profile=new ProfilePanel(this);dialogChrome(this.dialog);this.footer=installSettingsFooter(this.dialog);this.q('[data-speed]').title=this.q('#settings-animation-help').textContent;this.apply(this.current);installSettingsHeaders(this.dialog);this.installRefreshPresentation();this.homeAssistant.attachFooter();
  }
  installRefreshPresentation(){
    const setup=(name,owner,action,needed,host=this.q(`[data-settings-footer-page="${name}"] .settings-footer-actions`))=>{
      if(!action||!host)return;owner.readRetry=installSettingsRefresh(action,host,needed);
    };
    const boards=this.boards;setup('boards',boards,boards.q('[data-board-refresh]'),()=>boards.client.uncertain||Boolean(boards.snapshot?.recovery)||!boards.snapshot&&Boolean(boards.q('[data-board-error]').textContent));
    for(const row of this.categories.sections.values()){const panel=row.panel;setup('categories',panel,panel.q('[data-category-refresh]'),()=>panel.client.unresolved||!panel.page&&Boolean(panel.q('[data-category-error]').textContent),row.footer);}
    const quiet=this.quiet;setup('scheduling',quiet,quiet.refreshButton,()=>Boolean(quiet.client.pending)||quiet.feedback.classList.contains('error'));
    const actions=this.actions;setup('home-assistant',actions,actions.refresh,()=>!actions.current&&actions.feedback.classList.contains('error'));
    const gateway=this.gateway;setup('vestahome',gateway,gateway.q('[data-gateway-refresh]'),()=>gateway.unresolved||gateway.computers?.loadFailed||gateway.computers?.roles?.needsReadRetry||!gateway.state&&Boolean(gateway.q('[data-gateway-error]').textContent));
  }
  q(selector){return this.dialog.querySelector(selector);}
  page(name){
    if(this.pageName==='home-assistant'&&name!=='home-assistant')this.homeAssistant?.close();
    if(this.pageName==='scheduling'&&name!=='scheduling')this.quiet?.close();
    if(this.pageName==='categories'&&name!=='categories')this.categories?.close();
    if(this.pageName==='diagnostics'&&name!=='diagnostics')this.information?.close();
    if(this.pageName==='vestahome'&&name!=='vestahome')this.gateway?.close();
    const changed=this.pageName!==name;if(changed&&this.pageName==='home-assistant')this.actions?.close();this.pageName=name;this.footer?.show(name);
    for(const button of this.dialog.querySelectorAll('[data-page]')){const active=button.dataset.page===name;button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;this.q('#settings-'+button.dataset.page).hidden=!active;}
    this.tabNavigation?.sync();
    if(changed){const body=this.q('.settings-body');if(body)body.scrollTop=0;const content=this.q('#settings-'+name)?.querySelector?.('.settings-page-content');if(content)content.scrollTop=0;}
    if(changed&&this.dialog.open){if(name==='boards')this.boards?.open();if(name==='customization')this.profile?.open();if(name==='scheduling')this.quiet?.open();if(name==='home-assistant'){if(this.homeAssistant)this.homeAssistant.open();else this.actions?.open();}if(name==='categories')this.categories?.open();if(name==='diagnostics')this.information?.show();if(name==='vestahome')this.gateway?.open();}
  }
  openNoteBoard(){
    if(!this.workspace.isConnected||this.workspace.hass?.user?.is_admin!==true)return;
    this.open('boards');
    return this.boards.focusNoteCard();
  }
  async openAddBoard(){
    this.open('boards');
    const read=this.boards.readWork;
    await read;
    if(this.dialog.open&&this.pageName==='boards'&&this.boards.readWork===read)
      this.boards.q('[data-board-add]').click();
  }
  open(requested='boards'){const page=requested==='vestahome'?'vestahome':'boards';if(this.dialog.open){this.page(page);return;}this.clearFeedback();this.q('[data-enabled]').checked=this.current.animationEnabled;this.q('[data-speed]').value=String(this.current.animationSpeed);this.syncEnabled();this.page(page);this.dialog.showModal();this.q(`[data-page="${page}"]`).focus();if(page==='vestahome')this.gateway.open();else this.boards.open();}
  syncEnabled(){const disabled=!this.q('[data-enabled]').checked;this.q('[data-speed]').disabled=disabled;for(const button of this.dialog.querySelectorAll('[data-speed-step]'))button.disabled=disabled;}
  apply(value){
    const previous=this.current,workspace=this.workspace;
    workspace.stopPreview?.();workspace.stopCurrentMotion();
    const render=preferences=>{workspace.setAttribute('preview-style',preferences.previewStyle||'realistic');workspace.animationSpeed=preferences.animationSpeed;workspace.animationEnabled=preferences.animationEnabled;workspace.legacyFinish=preferences.finish;if(workspace.applyBoardAppearance)workspace.applyBoardAppearance();else workspace.setAttribute('finish',preferences.finish);workspace.startCurrentMotion();workspace.update();workspace.renderPreview?.();};
    try{render(value);this.current=value;}
    catch(error){try{render(previous);}catch{/* Keep the last committed preference even if rendering cannot recover. */}this.current=previous;throw error;}
  }
  clearFeedback(){this.q('[data-error]').textContent='';this.q('[data-status]').textContent='';}
  save(){
    this.clearFeedback();let value;
    try{value=presentationSettings({...this.current,animationEnabled:this.q('[data-enabled]').checked,animationSpeed:Number(this.q('[data-speed]').value)});}
    catch{this.q('[data-error]').textContent=PREFERENCE_ERROR;return;}
    try{this.apply(value);const stored=this.preference.write(value);this.q('[data-status]').textContent=stored?'':S.appliedForThisSessionOnlyBrowserStorage;if(stored)savedFeedback(this.q('[data-save]'));}
    catch{this.q('[data-error]').textContent=APPLY_ERROR;}
  }
  close(){this.dialog.close();}
  disconnect(){this.homeAssistant.close();this.profile.disconnect();this.boards.close();this.categories.close();this.information.close();this.gateway.close();this.actions.close();this.quiet.close();this.dialog.close();}
}
