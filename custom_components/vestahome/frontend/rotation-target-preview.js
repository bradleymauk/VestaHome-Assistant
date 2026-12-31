import {ROTATION_LABELS} from './board-labels.js';
import {measureLibraryWork} from './library-timing.js';
import {libraryError} from './library-client.js';
import {installBoardTargetPicker,readBoardCapabilities,selectedWorkspaceTarget,workspaceTargets} from './board-identity.js';
import {friendlyDateTime} from './date-display.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID,noteSnapshotFrame,observeSnapshot} from './note-board-settings.js';
import {schedulePublicationPending,BoardSession,captureCurrentAdmission,currentObservation,editorReadiness,retainedCurrentFrame} from './session.js';

// Only the snapshot Playground uses a different ID on the playback wire.
const playbackBoard=row=>row?.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID?{...row,entry_id:VIRTUAL_NOTE_PLAYBACK_TARGET_ID}:row;
const snapshotTarget=row=>row?.entry_id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID;

// A Rotation borrows an exact matching workspace stream. An alternate
// target observation belongs to the Rotation and never changes the editor.
export class RotationTargetPreview{
  constructor(editor){
    this.editor=editor;const label=editor.target.parentElement;label.classList.add('rotation-target');if(label.firstChild?.nodeType===3)label.firstChild.remove();
    const frame=document.createElement('span');frame.className='rotation-live-container';this.preview=document.createElement('span');this.preview.className='board rotation-live-preview';this.dot=document.createElement('span');this.dot.className='rotation-connectivity';this.dot.setAttribute('role','img');frame.append(this.preview,this.dot);this.identity=document.createElement('span');this.identity.className='rotation-target-identity text-primary';this.bit=document.createElement('span');this.bit.className='history-initial rotation-target-bit';this.name=document.createElement('span');this.identity.append(this.bit,this.name);this.status=document.createElement('span');this.status.className='rotation-target-status text-secondary';this.status.setAttribute('role','status');
    this.identity.hidden=true;label.insertBefore(frame,editor.target);label.insertBefore(this.identity,editor.target);label.append(this.status);
  }
  key(board){return board.publication_mode==='direct'?board.entry_id:board.shared_board||board.entry_id;}
  choicesKey(rows){return JSON.stringify(rows.map(row=>[row.entry_id,row.shared_board,row.name,row.virtual,row.appearance,row.area_id,row.publication_mode]));}
  choices(){
    const {editor}=this,workspace=editor.owner.workspace;
    const product=editor.product??'Flagship';
    const direct=editor.directRotation;
    const rows=workspaceTargets(workspace).filter(row=>(row.product??'Flagship')===product
      &&(direct?!row.virtual&&row.publication_mode==='direct':row.publication_mode!=='direct'));
    return rows.map(playbackBoard);
  }
  native(){
    const target=this.editor.target;
    const entry=Array.from(target.options??[]).find(option=>option.value===target.value)?.dataset.nativeEntry;
    const matches=this.choices().filter(row=>entry?row.entry_id===entry:this.key(row)===target.value);
    return matches.length===1?matches[0]:null;
  }
  populate(selected=''){
    const editor=this.editor,active=playbackBoard(selectedWorkspaceTarget(editor.owner.workspace));
    const rows=this.choices();
    this.optionsKey=this.choicesKey(rows);
    const initial=selected===''&&active?this.key(active):selected;
    const choose=new Option('choose a board','');
    editor.target.replaceChildren(choose,...rows.map(row=>{const option=new Option(row.name,this.key(row));option.dataset.nativeEntry=row.entry_id;return option;}));
    editor.target.value=rows.filter(row=>this.key(row)===initial).length===1?initial:'';
    editor.target.disposeAreaPicker?.();this.picker?.remove();
    this.picker=installBoardTargetPicker(editor.target,editor.owner.workspace.hass,{rows:rows.map(row=>({...row,id:this.key(row)})),
      label:'Publish to board',pickerClass:'rotation-target-picker',optionsClass:null});
  }
  synchronizeChoices(){
    const editor=this.editor,rows=this.choices();
    if(this.optionsKey===undefined||this.optionsKey===this.choicesKey(rows))return;
    const selected=[...editor.target.options].find(option=>option.value===editor.target.value),native=selected?.dataset.nativeEntry;
    const matches=rows.filter(row=>native?row.entry_id===native:this.key(row)===editor.target.value);
    this.populate(matches.length===1?this.key(matches[0]):null);
  }
  repairTarget(){
    const editor=this.editor,owner=editor.owner,workspace=owner.workspace,session=workspace.session,connection=workspace._hass?.connection;
    if(this.repair||!this.nativeEntry||session?.entryId!==this.nativeEntry||workspace.entryId!==this.nativeEntry||!session.ready
      ||!connection||connection.connected===false||owner.working||owner.client?.unresolved||editor.pending||owner.carouselMutations?.active
      ||this.choices().some(row=>row.entry_id===this.nativeEntry))return;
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
      const matches=this.choices().filter(row=>row.entry_id===entry);
      if(matches.length===1){this.populate(this.key(matches[0]));this.update();editor.sync?.();}
    }).catch(()=>{/* Optional metadata recovery never writes or replays a publication. A later valid stream state may retry within the bound. */})
      .finally(()=>{if(this.repair===ticket)this.repair=null;});
  }
  async refreshTargets(check){
    const workspace=this.editor.owner.workspace,hass=workspace._hass,connection=hass?.connection,baseline=workspace.capabilities;
    const capabilities=await readBoardCapabilities(hass);check();
    if(workspace.capabilities!==baseline||workspace._hass?.connection!==connection||connection?.connected===false)throw libraryError('library_session_changed');
    // Adopt one native roster generation without rebuilding the workspace or draft.
    workspace.capabilities={...baseline,boards:capabilities.boards};
  }
  async select(check){
    const {editor}=this,workspace=editor.owner.workspace;
    const target=editor.target.value,epoch=editor.epoch,selection=editor.targetSelectionRevision;
    const board=this.native();
    const identity=board&&[board.entry_id,board.shared_board,board.publication_mode];
    const owner=workspace.selectedBoard??workspace.session;
    const admitted=captureCurrentAdmission(owner,workspace._hass,()=>workspace._hass);
    const current=()=>{
      const selected=this.native();
      return editor.active&&editor.owner.library.open&&workspace.isConnected!==false
        &&owner===(workspace.selectedBoard??workspace.session)&&admitted()
        &&editor.epoch===epoch&&editor.target.value===target&&editor.targetSelectionRevision===selection
        &&identity&&selected?.entry_id===identity[0]&&selected.shared_board===identity[1]
        &&selected.publication_mode===identity[2];
    };
    this.retireObservation();
    this.update();
    if(!board||!current()||this.usesEditorPreview(board))return;
    const observation=this.observation={current};
    if(snapshotTarget(board)){
      observation.watch=observeSnapshot(workspace,{current,accept:snapshot=>{
        observation.visibleSnapshot=snapshot;editor.syncObservation();
      }});
      await observation.watch.refresh();
    }else{
      const session=observation.session=new BoardSession(()=>{
        if(this.observation!==observation)return;
        if(!current()){this.retireObservation();return;}
        editor.syncObservation();
      });
      await session.connect(workspace._hass,board.entry_id,workspace.values,{product:board.product??'Flagship'});
    }
    if(this.observation===observation&&!current())this.retireObservation();
    check();
  }
  usesEditorPreview(board){
    const workspace=this.editor.owner.workspace,active=playbackBoard(selectedWorkspaceTarget(workspace));
    return Boolean(board&&board.entry_id===active?.entry_id&&(snapshotTarget(board)||board.entry_id===workspace.session?.entryId));
  }
  get connected(){
    const workspace=this.editor.owner.workspace;
    return workspace.isConnected!==false&&workspace._hass?.connection?.connected!==false&&workspace._hass?.user?.is_admin!==false;
  }
  canSchedule(){
    const {editor}=this,workspace=editor.owner.workspace,board=this.native();
    if(!board||!editor.target.value||!this.connected)return false;
    // Rotation review can activate an unregistered native entry. Ordinary
    // inline Schedule still requires a portable binding before review.
    if(this.usesEditorPreview(board))return workspace.selectedBoard?.readiness?.ready===true;
    if(schedulePublicationPending(workspace,board)||!this.observation?.current())return false;
    return editorReadiness(this.observationSession(board),this.observation).ready;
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
    const current=captureCurrentAdmission(session,workspace._hass,()=>workspace._hass);
    const signature=JSON.stringify(observation);
    // The draft and the selected target may belong to different devices.
    // Only the exact observation just presented can supply Add Current.
    this.reviewedCurrent=()=>{
      if(editor.epoch!==epoch||editor.targetSelectionRevision!==selection||workspace!==editor.owner.workspace
        ||!current()||!editor.owner.library.open||editor.nativeTarget?.entry_id!==target.entry_id
        ||session!==this.observationSession(target)
        ||this.directObservation(editor.nativeTarget)!==observation||JSON.stringify(observation)!==signature)return null;
      return observation;
    };
    editor.syncCurrentSource?.();
  });}
  observationSession(target){
    if(!target||snapshotTarget(target))return null;
    if(this.usesEditorPreview(target))return this.editor.owner.workspace.session;
    return this.observation?.current()&&this.observation.session?.entryId===target.entry_id?this.observation.session:null;
  }
  directObservation(target){
    const {editor}=this;
    if(!target||target.entry_id!==editor.target.value||!editor.canPublishNativeTarget)return null;
    const stream=this.observationSession(target);
    return stream?.ready?stream.state?.current:null;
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
    if(this.observation&&!this.observation.current())this.retireObservation();
    const editor=this.editor,workspace=editor.owner.workspace,board=this.native(),session=this.observationSession(board);
    editor.target.syncSelectionPicker?.();
    if(board)this.nativeEntry=snapshotTarget(board)?null:board.entry_id;
    else if(!this.selecting)this.repairTarget();
    if(!board||!this.connected)return this.present(board,session,null,null);
    if(snapshotTarget(board)){
      const source=this.usesEditorPreview(board)?workspace.notePlayground:this.observation;
      const snapshot=source?.visibleSnapshot;
      const status=snapshot?.visible?{stale:Boolean(source.currentReadFailed)}:null;
      return this.present(board,null,status,status?noteSnapshotFrame(snapshot.bits):null);
    }
    const status=currentObservation(session),frame=status&&retainedCurrentFrame(session);
    this.present(board,session,frame?status:null,frame);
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
  resetVisual(board){
    this.capture=null;this.preview.replaceChildren();this.preview.removeAttribute('title');this.bit.replaceChildren();
    this.name.textContent=board?.name??'';this.status.textContent='';
    this.dot.dataset.state='unavailable';this.dot.title=ROTATION_LABELS.LiveTargetUnavailable;this.dot.setAttribute('aria-label',this.dot.title);
  }
  retireObservation(){
    this.observation?.watch?.stop();
    this.observation?.session?.disconnect();
    this.observation=null;
  }
  clear(){this.repair=null;this.repairScope=null;this.nativeEntry=null;this.retireObservation();this.reviewedCurrent=null;this.resetVisual(null);}
}
