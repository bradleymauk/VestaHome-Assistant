import {operationUuid} from './operation-uuid.js';
import {noteBoardIdentity,VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,readCurrentNote,readNoteSnapshot} from './note-board-settings.js';
import {Draft} from './editor.js';
import {sha256} from './sha256.js';
import {captureBrowserAuthority} from './record-read-scope.js';
import {settleReviewedOriginal,readOriginalCheckpoint,requireOriginalCheckpoint,forgetOriginalCheckpoint} from './original-checkpoint.js';
import {BoardSession} from './session.js';

// The workspace owns controls and layout. This owner fences the exact Note
// session and uses the same revision-checked current and send operations.
export class NotePlayground {
  constructor({glyphs,logical_values},getHass,changed,publicationClient=()=>null,reviewPhysical=async()=>false,usesSharedExecution=()=>false) {
    this.getHass=getHass;
    this.publicationClient=publicationClient;
    this.usesSharedExecution=usesSharedExecution;
    this.reviewPhysical=reviewPhysical;
    this.changed=changed;
    this.values=new Set(logical_values.filter(value=>value!=='Degree'));
    this.glyphs=Object.fromEntries(Object.entries(glyphs).filter(([,value])=>this.values.has(value)));
    this.glyphs['♥']='Heart';
    this.draft=this.virtualDraft=new Draft(this.glyphs,'Note');
    this.physicalDrafts=new Map();
    this.generation=0;
    this.observationRevision=0;
    this.originals=new Map();
  }

  get available() {
    const hass=this.getHass();
    return hass?.user?.is_admin===true&&!!hass.connection&&hass.connection.connected!==false;
  }

  get canBrowse() {return this.active&&this.available;}
  get ready() {return this.canBrowse&&(!this.physicalTarget||Boolean(this.physicalSession?.ready));}
  get busy() {return Boolean(this.pending);}
  get canRefresh() {return this.canBrowse&&!this.pending;}
  get isDirectPhysical() {return this.physicalTarget?.publication_mode==='direct';}
  get needsPhysicalBinding() {return this.physicalTarget?.publication_mode==='connected'&&!this.physicalTarget.shared_board;}
  get canSchedule() {return this.canBrowse&&!this.currentReadFailed&&this.snapshot?.visible===true
    &&(!this.physicalTarget||this.isDirectPhysical||Boolean(this.physicalTarget.shared_board));}
  get canPublish() {return this.canRefresh&&this.canSchedule&&!this.original()
    &&(!this.physicalTarget||Boolean(this.physicalSession?.canSend&&(this.isDirectPhysical||this.publicationClient())));}
  get visibleSnapshot() {return this.canBrowse&&this.snapshot?.visible===true?this.snapshot:null;}
  get canCopy() {return Boolean(this.visibleSnapshot);}
  get currentFrame(){
    const snapshot=this.visibleSnapshot;
    return snapshot&&{version:1,rows:3,columns:15,bits:Array.from({length:3},(_,row)=>snapshot.bits.slice(row*15,(row+1)*15))};
  }

  captureAdmission(hass) {
    const generation=this.generation,connection=hass.connection,user=hass.user.id;
    return ()=>generation===this.generation&&this.canBrowse&&
      this.getHass().connection===connection&&this.getHass().user.id===user;
  }

  selectTarget(target=null) {
    if(this.active)return;
    this.physicalTarget=target?{...target}:null;
    if(!target){this.draft=this.virtualDraft;return;}
    const retained=this.physicalDrafts.get(target.entry_id),hass=this.getHass();
    if(retained?.authority(hass)&&retained.binding===target.shared_board){
      this.draft=retained.draft;
      return;
    }
    this.draft=new Draft(this.glyphs,'Note');
    this.physicalDrafts.set(target.entry_id,{
      draft:this.draft,binding:target.shared_board,authority:captureBrowserAuthority(hass),
    });
  }

  // Keep only drafts for the current, visible picker roster. A reused entry ID
  // with a different shared binding must not inherit another board's edits.
  retainPhysicalDrafts(boards){
    const visible=new Map(boards.map(board=>[board.entry_id,board]));
    for(const [id,retained] of this.physicalDrafts){
      const target=visible.get(id);
      if(!target||target.shared_board!==retained.binding||!retained.authority(this.getHass()))
        this.physicalDrafts.delete(id);
    }
  }

