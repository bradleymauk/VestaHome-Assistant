// Actual SchedulePanel adoption, selection and painting; synthetic DOM/transport.
import {SchedulePanel} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {connectedScheduleRow} from '../../custom_components/vestahome/frontend/connected-schedule-reader.js';
import {managedRecordFixture,recordId as scheduleRenderId} from './managed-record-fixture.mjs';

export function scheduleRenderFixture(document,size=32){
  const surface=managedRecordFixture(document,'scheduled',Object.create(SchedulePanel.prototype));
  const {panel,host,root}=surface;
  host.scrollTop=135;host.scrollLeft=17;
  const edit=document.createElement('dialog'),confirm=document.createElement('dialog');
  edit.open=confirm.open=false;
  const connection={connected:true};
  Object.assign(panel,{edit,confirm,selectedId:null,cancelSelection:new Set(),cancelAnchor:null,
    workspace:{isConnected:true,_hass:{connection},shadowRoot:root,specialBit:'Heart',values:new Set(['Blank','S','W']),capabilities:{display:{S:'S',W:'W'},boards:[]}},
    client:{connected:true,generation:1,pending:null,writer:{pending:null},reader:{clear(){}},disconnect(){this.generation++;}},
    connectedWatch:{resume(){},stop(){},poke(){}}});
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
  return {...surface,page,reads,writes,select,adopt};
}
