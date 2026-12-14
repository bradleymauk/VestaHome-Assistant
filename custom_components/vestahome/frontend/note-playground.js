import {operationUuid} from './operation-uuid.js';
import {VIRTUAL_NOTE_DISPLAY_NAME,VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,readCurrentNote,readNoteSnapshot,writeReviewedNotePreference} from './note-board-settings.js';
import {Draft,validateMessage} from './editor.js';
import {sha256} from './sha256.js';
import {settleReviewedOriginal,readOriginalCheckpoint,retainOriginalCheckpoint,forgetOriginalCheckpoint} from './original-checkpoint.js';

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
    this.generation=0;
    this.observationRevision=0;
    this.originals=new Map();
    this.directQuiet=new Set();
    this.directUncertain=new Set();
  }

  get available() {
    const hass=this.getHass();
    return hass?.user?.is_admin===true&&!!hass.connection&&hass.connection.connected!==false;
  }

  get canBrowse() {return this.active&&this.available;}
  get canRefresh() {return this.canBrowse&&!this.pending&&!this.favoritePending;}
  get isDirectPhysical() {return this.physicalTarget?.publication_mode==='direct';}
  get needsPhysicalBinding() {return this.physicalTarget?.publication_mode==='connected'&&!this.physicalTarget.shared_board;}
  get canSchedule() {return this.canBrowse&&!this.currentReadFailed&&this.snapshot?.visible===true
    &&(!this.physicalTarget||this.isDirectPhysical||Boolean(this.physicalTarget.shared_board));}
  get canPublish() {return this.canRefresh&&this.canSchedule&&!this.original()
    &&(!this.physicalTarget||(this.isDirectPhysical
      ?!this.requiresDirectPublicationReview:Boolean(this.publicationClient())));}
  get directTargetKey() {return JSON.stringify([this.getHass()?.user?.id,this.physicalTarget?.entry_id]);}
  get requiresDirectPublicationReview(){return this.isDirectPhysical&&this.directUncertain.has(this.directTargetKey);}
  get visibleSnapshot() {return this.canBrowse&&this.snapshot?.visible===true?this.snapshot:null;}
  get canCopy() {return Boolean(this.visibleSnapshot);}
  get canChangeFavorite() {
    return !this.physicalTarget&&this.canSchedule&&!this.pending&&!this.favoritePending&&!this.favoriteNeedsRefresh;
  }

  async toggleFavorite() {
    if(!this.canChangeFavorite)return;
    const hass=this.getHass(),current=this.captureAdmission(hass),previous=this.snapshot;
    const observation=this.observationRevision,request={connection:hass.connection,user:hass.user.id};
    this.favoritePending=request;
    this.changed();
    try{
      if(!current()||this.snapshot!==previous)return;
      const {snapshot,applied}=await writeReviewedNotePreference(hass,previous,'favorite',this.values);
      if(!current()||this.snapshot!==previous||this.favoritePending!==request)return;
      if(observation!==this.observationRevision){
        this.currentReadFailed=true;
        return;
      }
      this.snapshot=snapshot;
      this.notice=applied?'':'Note settings changed. Review the current favorite before trying again.';
    }catch{
      if(current()&&this.snapshot===previous&&this.favoritePending===request){
        if(observation!==this.observationRevision)this.currentReadFailed=true;
        this.favoriteNeedsRefresh=true;
        this.notice='Note favorite could not be confirmed. Refresh the current Note before trying again.';
      }
    }finally{
      if(this.favoritePending===request){
        this.favoritePending=null;
        if(this.active){
          this.changed();
          if(!this.snapshot)await this.refreshObserved();
        }
      }
    }
  }

  captureAdmission(hass) {
    const generation=this.generation,connection=hass.connection,user=hass.user.id;
    return ()=>generation===this.generation&&this.canBrowse&&
      this.getHass().connection===connection&&this.getHass().user.id===user;
  }

  selectTarget(target=null) {
    if(this.active)return;
    this.physicalTarget=target?{...target}:null;
    this.draft=target?new Draft(this.glyphs,'Note'):this.virtualDraft;
  }

  updatePhysicalTarget(target){
    const selected=this.physicalTarget;
    if(!selected||!target||selected.entry_id!==target.entry_id||selected.shared_board!==target.shared_board)return false;
    Object.assign(selected,target);
    return true;
  }

  open() {
    if(!this.available||this.active)return;
    const hass=this.getHass();
    if(this.favoritePending&&(this.favoritePending.connection!==hass.connection||this.favoritePending.user!==hass.user.id))
      this.favoritePending=null;
    this.active=true;
    return this.refresh();
  }

  close() {
    this.generation++;
    this.active=this.pending=this.publishing=false;
    this.snapshot=this.notice=undefined;
    this.visualTransition=null;
    this.currentReadFailed=false;
    this.favoriteNeedsRefresh=false;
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
    this.draft=this.virtualDraft=new Draft(this.glyphs,'Note');
  }

  original(user=this.getHass()?.user?.id) {
    if(!user)return null;
    if(this.physicalTarget){
      const key=this.physicalOriginalKey(user);
      if(!key)return null;
      const stored=this.originals.get(key)??readOriginalCheckpoint(key,1024);
      if(stored?.target!==this.physicalTarget.shared_board||!validPublicationReceipt(stored))return null;
      this.originals.set(key,stored);
      return stored;
    }
    if(this.originals.has(user))return this.originals.get(user);
    const stored=readOriginalCheckpoint(`vestahome.note-publication.${user}`,1024);
    if(stored&&typeof stored.operation==='string'&&Number.isSafeInteger(stored.revision)&&stored.revision>=0
      &&(!stored.collection||stored.target===VIRTUAL_NOTE_PLAYBACK_TARGET_ID&&validPublicationReceipt(stored))){
      this.originals.set(user,stored);
      return stored;
    }
    return null;
  }

  refresh(confirmMissing=null) {
    if(!this.canRefresh)return;
    if(this.physicalTarget){
      if(this.original())return this.recoverPhysical(confirmMissing);
      if(this.isDirectPhysical)return this.refreshDirectPhysical();
      return this.readPhysical(true);
    }
    const original=this.original();
    return this.request('current',original?{operation:original.operation}:undefined,original,confirmMissing);
  }

  async refreshObserved(options={}) {
    if(!this.canRefresh||this.original())return false;
    if(this.physicalTarget)return this.readPhysical(false);
    return this.request('current',undefined,null,null,true,{options,previous:this.snapshot});
  }

  async readPhysical(refresh,{holdPending=false}={}) {
    const hass=this.getHass(), target=this.physicalTarget;
    const current=this.captureAdmission(hass), observation=this.observationRevision, generation=this.generation;
    const previous=this.visibleSnapshot,read={};
    this.physicalRead=read;
    const ownsRead=()=>this.physicalRead===read&&this.physicalTarget===target&&generation===this.generation;
    const admitted=()=>ownsRead()&&current()&&observation===this.observationRevision;
    this.pending=true;
    this.changed();
    try {
      if(!current())return false;
      const reply=await hass.callWS({type:refresh?'vestahome/refresh':'vestahome/current',product:'Note',entry_id:target.entry_id});
      if(!admitted())return false;
      const bits=validateMessage(reply.current,this.values,'Note');
      if(reply.read_success===false&&reply.stale===true){
        this.markPhysicalReadUnverified(previous);
        return false;
      }
      if(reply.read_success!==true||reply.stale!==false)throw new Error('Unverified physical Note frame');
      this.snapshot={bits,visible:true,appearance:target.appearance};
      this.currentReadFailed=false;
      this.notice='';
      return true;
    }catch(error){
      if(admitted())this.markPhysicalReadUnverified(error?.code==='refresh_failed'?previous:null);
      return false;
    }finally{
      if(ownsRead()&&this.active){
        this.physicalRead=null;
        if(!current())this.snapshot=undefined;
        if(!holdPending)this.pending=false;
        this.changed();
      }
    }
  }

  markPhysicalReadUnverified(previous){
    this.snapshot=previous??undefined;
    this.currentReadFailed=true;
    this.notice='Physical Note Current could not be verified.';
  }

  invalidateObserved(){this.observationRevision++;}

  publish(options={},transitionCurrent=()=>true) {
    if(!this.canPublish)return;
    if(this.physicalTarget)return this.isDirectPhysical
      ?this.publishDirectPhysical(options,transitionCurrent):this.publishPhysical(options,transitionCurrent);
    if(this.usesSharedExecution())return this.publishConnectedVirtual(options,transitionCurrent);
    const user=this.getHass().user.id;
    const frame=this.draft.message(),message=JSON.stringify(frame);
    const original={operation:operationUuid(),revision:this.snapshot.revision,fingerprint:sha256(message)};
    this.originals.set(user,original);
    retainOriginalCheckpoint(`vestahome.note-publication.${user}`,original);
    return this.request('send',{operation:original.operation,revision:original.revision,message,...options},original,null,false,{options,bits:frame.bits.flat()});
  }

  async publishConnectedVirtual(options,transitionCurrent){
    const hass=this.getHass(),current=this.captureAdmission(hass),generation=this.generation;
    const draft=this.draft,revision=draft.revision,expected=this.snapshot,frame=draft.message();
    const source=this.savedBoardSource;
    const operation=operationUuid(),client=this.publicationClient();
    const valid=()=>current()&&!this.physicalTarget&&this.usesSharedExecution()
      &&this.snapshot===expected&&this.draft===draft&&draft.revision===revision&&this.savedBoardSource===source&&transitionCurrent();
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
      if(permit.quiet_blocked&&!await this.reviewPhysical({kind:'quiet',target:{name:VIRTUAL_NOTE_DISPLAY_NAME},frame}))return false;
      if(!valid())return false;
      const original={...permit,revision:expected.revision};
      this.originals.set(hass.user.id,original);
      retainOriginalCheckpoint(`vestahome.note-publication.${hass.user.id}`,original);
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

  async refreshDirectPhysical(){
    const key=this.directTargetKey,current=this.captureAdmission(this.getHass());
    const verified=await this.readPhysical(true);
    if(verified&&current()&&this.isDirectPhysical&&this.directUncertain.delete(key)){
      this.notice='Current was refreshed. The previous delivery outcome is unknown.';
      this.changed();
    }
    return verified;
  }

  async publishDirectPhysical(options,transitionCurrent){
    const hass=this.getHass(),target=this.physicalTarget,key=this.directTargetKey;
    const admitted=this.captureAdmission(hass),draft=this.draft,revision=draft.revision;
    const current=()=>admitted()&&this.physicalTarget===target&&this.isDirectPhysical;
    const reviewed=()=>current()&&this.draft===draft&&draft.revision===revision&&transitionCurrent();
    const frame=draft.message(),quiet=this.directQuiet.has(key);
    const generation=this.generation;
    let acknowledged=false,dispatched=false;
    this.publishing=this.pending=true;
    this.changed();
    try{
      if(quiet&&!await this.reviewPhysical({kind:'quiet',target,frame}))return false;
      if(!reviewed())return false;
      this.directUncertain.add(key);
      dispatched=true;
      const reply=await hass.callWS({type:'vestahome/send',product:'Note',entry_id:target.entry_id,
        message:JSON.stringify(frame),...options,...(quiet?{quiet_override:true}:{})});
      if(reply?.publish_status!=='acknowledged')throw new Error('Unverified Note acknowledgement');
      this.directQuiet.delete(key);
      acknowledged=true;
      this.directUncertain.delete(key);
    }catch(error){
      if(!dispatched){
        if(current())this.notice='The publication review could not be confirmed.';
      }else if(error?.code==='quiet_hours'){
        this.directUncertain.delete(key);
        this.directQuiet.add(key);
        if(current())this.notice='Quiet Hours blocked publication. Choose Publish to review a one-publication override.';
      }else if(['connected_policy_required','target_unavailable','board_unavailable','invalid_request','invalid_message','invalid_transition'].includes(error?.code)){
        this.directUncertain.delete(key);
        if(current())this.notice=error.code==='connected_policy_required'
          ?'Shared execution is active. Reopen the workspace to verify this Note’s binding.'
          :'The Note publication was blocked. Refresh Current before continuing.';
      }else if(current())this.notice='Delivery was not confirmed. Refresh Current before deciding whether to publish again.';
    }finally{
      if(this.active&&this.generation===generation&&this.physicalTarget===target){
        this.publishing=this.pending=false;
        this.changed();
      }
    }
    if(!acknowledged||!current())return false;
    const refreshed=await this.readPhysical(true);
    if(current()){
      this.notice=refreshed?'Published to the physical Note.':'The Note acknowledged publication. Current could not be refreshed.';
      this.changed();
    }
    return true;
  }

  async publishPhysical(options={},transitionCurrent=()=>true){
    const hass=this.getHass(),client=this.publicationClient(),target=this.physicalTarget;
    const current=this.captureAdmission(hass),draft=this.draft,revision=draft.revision;
    const source=this.savedBoardSource;
    const reviewCurrent=()=>current()&&transitionCurrent()&&this.draft===draft&&draft.revision===revision&&this.savedBoardSource===source;
    const key=this.physicalOriginalKey(hass.user.id);
    const generation=this.generation,operation=operationUuid(),frame=draft.message();
    let prepared=null,notice='';
    this.publishing=this.pending=true;
    this.changed();
    try{
      if(!client.owned)await client.status();
      const {collection}=await client.ownedPolicy();
      if(!reviewCurrent())return false;
      const request=(op,args)=>client.transport('request',{version:2,op,collection,operation,...args});
      prepared=await request('publish_prepare',{target:target.shared_board,
        message:{version:1,kind:'board',product:'Note',frame},options,...(source?{source_id:source}:{})});
      if(!reviewCurrent()||this.physicalTarget!==target)return false;
      if(!validPublicationReceipt(prepared)||prepared.operation!==operation||prepared.collection!==collection
        ||prepared.target!==target.shared_board||prepared.state!=='prepared')throw new Error('Unverified publication permit');
      if(prepared.quiet_blocked&&!await this.reviewPhysical({kind:'quiet',target,frame}))return false;
      if(!reviewCurrent())return false;
      this.originals.set(key,prepared);
      retainOriginalCheckpoint(key,prepared);
      const result=await request('publish_execute',{permit:prepared.permit,confirmed:prepared.quiet_blocked});
      if(!current())return false;
      notice=this.settlePhysical(key,prepared,result);
    }catch{
      notice=this.originals.has(key)?'Delivery could not be confirmed. Refresh to check its original outcome.'
        :'The Note publication could not be prepared.';
    }finally{
      if(generation===this.generation&&this.physicalTarget===target&&this.active){
        this.publishing=this.pending=false;
        if(current())this.notice=notice;
        else{
          this.snapshot=undefined;
          this.currentReadFailed=true;
        }
        this.changed();
        if(current()&&notice==='Published to the physical Note.'){
          const refreshed=await this.readPhysical(true);
          if(current()&&(refreshed||this.currentReadFailed)){
            this.notice=refreshed?notice:notice+' '+this.notice;
            this.changed();
          }
        }
      }
    }
  }

  async recoverPhysical(confirmMissing){
    const hass=this.getHass(),client=this.publicationClient(),current=this.captureAdmission(hass);
    const original=this.original(),key=this.physicalOriginalKey(hass.user.id);
    const generation=this.generation,target=this.physicalTarget;
    if(!client||!original)return false;
    this.pending=true;
    this.changed();
    try{
      if(!client.owned)await client.status();
      const {collection}=await client.ownedPolicy();
      if(!current()||collection!==original.collection)return false;
      const result=await this.readPublicationOriginal(hass,original);
      if(!current())return false;
      const notice=result===null?'The publication outcome is unavailable.':this.settlePhysical(key,original,result);
      const fresh=await this.readPhysical(true,{holdPending:true});
      if(!current())return false;
      if(fresh&&this.original()&&confirmMissing){
        const reviewed=this.snapshot,observation=this.observationRevision;
        const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},(_,row)=>reviewed.bits.slice(row*15,(row+1)*15))};
        const valid=()=>current()&&this.original()===original&&observation===this.observationRevision;
        if(await settleReviewedOriginal({current:valid,confirm:()=>confirmMissing({kind:'uncertain',target,frame}),
          read:async()=>{
            const receipt=await this.readPublicationOriginal(hass,original);
            const terminal=['published','blocked','expired'].includes(receipt?.state);
            const unchanged=valid()&&!terminal&&await this.readPhysical(true,{holdPending:true})
              &&reviewed.bits.every((value,index)=>value===this.snapshot?.bits[index]);
            return {receipt,terminal,unchanged};
          },settle:({receipt,terminal,unchanged})=>{
            if(receipt!==null){
              const outcome=this.settlePhysical(key,original,receipt);
              if(terminal){this.notice=outcome;return true;}
            }
            if(!unchanged)return false;
            this.clearPhysical(key,original);
            this.notice='The original outcome was acknowledged.';
            return true;
          }}))return true;
        if(!current())return false;
      }
      if(fresh)this.notice=notice;
      else if(this.currentReadFailed)this.notice=notice+' '+this.notice;
      return fresh;
    }catch{
      if(current())this.notice='The publication outcome is unavailable. Refresh to check it again.';
      return false;
    }finally{
      if(generation===this.generation&&this.physicalTarget===target&&this.active){
        if(!current())this.snapshot=undefined;
        this.pending=false;
        this.changed();
      }
    }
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
    this.notice=receipt.committed?'Published to Playground Assistant Note.':'The current Note changed. Your draft is still here.';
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
      try {this.draft.replaceCells(validateMessage(frame,this.values,'Note'));}
      catch {return false;}
      this.savedSource=source?{source,draft:this.draft,generation,revision:this.draft.revision}:null;
      this.changed();
      return true;
    };
  }

  get savedBoardSource(){
    const saved=this.savedSource;
    return saved&&saved.generation===this.generation&&saved.draft===this.draft
      &&saved.revision===this.draft.revision?saved.source:null;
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
        this.snapshot=snapshot;
        if(!snapshot.visible)this.visualTransition=null;
        if(!this.favoritePending)this.favoriteNeedsRefresh=false;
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
    this.notice=receipt.state==='published'?'Published to Playground Assistant Note.'
      :'The Note publication was blocked. Your draft is still here.';
  }
}

const isTerminalPublication=receipt=>['published','blocked','expired'].includes(receipt?.state);

function verifyPublicationReceipt(original,result){
  if(!validPublicationReceipt(result)||['collection','operation','target','permit','fingerprint','quiet_blocked','name','zone']
    .some(field=>result[field]!==original[field]))throw new Error('Unverified Note publication');
}

function validPublicationReceipt(receipt){
  const id=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
  return Boolean(receipt&&['collection','operation','target','permit'].every(key=>id.test(receipt[key]))
    &&/^[0-9a-f]{64}$/.test(receipt.fingerprint)&&typeof receipt.quiet_blocked==='boolean'
    &&typeof receipt.name==='string'&&typeof receipt.zone==='string'
    &&['prepared','publishing','published','uncertain','blocked','expired'].includes(receipt.state));
}
