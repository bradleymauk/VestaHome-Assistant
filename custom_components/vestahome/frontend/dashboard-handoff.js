import {dialogChrome} from './dialog-chrome.js';
import {boardIdentity,visibleConfiguredTargets} from './board-identity.js';
import {VIRTUAL_NOTE_WORKSPACE_TARGET_ID,noteBoardIdentity,readCurrentNote,readNoteSnapshot} from './note-board-settings.js';

export function dashboardTargets(capabilities,hass){
  return visibleConfiguredTargets(capabilities,{includeNotes:hass?.user?.is_admin===true});
}

export async function readDashboardNote(hass,values) {
  if(hass?.user?.is_admin!==true||!hass.connection||hass.connection.connected===false)return null;
  const note=readNoteSnapshot(await readCurrentNote(hass),values);
  return note?.visible===true?note:null;
}

export const DASHBOARD_RESOURCE='/vestahome-static/index.js';
export const DASHBOARD_ACTION_LABEL='Add to HA dashboard';
export const DASHBOARD_ROUTE='/config/lovelace/dashboards';
export const DASHBOARD_RESOURCES_ROUTE='/config/lovelace/resources';
const HANDOFF_KEY='vestahome.dashboard-handoff.v1';
const HANDOFF_TTL=15*60*1000;

// Read HA's registered resources, not the currently loaded custom-card list:
// visiting the workspace can load the card without registering it for dashboards.
export async function dashboardResourceStatus(hass){
  if(!hass?.connection||hass.connection.connected===false||hass.user?.is_admin!==true)return 'unavailable';
  let timeout;
  try{
    const resources=await Promise.race([hass.callWS({type:'lovelace/resources'}),new Promise(resolve=>{timeout=setTimeout(()=>resolve(null),8000);})]);
    if(!Array.isArray(resources))return 'unavailable';
    const origin=globalThis.location?.origin??'http://vestahome.invalid';
    return resources.some(resource=>{
      if(resource?.type!=='module'||typeof resource.url!=='string')return false;
      try{const url=new URL(resource.url,origin);return url.origin===origin&&url.pathname===DASHBOARD_RESOURCE;}catch{return false;}
    })?'registered':'missing';
  }catch{return 'unavailable';}
  finally{clearTimeout(timeout);}
}

// One explicit own-card intent, in memory only. It is never dashboard state or
// permission evidence: HA and the card still authorize every actual read/save.
let intent;
function clearIntent(){const old=intent;intent=null;old?.retire();}
function sameContext(value,hass){return Boolean(value&&hass?.connection?.connected!==false&&hass?.connection===value.connection&&hass?.user?.is_admin===true&&hass.user.id===value.user);}
export function observeDashboardContext(hass){if(intent&&!sameContext(intent,hass))clearIntent();}
export function prepareDashboardCard(hass,entryId){
  clearIntent();
  if(!hass?.connection||hass.connection.connected===false||hass.user?.is_admin!==true||typeof hass.user.id!=='string'||!hass.user.id||typeof entryId!=='string'||!entryId)return false;
  let retire;const retired=new Promise(resolve=>retire=resolve);
  intent={connection:hass.connection,user:hass.user.id,entryId,retired,retire};return true;
}
export function retireDashboardCard(){clearIntent();}
function adoptDashboardHint(hass){
  if(!hass?.connection||hass.connection.connected===false||hass.user?.is_admin!==true)return;
  try{
    const storage=globalThis.sessionStorage,raw=storage?.getItem(HANDOFF_KEY);
    if(!raw)return;
    storage.removeItem(HANDOFF_KEY);
    const hint=JSON.parse(raw);
    if(hint?.user===hass.user.id&&Number.isFinite(hint.expires)&&hint.expires>Date.now())
      prepareDashboardCard(hass,hint.entryId);
  }catch{/* The native picker still lets the user select a board. */}
}
export async function dashboardCardStub(hass){
  observeDashboardContext(hass);
  if(!intent)adoptDashboardHint(hass);
  const current=intent;if(!current)return {};
  try{
    const capabilities=await Promise.race([hass.callWS({type:'vestahome/capabilities'}),current.retired]);
    if(current!==intent||!sameContext(current,hass))return {};
    const available=current.entryId===VIRTUAL_NOTE_WORKSPACE_TARGET_ID
      ? await Promise.race([readDashboardNote(hass,new Set(capabilities.logical_values)),current.retired])
      : dashboardTargets(capabilities,hass).some(board=>board.entry_id===current.entryId);
    if(current!==intent||!sameContext(current,hass))return {};
    if(!available){clearIntent();return {};}
    return {entry_id:current.entryId};
  }catch{if(intent===current)clearIntent();return {};}
}