  updatePhysicalTarget(target){
    const selected=this.physicalTarget;
    if(!selected||!target||selected.entry_id!==target.entry_id||selected.shared_board!==target.shared_board)return false;
    if((target.publication_mode==='direct')!==this.isDirectPhysical)return false;
    Object.assign(selected,target);
    return true;
  }

  open() {
    if(!this.available||this.active)return;
    this.active=true;
    if(this.physicalTarget)return this.openPhysical();
    return this.refresh();
  }

  // The same target stream as Flagship observes status-only changes. Opening
  // a Note or receiving an ACK must not supersede a pending device readback.
  async openPhysical(){
    if(!this.canBrowse||!this.physicalTarget)return false;
    const target=this.physicalTarget,admitted=this.captureAdmission(this.getHass());
    this.physicalSession?.disconnect();
    this.currentReadFailed=true;
    this.pending=true;
    const session=this.physicalSession=new BoardSession(()=>{
      if(this.physicalSession!==session)return;
      const state=admitted()?session.state:null;
      this.pending=this.publishing=session.busy;
      this.currentReadFailed=!session.ready||!state?.read_success||state.stale;
      if(!state)this.snapshot=undefined;
      else if(!this.currentReadFailed&&state!==this.observedPhysical){
        this.observedPhysical=state;
        this.snapshot={bits:state.current.bits.flat(),visible:true,appearance:target.appearance};
      }
      this.notice=admitted()?session.notice:'';
      this.changed();
    });
    this.changed();
    await session.connect(this.getHass(),target.entry_id,this.values,{product:'Note',retry:true});
    if(this.physicalSession===session&&this.pending&&!session.busy){this.pending=false;this.changed();}
    if(this.physicalSession!==session||!admitted())return false;
    // HA acknowledges the subscription before its first state. The permit
    // original is independent of the frame and must not wait for a manual poll.
    if(this.original()&&(session.unsubscribe||session.ready))return this.refreshPhysical(null,true);
    if(!session.ready)return false;
    if(session.pendingPublication)return this.refreshPhysical(null,true);
    return !this.currentReadFailed;
  }

  close() {
    this.physicalSession?.disconnect();
    this.physicalSession=this.observedPhysical=null;
    this.generation++;
    this.active=this.pending=this.publishing=false;
    this.snapshot=this.notice=undefined;
    this.visualTransition=null;
    this.currentReadFailed=false;
    this.selectTarget();
  }

  retireCurrent() {
    if(!this.active)return;
    this.generation++;
    this.snapshot=undefined;
    this.visualTransition=null;
    this.currentReadFailed=false;
    this.pending=this.publishing=false;
    this.changed();
  }

  reset() {
    this.close();
    this.physicalDrafts.clear();
    this.draft=this.virtualDraft=new Draft(this.glyphs,'Note');
  }

  original(user=this.getHass()?.user?.id) {
    if(!user)return null;
    if(this.physicalTarget){
      const key=this.physicalOriginalKey(user);
      if(!key)return null;
      const stored=this.originals.get(key)??readOriginalCheckpoint(key,1024);
      if(stored?.target!==this.physicalTarget.shared_board||!validPublicationReceipt(stored,true))return null;
      this.originals.set(key,stored);
      return stored;
    }
    if(this.originals.has(user))return this.originals.get(user);
    const stored=readOriginalCheckpoint(`vestahome.note-publication.${user}`,1024);
    if(stored&&typeof stored.operation==='string'&&Number.isSafeInteger(stored.revision)&&stored.revision>=0
      &&(!stored.collection||stored.target===VIRTUAL_NOTE_PLAYBACK_TARGET_ID&&validPublicationReceipt(stored,true))){
      this.originals.set(user,stored);
      return stored;
    }
    return null;
  }

  refresh(confirmMissing=null) {
    if(!this.canRefresh)return;
    if(this.physicalTarget)return this.refreshPhysical(confirmMissing);
    const original=this.original();
    return this.request('current',original?{operation:original.operation}:undefined,original,confirmMissing);
  }

  async refreshObserved(options={}) {
    if(!this.canRefresh||this.original())return false;
    if(this.physicalTarget)return this.ready;
    return this.request('current',undefined,null,null,true,{options,previous:this.snapshot});
  }

