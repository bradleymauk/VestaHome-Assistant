// Production History owner and renderer; only DOM and transport are synthetic.
import {HistoryPanel} from '../../custom_components/vestahome/frontend/history-panel.js';
import {renderBoard} from '../../custom_components/vestahome/frontend/board-renderer.js';
export const historyRenderId=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';

export function historyRenderFixture(document,size=30){
  const create=document.createElement,root={activeElement:null},nodes=new Map();let created=0,paints=0,clears=0;
  let host;
  document.createElement=tag=>{
    created++;const node=create(tag);node.ownerDocument=document;node.getRootNode=()=>root;let text='';
    Object.defineProperty(node,'textContent',{get:()=>text,set:value=>{text=value;node.replaceChildren();}});
    node.focus=options=>{root.activeElement=node;if(host&&!options?.preventScroll){host.scrollTop=0;host.scrollLeft=0;}};
    return node;
  };
  const dialog=document.createElement('dialog');dialog.open=true;host=document.createElement('div');dialog.append(host);host.scrollTop=145;host.scrollLeft=13;
  const connection={connected:true},reads=[],writes=[],hoverReads=[];
  const panel=Object.assign(Object.create(HistoryPanel.prototype),{dialog,confirm:{open:false},epoch:1,working:false,selection:new Set(),anchor:null,metadata:{display:{Blank:'',S:'S',A:'A',B:'B'}},
    workspace:{isConnected:true,_hass:{connection},shadowRoot:root,values:new Set(['Blank','S','A','B']),draft:{revision:1},session:{generation:1}},
    client:{generation:1,pending:null,busy:false,get:async(scope,entry)=>{reads.push({scope,entry});return {...entry,message:{bits:Array.from({length:6},()=>Array(22).fill('A'))}};},delete:async payload=>writes.push(payload)},
    hover:{cancel(){},bind(row,read,valid){hoverReads.push({row,read,valid});}},
    renderer:(element,cells,...args)=>{paints++;renderBoard(element,cells,...args);}});
  panel.q=selector=>{if(selector==='[data-entries]')return host;if(!nodes.has(selector)){const node=document.createElement('div');nodes.set(selector,node);dialog.append(node);}return nodes.get(selector);};
  const clear=panel.clear.bind(panel);panel.clear=()=>{clears++;clear();};
  const page={schema_version:5,initialized:true,store_id:historyRenderId(100),collection:historyRenderId(101),snapshot:'a'.repeat(64),revision:'1',entries:Array.from({length:size},(_,i)=>({id:historyRenderId(i+1),identity:historyRenderId(i+1),kind:'board',target_id:'synthetic',target_name:'Synthetic board '+i,source:'playground',author:'Codex',author_accent:'#3B82F6',published_utc:'2026-11-20T12:00:00Z'}))};
  panel.adopt(page);panel.controls();
  const adopt=change=>{const next=structuredClone(panel.scope);next.revision=String(BigInt(next.revision)+1n);change?.(next);panel.adopt(next,{retain:true});panel.controls();return next;};
  return {panel,host,root,page,reads,writes,hoverReads,adopt,stats:()=>({created,paints,clears}),cleanup:()=>{document.createElement=create;}};
}
