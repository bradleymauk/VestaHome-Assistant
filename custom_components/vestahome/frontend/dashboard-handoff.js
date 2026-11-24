import {dialogChrome} from './dialog-chrome.js';
import {boardDisplayName} from './board-identity.js';

export const DASHBOARD_RESOURCE='/vestahome-static/index.js';
export const DASHBOARD_ACTION_LABEL='Add to HA dashboard';
export const DASHBOARD_ROUTE='/config/lovelace/dashboards';
export const DASHBOARD_RESOURCES_ROUTE='/config/lovelace/resources';

// One explicit own-card intent, in memory only. It is never dashboard state or
// permission evidence: HA and the card still authorize every actual read/save.
let intent;
function clearIntent(){const old=intent;intent=null;old?.retire();}
function sameContext(value,hass){return Boolean(value&&hass?.connection?.connected!==false&&hass?.connection===value.connection&&hass?.user?.is_admin===true&&hass.user.id===value.user);}
export function observeDashboardContext(hass){if(intent&&!sameContext(intent,hass))clearIntent();}
export function prepareDashboardCard(hass,entryId,finish='Black'){
  clearIntent();
  if(!hass?.connection||hass.connection.connected===false||hass.user?.is_admin!==true||typeof hass.user.id!=='string'||!hass.user.id||typeof entryId!=='string'||!entryId||!['Black','White'].includes(finish))return false;
  let retire;const retired=new Promise(resolve=>retire=resolve);
  intent={connection:hass.connection,user:hass.user.id,entryId,finish,retired,retire};return true;
}
export function retireDashboardCard(){clearIntent();}
export async function dashboardCardStub(hass){
  observeDashboardContext(hass);
  const current=intent;if(!current)return {};
  try{
    const capabilities=await Promise.race([hass.callWS({type:'vestahome/capabilities'}),current.retired]);
    if(current!==intent||!sameContext(current,hass))return {};
    if(!capabilities?.boards?.some(board=>board.entry_id===current.entryId)){clearIntent();return {};}
    return {entry_id:current.entryId,finish:current.finish};
  }catch{if(intent===current)clearIntent();return {};}
}

// Ordinary same-origin panel navigation, without importing HA's private editor
// modules or reading/modifying Lovelace config/resource storage.
export function openDashboardRoute(history=globalThis.history,host=globalThis.window){
  if(!history?.pushState||!host?.dispatchEvent)return false;
  history.pushState(history.state,'',DASHBOARD_ROUTE);
  host.dispatchEvent(new CustomEvent('location-changed',{detail:{replace:false}}));return true;
}

export class DashboardHandoff{
  constructor(workspace){this.workspace=workspace;this.button=workspace.shadowRoot.querySelector('[data-add-dashboard]');if(this.button)this.button.onclick=()=>this.open();this.sync();}
  get board(){return this.workspace.capabilities?.boards?.find(board=>board.entry_id===this.workspace.entryId);}
  get available(){const w=this.workspace;return Boolean(w.isConnected&&!w.loading&&!w.session?.busy&&w.hass?.connection&&w.hass.connection.connected!==false&&w.hass.user?.is_admin===true&&w.hass.user.id&&this.board);}
  sync(){
    observeDashboardContext(this.workspace.hass);
    if(this.button){
      this.button.disabled=!this.available;
      const w=this.workspace;
      const reason=w.hass?.user?.is_admin!==true?'A Home Assistant administrator is required to configure dashboard resources and add this card.':!w.isConnected||!w.hass?.connection||w.hass.connection.connected===false?'Connect to Home Assistant before adding a dashboard card.':w.loading||w.session?.busy?'Wait for the current board operation to finish.':!this.board?'Select an available configured board first.':'Choose a dashboard and view, then add and save this board card in Home Assistant.';
      this.button.title=this.available?DASHBOARD_ACTION_LABEL:`${DASHBOARD_ACTION_LABEL} · ${reason}`;this.button.setAttribute('aria-description',reason);
    }
    if(!this.dialog)return;
    const w=this.workspace;
    // A temporary operation only pauses this guide. Losing the captured target
    // or authority retires it permanently, even if a later update switches back.
    if(!w.isConnected||!sameContext(this.context,w.hass)||this.context.entryId!==w.entryId||!this.board)this.invalidated=true;
    this.continueButton.disabled=Boolean(this.invalidated||!this.available);
    this.error.textContent=this.invalidated?'The selected board or connection changed. Close this dialog and try again.':this.navigationError;
  }
  open(){
    if(!this.available||this.dialog)return;
    const w=this.workspace,finish=w.getAttribute('finish')==='White'?'White':'Black';
    this.invalidated=false;this.navigationError='';
    this.context={connection:w.hass.connection,user:w.hass.user.id,entryId:w.entryId,finish};
    const dialog=document.createElement('dialog');dialog.className='dashboard-handoff';dialog.setAttribute('aria-labelledby','dashboard-handoff-title');
    dialog.innerHTML='<h2 id="dashboard-handoff-title">Add to HA dashboard</h2><p data-board></p><ol><li>In <a data-resources target="_blank" rel="noopener noreferrer">Dashboard resources</a>, make sure the resource below is registered as a <strong>JavaScript module</strong>. You only need to add it once.</li><li>Choose a dashboard and view in Home Assistant. If HA asks you to <strong>Take control</strong>, decide there before continuing.</li><li>Choose <strong>Add card → VestaHome board</strong>, review the selected board, and <strong>Save</strong> in Home Assistant.</li></ol><label>Card resource URL<input data-resource readonly></label><p class="muted">This leaves the workspace; save any draft you want to keep first. Nothing is published and the current board stays unchanged.</p><p class="error" role="alert" data-error></p><footer><button type="button" data-close>cancel</button><button type="button" class="primary" data-continue>Choose dashboard</button></footer>';
    dialog.querySelector('[data-board]').textContent=boardDisplayName(this.board,w.hass);
    dialog.querySelector('[data-resources]').href=DASHBOARD_RESOURCES_ROUTE;
    const resource=dialog.querySelector('[data-resource]');resource.value=DASHBOARD_RESOURCE;resource.onclick=()=>resource.select();
    const close=dialog.querySelector('[data-close]');this.continueButton=dialog.querySelector('[data-continue]');this.error=dialog.querySelector('[data-error]');this.dialog=dialog;
    close.onclick=()=>dialog.close();this.continueButton.onclick=()=>this.continue();
    dialog.onclose=()=>{dialog.remove();if(this.dialog===dialog){this.dialog=null;this.context=null;}if(w.isConnected&&!this.button?.disabled)this.button?.focus();};
    w.shadowRoot.append(dialog);dialogChrome(dialog,'[data-close]');this.sync();dialog.showModal();this.continueButton.focus();
  }
  continue(){
    this.sync();if(!this.context||this.continueButton.disabled)return false;
    const {entryId,finish}=this.context,hass=this.workspace.hass,dialog=this.dialog;
    if(!prepareDashboardCard(hass,entryId,finish))return false;
    try{
      if(!openDashboardRoute()){retireDashboardCard();this.navigationError='Open Settings → Dashboards in Home Assistant, then add VestaHome board.';this.sync();return false;}
      dialog.close();return true;
    }catch{retireDashboardCard();this.navigationError='Could not open Home Assistant dashboards. Close this dialog and try again.';this.sync();return false;}
  }
  disconnect(){this.dialog?.close();this.context=null;}
}
