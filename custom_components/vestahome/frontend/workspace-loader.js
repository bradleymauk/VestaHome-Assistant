// This entry point deliberately has no imports. It can show recovery before
// the versioned workspace or any of its dependencies have loaded.
const WORKSPACE='vestahome-workspace';
const revisions=new Map();
const DELAYS=[1000,...Array(47).fill(2000)]; // Keep the 95-second retry window.
const IMPORT_ATTEMPTS=4;

export class WorkspaceLoader extends HTMLElement{
  constructor(){
    super();
    this.attachShadow({mode:'open'});
    this.shadowRoot.innerHTML=`
      <style>
        :host{display:block}
        .startup-recovery:has(>dialog[open]){box-sizing:border-box;display:grid;place-items:center;
          min-height:calc(100dvh - var(--header-height,56px));padding:32px;background:#08090a}
        dialog{box-sizing:border-box;position:static;width:fit-content;max-width:min(100%,720px);
          margin:0;border:1px solid var(--vh-text-error,#f04747);border-radius:12px;padding:32px;
          background:var(--vh-surface-window,#111315);color:var(--vh-text-primary,#f6f1e8);text-align:center}
        h2{margin:0 0 16px;color:var(--vh-text-error,#f04747);font-size:28px;line-height:1.3}
        p{font-size:16px;line-height:1.6}
        nav{display:flex;align-items:center;justify-content:center;gap:16px;flex-wrap:wrap;margin-top:24px}
        nav>a,nav>button{box-sizing:border-box;padding:10px 13px;border:1px solid transparent;border-radius:8px;
          cursor:pointer;font-family:inherit;font-size:16px;font-weight:400;line-height:1.3;text-decoration:none;
          background:var(--vh-surface-action,#3a3f44);color:inherit}
        nav>button{background:var(--vh-accent-color,#ff8000);color:var(--vh-text-on-accent,#171a1d)}
        nav>:is(a,button):focus-visible{outline:2px solid var(--vh-accent-color,#ff8000);outline-offset:2px}
      </style>
      <div class="startup-recovery"><dialog aria-labelledby="vh-loader-title" aria-describedby="vh-loader-help">
        <h2 id="vh-loader-title">Reconnecting to VestaHome</h2>
        <p id="vh-loader-help" role="status"></p>
        <nav aria-label="Application recovery">
          <a href="/config/logs?filter=vestahome" target="_blank" rel="noopener">Open logs</a>
          <a href="/config/integrations/integration/vestahome" target="_blank" rel="noopener">Integration settings</a>
          <button type="button">Reconnect</button>
        </nav>
      </dialog></div>`;
    this.dialog=this.shadowRoot.querySelector('dialog');
    this.help=this.dialog.querySelector('p');
    this.button=this.dialog.querySelector('button');
    this.dialog.addEventListener('cancel',event=>event.preventDefault());
    this.button.onclick=()=>{
      if(this.reloadRequired)this.ownerDocument.defaultView.location.reload();
      else this.start();
    };
  }
  set hass(value){this._hass=value;if(this.workspace)this.workspace.hass=value;}
  connectedCallback(){if(!this.workspace)this.start();}
  disconnectedCallback(){
    this.clearTimer(this.retryTimer);
    this.scope=null;
    this.dialog.close();
  }
  start(){
    if(!this.isConnected||this.workspace)return;
    if(this.scope){
      if(!this.scope.running){this.clearTimer(this.retryTimer);this.load(this.scope);}
      return;
    }
    this.reloadRequired=false;
    this.button.textContent='Reconnect';
    this.help.textContent='Waiting for Home Assistant. VestaHome will reconnect automatically.';
    // An inline dialog cannot block Home Assistant if it retains this panel offscreen.
    if(!this.dialog.open)this.dialog.show();
    this.load(this.scope={attempt:0});
  }
  async readRevision(){
    const response=await fetch('/vestahome-frontend-revision',{cache:'no-store',signal:AbortSignal.timeout(8000)});
    if(!response.ok)throw new Error('Workspace assets are not available.');
    const revision=await response.text();
    if(!/^[0-9a-f]{24}$/.test(revision))throw new Error('Invalid workspace asset revision.');
    return revision;
  }
  importWorkspace(url){return import(url);}
  setTimer(callback,delay){return setTimeout(callback,delay);}
  clearTimer(timer){clearTimeout(timer);}
  async load(scope){
    let deadline;
    scope.running=true;
    try{
      if(!customElements.get(WORKSPACE)){
        const revision=await this.readRevision();
        if(this.scope!==scope)return;
        if(!customElements.get(WORKSPACE)){
          const attempt=revisions.get(revision)||0;
          if(attempt>=IMPORT_ATTEMPTS){this.showManualRecovery(true);return;}
          revisions.set(revision,attempt+1);
          const directory=revision+(attempt?'-retry-'+attempt:'');
          await Promise.race([
            this.importWorkspace('/vestahome-static/'+directory+'/index.js'),
            new Promise((_,reject)=>{deadline=this.setTimer(()=>reject(new Error('Workspace assets timed out.')),15000);}),
          ]);
        }
      }
      if(this.scope!==scope)return;
      if(!customElements.get(WORKSPACE))throw new Error('Workspace is not available.');
      const workspace=this.ownerDocument.createElement(WORKSPACE);
      if(this._hass)workspace.hass=this._hass;
      this.shadowRoot.append(workspace);
      this.workspace=workspace;
      this.scope=null;
      this.dialog.close();
    }catch{
      if(this.scope!==scope)return;
      if(scope.attempt===DELAYS.length){this.showManualRecovery(false);return;}
      this.retryTimer=this.setTimer(()=>this.load(scope),DELAYS[scope.attempt++]);
    }finally{scope.running=false;this.clearTimer(deadline);}
  }
  showManualRecovery(reload){
    this.scope=null;
    this.reloadRequired=reload;
    this.help.textContent=reload?'Reload this tab to try loading VestaHome again.':'Home Assistant has not responded. Select Reconnect to try again.';
    this.button.textContent=reload?'Reload':'Reconnect';
  }
}

if(!customElements.get('vestahome-workspace-loader'))customElements.define('vestahome-workspace-loader',WorkspaceLoader);
