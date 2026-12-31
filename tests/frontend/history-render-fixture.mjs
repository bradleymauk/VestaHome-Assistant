// Production History owner and renderer; only DOM and transport are synthetic.
import {HistoryPanel} from '../../custom_components/vestahome/frontend/history-panel.js';
import {ManagePanel,captureManageEditor} from '../../custom_components/vestahome/frontend/manage-panel.js';
import {managedRecordFixture,recordId as historyRenderId} from './managed-record-fixture.mjs';
export {historyRenderId};

export function beginHistoryEditor(history,button){
  const manager={history,workspace:history.workspace,scheduled:{},button};
  const {workspace}=history,note=workspace.notePlayground?.active?workspace.notePlayground:null;
  const product=note?'Note':'Flagship';
  workspace.entryId='reviewed-'+product;
  workspace.selectedBoard={activeAdapter:note,generation:1,stream:note?null:workspace.session,
    target:{entry_id:workspace.entryId,product,virtual:!!note}};
  ManagePanel.prototype.beginEditor.call(manager,captureManageEditor(manager));
}

export function bindHistoryEditor(panel,product,button){
  const {workspace}=panel;
  const note=workspace.notePlayground=product==='Note'?{active:true,canBrowse:true,generation:1,values:workspace.values}:null;
  beginHistoryEditor(panel,button);
  return note;
}

export function historyRenderFixture(document,size=30){
  const surface=managedRecordFixture(document,'history',Object.create(HistoryPanel.prototype));
  const {panel,host,root}=surface;
  host.scrollTop=145;host.scrollLeft=13;
  const connection={connected:true},reads=[],writes=[],hoverReads=[];let clears=0;
  Object.assign(panel,{confirm:{open:false},selection:new Set(),anchor:null,metadata:{display:{Blank:'',S:'S',A:'A',B:'B'}},
    workspace:{isConnected:true,_hass:{connection},shadowRoot:root,values:new Set(['Blank','S','A','B']),draft:{revision:1},session:{generation:1}},
    client:{generation:1,pending:null,busy:false,get:async(scope,entry)=>{reads.push({scope,entry});return {...entry,message:{bits:Array.from({length:6},()=>Array(22).fill('A'))}};},delete:async payload=>writes.push(payload)},
    hover:{cancel(){},bind(row,read,valid){hoverReads.push({row,read,valid});}}});
  const clear=panel.clear.bind(panel);panel.clear=()=>{clears++;clear();};
  const page={schema_version:5,initialized:true,store_id:historyRenderId(100),collection:historyRenderId(101),snapshot:'a'.repeat(64),revision:'1',entries:Array.from({length:size},(_,i)=>({id:historyRenderId(i+1),identity:historyRenderId(i+1),kind:'board',target_id:'synthetic',target_name:'Synthetic board '+i,source:'playground',author:'Codex',author_accent:'#3B82F6',published_utc:'2026-11-20T12:00:00Z'}))};
  bindHistoryEditor(panel,'Flagship');
  panel.adopt(page);panel.controls();
  const adopt=change=>{const next=structuredClone(panel.scope);next.revision=String(BigInt(next.revision)+1n);change?.(next);panel.adopt(next,{retain:true});panel.controls();return next;};
  return {...surface,page,reads,writes,hoverReads,adopt,stats:()=>({...surface.stats(),clears})};
}
