// Presentation navigation only; a link never approves a computer or initializes storage.
export function openSettingsLink(workspace,location){
  if(!workspace.isConnected||!workspace.settingsPanel||!['/vestahome','/vestahome/'].includes(location?.pathname)||location.hash!=='#settings/vestahome'||workspace.settingsLinkApplied)return false;
  workspace.settingsLinkApplied=true;workspace.settingsPanel.open('vestahome');return true;
}
