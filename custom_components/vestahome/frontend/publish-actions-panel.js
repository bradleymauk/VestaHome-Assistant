import {boardFeedback} from './board-feedback.js';
import {PublishActionPicker} from './publish-action-picker.js';
import {publishActionCard} from './publish-action-cards.js';

export const ACTION_TEXT=Object.freeze({title:'Home Assistant',help:'Choose one script for each Vestaboard or Playground. It starts after a successful manual or scheduled publish, including each rotation member. Publishing does not wait for the script to finish.',none:'No script',noneAttached:'No script attached',attach:'attach script',replace:'replace script',attachTitle:'Attach script',replaceTitle:'Replace script',remove:'remove attachment',cancel:'cancel',selectHelp:'Selecting a script does not run it.',search:'Search scripts',board:'Vestaboard',action:'Script',refresh:'refresh',save:'save',saved:'Script assignment saved.',unavailable:'Script assignments are unavailable. Refresh before saving again.',missing:'Selected script is missing or unavailable.',unsupported:'This assignment is not a script. Replace or remove it.',empty:'No scripts match.',noBoards:'No Vestaboards or Playgrounds are configured.',status:'Last script start',outcomes:Object.freeze({idle:'No script started',pending:'Starting',completed:'Script start accepted; see Home Assistant for execution details',failed:'Script could not be started; board publication is unchanged',uncertain:'Script start is uncertain; it will not be retried automatically',capacity:'Script was not started because its resource limit was reached'})});
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join(',')===[...keys].sort().join(',');
const text=(value,max)=>typeof value==='string'&&[...value].length<=max;
const selected=value=>value===null||exact(value,['version','registry_id','entity_id'])&&value.version===1&&text(value.registry_id,128)&&/^[A-Za-z0-9_-]+$/.test(value.registry_id)&&text(value.entity_id,140)&&/^(script|automation)\.[a-z0-9_]+$/.test(value.entity_id);
const stateValid=row=>typeof row.state==='string'&&['ready','running','unavailable'].includes(row.state)&&row.available===(row.state!=='unavailable');
export function actionSnapshot(value){
  if(!exact(value,['version','boards','actions'])||value.version!==1||!Array.isArray(value.boards)||value.boards.length>256||!Array.isArray(value.actions)||value.actions.length>4096)throw new Error(ACTION_TEXT.unavailable);
  const boards=new Set(),actions=new Set();
  for(const row of value.boards){if(!exact(row,['entry_id','name','baseline','selection','available','outcome'])||!text(row.entry_id,128)||!row.entry_id||boards.has(row.entry_id)||!text(row.name,256)||!text(row.baseline,64)||!/^[a-f0-9]{64}$/.test(row.baseline)||!selected(row.selection)||typeof row.available!=='boolean'||!Object.hasOwn(ACTION_TEXT.outcomes,row.outcome))throw new Error(ACTION_TEXT.unavailable);boards.add(row.entry_id);}
  for(const row of value.actions){if(!(exact(row,['version','registry_id','entity_id','name','available'])||exact(row,['version','registry_id','entity_id','name','available','state'])&&stateValid(row))||!selected({version:row.version,registry_id:row.registry_id,entity_id:row.entity_id})||!row.entity_id.startsWith('script.')||actions.has(row.registry_id)||!text(row.name,256)||typeof row.available!=='boolean')throw new Error(ACTION_TEXT.unavailable);actions.add(row.registry_id);}
  return structuredClone(value);
}
const element=(tag,value)=>{const node=document.createElement(tag);if(value!==undefined)node.textContent=value;return node;};
export class PublishActionsPanel{
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.epoch=0;this.busy=false;this.current=null;
    this.host=settings.q('[data-publish-actions]');this.form=element('form');this.body=element('div');this.feedback=element('p');boardFeedback(this.feedback);this.feedback.dataset.actionFeedback='';
    this.refresh=element('button',ACTION_TEXT.refresh);this.refresh.type='button';this.refresh.onclick=()=>this.open();const footer=element('footer');footer.append(this.refresh);
    this.form.append(this.body,this.feedback,footer);this.host.append(this.form);this.form.onsubmit=event=>event.preventDefault();this.draw();
  }
  active(epoch){return epoch===this.epoch&&this.workspace.isConnected&&this.settings.dialog.open&&this.settings.pageName==='home-assistant';}
  close(){this.epoch++;this.picker?.close();this.busy=false;this.current=null;boardFeedback(this.feedback);this.draw();}
  async request(action,fields={}){const hass=this.workspace.hass;if(!hass?.callWS)throw new Error(ACTION_TEXT.unavailable);return actionSnapshot(await hass.callWS({type:'vestahome/publish_actions',action,...fields}));}
  async run(action,success){
    if(this.busy)return;const epoch=this.epoch;this.busy=true;this.lock();boardFeedback(this.feedback);
    try{const value=await action();if(this.active(epoch)){this.current=value;this.draw();if(success)boardFeedback(this.feedback,success,'success');}}
    catch{if(this.active(epoch)){this.current=null;this.draw();boardFeedback(this.feedback,ACTION_TEXT.unavailable,'error');}}
    finally{if(this.active(epoch)){this.busy=false;this.lock();}}
  }
  open(){return this.run(()=>this.request('read'));}
  lock(){for(const input of this.body.querySelectorAll('button'))input.disabled=this.busy;this.refresh.disabled=this.busy;this.readRetry?.sync();}
  draw(){
    this.picker?.close();this.body.replaceChildren();this.target=null;this.body.className='publish-action-cards';
    if(!this.current){this.body.append(element('p',ACTION_TEXT.unavailable));this.lock();return;}
    if(!this.current.boards.length){this.body.append(element('p',ACTION_TEXT.noBoards));this.lock();return;}
    for(const target of this.current.boards)this.body.append(publishActionCard(target,this.current.actions,{text:ACTION_TEXT,hass:this.workspace.hass,identity:this.workspace.boardSettings?.boards.find(row=>row.entry_id===target.entry_id)||this.workspace.capabilities?.boards.find(row=>row.entry_id===target.entry_id)||target,choose:(row,opener)=>this.choose(row,opener),remove:row=>this.persist(row,''),inspect:(row,action)=>this.inspect(row,action)}));this.lock();
  }
  choose(target,opener){if(this.busy||!this.active(this.epoch)||!this.current?.boards.includes(target))return;this.picker?.close();this.picker=new PublishActionPicker(this,target,opener,ACTION_TEXT);}
  focusTarget(id){const card=[...this.body.querySelectorAll('.publish-action-card')].find(row=>row.dataset.entryId===id);(card?.querySelector('button')||this.refresh).focus();}
  inspect(target,action){
    if(this.busy||!this.active(this.epoch)||!this.current?.boards.includes(target)||!target.available||!this.current.actions.includes(action)||target.selection?.registry_id!==action.registry_id)return;
    this.settings.dialog.close();this.workspace.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:action.entity_id},bubbles:true,composed:true}));
  }
  persist(target=this.target,key=this.choices?.value){
    if(this.busy||!this.active(this.epoch)||!this.current?.boards.includes(target)||typeof key!=='string')return;const row=this.current.actions.find(item=>item.registry_id===key);
    if(key&&(!row||!row.available||!row.entity_id.startsWith('script.')))return;const selection=key?{version:1,registry_id:row.registry_id,entity_id:row.entity_id}:null;
    return this.run(()=>this.request('save',{entry_id:target.entry_id,baseline:target.baseline,selection}),ACTION_TEXT.saved);
  }
}
