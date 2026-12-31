import {operationUuid} from './operation-uuid.js';
import {noteBoardIdentity,noteSnapshotFrame,VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,readCurrentNote,readNoteSnapshot} from './note-board-settings.js';
import {snapshotCheckpoint,validPublicationReceipt} from './board-publication.js';
import {sha256} from './sha256.js';
import {settleReviewedOriginal,readOriginalCheckpoint,requireOriginalCheckpoint,forgetOriginalCheckpoint} from './original-checkpoint.js';
import {accessLost,captureCurrentAdmission,editorAvailable,dispatchReviewedBoard} from './session.js';

// Match publication_originals.command_fingerprint for the direct Note route.
// Current can verify the frame even after animation options have been discarded.
function directNoteOriginal(frame,message,options,revision){
  const {bits,columns,rows,version}=frame;
  const effects=Object.fromEntries(Object.keys(options).sort()
    .filter(key=>options[key]!=null).map(key=>[key,options[key]]));
  const command=[VIRTUAL_NOTE_PLAYBACK_TARGET_ID,{bits,columns,rows,version},effects,null,revision];
  return {operation:operationUuid(),revision,fingerprint:sha256(JSON.stringify(command)),frameFingerprint:sha256(message)};
}

// Typed Note data, visibility and publication receipts. The selected board
// owns the draft, transport lifetime and subscription for every product.
export class NotePlayground {
  constructor({logical_values},getHass,changed) {
    this.getHass=getHass;
    this.changed=changed;
    this.values=new Set(logical_values);
    this.generation=0;
    this.observationRevision=0;
    this.minimumRevision=0;
    this.originals=new Map();
  }

  get available() {return editorAvailable(this.getHass());}
  get active() {return Boolean(this.draft);}
  get canBrowse() {return this.active&&this.available;}
  get ready() {return this.canBrowse;}
  get canRefresh() {return this.canBrowse&&!this.pending;}
  get visibleSnapshot() {return this.canBrowse&&this.snapshot?.visible===true?this.snapshot:null;}
  get currentFrame(){
    const snapshot=this.visibleSnapshot;
    return snapshot&&noteSnapshotFrame(snapshot.bits);
  }

  captureAdmission(hass) {
    const admitted=captureCurrentAdmission(this,hass,this.getHass);
    return ()=>this.canBrowse&&admitted();
  }

  bind(draft,publication) {
    this.publication=publication;
    this.draft=draft;
  }