  refreshPhysical(confirmMissing,cached=false){
    const target=this.physicalTarget,original=this.original();
    const confirm=confirmMissing?state=>confirmMissing({kind:'uncertain',target,frame:state.current}):null;
    return this.physicalSession.refresh(confirm,{cached,
      recover:original?review=>this.recoverPhysical(original,review):null});
  }

  invalidateObserved(){this.observationRevision++;}

  observeSettings(target,watch){
    if(!this.physicalTarget&&target?.name&&this.snapshot&&target.target_revision>=this.snapshot.revision)this.snapshot.name=target.name;
    if(!this.active||this.physicalTarget||!target||target.target_revision<=(this.snapshot?.revision??-1))return;
    // A settings revision cannot establish a frame. Retire any held Current
    // read and let the normal observer wait for publication recovery to finish.
    this.currentReadFailed=true;
    if(!target.visible)this.snapshot=undefined;
    if(watch)watch.invalidate();
    else{
      this.invalidateObserved();
      void this.refreshObserved();
    }
  }

  publish(options={},transitionCurrent=()=>true) {
    if(!this.canPublish)return;
    if(this.physicalTarget){
      const target=this.physicalTarget,draft=this.draft,observation=this.observationRevision;
      const admitted=this.captureAdmission(this.getHass()),binding=target.shared_board;
      const client=this.isDirectPhysical?null:this.publicationClient(),generation=client?.generation;
      if(!this.isDirectPhysical&&!client)return false;
      return this.physicalSession.send(draft,options.strategy,options,{
        confirm:review=>this.reviewPhysical({...review,target}),
        prepare:client?review=>this.preparePhysical(client,review):null,
        reviewCurrent:()=>admitted()&&this.physicalTarget===target&&target.shared_board===binding
          &&(!client||client===this.publicationClient()&&client.generation===generation)
          &&!this.original()&&this.draft===draft&&observation===this.observationRevision&&transitionCurrent(),
      });
    }
    if(this.usesSharedExecution())return this.publishConnectedVirtual(options,transitionCurrent);
    const user=this.getHass().user.id;
    const frame=this.draft.message(),message=JSON.stringify(frame);
    const original={operation:operationUuid(),revision:this.snapshot.revision,fingerprint:sha256(message)};
    try{requireOriginalCheckpoint(`vestahome.note-publication.${user}`,original);}
    catch(error){this.notice=error.message;this.changed();return false;}
    this.originals.set(user,original);
    return this.request('send',{operation:original.operation,revision:original.revision,message,...options},original,null,false,{options,bits:frame.bits.flat()});
  }

  async publishConnectedVirtual(options,transitionCurrent){
    const hass=this.getHass(),current=this.captureAdmission(hass),generation=this.generation;
    const draft=this.draft,revision=draft.revision,expected=this.snapshot,frame=draft.message();
    const source=this.draft.savedBoardSource;
    const operation=operationUuid(),client=this.publicationClient();
    const valid=()=>current()&&!this.physicalTarget&&this.usesSharedExecution()
      &&this.snapshot===expected&&this.draft===draft&&draft.revision===revision&&draft.savedBoardSource===source&&transitionCurrent();
    if(!client)return false;
    this.pending=this.publishing=true;this.changed();
    try{
      if(!client.owned)await client.status();
      if(!valid())return false;
      const {collection}=await client.ownedPolicy();
      if(!valid())return false;
      const permit=await client.transport('request',{version:2,op:'publish_prepare',collection,operation,
        target:VIRTUAL_NOTE_PLAYBACK_TARGET_ID,note_revision:String(expected.revision),
        message:{version:1,kind:'board',product:'Note',frame},options,...(source?{source_id:source}:{})});
      if(!valid())return false;
      if(!validPublicationReceipt(permit)||permit.collection!==collection||permit.operation!==operation
        ||permit.target!==VIRTUAL_NOTE_PLAYBACK_TARGET_ID||permit.state!=='prepared')throw new Error('Unverified Note permit');
      if(permit.quiet_blocked&&!await this.reviewPhysical({kind:'quiet',target:noteBoardIdentity(this.snapshot),frame}))return false;
      if(!valid())return false;
      const original={...permit,revision:expected.revision};
      retainNotePermit(`vestahome.note-publication.${hass.user.id}`,original);
      this.originals.set(hass.user.id,original);
      return await this.request('send',{confirmed:permit.quiet_blocked},
        original,null,false,{options,bits:frame.bits.flat()});
    }catch {
      if(current())this.notice='The Note publication could not be prepared.';
      return false;
    }finally{
      if(generation===this.generation){this.pending=this.publishing=false;this.changed();}
    }
  }

