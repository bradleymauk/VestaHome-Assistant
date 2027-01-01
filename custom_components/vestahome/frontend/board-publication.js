import {captureBrowserAuthority} from './record-read-scope.js';
import {operationUuid} from './operation-uuid.js';
import {sha256} from './sha256.js';
import {settleReviewedOriginal,readOriginalCheckpoint,requireOriginalCheckpoint,forgetOriginalCheckpoint} from './original-checkpoint.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from './note-board-settings.js';

// Preserve the session key of already-issued permits, including on reopen.
function streamKey(user,target){
  return user&&target?`vestahome.physical-publication.${user}.${target}`:null;
}

export const snapshotCheckpoint=user=>`vestahome.note-publication.${user}`;

export function streamPermit(hass,board){
  const target=board?.shared_board;
  const stored=readOriginalCheckpoint(streamKey(hass?.user?.id,target),1024);
  return stored?.target===target&&validPublicationReceipt(stored,true)?stored:null;
}

// The roster chooses authority. The frame codec and revisioned Current
// transport supply data, never permission to bypass a connected permit.
export class BoardPublication{
  constructor(workspace,board){
    this.workspace=workspace;
    this.board=board;
    this.revisioned=board.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID;
    this.target=this.revisioned?VIRTUAL_NOTE_PLAYBACK_TARGET_ID:board.shared_board;
  }
  get connected(){
    return this.board.virtual?this.workspace.capabilities?.shared_execution===true:
      this.board.publication_mode==='connected'||(!this.board.publication_mode&&Boolean(this.target));
  }
  get needsBinding(){return this.connected&&!this.target;}
  get client(){return this.workspace.libraryPanel?.client;}
  checkpoint(user){
    return this.revisioned?snapshotCheckpoint(user):streamKey(user,this.target);
  }
  get available(){return !this.connected||Boolean(this.target&&this.client);}
  capture(){
    const client=this.client;
    if(!client||!this.target)return null;
    const generation=client.generation,authority=captureBrowserAuthority(this.workspace._hass);
    return {client,current:()=>authority(this.workspace._hass)&&this.workspace._hass.connection?.connected!==false
      &&client===this.client&&client.generation===generation};
  }

  async prepare(owner,{frame,options,source,reviewed},revision){
    const {client}=owner,user=this.workspace._hass.user.id,target=this.target;
    const key=this.checkpoint(user);
    if(!client.owned)await client.status();
    if(!reviewed())return null;
    const {collection}=await client.ownedPolicy();
    if(!reviewed())return null;
    const operation=operationUuid();
    const request=(op,args)=>client.transport('request',{version:2,op,collection,operation,...args});
    const message=this.board.product==='Note'?{version:1,kind:'board',product:'Note',frame}:frame;
    const prepared=await request('publish_prepare',{target,...(this.revisioned?{note_revision:String(revision)}:{}),
      message,options,...(source?{source_id:source}:{})});
    if(!reviewed())return null;
    if(!validPublicationReceipt(prepared)||prepared.operation!==operation||prepared.collection!==collection
      ||prepared.target!==target||prepared.state!=='prepared')throw new Error('Unverified publication permit');
    const original=this.revisioned?{...prepared,revision}:prepared;
    return {quiet:prepared.quiet_blocked,execute:async current=>{
      retainPermit(key,original);
      const execute=async valid=>{
        const result=await request('publish_execute',{permit:prepared.permit,confirmed:prepared.quiet_blocked});
        if(!valid()||!owner.current())return null;
        return {notice:this.settle(key,original,result),published:result.state==='published'};
      };
      return this.revisioned?this.workspace.notePlayground.executeSnapshot(original,execute,owner,frame,options):execute(current);
    }};
  }

  async readOriginal(client,original,current){
    if(!client.owned)await client.status();
    if(!current())throw new Error('Publication scope changed');
    const {collection}=await client.ownedPolicy();
    if(!current()||collection!==original.collection||original.target!==this.target)throw new Error('Publication scope changed');
    const receipt=await client.transport('request',{version:2,op:'publish_original',
      collection:original.collection,operation:original.operation,permit:original.permit});
    if(receipt!==null)verifyPublicationReceipt(original,receipt);
    return receipt;
  }

  async recover(source,original,{current,observe,confirmMissing}){
    const notify=(notice,error)=>source.setNotice(notice,error);
    const owner=this.capture(),hass=this.workspace._hass;
    const key=this.checkpoint(hass.user.id);
    const valid=()=>current()&&owner.current()&&readOriginalCheckpoint(key,1024)?.operation===original.operation;
    if(!owner||!valid())return false;
    const read=()=>this.readOriginal(owner.client,original,valid);
    const result=await read();
    if(!valid())return false;
    const notice=result===null?'The publication outcome is unavailable.':this.settle(key,original,result);
    notify(notice,result?.state!=='published');
    if(isTerminalPublication(result))return true;
    // A prepared or publishing permit can still settle. Only acknowledge
    // the same unknown or uncertain outcome against unchanged Current.
    if(!confirmMissing||result!==null&&result.state!=='uncertain')return false;
    const observed=await observe();
    if(!observed)return false;
    return settleReviewedOriginal({current:()=>valid()&&observed.current(),
      confirm:()=>confirmMissing(observed.review),read,settle:async receipt=>{
        if(isTerminalPublication(receipt)){
          notify(this.settle(key,original,receipt),receipt.state!=='published');
          return true;
        }
        if(receipt?.state!==result?.state)return false;
        if(observed.recheck&&(!await observed.recheck()||!valid()||!observed.current()))return false;
        forgetOriginalCheckpoint(key,value=>value.operation,original.operation,1024);
        notify('The original outcome was acknowledged.');
        return true;
      }});
  }

  settle(key,original,result){
    verifyPublicationReceipt(original,result);
    if(isTerminalPublication(result))forgetOriginalCheckpoint(key,value=>value.operation,original.operation,1024);
    return result.state==='published'?'Published to the selected board.':
      ['blocked','expired'].includes(result.state)?'The publication was blocked.':
        'Delivery could not be confirmed. Refresh to check its original outcome.';
  }
}

export const isTerminalPublication=receipt=>['published','blocked','expired'].includes(receipt?.state);

function permitScope({name,zone}){return sha256(JSON.stringify([name,zone]));}
function retainPermit(key,{operation,collection,target,permit,fingerprint,quiet_blocked,revision,name,zone}){
  requireOriginalCheckpoint(key,{operation,collection,target,permit,fingerprint,quiet_blocked,revision,
    scope:permitScope({name,zone}),state:'prepared'},1024);
}
export function verifyPublicationReceipt(original,result){
  if(!validPublicationReceipt(result)||typeof result.name!=='string'||typeof result.zone!=='string'
    ||permitScope(result)!==(original.scope??permitScope(original))
    ||['collection','operation','target','permit','fingerprint','quiet_blocked']
    .some(field=>result[field]!==original[field]))throw new Error('Unverified board publication');
}

export function validPublicationReceipt(receipt,restored=false){
  const id=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
  return Boolean(receipt&&['collection','operation','target','permit'].every(key=>id.test(receipt[key]))
    &&/^[0-9a-f]{64}$/.test(receipt.fingerprint)&&typeof receipt.quiet_blocked==='boolean'
    &&(typeof receipt.name==='string'&&typeof receipt.zone==='string'||restored&&/^[0-9a-f]{64}$/.test(receipt.scope))
    &&['prepared','publishing','published','uncertain','blocked','expired'].includes(receipt.state));
}