  release() {
    this.publication=this.draft=null;
    this.generation++;
    this.pending=this.publishing=false;
    this.snapshot=this.notice=undefined;
    this.minimumRevision=0;
    this.visualTransition=null;
    this.currentReadFailed=false;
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

  snapshotOriginal(user=this.getHass()?.user?.id) {
    if(!user)return null;
    if(this.originals.has(user))return this.originals.get(user);
    const stored=readOriginalCheckpoint(snapshotCheckpoint(user),1024);
    if(stored&&typeof stored.operation==='string'&&Number.isSafeInteger(stored.revision)&&stored.revision>=0
      &&(!stored.collection||stored.target===VIRTUAL_NOTE_PLAYBACK_TARGET_ID&&validPublicationReceipt(stored,true))){
      if(!stored.collection)this.originals.set(user,stored);
      return stored;
    }
    return null;
  }

  refreshSnapshot(confirmMissing=null) {
    if(!this.canRefresh)return;
    const original=this.snapshotOriginal();
    return this.request('current',original?{operation:original.operation}:undefined,original,confirmMissing);
  }

  async refreshObserved(options={}) {
    if(!this.canRefresh||this.snapshotOriginal())return false;
    return this.request('current',undefined,null,null,true,{options,previous:this.snapshot});
  }

  invalidateObserved(){this.observationRevision++;}

  observeSettings(target,watch){
    if(target?.name&&this.snapshot&&target.target_revision>=this.snapshot.revision)this.snapshot.name=target.name;
    if(!this.active||!target||target.target_revision<=(this.snapshot?.revision??-1))return;
    // A settings revision cannot establish a frame. Retire any held Current
    // read and let the normal observer wait for publication recovery to finish.
    if(Number.isSafeInteger(target.target_revision))this.minimumRevision=Math.max(this.minimumRevision,target.target_revision);
    this.currentReadFailed=true;
    if(!target.visible)this.snapshot=undefined;
    if(watch)watch.invalidate();
    else{
      this.invalidateObserved();
      void this.refreshObserved();
    }
  }

  dispatchVirtual(frame,options,revision) {
    const user=this.getHass().user.id;
    const message=JSON.stringify(frame);
    const original=directNoteOriginal(frame,message,options,revision);
    try{requireOriginalCheckpoint(snapshotCheckpoint(user),original);}
    catch(error){this.notice=error.message;this.changed();return false;}
    this.originals.set(user,original);
    return this.request('send',{operation:original.operation,revision:original.revision,message,...options},original,null,false,{options,bits:frame.bits.flat()});
  }

  executeSnapshot(original,execute,owner,frame,options){
    return this.request('send',null,original,null,false,{options,bits:frame.bits.flat()},owner,execute);
  }

  async sendSnapshot(options,{reviewCurrent,confirm,prepare},revision){
    const generation=this.generation;
    const draft=this.draft,frame=draft.message();
    this.pending=this.publishing=true;
    try{
      return await dispatchReviewedBoard({draft,frame,options,changed:()=>this.changed(),
        admitted:reviewCurrent,prepare,confirm,beforeDispatch:()=>this.changed(),
        dispatch:permit=>permit?permit.execute():this.dispatchVirtual(frame,options,revision),
      });
    }catch(error){
      if(reviewCurrent())this.notice=error?.code==='checkpoint_unavailable'?error.message:'The Note publication could not be prepared.';
      return false;
    }finally{
      if(generation===this.generation){this.pending=this.publishing=false;this.changed();}
    }
  }

  settleOriginal(user,original,reply){
    const receipt=reply.receipt;
    if(reply.operation!==original.operation||!receipt||receipt.expected!==original.revision||
      !Number.isSafeInteger(reply.revision)||!Number.isSafeInteger(receipt.revision)||receipt.revision<0||receipt.revision>reply.revision||
      !original.fingerprint||!original.frameFingerprint||original.fingerprint!==receipt.fingerprint||typeof receipt.committed!=='boolean'||
      (receipt.committed&&receipt.revision===reply.revision&&sha256(JSON.stringify({
        version:reply.frame.version,rows:reply.frame.rows,columns:reply.frame.columns,bits:reply.frame.bits,
      }))!==original.frameFingerprint)||
      (receipt.committed?receipt.revision!==original.revision+1:receipt.revision===original.revision))return false;
    this.clearOriginal(user,original);
    this.notice=receipt.committed?`Published to ${noteBoardIdentity(this.snapshot).name}.`:'The current Note changed. Your draft is still here.';
    return true;
  }

  clearOriginal(user,original){
    if(this.originals.get(user)===original)this.originals.delete(user);
    forgetOriginalCheckpoint(snapshotCheckpoint(user),value=>value.operation,original.operation,1024);
  }

  async request(type,fields,original,confirmMissing,preserveNotice=false,visual=null,
    owner=original?.collection?this.publication.capture():null,execute=null) {
    const hass=this.getHass(),generation=this.generation,user=hass.user.id,admitted=this.captureAdmission(hass);
    const current=()=>admitted()&&(!original?.collection||Boolean(owner?.current()));
    const observation=this.observationRevision;
    this.pending=true;
    this.publishing=type==='send';
    if(!preserveNotice)this.notice='';
    // Publish raised its pending state before final review. Do not run UI
    // callbacks between recording the original checkpoint and dispatch.
    if(!this.publishing)this.changed();
    try {
      if(!current())return false;
      const connected=Boolean(original?.collection);
      let reply,submitted;
      if(connected){
        if(execute){
          submitted=await execute(current);
          if(!submitted||!current())return false;
          this.notice=submitted.notice;
        }else{
          let rechecked=false;
          const observe=async()=>{
            reply=await readCurrentNote(hass);
            const snapshot=readNoteSnapshot(reply,this.values);
            if(!current()||observation!==this.observationRevision||!snapshot?.visible||snapshot.revision<this.minimumRevision)return null;
            this.snapshot=snapshot;
            this.minimumRevision=snapshot.revision;
            this.currentReadFailed=false;
            this.changed();
            return {review:{current:noteSnapshotFrame(snapshot.bits)},current:()=>this.snapshot===snapshot&&observation===this.observationRevision,
              recheck:async()=>{
                reply=await readCurrentNote(hass,undefined,{fresh:true});
                rechecked=true;
                const fresh=readNoteSnapshot(reply,this.values);
                return fresh?.visible&&fresh.revision===snapshot.revision&&snapshot.bits.every((bit,i)=>bit===fresh.bits[i]);
              }};
          };
          const settled=await this.publication.recover(original,{current,observe,confirmMissing,notify:notice=>{this.notice=notice;}});
          if(settled&&!rechecked)reply=undefined;
        }
        if(!current())return false;
        reply??=await readCurrentNote(hass);
      }else if(type==='current'){
        reply=await readCurrentNote(hass,original?.operation);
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
      // Explicit refresh and original lookup must respect the same lower
      // bound as observed reads, even after Hide cleared the previous frame.
      if(snapshot.revision<this.minimumRevision){
        this.currentReadFailed=true;
        return false;
      }
      const adopt=observation===this.observationRevision;
      if(adopt){
        this.minimumRevision=snapshot.revision;
        this.currentReadFailed=false;
        if(!snapshot.name&&this.snapshot?.name)snapshot.name=this.snapshot.name;
        this.snapshot=snapshot;
        if(!snapshot.visible)this.visualTransition=null;
      }
      else this.currentReadFailed=true;
      const settled=connected?submitted?.published:original&&this.settleOriginal(user,original,reply);
      const publishedRevision=connected?submitted?.published?original.revision+1:null
        :reply.receipt?.committed?reply.receipt.revision:null;
      const exactPublication=visual?.bits&&adopt&&snapshot.visible&&settled&&publishedRevision===snapshot.revision
        &&snapshot.bits.every((bit,index)=>bit===visual.bits[index]);
      const observedChange=visual?.previous?.visible&&snapshot.visible
        &&snapshot.revision>visual.previous.revision
        &&snapshot.bits.some((bit,index)=>bit!==visual.previous.bits[index]);
      if(exactPublication||observedChange)
        this.visualTransition={snapshot,options:observedChange?snapshot.rotationTransition??visual.options:visual.options};
      if(!connected&&original&&!settled){
        if(reply.operation!==original.operation||reply.receipt!==null&&original.fingerprint)
          throw new Error('Invalid Note receipt');
        this.notice='The original Note publication has no verifiable receipt. Review the current Note before publishing again.';
        if(confirmMissing&&adopt){
          this.changed();
          const valid=()=>current()&&observation===this.observationRevision&&this.snapshotOriginal(user)===original;
          await settleReviewedOriginal({current:valid,confirm:confirmMissing,
            read:()=>readCurrentNote(hass,original.operation),settle:fresh=>{
              const observed=readNoteSnapshot(fresh,this.values);
              if(!observed?.visible||observed.revision<this.minimumRevision||fresh.operation!==original.operation)throw new Error('Invalid Note original review');
              if(this.settleOriginal(user,original,fresh)){
                this.minimumRevision=observed.revision;
                this.snapshot=observed;return true;
              }
              if(fresh.receipt!==null)throw new Error('Invalid Note receipt');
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
      if(!preserveNotice||accessLost(error?.code)||!this.available)
        this.snapshot=undefined;
      if(!original||this.snapshotOriginal(user))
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

}
