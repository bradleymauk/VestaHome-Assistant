// Presentation navigation only; a link never approves a computer or initializes storage.
export function openSettingsLink(workspace,location,history){
  if(!['/vestahome','/vestahome/'].includes(location?.pathname)||location.hash!=='#settings/vestahome'){
    workspace.settingsLinkApplied=false;return false;
  }
  if(!workspace.isConnected||!workspace.settingsPanel||workspace.settingsLinkApplied)return false;
  workspace.settingsLinkApplied=true;workspace.settingsPanel.open('vestahome');
  if(history){
    // Consume this navigation intent so a later notification can reopen the tab.
    history.replaceState(history.state,'',location.pathname+(location.search||''));
    workspace.settingsLinkApplied=false;
  }
  return true;
}

export function openScheduleLink(workspace,location){
  const match=['/vestahome','/vestahome/'].includes(location?.pathname)
    && /^#schedule=([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/.exec(location.hash);
  if(!match){workspace.scheduleLinkApplied=null;return false;}
  if(!workspace.isConnected||!workspace.managePanel||workspace.scheduleLinkApplied===match[1])return false;
  workspace.scheduleLinkApplied=match[1];
  workspace.managePanel.openCapturedSchedule(match[1],()=>workspace.isConnected&&workspace.scheduleLinkApplied===match[1]);
  return true;
}
