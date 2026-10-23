import {UI_LABELS} from './shared-labels.js';
import {SHARED_LINKS,PACKAGE_INFO} from './settings-resources.js';

const KNOWN={publish_status:['idle','sending','acknowledged','delivery_uncertain','failed','cancelled_before_dispatch'],readback_status:['idle','pending','matched','different','failed','superseded'],history_status:['idle','pending','saved','failed']};
// WPF's decorative About header is a three-by-fifteen thumbnail, not a device message.
export function aboutHeaderBits(glyphs){
  const cells=Array(45).fill('Blank');
  for(const [index,letter] of [...'ABOUT'].entries())cells[20+index]=glyphs[letter]||'Blank';
  return cells;
}
export function diagnosticRows(workspace,libraryState='Not checked'){
  const state=workspace.session?.state;
  return [
    ['Frontend package',PACKAGE_INFO.version],
    ['HA command connection',workspace.hass?.connection?.connected===false?'Disconnected':workspace.hass?.connection?'Connected':'Unavailable'],
    ['Current-board subscription',workspace.session?.ready===true?'Ready':'Not ready'],
    ['Read status',state?.read_success===true?'Last read succeeded':state?.read_success===false?'Last read failed':'Not observed'],
    ['Observation',state?.stale===true?'Stale':state?.stale===false?'Current':'Not observed'],
    ...Object.entries(KNOWN).map(([key,values])=>[({publish_status:'Publication',readback_status:'Readback',history_status:'History capture'})[key],values.includes(state?.[key])?state[key]:'Unavailable']),
    ['Library',libraryState],
    ['Unresolved Library operation',workspace.libraryPanel?.client.unresolved?'Yes — check the original outcome in Library or Categories':'No'],
    ['Board settings',workspace.boardSettings?'Read in this session':'Not read in this session'],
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
    detailRows(about,[[UI_LABELS.AboutDistributionLabel,UI_LABELS.AboutDistributionDevelopment],[UI_LABELS.AboutVersionLabel,PACKAGE_INFO.version+' (frontend package)'],[UI_LABELS.AboutUpdateSourceLabel,'Home Assistant integration management; HACS release is not available yet.'],[UI_LABELS.AboutUpdateStatusLabel,UI_LABELS.AboutUpdateStatusPending],[UI_LABELS.AboutPrivacyLabel,UI_LABELS.AboutLinkNotPublished],[UI_LABELS.AboutReleaseNotesLabel,UI_LABELS.AboutLinkNotPublished]]);
    const links=settings.q('[data-about-links]');
    external(links,UI_LABELS.AboutReadmeLink,PACKAGE_INFO.documentation);
    external(links,'Report an issue',PACKAGE_INFO.issue_tracker);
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
    this.draw();status.textContent='';
    if(library.working||library.client.busy){status.textContent='A Library operation is finishing. Refresh diagnostics when it completes.';return;}
    this.busy=true;button.disabled=true;
    try{const result=await library.client.status();if(active()){this.draw(['new','starting','ready','failed','closing','closed'].includes(result.state)?result.state:'Unavailable');status.textContent=UI_LABELS.DiagnosticsRefreshed;}}
    catch{if(active()){this.draw('Unavailable');status.textContent='Library diagnostic status could not be read. No settings or board content were changed.';}}
    finally{this.busy=false;button.disabled=false;}
  }
}
