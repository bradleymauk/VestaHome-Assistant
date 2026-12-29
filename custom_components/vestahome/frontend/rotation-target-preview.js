import {ROTATION_LABELS} from './board-labels.js';
import {measureLibraryWork} from './library-timing.js';
import {libraryError} from './library-client.js';
import {installBoardTargetPicker,workspaceTargets} from './board-identity.js';
import {friendlyDateTime} from './date-display.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,noteSnapshotFrame} from './note-board-settings.js';
import {BoardSession,captureCurrentAdmission,currentObservation,noteObservation} from './session.js';

// Reuse the workspace stream for its exact device. Only an independently
// selected physical Note needs its own stream for the selection lifetime.
export class RotationTargetPreview{
  constructor(editor){
    this.editor=editor;const label=editor.target.parentElement;label.classList.add('rotation-target');if(label.firstChild?.nodeType===3)label.firstChild.remove();
    const frame=document.createElement('span');frame.className='rotation-live-container';this.preview=document.createElement('span');this.preview.className='board rotation-live-preview';this.dot=document.createElement('span');this.dot.className='rotation-connectivity';this.dot.setAttribute('role','img');frame.append(this.preview,this.dot);this.identity=document.createElement('span');this.identity.className='rotation-target-identity text-primary';this.bit=document.createElement('span');this.bit.className='history-initial rotation-target-bit';this.name=document.createElement('span');this.identity.append(this.bit,this.name);this.status=document.createElement('span');this.status.className='rotation-target-status text-secondary';this.status.setAttribute('role','status');
    this.identity.hidden=true;label.insertBefore(frame,editor.target);label.insertBefore(this.identity,editor.target);label.append(this.status);
  }
  key(board){return board.publication_mode==='direct'?board.entry_id:board.shared_board||board.entry_id;}
  choicesKey(rows){return JSON.stringify(rows.map(row=>[row.entry_id,row.shared_board,row.name,row.virtual,row.appearance,row.area_id,row.publication_mode]));}
  native(){const matches=this.flagshipChoices().filter(row=>this.key(row)===this.editor.target.value);return matches.length===1?matches[0]:null;}
  flagshipChoices(){
    const rows=workspaceTargets(this.editor.owner.workspace).filter(row=>row.product!=='Note');
    return this.editor.directFlagship?rows.filter(row=>row.publication_mode==='direct'&&!row.virtual):rows;
  }
  noteChoices(){
    const workspace=this.editor.owner.workspace,note=workspace.notePlayground,active=note?.physicalTarget;
    const direct=this.editor.directNote;
    const targets=workspaceTargets(workspace).filter(row=>row.product==='Note');
    const rows=targets.filter(row=>!row.virtual&&row.publication_mode===(direct?'direct':'connected')
      &&(direct||row.shared_board||row.entry_id===active?.entry_id));
    const virtual=targets.find(row=>row.virtual);
    if(!direct&&virtual)rows.unshift({...virtual,entry_id:VIRTUAL_NOTE_PLAYBACK_TARGET_ID});
    return rows;
  }
  selectedNote(){
    const target=this.editor.target;
    const native=Array.from(target.options??[]).find(option=>option.value===target.value)?.dataset.nativeEntry;
    const rows=this.noteChoices().filter(row=>!row.virtual&&(native?row.entry_id===native:this.key(row)===target.value));
    return rows.length===1?rows[0]:null;
  }
  populate(selected=''){
    const editor=this.editor,workspace=editor.owner.workspace,active=workspace.notePlayground?.physicalTarget;
    const rows=editor.note?this.noteChoices():this.flagshipChoices();
    this.optionsKey=this.choicesKey(rows);
    const initial=editor.note?active?this.key(active):VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
      editor.directFlagship?this.key(editor.directFlagship):'';
    const choose=new Option('choose a board','');
    editor.target.replaceChildren(choose,...rows.map(row=>{const option=new Option(row.name,this.key(row));option.dataset.nativeEntry=row.entry_id;return option;}));
    editor.target.value=rows.some(row=>this.key(row)===(selected||initial))?selected||initial:'';
    editor.target.disposeAreaPicker?.();this.picker?.remove();
    this.picker=installBoardTargetPicker(editor.target,workspace.hass,{rows:rows.map(row=>({...row,id:this.key(row)})),
      label:'Publish to board',pickerClass:'rotation-target-picker',optionsClass:null});
  }
  synchronizeChoices(){
    const editor=this.editor,rows=editor.note?this.noteChoices():this.flagshipChoices();
    if(this.optionsKey===undefined||this.optionsKey===this.choicesKey(rows))return;
    const selected=[...editor.target.options].find(option=>option.value===editor.target.value),native=selected?.dataset.nativeEntry;
    const matches=rows.filter(row=>native?row.entry_id===native:this.key(row)===editor.target.value);
    this.populate(matches.length===1?this.key(matches[0]):editor.note?editor.target.value:'');
  }
  repairTarget(){
    const editor=this.editor,owner=editor.owner,workspace=owner.workspace,session=workspace.session,connection=workspace._hass?.connection;
    if(this.repair||!this.nativeEntry||session?.entryId!==this.nativeEntry||workspace.entryId!==this.nativeEntry||!session.ready
      ||!connection||connection.connected===false||owner.working||owner.client?.unresolved||editor.pending||owner.carouselMutations?.active
      ||this.flagshipChoices().some(row=>row.entry_id===this.nativeEntry))return;
    const scope=this.repairScope;
    if(!scope||scope.session!==session||scope.generation!==session.generation||scope.stream!==session.stream||scope.connection!==connection)
      this.repairScope={session,generation:session.generation,stream:session.stream,connection,attempts:0,state:null};
    const current=this.repairScope;
    if(current.attempts>=3||current.state===session.state)return;
    current.attempts++;current.state=session.state;
    const ticket={},epoch=editor.epoch,librarySession=owner.librarySession,entry=this.nativeEntry,selection=editor.target.value;this.repair=ticket;
    const check=()=>{if(this.repair!==ticket||this.repairScope!==current||!editor.active||!owner.library.open||workspace.isConnected===false
      ||editor.epoch!==epoch||owner.librarySession!==librarySession||workspace._hass?.connection!==connection||connection.connected===false
      ||workspace.session!==session||session.generation!==current.generation||session.stream!==current.stream||!session.ready
      ||owner.working||owner.carouselMutations?.active||owner.client?.unresolved||editor.pending||workspace.entryId!==entry||session.entryId!==entry||editor.target.value!==selection)throw libraryError('library_session_changed');};
    this.repairTask=Promise.resolve().then(async()=>{
      check();await this.refreshTargets(check);check();
      const matches=this.flagshipChoices().filter(row=>row.entry_id===entry);
      if(matches.length===1){this.populate(this.key(matches[0]));this.update();editor.sync?.();}
    }).catch(()=>{/* Optional metadata recovery never writes or replays a publication. A later valid stream state may retry within the bound. */})
      .finally(()=>{if(this.repair===ticket)this.repair=null;});
  }
  async refreshTargets(check){
    if(this.editor.note&&!this.editor.physicalNote){check();return;}
    const workspace=this.editor.owner.workspace,hass=workspace._hass,connection=hass?.connection,baseline=workspace.capabilities;
    const capabilities=await hass.callWS({type:'vestahome/capabilities'});check();
    if(workspace.capabilities!==baseline||workspace._hass?.connection!==connection||connection?.connected===false)throw libraryError('library_session_changed');
    if(!Array.isArray(capabilities?.boards)||capabilities.boards.length>256)throw libraryError('invalid_library_response');
    // Refresh only native target metadata; do not rebuild the workspace or draft.
    if(this.editor.physicalNote){
      if(!Array.isArray(capabilities.note_boards)||capabilities.note_boards.length>256)throw libraryError('invalid_library_response');
      workspace.capabilities={...workspace.capabilities,note_boards:capabilities.note_boards};
    }else workspace.capabilities={...workspace.capabilities,boards:capabilities.boards};
  }
  async select(check){
    const editor=this.editor,workspace=editor.owner.workspace,board=this.native(),target=editor.target.value;
    if(board&&workspace.entryId!==board.entry_id){await workspace.selectFlagshipTarget(board.entry_id);check();if(target!==editor.target.value)throw new Error('Board changed.');}
    this.update();
  }
  update(){return measureLibraryWork('rotation-target-preview',()=>{
    this.reviewedCurrent=null;
    this.updateVisual();
    const {editor}=this;
    if(!editor.directRotation||!editor.active||!editor.owner.library.open)return;
    const target=editor.nativeTarget,workspace=editor.owner.workspace;
    const observation=this.directObservation(target);
    if(!observation){editor.syncCurrentSource?.();return;}
    const epoch=editor.epoch,selection=editor.targetSelectionRevision;
    const session=this.observationSession(target);
    const current=captureCurrentAdmission(session??workspace.notePlayground,workspace._hass,()=>workspace._hass);
    const signature=JSON.stringify(observation);
    // The draft and the selected target may belong to different devices.
    // Only the exact observation just presented can supply Add Current.
    this.reviewedCurrent=()=>{
      if(editor.epoch!==epoch||editor.targetSelectionRevision!==selection||workspace!==editor.owner.workspace
        ||!current()||!editor.owner.library.open||editor.nativeTarget?.entry_id!==target.entry_id
        ||session!==this.observationSession(target)
        ||this.directObservation(editor.nativeTarget)!==observation||JSON.stringify(observation)!==signature)return null;
      return editor.note?noteSnapshotFrame(observation.bits):observation;
    };
    editor.syncCurrentSource?.();
  });}
  observationSession(target){
    const {editor}=this,workspace=editor.owner.workspace;
    if(!editor.note)return workspace.session;
    return this.usesActiveNotePreview(target)?workspace.notePlayground.physicalSession:this.noteObservation?.session;
  }
  directObservation(target){
    const {editor}=this,workspace=editor.owner.workspace;
    if(!target||target.entry_id!==editor.target.value||workspace.isConnected===false
      ||workspace._hass?.connection?.connected===false||!editor.canPublishNativeTarget)return null;
    if(!editor.note)return workspace.entryId===target.entry_id&&workspace.session.ready?workspace.session.state?.current:null;
    const snapshot=this.noteSnapshot(target);
    return snapshot?.visible&&!snapshot.stale?snapshot:null;
  }
  showCurrentStatus(board,stale,checkedAt){
    const status=stale?ROTATION_LABELS.LiveTargetStale:ROTATION_LABELS.LiveTargetConnected;
    this.preview.title=status;
    this.status.textContent=stale?status:'';
    this.dot.dataset.state=stale?'stale':'connected';
    const valid=typeof checkedAt==='string'&&Number.isFinite(Date.parse(checkedAt));
    this.dot.title=board.virtual?status:`${status}\nLast checked: ${valid?friendlyDateTime(checkedAt):'not yet checked'}`;
    this.dot.setAttribute('aria-label',this.dot.title);
  }
  updateVisual(){
    if(!this.editor.active||!this.editor.owner.library.open){this.clear();return;}
    this.synchronizeChoices();
    if(this.noteObservation&&!this.noteObservation.current())this.retireObservation();
    if(this.editor.note){
      const {editor}=this;
      editor.target.syncSelectionPicker?.();
      const target=this.selectedNote(),choice=target??this.noteChoices().find(row=>row.virtual&&this.key(row)===editor.target.value);
      const snapshot=choice&&this.noteSnapshot(target);
      const session=this.observationSession(target);
      const status=snapshot?.visible&&(target?currentObservation(session)
        :{stale:this.usesActiveNotePreview(target)&&editor.owner.workspace.notePlayground.currentReadFailed});
      this.present(choice,session,status,status?noteSnapshotFrame(snapshot.bits):null);
      return;
    }
    const editor=this.editor,workspace=editor.owner.workspace,board=this.native(),session=workspace.session;
    if(board)this.nativeEntry=board.entry_id;
    else this.repairTarget();
    const current=this.flagshipChoices().find(row=>row.entry_id===workspace.entryId);
    const currentKey=current&&this.key(current);
    if(editor.active&&!this.selecting&&currentKey&&Array.from(editor.target.options).some(option=>option.value===currentKey)&&editor.target.value!==currentKey){editor.target.value=currentKey;return this.update();}
    this.editor.target.syncSelectionPicker?.();
    const liveState=board&&workspace.isConnected!==false&&workspace._hass?.connection?.connected!==false
      &&workspace.entryId===board.entry_id&&session?.entryId===board.entry_id?currentObservation(session):null;
    this.present(board,session,liveState,liveState?session.state.current:null);
  }
  present(board,session,liveState,frame){
    const {editor}=this,workspace=editor.owner.workspace;
    const checkedAt=liveState?.last_observed_at;
    // Presentation reuse only: resolve the exact native target and current
    // session on every pass. Include content rather than object identity so an
    // in-place state/display update cannot leave a stale private preview.
    const capture={session,connection:workspace._hass?.connection,checkedAt,signature:JSON.stringify([
      workspace.entryId,editor.target.value,board?.entry_id,board?.shared_board,board?.name,board?.virtual,
      session?.entryId,session?.ready,frame,board?.appearance,
      workspace.isConnected,workspace._hass?.connection?.connected,
      editor.owner.metadata?.display,workspace.specialBit,workspace.values?.has([...board?.name||''][0]?.toUpperCase())])};
    capture.stale=liveState?.stale;
    if(this.capture&&this.capture.session===capture.session&&this.capture.connection===capture.connection&&this.capture.signature===capture.signature){
      if(liveState&&(this.capture.checkedAt!==checkedAt||this.capture.stale!==capture.stale)){
        this.showCurrentStatus(board,liveState.stale,checkedAt);
        this.capture=capture;
      }
      return;
    }
    this.resetVisual(board);
    if(!liveState){this.status.textContent=ROTATION_LABELS.LiveTargetUnavailable;this.capture=capture;return;}
    editor.owner.board(this.preview,frame);
    const initial=[...board.name][0]?.toUpperCase();
    if(!editor.note&&editor.owner.renderer&&workspace.values)editor.owner.renderer(this.bit,[workspace.values.has(initial)?initial:'Blank'],editor.owner.metadata.display);
    this.showCurrentStatus(board,liveState.stale,checkedAt);
    this.capture=capture;
  }
  alternateReady(target){
    const observation=this.noteObservation;
    return Boolean(observation?.current()&&observation.snapshot?.visible
      &&(!target||observation.session?.entryId===target.entry_id&&observation.session.canSchedule));
  }
  noteSnapshot(target){
    const workspace=this.editor.owner.workspace;
    if(workspace.isConnected===false||workspace._hass?.connection?.connected===false)return null;
    if(this.usesActiveNotePreview(target))return workspace.notePlayground?.snapshot;
    return this.noteObservation?.current()?this.noteObservation.snapshot:null;
  }
  usesActiveNotePreview(target){
    const note=this.editor.owner.workspace.notePlayground;
    return target?target.entry_id===note?.physicalTarget?.entry_id
      :this.editor.target.value===VIRTUAL_NOTE_PLAYBACK_TARGET_ID&&!note?.physicalTarget;
  }
  async observeNoteSelection(){
    const {editor}=this,workspace=editor.owner.workspace;
    const target=editor.target.value,epoch=editor.epoch,selection=editor.targetSelectionRevision;
    const physical=this.selectedNote();
    const note=workspace.notePlayground,admitted=captureCurrentAdmission(note,workspace._hass,()=>workspace._hass);
    const current=()=>editor.active&&editor.owner.library.open&&workspace.isConnected!==false
      &&note===workspace.notePlayground&&admitted()&&editor.epoch===epoch&&editor.target.value===target&&editor.targetSelectionRevision===selection
      &&(physical?this.selectedNote()?.entry_id===physical.entry_id&&this.selectedNote()?.shared_board===physical.shared_board
        :target===VIRTUAL_NOTE_PLAYBACK_TARGET_ID&&this.noteChoices().some(row=>row.virtual));
    this.retireObservation();
    this.update();
    if(!current()||this.usesActiveNotePreview(physical))return;
    if(physical){
      const observation=this.noteObservation={current};
      const session=observation.session=new BoardSession(()=>{
        if(this.noteObservation!==observation)return;
        if(!current()){this.retireObservation();return;}
        observation.snapshot=noteObservation(session,physical.appearance,observation.snapshot).snapshot;
        editor.syncObservation();
      });
      await session.connect(workspace._hass,physical.entry_id,note.values??workspace.values,{product:'Note'});
      if(this.noteObservation===observation&&!current())this.retireObservation();
      return;
    }
    try{
      const snapshot=await editor.currentNote(()=>{if(!current())throw libraryError('library_session_changed');});
      if(current()){this.noteObservation={current,snapshot};editor.syncObservation();}
    }catch{/* The editor draft remains available without a verified Current. */}
  }
  resetVisual(board){
    this.capture=null;this.preview.replaceChildren();this.preview.removeAttribute('title');this.bit.replaceChildren();
    this.name.textContent=board?.name??'';this.status.textContent='';
    this.dot.dataset.state='unavailable';this.dot.title=ROTATION_LABELS.LiveTargetUnavailable;this.dot.setAttribute('aria-label',this.dot.title);
  }
  retireObservation(){
    this.noteObservation?.session?.disconnect();
    this.noteObservation=null;
  }
  clear(){this.repair=null;this.repairScope=null;this.nativeEntry=null;this.retireObservation();this.reviewedCurrent=null;this.resetVisual(null);}
}
