import {ManagePanel} from '../../custom_components/vestahome/frontend/manage-panel.js';
import {renderBoard} from '../../custom_components/vestahome/frontend/board-renderer.js';

export const recordId=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';

// Both lists are mounted inside Manage. Keep their transport, adoption and
// selection contracts separate, but exercise the same focus and refresh owner.
export function managedRecordFixture(document,active,panel){
  const create=document.createElement,root={activeElement:null},nodes=new Map();
  let created=0,paints=0,host;
  document.createElement=tag=>{
    created++;const node=create(tag);node.ownerDocument=document;node.getRootNode=()=>root;let text='';
    Object.defineProperty(node,'textContent',{get:()=>text,set:value=>{text=value;node.replaceChildren();}});
    node.classList.toggle=(name,on)=>on?node.classList.add(name):node.classList.remove(name);
    node.matches=selector=>selector.split(',').some(part=>part==='[data-close]'&&Object.hasOwn(node.dataset,'close')||part==='[data-cancel]'&&Object.hasOwn(node.dataset,'cancel'));
    node.focus=options=>{root.activeElement=node;if(host&&!options?.preventScroll){host.scrollTop=0;host.scrollLeft=0;}};
    return node;
  };
  const dialog=document.createElement('dialog');dialog.open=true;
  host=document.createElement('div');dialog.append(host);
  nodes.set(active==='history'?'[data-entries]':'[data-rows]',host);
  const manager=Object.assign(Object.create(ManagePanel.prototype),{
    active,[active]:panel,refreshAction:document.createElement('button'),refreshFooter:document.createElement('footer'),
  });
  Object.assign(panel,{dialog,manager,epoch:1,working:false,
    q(selector){
      if(!nodes.has(selector)){const node=document.createElement('div');nodes.set(selector,node);dialog.append(node);}
      return nodes.get(selector);
    },
    renderer(element,cells,...args){paints++;renderBoard(element,cells,...args);},
  });
  panel.q('[data-refresh]').hidden=true;
  return {panel,host,root,stats:()=>({created,paints}),cleanup:()=>{document.createElement=create;}};
}
