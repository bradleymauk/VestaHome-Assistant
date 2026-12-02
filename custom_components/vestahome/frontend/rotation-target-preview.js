import {ROTATION_LABELS} from './board-labels.js';
import {measureLibraryWork} from './library-timing.js';
import {libraryError} from './library-client.js';
import {installBoardTargetPicker} from './board-identity.js';
import {friendlyDateTime} from './date-display.js';

// Borrow the main page's exact native target and current session. No polling,
// extra subscription or name-based correspondence is introduced.
export class RotationTargetPreview{
  constructor(editor){
    this.editor=editor;const label=editor.target.parentElement;label.classList.add('rotation-target');if(label.firstChild?.nodeType===3)label.firstChild.remove();
    const frame=document.createElement('span');frame.className='rotation-live-container';this.preview=document.createElement('span');this.preview.className='board rotation-live-preview';this.dot=document.createElement('span');this.dot.className='rotation-connectivity';this.dot.setAttribute('role','img');frame.append(this.preview,this.dot);this.identity=document.createElement('span');this.identity.className='rotation-target-identity text-primary';this.bit=document.createElement('span');this.bit.className='history-initial rotation-target-bit';this.name=document.createElement('span');this.identity.append(this.bit,this.name);this.status=document.createElement('span');this.status.className='rotation-target-status text-secondary';this.status.setAttribute('role','status');
    this.identity.hidden=true;label.insertBefore(frame,editor.target);label.insertBefore(this.identity,editor.target);label.append(this.status);
  }
  key(board){return board.shared_board||board.entry_id;}
  choicesKey(rows){return JSON.stringify(rows.map(row=>[row.entry_id,row.shared_board,row.name,row.virtual,row.appearance,row.area_id]));}
  native(){const workspace=this.editor.owner.workspace,matches=(workspace.capabilities?.boards||[]).filter(row=>this.key(row)===this.editor.target.value);return matches.length===1?matches[0]:null;}
  populate(selected=''){
    const rows=this.editor.owner.workspace.capabilities?.boards||[];
    this.optionsKey=this.choicesKey(rows);
    this.editor.target.replaceChildren(new Option('choose a board',''),...rows.map(row=>{const option=new Option(row.name,this.key(row));option.dataset.nativeEntry=row.entry_id;return option;}));
    this.editor.target.value=rows.some(row=>this.key(row)===selected)?selected:'';
    this.editor.target.disposeAreaPicker?.();this.picker?.remove();
    this.picker=installBoardTargetPicker(this.editor.target,this.editor.owner.workspace.hass,{rows:rows.map(row=>({...row,id:this.key(row)})),
      label:'Publish to board',pickerClass:'rotation-target-picker',optionsClass:null});
  }
  synchronizeChoices(){
    const editor=this.editor,rows=editor.owner.workspace.capabilities?.boards||[];
    if(this.optionsKey===undefined||this.optionsKey===this.choicesKey(rows))return;
    const selected=[...editor.target.options].find(option=>option.value===editor.target.value),native=selected?.dataset.nativeEntry;
    const matches=rows.filter(row=>native?row.entry_id===native:this.key(row)===editor.target.value);
    this.populate(matches.length===1?this.key(matches[0]):'');
  }
  repairTarget(){
    const editor=this.editor,owner=editor.owner,workspace=owner.workspace,session=workspace.session,connection=workspace._hass?.connection;
    if(this.repair||!this.nativeEntry||session?.entryId!==this.nativeEntry||workspace.entryId!==this.nativeEntry||!session.ready
      ||!connection||connection.connected===false||owner.working||owner.client?.unresolved||editor.pending||owner.carouselMutations?.active
      ||workspace.capabilities?.boards?.some(row=>row.entry_id===this.nativeEntry))return;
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
      const matches=workspace.capabilities.boards.filter(row=>row.entry_id===entry);
      if(matches.length===1){this.populate(this.key(matches[0]));this.update();editor.sync?.();}
    }).catch(()=>{/* Optional metadata recovery never writes or replays a publication. A later valid stream state may retry within the bound. */})
      .finally(()=>{if(this.repair===ticket)this.repair=null;});
  }
  async refreshTargets(check){
    const workspace=this.editor.owner.workspace,hass=workspace._hass,connection=hass?.connection;
    const capabilities=await hass.callWS({type:'vestahome/capabilities'});check();
    if(workspace._hass?.connection!==connection||connection?.connected===false)throw libraryError('library_session_changed');
    if(!Array.isArray(capabilities?.boards)||capabilities.boards.length>256)throw libraryError('invalid_library_response');
    // Refresh only native target metadata; do not rebuild the workspace or draft.
    workspace.capabilities={...workspace.capabilities,boards:capabilities.boards};
  }
  async select(check){
    const editor=this.editor,workspace=editor.owner.workspace,board=this.native(),target=editor.target.value;
    if(board&&workspace.entryId!==board.entry_id&&workspace.picker?.onchange){workspace.picker.value=board.entry_id;await workspace.picker.onchange();check();if(target!==editor.target.value)throw new Error('Board changed.');}
    this.update();
  }
  update(){return measureLibraryWork('rotation-target-preview',()=>this.updateVisual());}
  updateStatusTooltip(status,checkedAt){
    const valid=typeof checkedAt==='string'&&Number.isFinite(Date.parse(checkedAt));
    this.dot.title=`${status}\nLast checked: ${valid?friendlyDateTime(checkedAt):'not yet checked'}`;
    this.dot.setAttribute('aria-label',this.dot.title);
  }
  updateVisual(){
    if(!this.editor.active||!this.editor.owner.library.open){this.clear();return;}
    this.synchronizeChoices();
    const editor=this.editor,workspace=editor.owner.workspace,board=this.native(),session=workspace.session;
    if(board)this.nativeEntry=board.entry_id;
    else this.repairTarget();
    const current=workspace.capabilities?.boards?.find(row=>row.entry_id===workspace.entryId);
    const currentKey=current&&this.key(current);
    if(editor.active&&!this.selecting&&currentKey&&Array.from(editor.target.options).some(option=>option.value===currentKey)&&editor.target.value!==currentKey){editor.target.value=currentKey;return this.update();}
    this.editor.target.syncSelectionPicker?.();
    const liveState=board&&workspace.isConnected!==false&&workspace._hass?.connection?.connected!==false
      &&workspace.entryId===board.entry_id&&session?.entryId===board.entry_id&&session?.ready?session.state:null;
    const checkedAt=liveState?.last_observed_at;
    // Presentation reuse only: resolve the exact native target and current
    // session on every pass. Include content rather than object identity so an
    // in-place state/display update cannot leave a stale private preview.
    const capture={session,connection:workspace._hass?.connection,checkedAt,signature:JSON.stringify([
      workspace.entryId,editor.target.value,board?.entry_id,board?.shared_board,board?.name,
      session?.entryId,session?.ready,session?.state?.current,session?.state?.stale,
      workspace.isConnected,workspace._hass?.connection?.connected,
      editor.owner.metadata?.display,workspace.specialBit,workspace.values?.has([...board?.name||''][0]?.toUpperCase())])};
    if(this.capture&&this.capture.session===capture.session&&this.capture.connection===capture.connection&&this.capture.signature===capture.signature){
      if(liveState&&this.capture.checkedAt!==checkedAt){
        this.updateStatusTooltip(this.preview.title,checkedAt);
        this.capture.checkedAt=checkedAt;
      }
      return;
    }
    this.capture=null;this.preview.replaceChildren();this.bit.replaceChildren();this.name.textContent=board?.name||'';this.status.textContent='';this.preview.removeAttribute('title');this.dot.dataset.state='unavailable';this.dot.title=ROTATION_LABELS.LiveTargetUnavailable;this.dot.setAttribute('aria-label',this.dot.title);
    if(!liveState){this.status.textContent=ROTATION_LABELS.LiveTargetUnavailable;this.capture=capture;return;}
    editor.owner.board(this.preview,liveState.current);const initial=[...board.name][0]?.toUpperCase();if(editor.owner.renderer&&workspace.values)editor.owner.renderer(this.bit,[workspace.values.has(initial)?initial:'Blank'],editor.owner.metadata.display);this.dot.dataset.state=liveState.stale?'stale':'connected';
    this.preview.title=liveState.stale?ROTATION_LABELS.LiveTargetStale:ROTATION_LABELS.LiveTargetConnected;
    this.updateStatusTooltip(this.preview.title,checkedAt);
    this.status.textContent=liveState.stale?ROTATION_LABELS.LiveTargetStale:'';this.capture=capture;
  }
  clear(){this.repair=null;this.repairScope=null;this.nativeEntry=null;this.capture=null;this.preview.replaceChildren();this.preview.removeAttribute('title');this.bit.replaceChildren();this.name.textContent=this.status.textContent='';this.dot.dataset.state='unavailable';this.dot.title='';this.dot.setAttribute('aria-label',ROTATION_LABELS.LiveTargetUnavailable);}
}