// Use the click's activation and seed only the new tab before loading HA.
export function openDashboardRoute(context,host=globalThis.window){
  if(!host?.open)return false;
  const url=new URL(DASHBOARD_ROUTE,host.location.href);
  const tab=host.open('about:blank','_blank');
  if(!tab)return false;
  try{
    tab.opener=null;
    const {user,entryId}=context;
    try{tab.sessionStorage.setItem(HANDOFF_KEY,JSON.stringify({user,entryId,expires:Date.now()+HANDOFF_TTL}));}
    catch{/* Restricted storage must not prevent opening the dashboard picker. */}
    tab.location.replace(url.href);
    return true;
  }catch(error){tab.close();throw error;}
}

export class DashboardHandoff{
  constructor(workspace){this.workspace=workspace;this.button=workspace.shadowRoot.querySelector('[data-add-dashboard]');if(this.button)this.button.onclick=()=>this.open();this.sync();}
  get board(){
    const w=this.workspace,note=w.notePlayground;
    if(note?.active){
      if(!note.canBrowse||note.snapshot?.visible!==true)return null;
      return note.physicalTarget
        ?dashboardTargets(w.capabilities,w.hass).find(board=>board.entry_id===note.physicalTarget.entry_id&&board.product==='Note')
        :noteBoardIdentity(note.snapshot);
    }
    return w.capabilities?.boards?.find(board=>board.entry_id===w.entryId);
  }
  get busy(){const w=this.workspace;return w.loading||(w.notePlayground?.active?w.notePlayground.publishing:w.session?.busy);}
  get available(){const w=this.workspace;return Boolean(w.isConnected&&!this.busy&&w.hass?.connection&&w.hass.connection.connected!==false&&w.hass.user?.is_admin===true&&w.hass.user.id&&this.board);}
  sync(){
    observeDashboardContext(this.workspace.hass);
    if(this.button){
      this.button.disabled=!this.available;
      const w=this.workspace;
      const reason=w.hass?.user?.is_admin!==true?'A Home Assistant administrator is required to configure dashboard resources and add this card.':!w.isConnected||!w.hass?.connection||w.hass.connection.connected===false?'Connect to Home Assistant before adding a dashboard card.':this.busy?'Wait for the current board operation to finish.':!this.board?'Select an available configured board first.':'Choose a dashboard and view, then add and save this board card in Home Assistant.';
      this.button.title=this.available?DASHBOARD_ACTION_LABEL:`${DASHBOARD_ACTION_LABEL} · ${reason}`;this.button.setAttribute('aria-description',reason);
    }
    if(!this.dialog)return;
    const w=this.workspace;
    // A temporary operation only pauses this guide. Losing the captured target
    // or authority retires it permanently, even if a later update switches back.
    if(!w.isConnected||!sameContext(this.context,w.hass)||this.context.entryId!==this.board?.entry_id)this.invalidated=true;
    this.continueButton.disabled=Boolean(this.invalidated||!this.available);
    this.error.textContent=this.invalidated?'The selected board or connection changed. Close this dialog and try again.':this.navigationError;
  }
  open(){
    if(!this.available||this.dialog)return;
    const w=this.workspace;
    this.invalidated=false;this.navigationError='';
    this.context={connection:w.hass.connection,user:w.hass.user.id,entryId:this.board.entry_id};
    const dialog=document.createElement('dialog');dialog.className='dashboard-handoff';dialog.setAttribute('aria-labelledby','dashboard-handoff-title');
    dialog.innerHTML='<h2 id="dashboard-handoff-title">Add to HA dashboard</h2><div data-board></div><p>Use an editable custom dashboard, such as Home. The built-in Overview does not support this card.</p><p class="error" data-setup role="alert" hidden></p><div data-resource-details hidden><p>In <a data-resources target="_blank" rel="noopener noreferrer">Dashboard resources</a>, use this URL as a <strong>JavaScript module</strong>. Replace an older VestaHome URL or add the resource if missing, then reopen this guide.</p><label>Card resource URL<input data-resource readonly></label></div><ol data-instructions hidden><li>Open your custom dashboard and edit the desired view.</li><li>Choose <strong>Add card → VestaHome board</strong>, review the selected board, and <strong>Save</strong>.</li></ol><p class="error" role="alert" data-error></p><footer><button type="button" data-close>cancel</button><button type="button" class="primary" data-continue>Open dashboards</button></footer>';
    const identity=boardIdentity(this.board,w.hass);identity.querySelector('.board-identity-details')?.remove();dialog.querySelector('[data-board]').append(identity);
    dialog.querySelector('[data-resources]').href=DASHBOARD_RESOURCES_ROUTE;
    const resource=dialog.querySelector('[data-resource]');resource.value=DASHBOARD_RESOURCE;resource.onclick=()=>resource.select();
    const retry=document.createElement('button');retry.type='button';retry.textContent='Retry resource check';retry.hidden=true;
    retry.onclick=()=>this.checkResources();dialog.querySelector('[data-setup]').after(retry);this.resourceRetry=retry;
    const close=dialog.querySelector('[data-close]');this.continueButton=dialog.querySelector('[data-continue]');this.error=dialog.querySelector('[data-error]');this.dialog=dialog;
    close.onclick=()=>dialog.close();this.continueButton.onclick=()=>this.continue();
    dialog.onclose=()=>{dialog.remove();if(this.dialog===dialog){this.dialog=null;this.context=null;}if(w.isConnected&&!this.button?.disabled)this.button?.focus();};
    w.shadowRoot.append(dialog);dialogChrome(dialog,'[data-close]');this.sync();dialog.showModal();this.continueButton.focus();void this.checkResources();
  }
  async checkResources(){
    this.sync();if(!this.dialog||this.invalidated||!this.available)return;
    const dialog=this.dialog,context=this.context,read={};this.resourceRead=read;
    const status=dialog.querySelector('[data-setup]'),details=dialog.querySelector('[data-resource-details]'),instructions=dialog.querySelector('[data-instructions]');
    status.textContent='';status.hidden=true;details.hidden=true;instructions.hidden=true;this.resourceRetry.hidden=true;
    const result=await dashboardResourceStatus(this.workspace.hass);
    this.sync();
    if(this.dialog!==dialog||this.context!==context||this.resourceRead!==read||this.invalidated)return;
    const ready=result==='registered',missing=result==='missing';
    status.textContent=ready?'':missing?'The VestaHome dashboard resource is missing.':'Could not check Home Assistant dashboard resources.';
    status.hidden=ready;details.hidden=!missing;instructions.hidden=!ready;this.resourceRetry.hidden=result!=='unavailable';
  }
  continue(){
    this.sync();if(!this.context||this.continueButton.disabled)return false;
    const dialog=this.dialog;
    try{
      if(!openDashboardRoute(this.context)){this.navigationError='Allow pop-ups for Home Assistant, then select Open dashboards again.';this.sync();return false;}
      dialog.close();return true;
    }catch{this.navigationError='Could not open Home Assistant dashboards. Try again.';this.sync();return false;}
  }
  disconnect(){this.dialog?.close();this.context=null;}
}
