import {DIAGNOSTIC_TEXT as D} from './settings-text.js';
import {UI_LABELS} from './board-labels.js';
import {SHARED_LINKS,PACKAGE_INFO} from './settings-resources.js';
import {externalLink} from './external-link.js';
import {installTabNavigation} from './tab-theme.js';
import {renderNotePreview} from './board-renderer.js';
import {friendlyDateTime} from './date-display.js';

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
function external(host,label,url,help=null){host.append(externalLink(label,url,help));}
const integer=value=>Number.isSafeInteger(value)&&value>=0;
const storageTab=name=>name==='data'||name==='schema';
const number=value=>integer(value)?value.toLocaleString():D.unavailable;
export function storageSize(bytes){
  if(!integer(bytes))return D.unavailable;
  return bytes>=1_000_000?(bytes/1_000_000).toFixed(2)+' mb':(bytes/1_000).toFixed(1)+' kb';
}
function tableRows(host,rows){
  host.replaceChildren(...rows.map(([label,...values])=>{
    const row=document.createElement('tr'),heading=document.createElement('th');
    heading.scope='row';heading.textContent=label;row.append(heading);
    for(const value of values){const cell=document.createElement('td');cell.textContent=value;row.append(cell);}
    return row;
  }));
}
export class SettingsInformation {
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.generation=0;this.busy=false;
    renderNotePreview(settings.q('[data-about-board]'),aboutHeaderBits(this.workspace.capabilities.glyphs),this.workspace.capabilities.display,'ABOUT');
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
    const tabs=settings.q('.diagnostics-tabs');
    this.tabs=[...tabs.querySelectorAll('[data-diagnostics-tab]')];
    this.panelFor=tab=>settings.q('[data-diagnostics-panel="'+tab.dataset.diagnosticsTab+'"]');
    for(const tab of this.tabs)tab.onclick=()=>this.select(tab.dataset.diagnosticsTab);
    this.activeTab='connection';
    this.tabNavigation=installTabNavigation(tabs,'[data-diagnostics-tab]',tab=>tab.dataset.diagnosticsTab===this.activeTab,UI_LABELS.Diagnostics,this.panelFor);
    for(const button of settings.dialog.querySelectorAll('[data-diagnostics-session-refresh]'))
      button.onclick=()=>this.draw(this.libraryState);
    settings.q('[data-diagnostics-data-refresh]').onclick=()=>this.refreshData();
    this.draw();
  }
  close(){this.generation++;if(this.tabs)this.clearData();}
  clearData(){
    this.dataRequest=null;
    this.storageLoaded=false;
    this.settings.q('[data-diagnostics-data-refresh]').disabled=false;
    this.drawData(null);
  }
  syncAuthority(){
    const admin=this.workspace.hass?.user?.is_admin===true;
    for(const tab of this.tabs)if(storageTab(tab.dataset.diagnosticsTab))tab.hidden=!admin;
    this.clearData();
    if(!admin&&storageTab(this.activeTab))this.select('connection');
    else this.tabNavigation.sync();
    return admin;
  }
  show(){
    this.select(this.syncAuthority()?'data':'connection');
  }
  select(name){
    if(storageTab(name)&&this.workspace.hass?.user?.is_admin!==true)return;
    this.settings.q('[data-storage-toolbar]').hidden=!storageTab(name);
    this.activeTab=name;
    for(const tab of this.tabs){
      const panel=this.panelFor(tab);
      panel.hidden=tab.dataset.diagnosticsTab!==name;
      panel.setAttribute('aria-labelledby',tab.id);
    }
    this.tabNavigation.sync();
    if(storageTab(name)){if(!this.storageLoaded)void this.refreshData();}
    else if(name==='library')void this.open();
    else this.draw(this.libraryState);
  }
  draw(state){
    this.libraryState=state;
    const rows=diagnosticRows(this.workspace,state);
    detailRows(this.settings.q('[data-diagnostics-connection]'),[...rows.slice(0,2),rows[10]]);
    detailRows(this.settings.q('[data-diagnostics-activity]'),rows.slice(2,8));
    detailRows(this.settings.q('[data-diagnostics-rows]'),rows.slice(8,10));
  }
  drawData(snapshot,message=''){
    const q=selector=>this.settings.q(selector);
    const captured=new Date(typeof snapshot?.captured_at==='string'?snapshot.captured_at:NaN);
    const timestamp=q('[data-diagnostics-captured]'),hasTimestamp=!message&&!Number.isNaN(captured.getTime());
    timestamp.textContent=message||(hasTimestamp?D.snapshotTime+' '+friendlyDateTime(captured):'');
    timestamp.title=hasTimestamp?captured.toLocaleString():'';
    const {used,limit}=snapshot?.attribution??{};
    const valid=integer(used)&&integer(limit)&&limit>0;
    q('[data-diagnostics-capacity]').textContent=valid?number(used)+' / '+number(limit)+' '+D.entriesUsed:D.unavailable;
    q('[data-diagnostics-remaining]').textContent=valid?number(Math.max(0,limit-used))+' '+D.entriesAvailable:
      integer(limit)&&limit>0?D.entryLimit+' '+number(limit):'';
    const meter=q('[data-diagnostics-meter]');meter.hidden=!valid;
    if(valid){meter.max=limit;meter.value=Math.min(used,limit);}
    tableRows(q('[data-diagnostics-stores]'),D.storeLabels.map(([key,label])=>[label,storageSize(snapshot?.stores?.[key])]));
    tableRows(q('[data-diagnostics-schema]'),D.storeLabels.map(([key,label])=>{
      const version=snapshot?.versions?.[key];
      return [label,integer(version)?String(version):version==='missing'?D.missingStore:D.unavailable];
    }));
    tableRows(q('[data-diagnostics-total]'),[[D.total,storageSize(snapshot?.total_bytes)]]);
    tableRows(q('[data-diagnostics-records]'),[[D.boardRecords,snapshot?.boards],[D.rotationRecords,snapshot?.rotations]].map(([label,count])=>[label,number(count?.[0]),number(count?.[1])]));
  }
  async refreshData(){
    const hass=this.workspace.hass,connection=hass?.connection,user=hass?.user;
    if(this.dataRequest||!storageTab(this.activeTab)||user?.is_admin!==true||!connection||connection.connected===false)return;
    const request={};this.dataRequest=request;
    const button=this.settings.q('[data-diagnostics-data-refresh]');button.disabled=true;
    const active=()=>this.dataRequest===request&&this.settings.dialog.open&&this.settings.pageName==='diagnostics'&&this.workspace.isConnected&&connection===this.workspace.hass?.connection&&connection.connected!==false&&user.id===this.workspace.hass?.user?.id&&this.workspace.hass.user.is_admin===true;
    this.drawData(null,D.dataLoading);
    try{
      const data=await hass.callWS({type:'vestahome/library',action:'storage_diagnostics'});
      if(active()){this.storageLoaded=true;this.drawData(data);}
    }catch{
      if(active())this.drawData(null,D.dataUnavailable);
    }finally{
      if(this.dataRequest===request){this.dataRequest=null;button.disabled=false;}
    }
  }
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