  physicalOriginalKey(user){
    const target=this.physicalTarget?.shared_board;
    return target?`vestahome.physical-publication.${user}.${target}`:null;
  }


  async preparePhysical(client,{frame,options,source,reviewed}){
    const hass=this.getHass(),target=this.physicalTarget.shared_board;
    const admitted=this.captureAdmission(hass),key=this.physicalOriginalKey(hass.user.id);
    const generation=client.generation;
    if(!client.owned)await client.status();
    if(!reviewed())return null;
    const {collection}=await client.ownedPolicy();
    if(!reviewed())return null;
    const operation=operationUuid();
    const request=(op,args)=>client.transport('request',{version:2,op,collection,operation,...args});
    const prepared=await request('publish_prepare',{target,
      message:{version:1,kind:'board',product:'Note',frame},options,...(source?{source_id:source}:{})});
    if(!validPublicationReceipt(prepared)||prepared.operation!==operation||prepared.collection!==collection
      ||prepared.target!==target||prepared.state!=='prepared')throw new Error('Unverified publication permit');
    return {quiet:prepared.quiet_blocked,execute:async current=>{
      retainNotePermit(key,prepared);
      this.originals.set(key,prepared);
      const result=await request('publish_execute',{permit:prepared.permit,confirmed:prepared.quiet_blocked});
      if(!current()||!admitted()||client!==this.publicationClient()||client.generation!==generation)return null;
      return {notice:this.settlePhysical(key,prepared,result),published:result.state==='published'};
    }};
  }

  async recoverPhysical(original,{current,observe,confirmMissing,notify}){
    const hass=this.getHass(),client=this.publicationClient(),admitted=this.captureAdmission(hass);
    const key=this.physicalOriginalKey(hass.user.id),generation=client?.generation;
    const valid=()=>current()&&admitted()&&client===this.publicationClient()
      &&client.generation===generation&&this.original()===original;
    if(!client||!valid())return false;
    if(!client.owned)await client.status();
    if(!valid())return false;
    const {collection}=await client.ownedPolicy();
    if(!valid()||collection!==original.collection)return false;
    const result=await this.readPublicationOriginal(hass,original);
    if(!valid())return false;
    const notice=result===null?'The publication outcome is unavailable.':this.settlePhysical(key,original,result);
    notify(notice,result?.state!=='published');
    if(!this.original())return true;
    // An in-flight permit can still settle. Only review an unknown or
    // uncertain outcome and require the same evidence after confirmation.
    if(!confirmMissing||result!==null&&result.state!=='uncertain')return false;
    const observed=await observe();
    if(!observed)return false;
    return await settleReviewedOriginal({current:()=>valid()&&observed.current(),
      confirm:()=>confirmMissing(observed.review),
      read:()=>this.readPublicationOriginal(hass,original),
      settle:receipt=>{
        if(receipt!==null){
          const outcome=this.settlePhysical(key,original,receipt);
          if(isTerminalPublication(receipt)){notify(outcome,receipt.state!=='published');return true;}
        }
        if(receipt?.state!==result?.state)return false;
        this.clearPhysical(key,original);
        notify('The original outcome was acknowledged.');
        return true;
      }});
  }

  settlePhysical(key,original,result){
    verifyPublicationReceipt(original,result);
    if(isTerminalPublication(result))this.clearPhysical(key,original);
    return result.state==='published'?'Published to the physical Note.':
      ['blocked','expired'].includes(result.state)?'The Note publication was blocked.':
        'Delivery could not be confirmed. Refresh to check its original outcome.';
  }

  clearPhysical(key,original){
    if(this.originals.get(key)?.operation===original.operation)this.originals.delete(key);
    forgetOriginalCheckpoint(key,value=>value.operation,original.operation,1024);
  }

