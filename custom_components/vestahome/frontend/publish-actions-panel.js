import {boardFeedback} from './board-feedback.js';

export const ACTION_TEXT=Object.freeze({title:'Home Assistant',help:'Choose a script or automation for each physical Vestaboard. It runs after successful manual and scheduled publishes, including each rotation member. Automation conditions are respected.',none:'No action',search:'Search scripts and automations',board:'Vestaboard',action:'After publication',refresh:'refresh',save:'save',saved:'Publish action saved.',unavailable:'Publish actions are unavailable. Refresh before saving again.',missing:'Selected action is missing or unavailable.',empty:'No scripts or automations match.',noBoards:'No physical Vestaboards are configured.',status:'Last action',outcomes:Object.freeze({idle:'No action run',pending:'Running',completed:'Action finished or was skipped by its conditions',failed:'Action failed; board publication is unchanged',uncertain:'Action outcome is uncertain; it will not be retried automatically',capacity:'Action was not started because its resource limit was reached'})});
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join(',')===[...keys].sort().join(',');
const text=(value,max)=>typeof value==='string'&&[...value].length<=max;
const selected=value=>value===null||exact(value,['version','registry_id','entity_id'])&&value.version===1&&text(value.registry_id,128)&&/^[A-Za-z0-9_-]+$/.test(value.registry_id)&&text(value.entity_id,140)&&/^(script|automation)\.[a-z0-9_]+$/.test(value.entity_id);
export function actionSnapshot(value){
  if(!exact(value,['version','boards','actions'])||value.version!==1||!Array.isArray(value.boards)||value.boards.length>256||!Array.isArray(value.actions)||value.actions.length>4096)throw new Error(ACTION_TEXT.unavailable);
  const boards=new Set(),actions=new Set();
  for(const row of value.boards){if(!exact(row,['entry_id','name','baseline','selection','available','outcome'])||!text(row.entry_id,128)||!row.entry_id||boards.has(row.entry_id)||!text(row.name,256)||!text(row.baseline,64)||!/^[a-f0-9]{64}$/.test(row.baseline)||!selected(row.selection)||typeof row.available!=='boolean'||!Object.hasOwn(ACTION_TEXT.outcomes,row.outcome))throw new Error(ACTION_TEXT.unavailable);boards.add(row.entry_id);}
  for(const row of value.actions){if(!exact(row,['version','registry_id','entity_id','name','available'])||!selected({version:row.version,registry_id:row.registry_id,entity_id:row.entity_id})||actions.has(row.registry_id)||!text(row.name,256)||typeof row.available!=='boolean')throw new Error(ACTION_TEXT.unavailable);actions.add(row.registry_id);}
  return structuredClone(value);
}
const element=(tag,value)=>{const node=document.createElement(tag);if(value!==undefined)node.textContent=value;return node;};
export class PublishActionsPanel{
  constructor(settings){
    this.settings=settings;this.workspace=settings.workspace;this.epoch=0;this.busy=false;this.current=null;
    this.host=settings.q('[data-publish-actions]');this.form=element('form');this.body=element('div');this.feedback=element('p');boardFeedback(this.feedback);this.feedback.dataset.actionFeedback='';
    this.refresh=element('button',ACTION_TEXT.refresh);this.refresh.type='button';this.refresh.onclick=()=>this.open();this.save=element('button',ACTION_TEXT.save);this.save.type='submit';this.save.className='primary';const footer=element('footer');footer.append(this.refresh,this.save);
    this.form.append(this.body,this.feedback,footer);this.host.append(this.form);this.form.onsubmit=event=>{event.preventDefault();this.persist();};this.draw();
  }
  active(epoch){return epoch===this.epoch&&this.workspace.isConnected&&this.settings.dialog.open&&this.settings.pageName==='home-assistant';}
  close(){this.epoch++;this.busy=false;this.current=null;boardFeedback(this.feedback);this.draw();}
  async request(action,fields={}){const hass=this.workspace.hass;if(!hass?.callWS)throw new Error(ACTION_TEXT.unavailable);return actionSnapshot(await hass.callWS({type:'vestahome/publish_actions',action,...fields}));}
  async run(action,success){
    if(this.busy)return;const epoch=this.epoch;this.busy=true;this.lock();boardFeedback(this.feedback);
    try{const value=await action();if(this.active(epoch)){this.current=value;this.draw();if(success)boardFeedback(this.feedback,success,'success');}}
    catch{if(this.active(epoch)){this.current=null;this.draw();boardFeedback(this.feedback,ACTION_TEXT.unavailable,'error');}}
    finally{if(this.active(epoch)){this.busy=false;this.lock();}}
  }
  open(){return this.run(()=>this.request('read'));}
  lock(){for(const input of this.body.querySelectorAll('input,select'))input.disabled=this.busy;this.refresh.disabled=this.busy;this.save.disabled=this.busy||!this.current||!this.target;}
  draw(){
    const selectedBoard=this.board?.value,searchValue=this.search?.value||'';const help=element('p',ACTION_TEXT.help);help.className='muted';this.body.replaceChildren(help);this.target=null;
    if(!this.current){this.body.append(element('p',ACTION_TEXT.unavailable));this.lock();return;}
    if(!this.current.boards.length){this.body.append(element('p',ACTION_TEXT.noBoards));this.lock();return;}
    this.board=element('select');this.board.setAttribute('aria-label',ACTION_TEXT.board);for(const row of this.current.boards){const option=element('option',row.name);option.value=row.entry_id;this.board.append(option);}if(this.current.boards.some(row=>row.entry_id===selectedBoard))this.board.value=selectedBoard;
    this.search=element('input');this.search.type='search';this.search.placeholder=ACTION_TEXT.search;this.search.setAttribute('aria-label',ACTION_TEXT.search);this.search.value=searchValue;
    this.choices=element('select');this.choices.setAttribute('aria-label',ACTION_TEXT.action);this.choices.size=6;this.description=element('p');this.description.className='muted';
    for(const [caption,input] of [[ACTION_TEXT.board,this.board],[ACTION_TEXT.search,this.search],[ACTION_TEXT.action,this.choices]]){const label=element('label',caption);label.append(input);this.body.append(label);}
    this.body.append(this.description);this.board.onchange=()=>this.options(true);this.search.oninput=()=>this.options(false);this.options(true);this.lock();
  }
  options(reset){
    const target=this.current.boards.find(row=>row.entry_id===this.board.value);this.target=target;if(!target)return;
    const previous=reset?target.selection?.registry_id||'':this.choices.value,query=this.search.value.trim().toLocaleLowerCase();this.choices.replaceChildren();const none=element('option',ACTION_TEXT.none);none.value='';this.choices.append(none);
    const chosen=this.current.actions.find(row=>row.registry_id===previous);let visible=0;
    for(const row of this.current.actions){if(row.registry_id!==previous&&!`${row.name} ${row.entity_id}`.toLocaleLowerCase().includes(query))continue;const option=element('option',`${row.name} (${row.entity_id})${row.available?'':' — unavailable'}`);option.value=row.registry_id;option.disabled=!row.available;this.choices.append(option);visible++;}
    if(previous&&!chosen){const missing=element('option',ACTION_TEXT.missing);missing.value=previous;missing.disabled=true;this.choices.append(missing);}
    this.choices.value=previous;this.description.textContent=(!target.available&&target.selection?ACTION_TEXT.missing+' ':'')+`${ACTION_TEXT.status}: ${ACTION_TEXT.outcomes[target.outcome]}`+(!visible?' '+ACTION_TEXT.empty:'');
  }
  persist(){
    if(this.busy||!this.target)return;const target=this.target,key=this.choices.value,row=this.current.actions.find(item=>item.registry_id===key);
    if(key&&(!row||!row.available))return;const selection=key?{version:1,registry_id:row.registry_id,entity_id:row.entity_id}:null;
    return this.run(()=>this.request('save',{entry_id:target.entry_id,baseline:target.baseline,selection}),ACTION_TEXT.saved);
  }
}
