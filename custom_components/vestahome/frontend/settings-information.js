import {DIAGNOSTIC_TEXT as D} from './settings-text.js';
import {UI_LABELS} from './board-labels.js';
import {SHARED_LINKS,PACKAGE_INFO} from './settings-resources.js';

const KNOWN={publish_status:['idle','sending','acknowledged','delivery_uncertain','failed','cancelled_before_dispatch'],readback_status:['idle','pending','matched','different','failed','superseded'],history_status:['idle','pending','saved','failed']};
// WPF's decorative About header is a three-by-fifteen thumbnail, not a device message.
export function aboutHeaderBits(glyphs){
  const cells=Array(45).fill('Blank');
  for(const [index,letter] of [...'ABOUT'].entries())cells[20+index]=glyphs[letter]||'Blank';
  return cells;
}
export function diagnosticRows(workspace,libraryState=D.notChecked){
  const state=workspace.session?.state;
  return [
    [D.frontendPackage,PACKAGE_INFO.version],
    [D.haCommandConnection,workspace.hass?.connection?.connected===false?D.disconnected:workspace.hass?.connection?D.connected:D.unavailable],
    [D.currentBoardSubscription,workspace.session?.ready===true?D.ready:D.notReady],
    [D.readStatus,state?.read_success===true?D.lastReadSucceeded:state?.read_success===false?D.lastReadFailed:D.notObserved],
    [D.observation,state?.stale===true?D.stale:state?.stale===false?D.current:D.notObserved],
    ...Object.entries(KNOWN).map(([key,values])=>[({publish_status:D.publication,readback_status:D.readback,history_status:D.historyCapture})[key],values.includes(state?.[key])?state[key]:D.unavailable]),
    [D.library,libraryState],
    [D.unresolvedLibraryOperation,workspace.libraryPanel?.client.unresolved?D.yesCheckTheOriginalOutcomeInLibrary:D.no],
    [D.boardSettings,workspace.boardSettings?D.readInThisSession:D.notReadInThisSession],
  ];
}
export function detailRows(host,rows){
  const children=[];for(const [label,value]of rows){const term=document.createElement('dt'),description=document.createElement('dd');term.textContent=label;description.textContent=value;children.push(term,description);}host.replaceChildren(...children);
}
function external(host,label,url,help=null){const link=document.createElement('a');link.textContent=label;link.href=url;link.target='_blank';link.rel='noopener noreferrer';if(help)link.title=help;host.append(link);}
export class SettingsInformation {
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.generation=0;this.busy=false;
    this.workspace.libraryPanel.renderer(settings.q('[data-about-board]'),aboutHeaderBits(this.workspace.capabilities.glyphs),this.workspace.capabilities.display);
    settings.q('[data-about-board]').setAttribute('aria-label','ABOUT');
    const about=settings.q('[data-about-info]');
    detailRows(about,[[UI_LABELS.AboutDistributionLabel,UI_LABELS.AboutDistributionDevelopment],[UI_LABELS.AboutVersionLabel,PACKAGE_INFO.version+' (frontend package)'],[UI_LABELS.AboutUpdateSourceLabel,D.homeAssistantIntegrationManagementHACSReleaseIs],[UI_LABELS.AboutUpdateStatusLabel,UI_LABELS.AboutUpdateStatusPending],[UI_LABELS.AboutPrivacyLabel,UI_LABELS.AboutLinkNotPublished],[UI_LABELS.AboutReleaseNotesLabel,UI_LABELS.AboutLinkNotPublished]]);
    const links=settings.q('[data-about-links]');
    external(links,UI_LABELS.AboutReadmeLink,PACKAGE_INFO.documentation);
    external(links,D.reportAnIssue,PACKAGE_INFO.issue_tracker);
    external(links,UI_LABELS.AboutSupportLink,'mailto:'+SHARED_LINKS.SupportEmail,UI_LABELS.AboutSupportHelp);
    external(links,UI_LABELS.AboutOfficialWebsiteLink,SHARED_LINKS.VestaboardWebsiteUri);
    settings.q('[data-about-disclaimer]').textContent=UI_LABELS.AboutVestaboardDisclaimer;
    settings.q('[data-diagnostics-refresh]').onclick=()=>this.open();
    this.draw();
  }
  close(){this.generation++;}
  draw(state){detailRows(this.settings.q('[data-diagnostics-rows]'),diagnosticRows(this.workspace,state));}
  async open(){
    if(this.busy)return;const generation=++this.generation,connection=this.workspace.hass?.connection;
    const active=()=>generation===this.generation&&this.settings.dialog.open&&this.settings.pageName==='diagnostics'&&this.workspace.isConnected&&connection===this.workspace.hass?.connection;
    const status=this.settings.q('[data-diagnostics-status]'),button=this.settings.q('[data-diagnostics-refresh]'),library=this.workspace.libraryPanel;
    this.draw();status.textContent='';this.readFailed=false;
    if(library.working||library.client.busy){status.textContent=D.aLibraryOperationIsFinishingRefreshDiagnostics;return;}
    this.busy=true;button.disabled=true;
    try{const result=await library.client.status();if(active()){this.draw(['new','starting','ready','failed','closing','closed'].includes(result.state)?result.state:D.unavailable);status.textContent='';}}
    catch{if(active()){this.readFailed=true;this.draw(D.unavailable);status.textContent=D.libraryDiagnosticStatusCouldNotBeRead;}}
    finally{this.busy=false;button.disabled=false;this.readRetry?.sync();}
  }
}
