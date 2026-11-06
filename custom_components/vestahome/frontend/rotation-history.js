import {RotationCarousel,validateRotation,rotationTimingCaption} from './rotation-components.js';
import {historyCapturedTime as capturedTime} from './library-client.js';

// The normal History dialog owns selection, focus, confirmation and deletion.
// This adapter supplies typed run evidence through that same ordered list.
export class RotationHistory{
  constructor(panel){this.panel=panel;}
  async request(payload){
    const panel=this.panel,hass=panel.workspace._hass,epoch=panel.epoch;
    const current=()=>{if(epoch!==panel.epoch||!panel.dialog.open||panel.workspace._hass?.connection!==hass?.connection)throw new Error('History changed.');};
    current();
    const reply=await hass.callWS({type:'vestahome/library',action:'request',payload:JSON.stringify({version:2,...payload})});
    current();
    if(typeof reply?.payload!=='string'||new TextEncoder().encode(reply.payload).length>262144)throw new Error('History unavailable.');
    const value=JSON.parse(reply.payload);if(value.version!==2)throw new Error('History unavailable.');return value.result;
  }
  async page(){
    const panel=this.panel,hass=panel.workspace._hass,epoch=panel.epoch;
    const status=await hass.callWS({type:'vestahome/library',action:'status'});
    if(epoch!==panel.epoch||!panel.dialog.open||panel.workspace._hass?.connection!==hass?.connection)throw new Error('History changed.');
    if(status?.state!=='ready')throw new Error('History unavailable.');
    // Legacy stores cannot interpret v2 policy requests. Keep their ordinary
    // History owner; a failed connected request must never downgrade to it.
    if(status.connected!==true)return null;
    const policy=await this.request({op:'policy'});if(policy.rotation_execution!==1)return null;
    return this.validate(await this.request({op:'rotation_history_mixed',collection:policy.collection}),policy.collection);
  }
  validate(page,collection){
    const id=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
    const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
    if(page?.collection!==collection||page.schema_version!==5||!id(page.store_id)||!counter(page.revision)||typeof page.snapshot!=='string'||!/^[0-9a-f]{64}$/.test(page.snapshot)||typeof page.initialized!=='boolean'||!Array.isArray(page.entries)||page.entries.length>30)throw new Error('History unavailable.');
    const seen=new Set();
    for(const row of page.entries){
      if(!id(row.id)||!id(row.identity)||seen.has(row.id)||!['board','rotation'].includes(row.kind)||!capturedTime(row.published_utc)||typeof row.target_name!=='string'||row.target_name.length>100||!row.target_name.length||Object.hasOwn(row,'message')||Object.hasOwn(row,'definition')||row.kind==='rotation'&&(!counter(row.revision)||row.revision==='0'))throw new Error('History unavailable.');
      seen.add(row.id);
    }
    return page;
  }
  deletion(scope,payload){return Object.freeze({...payload,op:'rotation_history_hide',collection:scope.collection,snapshot:scope.snapshot,confirmed:true});}
  async remove(payload){
    const page=this.validate(await this.request({op:payload.op,collection:payload.collection,operation:payload.operation_id,snapshot:payload.snapshot,identities:payload.identities,confirmed:payload.confirmed}),payload.collection);
    if(page.deletion?.operation_id!==payload.operation_id||page.deletion.deleted_count!==payload.identities.length||page.entries.some(row=>payload.identities.includes(row.id)))throw new Error('History deletion is not confirmed.');
    return page;
  }
  async readPage(scope,row,cursor,valid){
    const panel=this.panel,result=await this.request({op:'rotation_history_get',collection:scope.collection,identity:row.identity,revision:row.revision,cursor});
    valid();if(panel.scope!==scope||result.record?.id!==row.identity||result.record.revision!==row.revision)throw new Error('History changed.');
    validateRotation(result.definition,panel.workspace.values);
    if(result.cursor!==cursor||!Number.isInteger(result.total)||result.total<1||result.total>120||cursor>=result.total||result.definition.entries.length!==Math.min(16,result.total-cursor)||result.next_cursor!==(cursor+result.definition.entries.length<result.total?cursor+result.definition.entries.length:null))throw new Error('History changed.');
    return result;
  }
  async readAll(scope,row,valid){
    const policy=await this.request({op:'policy'});valid();
    if(policy.collection!==scope.collection||typeof policy.policy_revision!=='string'||!/^(0|[1-9][0-9]{0,18})$/.test(policy.policy_revision)||BigInt(policy.policy_revision)>=2n**63n)throw new Error('History changed.');
    let cursor=0,first=null,lastSlot=-1;const entries=[],identities=new Set();
    do{
      const page=await this.readPage(scope,row,cursor,valid);
      first??=page;
      if(page.total!==first.total||page.definition.frequency_minutes!==first.definition.frequency_minutes||page.definition.duration_minutes!==first.definition.duration_minutes||page.record.name!==first.record.name||!Array.isArray(page.slots)||page.slots.length!==page.definition.entries.length)throw new Error('History changed.');
      for(const [index,entry]of page.definition.entries.entries()){
        const slot=page.slots[index];
        if(identities.has(entry.id)||!Number.isInteger(slot?.slot)||slot.slot<=lastSlot||slot.slot>119||!capturedTime(slot.at_utc))throw new Error('History changed.');
        identities.add(entry.id);lastSlot=slot.slot;entries.push(entry);
      }
      cursor=page.next_cursor;
    }while(cursor!==null);
    const after=await this.request({op:'policy'});valid();
    if(this.panel.scope!==scope||after.collection!==policy.collection||after.policy_revision!==policy.policy_revision||entries.length!==first.total||typeof first.record.name!=='string'||!first.record.name.length||first.record.name.length>80)throw new Error('History changed.');
    const definition={version:1,frequency_minutes:first.definition.frequency_minutes,duration_minutes:first.definition.duration_minutes,entries};
    validateRotation(definition,this.panel.workspace.values);return structuredClone({name:first.record.name,definition});
  }
  async show(scope,row,cursor,valid){
    const panel=this.panel,result=await this.readPage(scope,row,cursor,valid);
    const content=panel.q('[data-preview]');content.replaceChildren();content.classList.add('rotation-history-preview');content.setAttribute('role','group');
    const parameters=document.createElement('p');parameters.className='record-preview-caption';parameters.textContent=rotationTimingCaption(result.definition);
    const carousel=document.createElement('div');content.append(carousel);
    new RotationCarousel(carousel,(host,message)=>panel.renderer(host,message.bits.flat(),panel.workspace.capabilities.display,-1,[],'Published rotation board')).render(result.definition.entries,null,{offset:cursor});
    content.append(parameters);
    const paging=document.createElement('p');paging.textContent=(cursor+1)+'–'+(cursor+result.definition.entries.length)+' of '+result.total+' acknowledged boards';content.append(paging);
    const controls=document.createElement('div');controls.className='record-preview-paging';controls.setAttribute('role','group');controls.setAttribute('aria-label','Published rotation pages');content.append(controls);
    for(const [label,next] of [['previous',cursor-16],['next',result.next_cursor]]){
      const button=document.createElement('button');button.type='button';button.textContent=label;button.disabled=next===null||next<0;
      button.onclick=()=>panel.run(check=>this.show(scope,row,next,check));controls.append(button);
    }
    panel.selected=row;panel.q('[data-detail]').hidden=false;
    const host=[...panel.q('[data-entries]').children].find(element=>element.dataset?.identity===row.id);host?.append(panel.q('[data-detail]'));
  }
}
