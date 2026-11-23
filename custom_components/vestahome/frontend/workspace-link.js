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
