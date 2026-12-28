import {beginWorkflowTiming} from './workflow-timing.js';
import {visibleConfiguredTargets} from './board-identity.js';

// The existing load owner performs read-only recovery; this surface never sends.
export class WorkspaceErrorOverlay {
  constructor(host,retry){this.host=host;this.retry=retry;this.paused=new Set();this.modals=[];}
  syncWorkspace(changed){
    const {capabilities,loading,notePlayground,session,workspaceFailure}=this.host;
    const offline=this.observe(this.host._hass?.connection,changed);
    const noteAvailable=notePlayground?.active||capabilities?.note_boards?.length;
    const reconnecting=offline||workspaceFailure==='reconnecting'||(!notePlayground?.active&&session.reconnecting);
    this.sync(reconnecting?'reconnecting':noteAvailable?null:workspaceFailure,loading,offline);
    this.observeWorkflow(reconnecting,offline);
  }
  // One sample spans retries. A socket-ready notification alone does not
  // establish whether the active editor can use its workspace again.
  observeWorkflow(reconnecting,offline){
    const {loading,workspaceFailure,notePlayground:note,session,capabilities}=this.host;
    if(!this.host.isConnected)return;
    if(!this.usable&&loading)this.finishWorkflow??=beginWorkflowTiming('startup');
    if(this.usable&&reconnecting)this.finishWorkflow??=beginWorkflowTiming('reconnect');
    // Only an observed socket outage has a transport interval. One sample
    // covers repeated lost events until the socket actually becomes ready.
    if(this.usable&&offline)this.finishTransport??=beginWorkflowTiming('reconnect');
    if(!offline&&this.finishTransport){
      this.finishTransport('ready','all','transport');
      this.finishTransport=null;
    }
    if(!this.finishWorkflow||loading||reconnecting||workspaceFailure==='setup_retry')return;
    if(workspaceFailure==='setup_error'||workspaceFailure==='not_configured'){
      this.retireWorkflow('failed');
      return;
    }
    const observed=note?.active
      ?note.ready&&!note.pending&&!note.currentReadFailed&&note.snapshot
      :session.ready&&session.state?.read_success&&!session.state.stale;
    const empty=!note?.active&&!session.ready&&capabilities?.has_hidden_boards&&!visibleConfiguredTargets(capabilities).length;
    if(!observed&&!empty)return;
    const product=note?.active?'Note':session.ready?'Flagship':'all';
    this.usable=true;
    this.finishWorkflow?.('ready',product,empty?'workspace':'current');
    this.finishWorkflow=null;
  }
  retireWorkflow(outcome){
    this.finishTransport?.(outcome,'all','transport');
    this.finishTransport=null;
    this.finishWorkflow?.(outcome,'all','workspace');
    this.finishWorkflow=null;
    this.usable=false;
  }
  observe(connection,changed){
    if(this.connection!==connection){
      this.stopObserving?.();
      this.connection=connection;
      this.offline=connection?.connected===false;
      const lost=()=>{this.offline=true;changed();};
      const ready=()=>{this.offline=false;changed();};
      connection?.addEventListener?.('disconnected',lost);
      connection?.addEventListener?.('ready',ready);
      this.stopObserving=()=>{
        connection?.removeEventListener?.('disconnected',lost);
        connection?.removeEventListener?.('ready',ready);
      };
    }
    return this.offline||connection?.connected===false;
  }
  sync(reason,checking=false,offline=false){
    if(!reason){this.close();return;}
    if(!this.dialog?.isConnected){
      const dialog=this.host.ownerDocument.createElement('dialog');
      dialog.className='workspace-error';dialog.setAttribute('role','alertdialog');dialog.setAttribute('aria-labelledby','workspace-error-title');dialog.setAttribute('aria-describedby','workspace-error-help');
      dialog.innerHTML=`<section class="workspace-error-message"><h2 id="workspace-error-title" tabindex="-1"></h2><p id="workspace-error-help"></p><p data-log-help>Review the logs or integration settings, then check again.</p><nav aria-label="Application recovery"><button type="button" data-button-family="Secondary" data-open-logs title="Open VestaHome-filtered Home Assistant logs in a new tab. Look for VH-SETUP-FAILED and include its reference when reporting an issue.">Open logs</button><button type="button" data-button-family="Secondary" data-open-integration title="Open integration settings in a new tab. Your current draft stays here.">Integration settings</button><button type="button" data-button-family="Primary" data-workspace-retry>Check again</button></nav></section>`;
      dialog.addEventListener('cancel',event=>event.preventDefault());
      dialog.querySelector('[data-workspace-retry]').onclick=()=>this.retry();
      dialog.querySelector('[data-open-logs]').onclick=()=>this.host.ownerDocument.defaultView.open('/config/logs?filter=vestahome','_blank','noopener');
      dialog.querySelector('[data-open-integration]').onclick=()=>this.host.ownerDocument.defaultView.open('/config/integrations/integration/vestahome','_blank','noopener');
      this.host.shadowRoot.append(dialog);this.dialog=dialog;
    }
    const setup=reason==='setup_retry',empty=reason==='not_configured',reconnecting=reason==='reconnecting';
    this.dialog.querySelector('h2').textContent=reconnecting?'Reconnecting to VestaHome':empty?'No boards are configured':setup?'VestaHome Assistant is waiting to start':'VestaHome Assistant could not start';
    this.dialog.querySelector('#workspace-error-help').textContent=reconnecting?'Waiting for Home Assistant. Your draft is retained.':empty?'Add a Vestaboard or Playground in Integration settings, then check again.':setup?'Home Assistant is retrying setup. Your draft is retained.':'The workspace is unavailable. Your draft is retained.';
    this.dialog.querySelector('[data-log-help]').hidden=empty||reconnecting;
    const logs=this.dialog.querySelector('[data-open-logs]');
    const integration=this.dialog.querySelector('[data-open-integration]');
    const retry=this.dialog.querySelector('[data-workspace-retry]');
    // A hidden or disabled button loses focus before close can restore the draft.
    // Keep focus in recovery only if the action about to disappear owns it.
    const active=this.host.shadowRoot.activeElement;
    if(((offline||checking)&&active===retry)||(reconnecting&&(active===logs||active===integration))){
      this.dialog.querySelector('h2').focus({preventScroll:true});
    }
    logs.hidden=integration.hidden=reconnecting;
    retry.hidden=offline;retry.disabled=offline||checking;
    retry.textContent=checking?'Checking…':reconnecting?'Reconnect':'Check again';
    this.host.toggleAttribute('workspace-reconnecting',reconnecting);
    this.host.toggleAttribute('workspace-error',true);
    if(this.host.isConnected)this.coverWorkspace();
  }
  coverWorkspace(){
    const root=this.host.shadowRoot;
    // A modal in a shadow tree still makes the entire HA document inert. Keep
    // recovery in the panel and suspend only this workspace's existing modals.
    if(!this.dialog.open)this.previousFocus=root.activeElement;
    for(const popup of root.querySelectorAll('dialog:modal')){
      // close queues an event. This temporary demotion is not a user dismissal.
      popup.addEventListener('close',event=>event.stopImmediatePropagation(),{capture:true,once:true});
      popup.close();
      popup.open=true;
      this.modals.push(popup);
    }
    for(const node of root.children){
      if(node===this.dialog||node.inert||node.tagName==='STYLE')continue;
      node.inert=true;
      this.paused.add(node);
    }
    if(this.dialog.open)return;
    // Setting open directly avoids moving focus away from HA's navigation.
    this.dialog.open=true;
    if(this.previousFocus)this.dialog.querySelector('h2').focus({preventScroll:true});
  }
  close(){
    this.host.removeAttribute('workspace-reconnecting');
    this.host.removeAttribute('workspace-error');
    if(!this.dialog?.open)return;
    const restoreFocus=this.dialog.contains(this.host.shadowRoot.activeElement);
    this.dialog.close();
    for(const node of this.paused)node.inert=false;
    this.paused.clear();
    for(const popup of this.modals){
      if(!popup.open||!popup.isConnected||!this.host.getClientRects().length)continue;
      popup.open=false;
      popup.showModal();
    }
    this.modals=[];
    if(restoreFocus&&this.previousFocus?.isConnected)this.previousFocus.focus({preventScroll:true});
    this.previousFocus=null;
  }
  dispose(){
    this.retireWorkflow('cancelled');
    this.stopObserving?.();this.stopObserving=null;this.connection=null;
    this.close();this.dialog?.remove();this.dialog=null;
  }
}
