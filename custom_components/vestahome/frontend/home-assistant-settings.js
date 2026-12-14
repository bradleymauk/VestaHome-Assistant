import {HA_SETTINGS_TEXT as T,TRIGGER_COPY_TEXT as C,ACTIVITY_TOOLTIP_TEXT as A,CALENDAR_SETTINGS_TEXT,ACTIVITY_ROWS,AUTOMATION_EVENTS} from './home-assistant-settings-text.js';
import {discoverAutomations,settingsReply} from './automation-discovery.js';
import {boardDisplayName,visibleConfiguredTargets} from './board-identity.js';
import {themedTooltip} from './themed-tooltip.js';
import {savedFeedback} from './dialog-chrome.js';
import {LIBRARY_EXPANDER_ICON,LIBRARY_COPY_ICON} from './library-icons.js';
import {writeCopy} from './editor.js';
import {installTabNavigation} from './tab-theme.js';
import {externalLink} from './external-link.js';
import {VIRTUAL_NOTE_WORKSPACE_TARGET_ID,noteBoardIdentity} from './note-board-settings.js';

const node=(tag,text)=>{const value=document.createElement(tag);if(text!==undefined)value.textContent=text;return value;};
const expanderSummary=label=>{const summary=node('summary');summary.className='settings-expander-summary';summary.innerHTML=LIBRARY_EXPANDER_ICON;summary.append(node('span',label));return summary;};
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join(',')===[...keys].sort().join(',');
const preferenceKeys=ACTIVITY_ROWS.map(([key])=>key);
export const TRIGGER_EXAMPLE='triggers:\n  - trigger: event\n    event_type: vestahome_published\n    event_data:\n      entry_id: YOUR_BOARD_ENTRY_ID';
export function triggerCodeBlock(copyText= text=>writeCopy(text,globalThis.navigator?.clipboard,globalThis.isSecureContext),current=()=>true){
  let request=0;
  const box=node('div');box.className='ha-trigger-code';const pre=node('pre',TRIGGER_EXAMPLE),copy=node('button'),manual=node('textarea'),notice=node('p');
  copy.type='button';copy.className='ha-trigger-code-copy';copy.setAttribute('aria-label',C.label);copy.innerHTML=LIBRARY_COPY_ICON;themedTooltip(copy,node('span',C.label));
  manual.value=TRIGGER_EXAMPLE;manual.readOnly=true;manual.rows=6;manual.wrap='off';manual.hidden=true;manual.setAttribute('aria-label',C.label);notice.className='ha-trigger-copy-notice';notice.setAttribute('role','status');
  copy.onclick=async()=>{const captured=current(),operation=++request;if(!captured)return;let copied=false;try{copied=await copyText(TRIGGER_EXAMPLE);}catch{/* Browser clipboard refusal uses the same explicit manual copy path. */}if(current()!==captured||operation!==request||!box.isConnected)return;if(copied){manual.hidden=true;pre.hidden=false;notice.textContent='';void savedFeedback(copy,{label:C.copied});}else{pre.hidden=true;manual.hidden=false;manual.focus();manual.select();notice.textContent=C.manual;}};
  box.append(copy,pre,manual,notice);return box;
}
const validPreferences=value=>exact(value,preferenceKeys)&&preferenceKeys.every(key=>typeof value[key]==='boolean');
export function activitySnapshot(value){
  if(!exact(value,['version','defaults','boards'])||value.version!==1||!validPreferences(value.defaults)||!Array.isArray(value.boards)||value.boards.length>256)throw new Error(T.error);
  const seen=new Set();
  for(const row of value.boards){if(!exact(row,['entry_id','baseline','preferences'])||typeof row.entry_id!=='string'||!row.entry_id||seen.has(row.entry_id)||typeof row.baseline!=='string'||!/^[a-f0-9]{64}$/.test(row.baseline)||!validPreferences(row.preferences))throw new Error(T.error);seen.add(row.entry_id);}
  return structuredClone(value);
}

export function automationStatus(state){
  const enabled=state==='on',disabled=state==='off',label=enabled?T.enabled:disabled?T.disabled:T.unknown;
  const badge=node('span'),icon=node('ha-icon');badge.className='automation-enabled-glyph';badge.dataset.state=enabled?'enabled':disabled?'disabled':'unknown';badge.setAttribute('aria-label',label);badge.tabIndex=0;
  icon.setAttribute('icon',enabled?'mdi:check-circle-outline':disabled?'mdi:minus-circle-outline':'mdi:help-circle-outline');icon.setAttribute('aria-hidden','true');badge.append(icon);themedTooltip(badge,node('span',label));return badge;
}

