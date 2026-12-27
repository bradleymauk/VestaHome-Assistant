import {RotationCarousel,rotationTimingCaption} from './rotation-components.js';
import {validateRotation} from './rotation-definition.js';
import {historyCapturedTime as capturedTime} from './library-client.js';
import {renderStoredBoardPreview} from './board-renderer.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID} from './note-board-settings.js';
import {captureBrowserAuthority} from './record-read-scope.js';

export const rotationHistoryProduct=row=>row.product==='Note'||row.target_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID?'Note':'Flagship';

// The History tab owns selection, confirmation and deletion. Manage owns focus.
// This adapter reads the shared Board and Rotation timeline and its run evidence.
export class MixedHistory{
  constructor(panel){this.panel=panel;}
  async request(payload,{settleOutcome=false}={}){
    const panel=this.panel,hass=panel.workspace._hass,epoch=panel.epoch;
    const authority=captureBrowserAuthority(hass);
    const current=()=>authority(panel.workspace._hass)&&hass?.connection?.connected!==false;
    const attached=()=>epoch===panel.epoch&&panel.dialog.open;
    if(!attached()||!current())throw new Error('History changed.');
    const reply=await hass.callWS({type:'vestahome/library',action:'request',payload:JSON.stringify({version:2,...payload})});
    if(!current()||!settleOutcome&&!attached())throw new Error('History changed.');
    if(typeof reply?.payload!=='string'||new TextEncoder().encode(reply.payload).length>262144)throw new Error('History unavailable.');
    const value=JSON.parse(reply.payload);if(value.version!==2)throw new Error('History unavailable.');return value.result;
  }
  async page(){
    const panel=this.panel,hass=panel.workspace._hass,epoch=panel.epoch;
    const current=captureBrowserAuthority(hass);
    const status=await hass.callWS({type:'vestahome/library',action:'status'});
    if(epoch!==panel.epoch||!panel.dialog.open||!current(panel.workspace._hass)||hass.connection?.connected===false)throw new Error('History changed.');
    if(status?.state!=='ready')throw new Error('History unavailable.');
    // A native Rotation can already have published before shared execution is provisioned.
    // Only a host without a connected catalog uses the ordinary History owner.
    if(status.connected!==true)return null;
    const policy=await this.request({op:'policy'});
    // Both editors review the same timeline. The opening editor limits reuse,
    // while the reviewed snapshot defines the scope of a deletion.
    const page=this.validate(await this.request({op:'rotation_history_mixed',collection:policy.collection}),policy.collection);
    if(page.policy_revision!==policy.policy_revision)throw new Error('History changed.');
    return page;
  }
  validate(page,collection){
    const id=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
    const counter=value=>typeof value==='string'&&/^(0|[1-9][0-9]{0,18})$/.test(value)&&BigInt(value)<2n**63n;
    if(page?.collection!==collection||page.schema_version!==5||!id(page.store_id)||!counter(page.revision)||!counter(page.policy_revision)||typeof page.snapshot!=='string'||!/^[0-9a-f]{64}$/.test(page.snapshot)||typeof page.initialized!=='boolean'||!Array.isArray(page.entries)||page.entries.length>30)throw new Error('History unavailable.');
    const seen=new Set();
    for(const row of page.entries){
      if(!id(row.id)||!id(row.identity)||seen.has(row.id)||!['board','rotation'].includes(row.kind)||!capturedTime(row.published_utc)||typeof row.target_name!=='string'||row.target_name.length>100||!row.target_name.length||Object.hasOwn(row,'message')||Object.hasOwn(row,'definition')||row.kind==='rotation'&&(!counter(row.revision)||row.revision==='0'))throw new Error('History unavailable.');
      seen.add(row.id);
    }
    return page;
  }
  deletion(scope,payload){return Object.freeze({...payload,op:'rotation_history_hide',collection:scope.collection,snapshot:scope.snapshot,confirmed:true});}
  async remove(payload,recovering=false){
    const request={op:payload.op,collection:payload.collection,operation:payload.operation_id,snapshot:payload.snapshot,
      identities:payload.identities,confirmed:payload.confirmed,...(payload.product?{product:payload.product}:{}),
      ...(recovering?{original_only:true}:{})};
    const page=this.validate(await this.request(request,{settleOutcome:true}),payload.collection);
    if(page.store_id!==payload.store_id||BigInt(page.revision)<BigInt(payload.revision)||page.deletion?.operation_id!==payload.operation_id||page.deletion.deleted_count!==payload.identities.length||page.entries.some(row=>payload.identities.includes(row.id)))throw new Error('History deletion is not confirmed.');
    return page;
  }
  async readPage(scope,row,cursor,valid){
    const panel=this.panel,product=rotationHistoryProduct(row);
    const result=await this.request({op:'rotation_history_get',collection:scope.collection,identity:row.identity,revision:row.revision,cursor,...(product==='Note'?{product}:{})});
    valid();if(panel.scope!==scope||result.record?.id!==row.identity||result.record.revision!==row.revision)throw new Error('History changed.');
    if(product==='Note'&&result.record.target!==(row.target_id??VIRTUAL_NOTE_PLAYBACK_TARGET_ID)||
      product==='Flagship'&&result.record.target===VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
      throw new Error('History changed.');
    validateRotation(result.definition,panel.workspace.values,rotationHistoryProduct(row));
    if(result.cursor!==cursor||!Number.isInteger(result.total)||result.total<1||result.total>120||cursor>=result.total||result.definition.entries.length!==Math.min(16,result.total-cursor)||result.next_cursor!==(cursor+result.definition.entries.length<result.total?cursor+result.definition.entries.length:null))throw new Error('History changed.');
    return result;
  }
  async readAll(scope,row,valid){
    const policy=await this.request({op:'policy'});valid();
    if(policy.collection!==scope.collection||typeof policy.policy_revision!=='string'||!/^(0|[1-9][0-9]{0,18})$/.test(policy.policy_revision)||BigInt(policy.policy_revision)>=2n**63n)throw new Error('History changed.');
    let cursor=0,first=null,lastSlot=-1;const entries=[],identities=new Set(),savers=new Map();
    do{
      const page=await this.readPage(scope,row,cursor,valid);
      const pageSavers=page.record.last_savers;
      if(pageSavers!==undefined&&(!Array.isArray(pageSavers)||pageSavers.length!==page.definition.entries.length))throw new Error('History changed.');
      first??=page;
      if(page.total!==first.total||page.definition.frequency_minutes!==first.definition.frequency_minutes||page.definition.duration_minutes!==first.definition.duration_minutes||page.record.name!==first.record.name||!Array.isArray(page.slots)||page.slots.length!==page.definition.entries.length)throw new Error('History changed.');
      for(const [index,entry]of page.definition.entries.entries()){
        const slot=page.slots[index];
        if(identities.has(entry.id)||!Number.isInteger(slot?.slot)||slot.slot<=lastSlot||slot.slot>119||!capturedTime(slot.at_utc))throw new Error('History changed.');
        identities.add(entry.id);lastSlot=slot.slot;entries.push(entry);
        if(pageSavers?.[index])savers.set(entry.id,pageSavers[index]);
      }
      cursor=page.next_cursor;
    }while(cursor!==null);
    const after=await this.request({op:'policy'});valid();
    if(this.panel.scope!==scope||after.collection!==policy.collection||after.policy_revision!==policy.policy_revision||entries.length!==first.total||typeof first.record.name!=='string'||!first.record.name.length||first.record.name.length>80)throw new Error('History changed.');
    const {version,product,frequency_minutes,duration_minutes}=first.definition;
    const definition={version,...(product?{product}:{}),frequency_minutes,duration_minutes,entries};
    validateRotation(definition,this.panel.workspace.values,rotationHistoryProduct(row));
    return structuredClone({name:first.record.name,definition,savers});
  }
  async show(scope,row,valid){
    const panel=this.panel,{definition,savers}=await this.readAll(scope,row,valid);
    valid();panel.historyCarousel?.dispose();
    const content=panel.q('[data-preview]');content.replaceChildren();content.classList.add('rotation-history-preview');content.setAttribute('role','group');
    const parameters=document.createElement('p');parameters.className='record-preview-caption';
    const count=definition.entries.length;
    parameters.textContent=rotationTimingCaption(definition)+' · 1–'+count+' of '+count+' acknowledged boards';
    const carousel=document.createElement('div');content.append(carousel);
    panel.historyCarousel=new RotationCarousel(carousel,(host,message)=>{
      renderStoredBoardPreview(host,message,panel.workspace.capabilities.display,'Published rotation board',panel.renderer);
    });panel.historyCarousel.render(definition.entries,null,{synced:true,occurrences:definition.entries.map(entry=>({id:entry.id,board:entry.board,private:false,synced:true,last_saver:savers.get(entry.id)??null}))});
    content.append(parameters);
    panel.selected=row;panel.q('[data-detail]').hidden=false;
    const host=[...panel.q('[data-entries]').children].find(element=>element.dataset?.identity===row.id);host?.append(panel.q('[data-detail]'));
  }
}
