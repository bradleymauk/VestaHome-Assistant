// Actual SchedulePanel adoption, selection and painting; synthetic DOM/transport.
import {SchedulePanel} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {connectedScheduleRow} from '../../custom_components/vestahome/frontend/connected-schedule-reader.js';
import {renderBoard} from '../../custom_components/vestahome/frontend/board-renderer.js';
import {recordNode} from './record-test-dom.mjs';

export const scheduleRenderId=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
export function scheduleRenderFixture(document,size=32){
  const original=document.createElement,root={activeElement:null},nodes=new Map();let created=0,paints=0;
  let host;
  document.createElement=tag=>{
    created++;const node=original(tag);node.ownerDocument=document;node.getRootNode=()=>root;let text='';
    Object.defineProperty(node,'textContent',{get:()=>text,set:value=>{text=value;node.replaceChildren();}});
    node.classList.toggle=(name,on)=>on?node.classList.add(name):node.classList.remove(name);
    node.matches=selector=>selector.split(',').some(part=>part==='[data-close]'&&Object.hasOwn(node.dataset,'close')||part==='[data-cancel]'&&Object.hasOwn(node.dataset,'cancel'));
    node.focus=options=>{root.activeElement=node;if(host&&!options?.preventScroll){host.scrollTop=0;host.scrollLeft=0;}};
    const insert=node.insertBefore.bind(node);node.insertBefore=(child,before)=>{insert(child,before);child.isConnected=true;};return node;
  };
  const dialog=document.createElement('dialog'),edit=document.createElement('dialog'),confirm=document.createElement('dialog');host=document.createElement('div');dialog.open=true;edit.open=confirm.open=false;
  dialog.append(host);host.scrollTop=135;host.scrollLeft=17;const connection={connected:true};
  const panel=Object.assign(Object.create(SchedulePanel.prototype),{dialog,edit,confirm,epoch:1,working:false,selectedId:null,cancelSelection:new Set(),cancelAnchor:null,
    workspace:{isConnected:true,_hass:{connection},shadowRoot:root,specialBit:'Heart',values:new Set(['Blank','S','W']),capabilities:{display:{S:'S',W:'W'},boards:[]}},
    client:{connected:true,generation:1,pending:null,writer:{pending:null},reader:{clear(){}},disconnect(){this.generation++;}},
    connectedWatch:{resume(){},stop(){},poke(){}},
    renderer:(element,cells,...args)=>{paints++;renderBoard(element,cells,...args);}});
  panel.q=key=>{if(key==='[data-rows]')return host;if(!nodes.has(key)){const node=document.createElement('div');nodes.set(key,node);dialog.append(node);}return nodes.get(key);};
  panel.bulkCancel=panel.q('[data-bulk-cancel]');panel.capturedPreview=document.createElement('div');
  edit.querySelector=()=>panel.q('[data-error]');
  const reviewControls=new Map();
  confirm.querySelector=selector=>{
    if(!reviewControls.has(selector))reviewControls.set(selector,document.createElement('button'));
    return reviewControls.get(selector);
  };
  confirm.showModal=()=>{confirm.open=true;};
  confirm.close=()=>{confirm.open=false;panel.action=null;};
  const entries=Array.from({length:size},(_,i)=>connectedScheduleRow({id:scheduleRenderId(i+1),series_id:scheduleRenderId(i+1),revision:1,target_id:i%2?'target-b':'target-a',
    local:'2027-01-01T12:00',zone:'UTC',repeat:'daily',state:'active',reason:'',private:false,redacted:false,own_group:true,can_edit:true,can_cancel:true,
    creator_computer:'synthetic',author:'Codex',author_accent:'#3B82F6',quiet_conflict:false,quiet_approved:false}));
  const page={state:'ready',connected:true,collection:scheduleRenderId(800),store_id:scheduleRenderId(900),executor:scheduleRenderId(999),generation:'1',policy_revision:'1',time_zone:'UTC',
    entries,targets:[{id:'target-a',name:'Synthetic board'},{id:'target-b',name:'Workshop'}]};
  const reads=[],writes=[];
  panel.client.request=async request=>{reads.push(request);return {message:{version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))}};};
  panel.client.list=async()=>structuredClone(panel.page);
  panel.client.change=async request=>{writes.push(request);const removed=new Set(request.entries?.map(row=>row.id)||[request.id]);return {...structuredClone(panel.page),generation:String(BigInt(panel.page.generation)+1n),entries:panel.page.entries.filter(row=>!removed.has(row.id))};};
  panel.adopt(structuredClone(page));
  panel.controls();
  panel.q('[data-status]');
  panel.q('[data-refresh]');
  const select=async(index=size-1)=>{const row=host.children[index],choice=row.querySelector('.schedule-select');await panel.selectEntry(panel.page.entries[index],row,choice);};
  const adopt=change=>{const next=structuredClone(panel.page);next.generation=String(BigInt(next.generation)+1n);change?.(next);panel.adopt(next);panel.controls();return next;};
  return {panel,host,root,page,reads,writes,select,adopt,stats:()=>({created,paints}),cleanup:()=>{document.createElement=original;}};
}
