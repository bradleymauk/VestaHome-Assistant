import test from 'node:test';
import assert from 'node:assert/strict';

test('Panel stays visible across manifest and module failures and mounts once with fresh HA context',async()=>{
  const revision='a'.repeat(24),workspaceTag='vestahome-workspace',timers=new Map(),imports=[],mounted=[];
  let sequence=0,defined=false,reads=0;
  const dialog={open:false,help:{},button:{},querySelector(tag){return tag==='p'?this.help:this.button;},addEventListener(){},show(){this.open=true;},close(){this.open=false;}};
  const previousElement=globalThis.HTMLElement,previousRegistry=globalThis.customElements;
  globalThis.HTMLElement=class{
    constructor(){this.isConnected=true;this.ownerDocument={createElement:tag=>({tag})};}
    attachShadow(){this.shadowRoot={querySelector:()=>dialog,append:node=>mounted.push(node)};}
  };
  globalThis.customElements={get:tag=>tag===workspaceTag&&defined?{}:null,define(){}};
  try{
    const {WorkspaceLoader}=await import('../../custom_components/vestahome/frontend/workspace-loader.js');
    const panel=new WorkspaceLoader();
    panel.readRevision=async()=>{if(++reads===1)throw Error('Home Assistant restarting');return revision;};
    panel.importWorkspace=async url=>{imports.push(url);if(imports.length===1)throw Error('Initial import failed');defined=true;};
    panel.setTimer=(callback,delay)=>{const token=++sequence;timers.set(token,{callback,delay});return token;};
    panel.clearTimer=token=>timers.delete(token);
    const step=()=>{const [id,timer]=timers.entries().next().value;timers.delete(id);return timer.callback();};
    panel.hass={connection:'before'};
    panel.connectedCallback();
    assert.equal(dialog.open,true);
    assert.match(dialog.help.textContent,/will reconnect automatically/);
    assert.match(panel.shadowRoot.innerHTML,/aria-label="Application recovery"/);
    assert.match(panel.shadowRoot.innerHTML,/href="\/config\/logs\?filter=vestahome"[^>]*>Open logs<\/a>/);
    assert.match(panel.shadowRoot.innerHTML,/href="\/config\/integrations\/integration\/vestahome"[^>]*>Integration settings<\/a>/);
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(timers.size,1);assert.equal([...timers.values()][0].delay,1000);
    await step();assert.equal(dialog.open,true);assert.equal([...timers.values()][0].delay,2000);
    panel.hass={connection:'after'};
    await step();
    assert.deepEqual(imports,['/vestahome-static/'+revision+'/index.js','/vestahome-static/'+revision+'-retry-1/index.js']);
    assert.deepEqual(mounted,[{tag:workspaceTag,hass:{connection:'after'}}]);
    assert.equal(dialog.open,false);
    assert.equal(timers.size,0);
    panel.disconnectedCallback();panel.connectedCallback();
    assert.equal(mounted.length,1);
  }finally{
    if(previousElement===undefined)delete globalThis.HTMLElement;else globalThis.HTMLElement=previousElement;
    if(previousRegistry===undefined)delete globalThis.customElements;else globalThis.customElements=previousRegistry;
  }
});