  settleOriginal(user,original,reply){
    const receipt=reply.receipt;
    if(reply.operation!==original.operation||!receipt||receipt.expected!==original.revision||
      !Number.isSafeInteger(reply.revision)||!Number.isSafeInteger(receipt.revision)||receipt.revision<0||receipt.revision>reply.revision||
      !original.fingerprint||original.fingerprint!==receipt.fingerprint||typeof receipt.committed!=='boolean'||
      (receipt.committed&&receipt.revision===reply.revision&&sha256(JSON.stringify({
        version:reply.frame.version,rows:reply.frame.rows,columns:reply.frame.columns,bits:reply.frame.bits,
      }))!==original.fingerprint)||
      (receipt.committed?receipt.revision!==original.revision+1:receipt.revision===original.revision))return false;
    this.clearOriginal(user,original);
    this.notice=receipt.committed?`Published to ${noteBoardIdentity(this.snapshot).name}.`:'The current Note changed. Your draft is still here.';
    return true;
  }

  clearOriginal(user,original){
    if(this.originals.get(user)===original)this.originals.delete(user);
    forgetOriginalCheckpoint(`vestahome.note-publication.${user}`,value=>value.operation,original.operation,1024);
  }

  readPublicationOriginal(hass,original){
    if(!original.collection)return readCurrentNote(hass,original.operation);
    return this.publicationClient().transport('request',{version:2,op:'publish_original',
      collection:original.collection,operation:original.operation,permit:original.permit});
  }

  async readConnectedVirtualOriginal(hass,original,current){
    const client=this.publicationClient();
    if(!client.owned)await client.status();
    const {collection}=await client.ownedPolicy();
    if(!current()||collection!==original.collection)throw new Error('Note publication scope changed');
    const receipt=await this.readPublicationOriginal(hass,original);
    if(receipt!==null)verifyPublicationReceipt(original,receipt);
    return receipt;
  }

  loadCaptured() {
    const generation=this.generation;
    return (frame,source)=>{
      if(generation!==this.generation||!this.canBrowse)return false;
      try {this.draft.load(frame,this.values,source);}
      catch {return false;}
      this.changed();
      return true;
    };
  }