export class HomeAssistantSettings{
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.epoch=0;this.name='scripts';this.dirty=new Map();this.value=null;this.busy=false;
    this.section=settings.q('#settings-home-assistant');const actions=settings.actions;
    const tabs=node('div');tabs.className='library-tabs ha-settings-tabs';tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label','Home Assistant settings');this.tabs=tabs;this.panels=new Map();
    const scripts=node('div');scripts.className='ha-settings-page';scripts.dataset.haPage='scripts';
    for(const selector of ['.settings-subtitle','.settings-section-divider','[data-publish-actions]']){const child=this.section.querySelector(selector);if(child)scripts.append(child);}
    this.panels.set('scripts',scripts);
    for(const [name,title] of [['scripts',T.scripts],['automation',T.automation],['activities',T.activities],['calendars',CALENDAR_SETTINGS_TEXT.tab]]){
      const button=node('button',title);button.type='button';button.id='ha-settings-tab-'+name;button.dataset.haTab=name;button.setAttribute('role','tab');button.setAttribute('aria-controls','ha-settings-page-'+name);button.onclick=()=>this.select(name);tabs.append(button);
      const panel=this.panels.get(name)||node('div');panel.id='ha-settings-page-'+name;panel.className='ha-settings-page';panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby',button.id);panel.hidden=name!=='scripts';this.panels.set(name,panel);
    }
    this.section.append(tabs,...this.panels.values());this.buildAutomation();this.buildActivities();this.buildCalendars();this.actions=actions;
    this.tabNavigation=installTabNavigation(tabs,'[data-ha-tab]',tab=>tab.dataset.haTab===this.name,'Home Assistant settings',tab=>this.panels.get(tab.dataset.haTab));
  }
  attachFooter(){
    const host=this.settings.q('[data-settings-footer-page="home-assistant"] .settings-footer-actions'),feedback=this.settings.q('[data-settings-footer-page="home-assistant"] .settings-footer-feedback');
    this.scriptFooter=[...host.children];host.append(this.automationFooter,this.activityFooter);feedback.append(this.error);
    this.section.querySelector('.settings-page-header').append(this.panels.get('activities'));this.select(this.name,false);
  }
  buildAutomation(){
    const panel=this.panels.get('automation'),intro=node('p','Use VestaHome events to trigger automations in Home Assistant.');intro.className='ha-settings-subtext';const divider=node('hr');divider.className='settings-section-divider';panel.append(intro,divider);
    const section=(label,open=false)=>{const details=node('details'),body=node('div');details.open=open;body.className='ha-automation-content';details.append(expanderSummary(label),body);panel.append(details);return body;};
    const events=section(T.events);
    for(const [name,description] of AUTOMATION_EVENTS){const group=node('div');group.className='ha-automation-event';group.append(node('code',name),node('p',description));events.append(group);}
    const help=section(T.how);help.append(node('p','Create an automation with an event trigger, then add the desired actions. Filter event data by entry_id to limit it to one board.'));
    this.copyTrigger=triggerCodeBlock(undefined,()=>this.workspace.isConnected&&this.settings.dialog.open&&this.settings.pageName==='home-assistant'&&this.name==='automation'?this.epoch:false);help.append(this.copyTrigger);
    const helpFooter=node('div');helpFooter.className='ha-settings-help-footer';helpFooter.append(node('p','Activity preferences do not disable automation events.'),externalLink(T.openAutomations,'/config/automation/dashboard'));help.append(helpFooter);
    const discovery=section(T.automations,true);discovery.append(node('p',T.discoveryHelp));this.automationRows=node('div');this.discoveryStatus=node('p');this.discoveryStatus.setAttribute('role','status');discovery.append(this.automationRows,this.discoveryStatus);
    this.automationFooter=node('footer');const refresh=node('button',T.refresh);refresh.type='button';refresh.onclick=()=>this.readAutomations();this.automationFooter.append(refresh);
  }
  buildCalendars(){
    const text=CALENDAR_SETTINGS_TEXT,panel=this.panels.get('calendars');
    const intro=node('p',text.intro),divider=node('hr'),footer=node('div');
    intro.className='ha-settings-subtext';divider.className='settings-section-divider';footer.className='ha-settings-help-footer';
    footer.append(node('p',text.manage),externalLink(text.open,'/calendar'));
    panel.append(intro,divider,node('p',text.visibility),footer);
  }
  buildActivities(){
    const panel=this.panels.get('activities'),intro=node('p',T.activityHelp);intro.className='ha-settings-subtext';const divider=node('hr');divider.className='settings-section-divider';panel.append(intro,divider);
    const label=node('label',T.scope);label.className='activity-scope';this.scope=node('select');this.scope.setAttribute('aria-label',T.scope);this.scope.setAttribute('data-dismiss-tooltip-on-open','');this.scope.onchange=()=>this.drawPreferences();label.append(this.scope);panel.append(label);
    const table=node('table');table.className='activity-options';const head=node('thead'),header=node('tr');for(const text of ['',T.name,T.description])header.append(node('th',text));head.append(header);const body=node('tbody');body.tabIndex=-1;body.setAttribute('aria-label','Activity choices');this.boxes=new Map();
    for(const [key,name,description] of ACTIVITY_ROWS){const row=node('tr'),cell=node('td'),box=node('input'),caption=node('label',name),nameCell=node('td');box.type='checkbox';box.id='ha-activity-'+key;caption.setAttribute('for',box.id);box.setAttribute('aria-label',name);box.onchange=()=>this.editPreference(key,box.checked);cell.append(box);nameCell.append(caption);row.append(cell,nameCell,node('td',description));body.append(row);this.boxes.set(key,box);}table.append(head,body);const footnote=node('p',T.future);footnote.className='ha-settings-subtext activity-footnote';panel.append(table,footnote);
    this.activityFooter=node('footer');this.defaults=node('button',T.defaults);this.defaults.type='button';this.defaults.title=A.defaults;this.defaults.onclick=()=>{if(!this.value)return;for(const key of this.boxes.keys())this.editPreference(key,this.value.defaults[key]);};
    this.save=node('button',T.save);this.save.type='button';this.save.className='primary';this.save.onclick=()=>this.savePreferences();this.activityRefresh=node('button',T.refresh);this.activityRefresh.type='button';this.activityRefresh.onclick=()=>this.readActivities();this.activityFooter.append(this.activityRefresh,this.defaults,this.save);
    this.save.title=A.save;this.activityRefresh.title=A.refresh;
    this.error=node('p');this.error.className='error';this.error.setAttribute('role','alert');
  }
  select(name,load=true){
    if(!this.panels.has(name))return;const changed=this.name!==name;this.epoch++;this.busy=false;this.name=name;
    if(name==='activities')this.section.classList.add('ha-activities-active');else this.section.classList.remove('ha-activities-active');
    if(changed)this.actions.close();
    for(const button of this.tabs.querySelectorAll('button')){const active=button.dataset.haTab===name;button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;}
    for(const [key,panel] of this.panels)panel.hidden=key!==name;
    this.tabNavigation?.sync();
    for(const child of this.scriptFooter||[])child.hidden=name!=='scripts';this.actions.feedback.hidden=name!=='scripts';this.automationFooter.hidden=name!=='automation';this.activityFooter.hidden=name!=='activities';this.error.hidden=name!=='activities';
    if(load&&this.settings.dialog.open){if(name==='scripts')this.actions.open();else if(name==='activities')void this.readActivities();else if(name==='automation')void this.readAutomations();}
  }
  open(){this.select(this.name);}
  close(){this.epoch++;this.busy=false;this.value=null;this.dirty.clear();this.automationRows.replaceChildren();this.discoveryStatus.textContent='';this.error.textContent='';this.syncSave();}
  context(){const hass=this.workspace.hass,connection=hass?.connection,user=hass?.user,epoch=++this.epoch;return ()=>this.epoch===epoch&&this.workspace.isConnected&&this.settings.dialog.open&&this.settings.pageName==='home-assistant'&&this.workspace.hass?.connection===connection&&connection?.connected!==false&&this.workspace.hass?.user===user&&user?.is_admin===true;}
  async readActivities(){
    const current=this.context();if(!current())return;this.busy=true;this.value=null;this.error.textContent='';this.syncSave();
    try{
      const value=activitySnapshot(await settingsReply(this.workspace.hass.callWS({type:'vestahome/activity_settings',action:'read'})));if(!current())return;
      this.value=value;this.dirty.clear();const selected=this.scope.value;this.scope.replaceChildren();const all=node('option',T.all);all.value='';this.scope.append(all);
      for(const row of value.boards){const option=node('option','Configured board');option.value=row.entry_id;this.scope.append(option);}this.scope.value=value.boards.some(row=>row.entry_id===selected)?selected:'';this.syncNativeLabels();this.drawPreferences();
    }catch{if(current())this.error.textContent=T.error;}finally{if(current()){this.busy=false;this.syncSave();}}
  }
  syncNativeLabels(){
    if(!this.value||this.settings.pageName!=='home-assistant')return;
    const targets=new Map(visibleConfiguredTargets(this.workspace.capabilities).map(board=>[board.entry_id,board]));
    targets.set(VIRTUAL_NOTE_WORKSPACE_TARGET_ID,noteBoardIdentity(this.workspace.notePlayground?.snapshot));
    for(const option of this.scope.children){
      const board=targets.get(option.value);
      if(!board)continue;
      const label=boardDisplayName(board,this.workspace.hass);
      if(option.textContent!==label)option.textContent=label;
    }
  }
  selectedBoards(){return (this.value?.boards||[]).filter(row=>!this.scope.value||row.entry_id===this.scope.value);}
  editPreference(key,checked){
    if(this.busy||!this.value)return;
    for(const row of this.selectedBoards()){
      const draft=this.dirty.get(row.entry_id)||{baseline:row.baseline,preferences:{}};
      if(checked===row.preferences[key])delete draft.preferences[key];else draft.preferences[key]=checked;
      if(Object.keys(draft.preferences).length)this.dirty.set(row.entry_id,draft);else this.dirty.delete(row.entry_id);
    }
    this.drawPreferences();
  }
  effectivePreference(row,key){return this.dirty.get(row.entry_id)?.preferences[key]??row.preferences[key];}
  drawPreferences(){const boards=this.selectedBoards();this.scope.title=this.scope.value?A.scope:A.all;for(const [key,box] of this.boxes){box.checked=boards.length>0&&boards.every(row=>this.effectivePreference(row,key));box.indeterminate=boards.some(row=>this.effectivePreference(row,key))&&boards.some(row=>!this.effectivePreference(row,key));box.title=box.indeterminate?A.mixed:A.choice;}this.syncSave();}
  syncSave(){const disabled=this.busy||!this.value;this.save.disabled=disabled||!this.selectedBoards().some(row=>this.dirty.has(row.entry_id));this.defaults.disabled=disabled;this.scope.disabled=disabled;for(const box of this.boxes.values())box.disabled=disabled;this.activityRefresh.disabled=this.busy;}
  async savePreferences(){
    if(this.save.disabled)return;const current=this.context();if(!current())return;
    const boards=this.selectedBoards().map(row=>({entry_id:row.entry_id,baseline:this.dirty.get(row.entry_id)?.baseline??row.baseline,preferences:{...row.preferences,...this.dirty.get(row.entry_id)?.preferences}}));this.busy=true;this.error.textContent='';this.syncSave();
    try{const result=activitySnapshot(await settingsReply(this.workspace.hass.callWS({type:'vestahome/activity_settings',action:'save',boards})));if(!current())return;this.value=result;for(const row of boards)this.dirty.delete(row.entry_id);this.drawPreferences();void savedFeedback(this.save);}
    catch{if(current()){this.value=null;this.error.textContent=T.error;}}
    finally{if(current()){this.busy=false;this.syncSave();}}
  }
  async readAutomations(){
    const current=this.context();if(!current())return;this.automationRows.replaceChildren();this.discoveryStatus.className='';this.discoveryStatus.textContent='Checking automations…';
    try{
      const result=await discoverAutomations(this.workspace.hass,current);if(!current()||!result)return;
      const table=node('table');table.className='automation-references';const header=node('tr');for(const value of ['Automation','Uses','Status'])header.append(node('th',value));const head=node('thead');head.append(header);const body=node('tbody');
      for(const row of result.rows){const tr=node('tr'),name=node('td'),link=node('a',row.name),status=node('td');link.href='/config/automation/dashboard';link.title=row.id;link.target='_blank';link.rel='noopener noreferrer';name.append(link);status.append(automationStatus(row.state));tr.append(name,node('td',row.events.join('\n')),status);body.append(tr);}table.append(head,body);this.automationRows.append(table);this.discoveryStatus.className=!result.incomplete&&!result.rows.length?'automation-discovery-empty':'';this.discoveryStatus.textContent=result.incomplete?T.incomplete:result.rows.length?'':T.noAutomations;
    }catch{if(current())this.discoveryStatus.textContent=T.discoveryError;}
  }
}