  async request(type,fields,original,confirmMissing,preserveNotice=false,visual=null) {
    const hass=this.getHass(),generation=this.generation,user=hass.user.id,current=this.captureAdmission(hass);
    const observation=this.observationRevision;
    this.pending=true;
    this.publishing=type==='send';
    if(!preserveNotice)this.notice='';
    this.changed();
    try {
      if(!current())return false;
      const connected=Boolean(original?.collection);
      let reply,receipt;
      if(connected){
        if(type==='send'){
          receipt=await this.publicationClient().transport('request',{version:2,op:'publish_execute',
            collection:original.collection,operation:original.operation,permit:original.permit,...fields});
          verifyPublicationReceipt(original,receipt);
        }else receipt=await this.readConnectedVirtualOriginal(hass,original,current);
        if(!current())return false;
        if(isTerminalPublication(receipt))this.settleConnectedVirtual(user,original,receipt);
        reply=await readCurrentNote(hass);
      }else if(type==='current'){
        reply=original?await this.readPublicationOriginal(hass,original):await readCurrentNote(hass);
      }else{
        reply=await hass.callWS({type:'vestahome/send',product:'Note',entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,...fields});
      }
      if(!current())return false;
      if(type==='current'&&!original&&observation!==this.observationRevision)return false;
      const snapshot=readNoteSnapshot(reply,this.values);
      if(!snapshot){
        this.snapshot=undefined;
        throw new Error('Invalid Note snapshot');
      }
      if(visual?.previous&&snapshot.revision<visual.previous.revision)return false;
      const adopt=observation===this.observationRevision;
      if(adopt){
        this.currentReadFailed=false;
        if(!snapshot.name&&this.snapshot?.name)snapshot.name=this.snapshot.name;
        this.snapshot=snapshot;
        if(!snapshot.visible)this.visualTransition=null;
      }
      else this.currentReadFailed=true;
      const settled=connected?isTerminalPublication(receipt):original&&this.settleOriginal(user,original,reply);
      const publishedRevision=connected?receipt?.state==='published'?original.revision+1:null
        :reply.receipt?.committed?reply.receipt.revision:null;
      const exactPublication=visual?.bits&&adopt&&snapshot.visible&&settled&&publishedRevision===snapshot.revision
        &&snapshot.bits.every((bit,index)=>bit===visual.bits[index]);
      const observedChange=visual?.previous?.visible&&snapshot.visible
        &&snapshot.revision>visual.previous.revision
        &&snapshot.bits.some((bit,index)=>bit!==visual.previous.bits[index]);
      if(exactPublication||observedChange)
        this.visualTransition={snapshot,options:observedChange?snapshot.rotationTransition??visual.options:visual.options};
      if(original&&!settled){
        if(!connected&&(reply.operation!==original.operation||reply.receipt!==null&&original.fingerprint))
          throw new Error('Invalid Note receipt');
        this.notice='The original Note publication has no verifiable receipt. Review the current Note before publishing again.';
        if(confirmMissing&&adopt){
          this.changed();
          const valid=()=>current()&&observation===this.observationRevision&&this.original(user)===original;
          const read=connected?async()=>{
            const recovered=await this.readConnectedVirtualOriginal(hass,original,valid);
            return {fresh:await readCurrentNote(hass),recovered};
          }:async()=>({fresh:await this.readPublicationOriginal(hass,original)});
          await settleReviewedOriginal({current:valid,confirm:confirmMissing,read,
            settle:({fresh,recovered})=>{
              const observed=readNoteSnapshot(fresh,this.values);
              if(!observed?.visible||!connected&&fresh.operation!==original.operation)throw new Error('Invalid Note original review');
              if(connected?isTerminalPublication(recovered):this.settleOriginal(user,original,fresh)){
                if(connected)this.settleConnectedVirtual(user,original,recovered);
                this.snapshot=observed;return true;
              }
              if(!connected&&fresh.receipt!==null)throw new Error('Invalid Note receipt');
              if(observed.revision!==snapshot.revision||observed.bits.some((bit,index)=>bit!==snapshot.bits[index]))return false;
              this.clearOriginal(user,original);
              this.notice='Unknown Note publication acknowledged. Your draft is still here.';
              return true;
            }});
        }
      }
      return true;
    } catch (error) {
      if(!current())return false;
      this.currentReadFailed=true;
      if(!preserveNotice||['unauthorized','not_found','forbidden'].includes(error?.code)||!this.available)
        this.snapshot=undefined;
      if(!original||this.original(user))
        this.notice=original?'The original Note publication could not be verified. Refresh to check its outcome. Your draft is still here.'
          :'Current Note could not be verified. Refresh the Note before publishing again.';
      else this.notice+=' Current could not be refreshed.';
      return false;
    } finally {
      if(generation===this.generation&&this.active){
        if(!current())this.snapshot=undefined;
        this.pending=this.publishing=false;
        this.changed();
      }
    }
  }

  settleConnectedVirtual(user,original,receipt){
    this.clearOriginal(user,original);
    this.notice=receipt.state==='published'?`Published to ${noteBoardIdentity(this.snapshot).name}.`
      :'The Note publication was blocked. Your draft is still here.';
  }
}

const isTerminalPublication=receipt=>['published','blocked','expired'].includes(receipt?.state);

function permitScope({name,zone}){return sha256(JSON.stringify([name,zone]));}
function retainNotePermit(key,{operation,collection,target,permit,fingerprint,quiet_blocked,revision,name,zone}){
  requireOriginalCheckpoint(key,{operation,collection,target,permit,fingerprint,quiet_blocked,revision,
    scope:permitScope({name,zone}),state:'prepared'},1024);
}
function verifyPublicationReceipt(original,result){
  if(!validPublicationReceipt(result)||typeof result.name!=='string'||typeof result.zone!=='string'
    ||permitScope(result)!==(original.scope??permitScope(original))
    ||['collection','operation','target','permit','fingerprint','quiet_blocked']
    .some(field=>result[field]!==original[field]))throw new Error('Unverified Note publication');
}

function validPublicationReceipt(receipt,restored=false){
  const id=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
  return Boolean(receipt&&['collection','operation','target','permit'].every(key=>id.test(receipt[key]))
    &&/^[0-9a-f]{64}$/.test(receipt.fingerprint)&&typeof receipt.quiet_blocked==='boolean'
    &&(typeof receipt.name==='string'&&typeof receipt.zone==='string'||restored&&/^[0-9a-f]{64}$/.test(receipt.scope))
    &&['prepared','publishing','published','uncertain','blocked','expired'].includes(receipt.state));
}
