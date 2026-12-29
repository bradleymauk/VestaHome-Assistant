import {beginWorkflowTiming} from './workflow-timing.js';
import {inlineScheduleReady,schedulePublicationPending} from './session.js';
// Actual product scheduling UI. Synthetic review may replace transport, never rows.
import {validateMessage,validNoteTransitionOptions} from './editor.js';
import {RotationCarousel,rotationTimingCaption} from './rotation-components.js';
import {validateRotation} from './rotation-definition.js';
import {recordIdentity,recordTargetBit} from './record-identity.js';
import {buttonFamily} from './button-families.js';
import {boardFeedback} from './board-feedback.js';
import {SCHEDULE_CONFLICT_MESSAGE,UI_LABELS} from './board-labels.js';
import {ROTATION_LABELS} from './board-labels.js';
import {boardStatusBadge,cancelPublishButton,editButton} from './library-icons.js';
import {chronologicalPage,recordNavigationIndex,recordPageSize,recordSelectAllKey,recordSelection} from './record-navigation.js';
import {appendRecordListFrame} from './record-row.js';
import {dialogChrome,savedFeedback,clearSavedFeedback,restoreActionFocus,confirmDialogOnEnter,showCapturedReview} from './dialog-chrome.js';
import {friendlyScheduleTime} from './date-display.js';
import {authorBadge,appendAuthorPreview,ASSISTANT_AUTHOR} from './author-badge.js';
import {ConnectedScheduleReader,connectedScheduleRow,connectedVirtualNoteCommand,exchangeSchedulePayload,requireScheduleGeneration,
  validScheduleCounter,validScheduleId,validScheduleLocal,validScheduleRecurrence,validScheduleRow} from './connected-schedule-reader.js';
import {ConnectedScheduleWriter,ScheduleOriginalCheckpoint,admitScheduleAction,canCancelSchedule,canGroupScheduleCancellation,
  canPublishScheduleNow,canResumeSchedule,missedSeriesSnapshot,recoverScheduleChange,scheduleEditMode,settleScheduleChange} from './connected-schedule-writer.js';
import {SharedQuietHoursClient,QUIET_TEXT as Q} from './shared-quiet-hours-client.js';
import {reviewScheduleQuietHours} from './quiet-schedule-review.js';
import {observeQuietly} from './quiet-observation.js';
import {watchRefresh} from './refresh-subscription.js';
import {boardDisplayName,installBoardTargetPicker,virtualNoteTarget,workspaceTarget,workspaceTargets} from './board-identity.js';
import {captureBrowserAuthority,recordReadCurrent,retainRecordPreview,retainRecordSelection,sameBrowserAuthority} from './record-read-scope.js';
import {sha256} from './sha256.js';
import {scheduleCalendar} from './schedule-calendar.js';
import {renderStoredBoardPreview} from './board-renderer.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_SCHEDULE_STORE_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from './note-board-settings.js';
import {matchesProjectionValue,reconcileCategoryRows,retainedProjectionRow,revealLibraryRecord} from './library-layout.js';

const recurrenceSelect = `<select data-repeat aria-label="${UI_LABELS.Recurrence}" title="${UI_LABELS.RecurrenceTooltip}"><option value="once">Once</option><option value="daily">Daily</option><option value="weekly">Weekly</option></select>`;
const scheduleReason = code => code==='schedule_conflict' ? SCHEDULE_CONFLICT_MESSAGE : code.replaceAll('_',' ');
export function filterConnectedNoteSchedules(page,identity=VIRTUAL_NOTE_PLAYBACK_TARGET_ID){
  if(!page.connected)return {state:'uninitialized',connected:true,can_initialize:false,entries:[],targets:[]};
  return {...page,can_initialize:false,targets:(page.targets??[]).filter(target=>target.product==='Note'||target.id===identity),entries:(page.entries??[]).filter(row=>row.target_id===identity
    &&(identity!==VIRTUAL_NOTE_PLAYBACK_TARGET_ID||row.content_kind==='rotation'||row.redacted))};
}
function sharedScheduleTarget(page,identity,workspace){
  const target=page.targets?.find(board=>board.id===identity);
  if(identity===VIRTUAL_NOTE_PLAYBACK_TARGET_ID){
    const board=virtualNoteTarget(workspace,target??(page.note_rotation_available?{}:null));
    return board&&{...board,id:identity,special_bit:'Heart'};
  }
  if(!target)return;
  const native=workspaceTargets(workspace).find(row=>row.shared_board===identity||row.entry_id===identity);
  return native?{...native,...target,entry_id:native.entry_id}:target;
}
const nativeScheduleBoards=workspace=>workspaceTargets(workspace).filter(row=>row.entry_id!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
function noteScheduleTargets(workspace,verified,id=VIRTUAL_NOTE_WORKSPACE_TARGET_ID){
  const board=verified&&virtualNoteTarget(workspace,verified);
  return board?[{...board,id,special_bit:'Heart'}]:[];
}
const scheduleTarget=(page,id,workspace)=>page?.connected||page?.note
  ?sharedScheduleTarget(page,id,workspace):nativeScheduleBoards(workspace).find(board=>board.entry_id===id);
const scheduleRowScope=(page,id)=>page?.rotationScope?.entries.some(row=>row.id===id)
  ?page.rotationScope:page?.boardScope??page;
const sameScheduleScope=(page,first,second)=>scheduleRowScope(page,first)===scheduleRowScope(page,second);
const mixedScheduleRefresh=Object.freeze(['schedules','note_schedules']);

function combineNoteSchedules(boardScope,rotationScope){
  const ids=new Set(boardScope.entries.map(row=>row.id));
  require(rotationScope.entries.every(row=>!ids.has(row.id)));
  const entries=[...boardScope.entries,...rotationScope.entries];
  return {...boardScope,entries,boardScope,rotationScope};
}
const isNoteBoard=message=>message?.kind==='board'&&message.product==='Note';
const isNoteRotation=message=>message?.kind==='rotation'&&message.definition?.product==='Note';

// Timing-only rows have no readable message. Derive their product from the
// admitted target, never from a payload read or the currently selected editor.
function scheduleChoices(workspace,page,definition){
  const {target_id:id,message}=definition;
  if(page.note){
    const verified=page.targets?.find(row=>row.id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    return id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID?noteScheduleTargets(workspace,verified):[];
  }
  const virtual=id===VIRTUAL_NOTE_PLAYBACK_TARGET_ID;
  if(virtual){
    if(!page.connected||message&&!isNoteRotation(message))return [];
    if(!message)return page.note_rotation_available?[sharedScheduleTarget(page,id,workspace)].filter(Boolean):[];
  }
  const native=nativeScheduleBoards(workspace);
  const origin=page.connected?page.targets?.find(row=>row.id===id):native.find(row=>row.entry_id===id);
  if(!message&&!origin)return [];
  const product=message?(isNoteBoard(message)||isNoteRotation(message)?'Note':'Flagship'):origin.product??'Flagship';
  const choices=[];
  for(const board of native){
    if((board.product??'Flagship')!==product)continue;
    if(page.connected){
      const remote=page.targets?.find(row=>row.id===board.shared_board);
      if(!remote||(remote.product??'Flagship')!==product||board.publication_mode==='direct')continue;
      choices.push({...board,...remote});
    }else if(board.publication_mode!=='connected'&&(product!=='Note'||board.publication_mode==='direct')
      &&!(board.virtual&&message?.kind==='rotation')){
      choices.push({...board,id:board.entry_id});
    }
  }
  if(page.connected&&isNoteRotation(message)&&(page.note_rotation_available||virtual)){
    const target=sharedScheduleTarget(page,VIRTUAL_NOTE_PLAYBACK_TARGET_ID,workspace);
    if(target)choices.push(target);
  }
  return choices;
}

const scheduleBinding=board=>board&&JSON.stringify([board.entry_id,board.shared_board,
  board.product??'Flagship',Boolean(board.virtual),board.publication_mode]);
// Manage can target an unselected board. Use only its own retained proof.
// The server rechecks the destination at commit even without a local stream.
function requireScheduleDestination(workspace,board,collection){
  if(!board)throw fail('target_unavailable');
  if(schedulePublicationPending(workspace,board,collection))throw fail('schedule_publication_pending');
}
function requireScheduleChoice(workspace,page,definition,target,reviewed){
  const current=scheduleChoices(workspace,page,definition).filter(row=>row.id===target);
  if(current.length!==1||reviewed.get(target)!==scheduleBinding(current[0]))throw fail('target_unavailable');
  requireScheduleDestination(workspace,current[0],page.collection);
}
const reviewScheduleChoices=choices=>new Map(choices.map(row=>[row.id,scheduleBinding(row)]));
const timingFields = () => `<div class="schedule-date-field"><label for="schedule-edit-date">${UI_LABELS.ScheduleDateAndTime}</label><input id="schedule-edit-date" data-local type="datetime-local" required></div><label>${UI_LABELS.Recurrence}${recurrenceSelect}</label>`;

// Main-board and rotation composers share presentation and the same schedule writer.
export function inlineScheduleControls(mode,action,locale,suggestedDate){
  const dateTime=document.createElement('div');dateTime.className='inline-schedule-date';
  dateTime.innerHTML=`<input data-local type="datetime-local" aria-label="${UI_LABELS.ScheduleDateAndTime}" required>`;
  const local=dateTime.querySelector('[data-local]'),calendar=scheduleCalendar(local,locale,suggestedDate);
  mode.closest('.publish-mode').parentElement.after(dateTime);
  const recurrence=document.createElement('div');recurrence.className='inline-schedule-recurrence';
  recurrence.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m17 2 4 4-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4m14-1v2a3 3 0 0 1-3 3H3"/></svg>${recurrenceSelect}`;
  const repeat=recurrence.querySelector('select');repeat.dataset.dismissTooltipOnOpen='';action.before(recurrence);
  return {local,repeat,calendar};
}

function scheduleWallTime(now, timeZone) {
  const formatter = new Intl.DateTimeFormat('en-US', {
    timeZone, year:'numeric', month:'2-digit', day:'2-digit',
    hour:'2-digit', minute:'2-digit', second:'2-digit', hourCycle:'h23',
  });
  const parts = Object.fromEntries(formatter.formatToParts(now).map(({type,value})=>[type,Number(value)]));
  return Date.UTC(parts.year,parts.month-1,parts.day,parts.hour,parts.minute,parts.second,now.getUTCMilliseconds());
}

export function defaultScheduleLocal(now, timeZone) {
  // Round the scheduler's wall time, as WPF does, without converting the input back to UTC.
  const wallTime = scheduleWallTime(now,timeZone);
  const step = 5 * 60 * 1000;
  return new Date(Math.ceil((wallTime + step) / step) * step).toISOString().slice(0,16);
}

const fail=code=>Object.assign(new Error('Schedules are unavailable. Refresh before continuing.'),{code});
const require=value=>{if(!value)throw fail('invalid_schedule_response');};
const object=value=>value&&typeof value==='object'&&!Array.isArray(value);
function immutable(value){if(value&&typeof value==='object'){for(const child of Object.values(value))immutable(child);Object.freeze(value);}return value;}
export function connectedScheduleOwnership(entry){return entry.redacted?UI_LABELS.ConnectedScheduleRedacted:entry.own_group?ASSISTANT_AUTHOR:'Shared schedule';}
const EDIT_SCHEDULE=UI_LABELS.ScheduleEdit;
const usesSharedScheduleExecution=status=>status?.shared_execution??status?.connected;
const nativePolicyAvailable=page=>page?.state==='ready'&&!page.connected&&!page.collection&&!page.note&&page.quiet;
function sameScheduleDraftRow(previous,next,note){
  if(!note||!previous?.frame_fingerprint||previous.frame_fingerprint!==next.frame_fingerprint)
    return matchesProjectionValue(previous,next);
  // Virtual Note uses the store generation for point and mutation fences.
  // Only a matching content fingerprint allows an unchanged row to rebase.
  return matchesProjectionValue({...previous,revision:next.revision},next);
}
import {createUuid as scheduleId} from './original-checkpoint.js';
export {scheduleId};
export function schedulePage(value){
  require(object(value)&&['ready','uninitialized'].includes(value.state));if(value.state==='uninitialized')return value;
  require(validScheduleId(value.store_id)&&validScheduleCounter(value.generation)&&Array.isArray(value.entries)&&value.entries.length<=200&&object(value.quiet)&&typeof value.quiet.enabled==='boolean'&&Array.isArray(value.quiet.periods)&&value.quiet.periods.length===7);
  const ids=new Set();
  for(const entry of value.entries){
    require(validScheduleRow(entry)&&!ids.has(entry.id)&&/^[A-Za-z0-9_-]{1,64}$/.test(entry.target_id)
      &&entry.reason.length<=40&&!Object.hasOwn(entry,'message'));
    ids.add(entry.id);
  }
  for(const period of value.quiet.periods)require(object(period)&&typeof period.enabled==='boolean'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(period.start)&&/^([01]\d|2[0-3]):[0-5]\d$/.test(period.end));return value;
}
const scheduleStates=new Set(['active','paused','missed']);
const invalidNoteSchedule=()=>Object.assign(new Error('Note schedules are unavailable.'),{code:'invalid_note_schedule_response'});
const pendingScheduleOriginal=()=>Object.assign(new Error('Check the original schedule change before making another change.'),{code:'schedule_action_pending'});
const manualOutcomes=new Set(['published','blocked','startup_overdue','late','quiet_hours',
  'invalid_local_time','target_unavailable','failed','interrupted','delivery_uncertain','pending']);
const refusedNoteScheduleChanges=new Set(['stale_schedules','invalid_schedule_request','invalid_note_schedule','publication_changed',
  'invalid_schedule','invalid_schedule_edit','invalid_schedule_time','schedule_future_required','note_schedule_hidden','note_schedule_conflict']);
const scheduleAccessLossCodes=new Set(['blocked','unauthorized','connected_unauthorized','connected_policy_changed',
  'stale_policy','stale_collection','schedule_store_changed','schedule_read_retired','note_schedule_hidden']);
const staleSchedulePointCodes=new Set(['stale_schedules','schedule_projection_stale']);
const retainedScheduleReadCode='retained_schedule_read';

export class ScheduleClient {
  constructor(getHass,values){this.getHass=getHass;this.values=values;
    this.localOriginals=new ScheduleOriginalCheckpoint(getHass,'native',
      value=>validScheduleId(value?.request_id)&&validScheduleId(value.store_id)&&Object.keys(value).length===4
        &&['create','edit','delete','delete_selected','resume','quiet','publish_now'].includes(value.op)&&/^[0-9a-f]{64}$/.test(value.fingerprint),
      value=>[value.store_id,value.request_id,value.fingerprint].join('/'));
    this.busy=false;this.generation=0;this.connected=false;this.reader=new ConnectedScheduleReader(getHass,values);this.writer=new ConnectedScheduleWriter(this.reader);this.noteOriginals=new ScheduleOriginalCheckpoint(getHass,'note',
      value=>validScheduleId(value?.request_id)&&Object.keys(value).length===(value.collection===undefined?2:3)
        &&(value.collection===undefined||validScheduleId(value.collection))&&Number.isSafeInteger(value.revision)&&value.revision>=0,
      value=>[value.request_id,value.revision,value.collection].join("/"),220);}
  get pending(){return this.writer.pending||this.localOriginals.pending;}
  static scopeFor(note){return note?(note.physicalTarget?'physical-target':'virtual-boards'):null;}
  static pendingFor(client,scope){
    // The virtual view includes its Board ledger and installation schedules.
    // Only the matching writer can reconcile each retained operation.
    if(scope==='virtual-boards'&&client.pendingNoteSchedule)return client.pendingNoteSchedule;
    return scope==='physical-target'&&client.connected?client.writer.pending:client.pending;
  }
  pendingOriginal(note){return note?this.pendingNoteSchedule:this.pending;}
  reconcile({note=false,current=()=>true,reviewed=null}={}){
    if(note)return this.recoverNoteSchedule(current,reviewed);
    if(this.writer.pending)return reviewed?this.writer.acknowledge(reviewed,current):this.writer.reconcile(current);
    return this.recoverLocalSchedule(current,reviewed);
  }
  async saveNativePolicy(page,quiet,current){
    require(current()&&nativePolicyAvailable(page)&&!this.connected
      &&this.getHass()?.user?.is_admin===true&&!this.pending);
    const {store_id,generation}=page;
    const result=await this.change({op:'quiet',store_id,generation,request_id:scheduleId(),quiet},{current});
    require(nativePolicyAvailable(result));
    return result;
  }
  async recoverLocalSchedule(current,reviewed){
    const original=this.pending;
    if(!original||this.connected||!current())throw fail('schedules_unavailable');
    const hass=this.getHass(),generation=this.generation;
    const valid=()=>current()&&!this.connected&&this.pending===original
      &&generation===this.generation&&sameBrowserAuthority(hass,this.getHass());
    return recoverScheduleChange({
      current:valid,
      lookup:async()=>{
        const receipt=await this.request({op:'original',request:original},{current:valid});
        const outcome=receipt.original_outcome;
        if(outcome!==null){
          require(original.op==='publish_now'?manualOutcomes.has(outcome):outcome==='committed');
          if(outcome==='pending')throw pendingScheduleOriginal();
        }
        const page=await this.request({op:'list'},{current:valid});
        require(page.store_id===receipt.store_id&&BigInt(page.generation)>=BigInt(receipt.generation));
        if(original.op==='publish_now'&&outcome!==null)page.publication_outcome=outcome;
        return {receipt,page};
      },
      verified:({receipt})=>receipt.original_outcome!==null,
      acknowledged:({receipt,page})=>reviewed?.originalMissing===original.request_id
        &&reviewed.store_id===page.store_id&&reviewed.generation===page.generation&&receipt.generation===page.generation,
      adopt:({page})=>this.admitSchedulePage(page),
      forget:()=>this.localOriginals.forget(this.localOriginals.key,original),
      missing:({page})=>this.admitSchedulePage({...page,originalMissing:original.request_id}),
    });
  }
  disconnect(){this.generation++;this.reader.clear();this.noteListScope=null;this.nativeScheduleScope=null;}
  async request(payload,{page,current=()=>true}={}){
    if(page?.note)return this.readNotePreview(page,payload.id,current);
    if(this.connected){if(payload.op==='initialize'&&payload.confirm===true)return this.writer.initialize();if(payload.op!=='get')throw fail('connected_schedules_unavailable');return this.reader.get(payload,current);}
    const hass=this.getHass();if(this.busy||!hass?.callWS||hass.connection?.connected===false)throw fail('schedules_unavailable');this.busy=true;const generation=this.generation,onLost=()=>this.generation++;hass.connection.addEventListener?.('disconnected',onLost);
    try{const value=await exchangeSchedulePayload(hass,{type:'vestahome/schedules',payload:JSON.stringify(payload)},
      ()=>current()&&generation===this.generation&&sameBrowserAuthority(hass,this.getHass()),
      {limit:payload.op==='original'?2048:256*1024,error:()=>fail('schedules_unavailable')});
      if(payload.op==='get'){
        require(value.store_id===payload.store_id&&value.generation===payload.generation&&value.entry?.id===payload.id);
        const {message,options}=value.entry;
        if(isNoteBoard(message)){
          require(message.version===1&&Object.keys(message).sort().join()==='frame,kind,product,version'
            &&validNoteTransitionOptions(options));
          validateMessage(message.frame,this.values,'Note');
        }else if(message?.kind==='rotation'){
          require(message.version===1&&Object.keys(message).sort().join()==='definition,kind,version'
            &&object(options)&&Object.keys(options).length===0);
          validateRotation(message.definition,this.values,isNoteRotation(message)?'Note':'Flagship');
        }else validateMessage(message,this.values);
        return value.entry;
      }
      if(payload.op==='original'){
        require(object(value)&&value.state==='ready'&&value.store_id===payload.request.store_id
          &&value.operation_id===payload.request.request_id&&validScheduleCounter(value.generation));
        return value;
      }
      return schedulePage(value);
    }finally{hass.connection.removeEventListener?.('disconnected',onLost);this.busy=false;}
  }
  async list({note=false,current=()=>true}={}){
    const hass=this.getHass(),connection=hass?.connection,generation=this.generation;
    require(current()&&connection&&connection.connected!==false);
    if(this.modeConnection!==connection){this.connected=false;this.reader.clear();this.nativeScheduleScope=null;this.modeConnection=connection;}
    const read=this.reader.startList(()=>current()&&generation===this.generation);
    let status;
    try{status=await hass.callWS({type:'vestahome/library',action:'status'});}
    finally{read.check();}
    if(usesSharedScheduleExecution(status)===true)this.connected=true;else require(!this.connected);
    if(note){
      try{
        const page=this.readNotePage(this.connected
          ?await this.reader.readVirtualNoteList(read)
          :await this.exchangeNoteSchedule({op:'list'},read.check));
        read.check();
        return this.admitSchedulePage(page);
      }finally{read.check();}
    }
    if(this.connected)return this.reader.readList(read);
    const page=await this.request({op:'list'},{current:read.check});
    read.check();
    return this.admitSchedulePage(page);
  }
  currentScheduleScope(note){
    const scope=note?this.noteListScope:this.nativeScheduleScope;
    return scope?.generation===this.generation&&scope.authority(this.getHass())?scope:null;
  }
  admitSchedulePage(page){
    const prior=this.currentScheduleScope(page.note)?.page;
    if(page.state==='ready'&&prior&&prior.collection===page.collection)
      requireScheduleGeneration(page,prior,prior.policy_revision===page.policy_revision);
    const scope={authority:captureBrowserAuthority(this.getHass()),generation:this.generation,
      page:{store_id:page.store_id,generation:page.generation,collection:page.collection,policy_revision:page.policy_revision}};
    if(page.note)this.noteListScope=scope;else this.nativeScheduleScope=scope;
    return page;
  }
  async verifyScheduleDisplay(page,current){
    if(page.connected)return this.reader.verifyDisplayAuthority(page,current);
    const hass=this.getHass(),authority=captureBrowserAuthority(hass);
    if(!current()||hass?.user?.is_admin!==true||hass.connection?.connected===false)return false;
    const scope=this.currentScheduleScope(page.note),admitted=scope?.page;
    if(!admitted||admitted.store_id!==page.store_id||admitted.collection!==page.collection
      ||admitted.policy_revision!==page.policy_revision||admitted.generation!==page.generation)return false;
    const active=()=>current()&&authority(this.getHass())&&this.currentScheduleScope(page.note)===scope;
    if(page.note&&page.collection){
      const policy=await this.reader.policy(hass,this.reader.epoch,active);
      return active()&&policy.collection===page.collection&&policy.policy_revision===page.policy_revision;
    }
    const status=await hass.callWS({type:'vestahome/library',action:'status'});
    const useShared=usesSharedScheduleExecution(status);
    return active()&&!this.connected&&(page.note?useShared!==true:useShared===false);
  }
  async change(payload,{page,current=()=>true,review}={}){
    const admit=()=>{require(current());review?.();return true;};
    admit();
    if(!page?.note&&this.connected)return this.writer.change(payload,admit);
    if(ScheduleClient.pendingFor(this,page?.note?'virtual-boards':'native'))throw pendingScheduleOriginal();
    if(page?.note||payload.op!=='quiet')admitScheduleAction(page,payload);
    if(page?.note)return this.writeNoteSchedule(page,payload,current);
    require(!page?.connected&&!page?.collection);
    const command=immutable(structuredClone(payload)),key=this.localOriginals.key;
    // Match ScheduleStore.encode (ASCII JSON, including UTF-16 surrogate pairs).
    const ascii=JSON.stringify(command).replace(/[\u007f-\uffff]/g,ch=>'\\u'+ch.charCodeAt(0).toString(16).padStart(4,'0'));
    const original={op:command.op,store_id:command.store_id,request_id:command.request_id,fingerprint:sha256(ascii)};
    return settleScheduleChange({
      retain:()=>this.localOriginals.retain(key,original),
      sendVerified:async()=>{
        const result=await this.request(command,{current});
        require(current()&&this.pending===original&&result.store_id===original.store_id&&result.operation_id===original.request_id);
        if(original.op==='publish_now'){
          require(manualOutcomes.has(result.publication_outcome));
          if(result.publication_outcome==='pending')throw pendingScheduleOriginal();
        }
        return this.admitSchedulePage(result);
      },
      forget:()=>this.localOriginals.forget(key,original),
      forgetRefusal:error=>this.pending===original&&['stale_schedules','schedule_missing','schedule_store_changed','schedule_conflict',
        'schedule_future_required','invalid_schedule_request','invalid_schedule','schedule_running','target_unavailable',
        'schedule_limit','invalid_quiet_hours'].includes(error.code),
    });
  }
  get noteCheckpointKey(){return this.noteOriginals.key;}
  get pendingNoteSchedule(){return this.noteCheckpointKey?this.noteOriginals.pending:null;}

  async readNotePreview(page,id,current) {
    const entry=page.entries.find(row=>row.id===id);
    if(!entry)throw invalidNoteSchedule();
    const reply=await this.exchangeNoteSchedule({op:'get',id,store_id:VIRTUAL_NOTE_SCHEDULE_STORE_ID,generation:String(page.generation),
      ...(page.collection?{collection:page.collection}:{})},current);
    if(page.collection&&reply?.entry){
      const {message,options,...metadata}=connectedScheduleRow(reply.entry,{payload:true,virtualNote:true});
      if(entry.redacted||reply.collection!==page.collection||reply.generation!==String(page.generation)
        ||metadata.target_id!==VIRTUAL_NOTE_SCHEDULE_STORE_ID||!object(options)||Object.keys(options).length!==0
        ||!isNoteBoard(message)||message.version!==1||Object.keys(message).sort().join()!=='frame,kind,product,version'
        ||!matchesProjectionValue(entry,{...metadata,target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:page.generation}))throw invalidNoteSchedule();
      return {...entry,message:this.validateNoteFrame(message.frame)};
    }
    if(reply?.collection!==page.collection||reply.revision!==page.generation||reply.row_id!==id||reply.target_id!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID)throw invalidNoteSchedule();
    this.validateNoteFrame(reply.frame);
    return {...entry,message:reply.frame};
  }

  async writeNoteSchedule(page,payload,current) {
    const key=this.noteCheckpointKey;
    const authority=captureBrowserAuthority(this.getHass()),generationAtDispatch=this.generation;
    const admitted=()=>current()&&generationAtDispatch===this.generation&&authority(this.getHass());
    if(!key||!current())throw invalidNoteSchedule();
    const {confirmed,store_id,generation,definition,...fields}=payload;
    if(definition&&definition.target_id!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID)throw invalidNoteSchedule();
    const scope=page.collection?{collection:page.collection}:{};
    const original={request_id:fields.request_id,revision:page.generation,...scope};
    const change={...fields,...scope,store_id:VIRTUAL_NOTE_SCHEDULE_STORE_ID,generation:String(page.generation),
      ...(definition?{definition:{...definition,target_id:VIRTUAL_NOTE_PLAYBACK_TARGET_ID,options:definition.options??{}}}:{})};
    if(page.collection)change.confirmed=confirmed===true||fields.confirm===true;
    if(fields.op==='retime'){
      const {target_id,local,repeat}=change.definition;
      Object.assign(change,{target_id,local,repeat,revision:String(Math.max(1,page.generation)),policy_revision:page.policy_revision});
      delete change.definition;
    }
    return settleScheduleChange({
      retain:()=>this.noteOriginals.retain(key,original),
      sendVerified:async()=>{
        const reply=await this.exchangeNoteSchedule(change,admitted);
        const next=this.readNotePage(reply);
        if(!admitted()||key!==this.noteCheckpointKey||next.collection!==page.collection
          ||next.policy_revision!==page.policy_revision||next.generation!==page.generation+1
          ||!this.matchesReceipt(reply,original)||!this.matchesNoteChange(page,next,fields,definition))
          throw pendingScheduleOriginal();
        if(fields.op==='publish_now'){
          if(reply.publication_outcome!=='published')throw pendingScheduleOriginal();
          next.publication_outcome=reply.publication_outcome;
        }
        return this.admitSchedulePage(next);
      },
      forget:()=>{
        if(!admitted()||key!==this.noteCheckpointKey)throw pendingScheduleOriginal();
        this.noteOriginals.forget(key,original);
      },
      forgetRefusal:error=>admitted()&&key===this.noteCheckpointKey&&refusedNoteScheduleChanges.has(error.code),
    });
  }

  matchesNoteChange(page,next,fields,definition) {
    const prior=new Set(page.entries.map(row=>row.id));
    const result=new Map(next.entries.map(row=>[row.id,row]));
    if(fields.op==='publish_now'){
      const reviewed=page.entries.find(row=>row.id===fields.id),updated=result.get(fields.id);
      if(!reviewed)return false;
      if(reviewed.repeat==='once')return !updated;
      return updated?.state==='active'&&updated.repeat===reviewed.repeat&&updated.local>reviewed.local;
    }
    if(fields.op==='delete')prior.delete(fields.id);
    else if(fields.op==='delete_selected'){
      if(!Array.isArray(fields.entries))return false;
      for(const row of fields.entries)prior.delete(row.id);
    }
    else if(fields.op==='create')prior.add(fields.id);
    if(prior.size!==result.size||[...prior].some(id=>!result.has(id)))return false;
    if(fields.op==='delete'||fields.op==='delete_selected')return true;
    const row=result.get(fields.id);
    if(!row)return false;
    if(fields.op==='resume')return row.state==='active'&&(!fields.local||row.local===fields.local);
    if(fields.op==='create'&&row.state!=='active')return false;
    return row.local===definition?.local&&row.repeat===definition?.repeat;
  }

  matchesReceipt(reply,original) {
    if(reply?.store_id!==undefined&&reply.collection!==undefined){
      const generation=Number(reply.generation);
      return reply.store_id===VIRTUAL_NOTE_SCHEDULE_STORE_ID&&reply.collection===original.collection
        &&reply.operation_id===original.request_id&&reply.outcome==='committed'
        &&reply.committed_generation===String(original.revision+1)&&Number.isSafeInteger(generation)
        &&String(generation)===reply.generation&&generation>=original.revision+1;
    }
    return reply?.receipt?.request_id===original.request_id&&
      reply.receipt.revision===original.revision+1&&reply.revision>=reply.receipt.revision;
  }

  async recoverNoteSchedule(current,reviewed=null) {
    const key=this.noteCheckpointKey,original=this.pendingNoteSchedule;
    const authority=captureBrowserAuthority(this.getHass()),generationAtLookup=this.generation;
    const admitted=()=>current()&&generationAtLookup===this.generation&&authority(this.getHass());
    if(!key||!original)throw invalidNoteSchedule();
    return recoverScheduleChange({
      current:()=>admitted()&&this.noteCheckpointKey===key&&this.pendingNoteSchedule===original,
      lookup:async()=>{
        const reply=await this.exchangeNoteSchedule({op:'original',store_id:VIRTUAL_NOTE_SCHEDULE_STORE_ID,operation:original.request_id,
          ...(original.collection?{collection:original.collection}:{})},admitted);
        if(reply!==null&&reply.collection!==original.collection)throw pendingScheduleOriginal();
        const read=this.reader.startList(admitted);
        // A native receipt remains actor-bound after provisioning. Its replacement
        // list must still be read through the now-authoritative shared policy.
        const provisioned=this.connected&&original.collection===undefined;
        const page=this.readNotePage(original.collection||provisioned
          ?await this.reader.readVirtualNoteList(read)
          :await this.exchangeNoteSchedule({op:'list'},read.check));
        read.check();
        if(!provisioned&&page.collection!==original.collection
          ||reply?.policy_revision!==undefined&&reply.policy_revision!==page.policy_revision)
          throw pendingScheduleOriginal();
        return {reply,page};
      },
      verified:({reply,page})=>this.matchesReceipt(reply,original)&&page.generation>=Number(reply.generation??reply.revision),
      acknowledged:({reply,page})=>this.noteOriginalMissing(reply)&&reviewed?.generation===page.generation
        &&reviewed.collection===page.collection&&reviewed.policy_revision===page.policy_revision
        &&reviewed?.originalMissing===original.request_id,
      adopt:({page})=>this.admitSchedulePage(page),
      forget:()=>this.noteOriginals.forget(key,original),
      missing:({reply,page})=>{
        if(!this.noteOriginalMissing(reply))throw pendingScheduleOriginal();
        return this.admitSchedulePage({...page,originalMissing:original.request_id});
      },
    });
  }

  noteOriginalMissing(reply){
    return reply===null||reply?.receipt===null;
  }

  async exchangeNoteSchedule(command,current) {
    const hass=this.getHass();
    const userId=hass?.user?.id;
    const admitted=()=>{
      const latest=this.getHass();
      return current()&&latest?.connection===hass?.connection&&latest?.user?.id===userId&&latest?.user?.is_admin===true;
    };
    if(command.collection!==undefined)
      return this.reader.exchange(connectedVirtualNoteCommand(command),hass,this.reader.epoch,admitted);
    return exchangeSchedulePayload(hass,{type:'vestahome/schedules',payload:JSON.stringify({product:'Note',...command})},
      admitted,{error:invalidNoteSchedule});
  }

  readNotePage(reply) {
    if(reply?.store_id!==undefined&&reply.collection!==undefined)
      return this.readConnectedNoteProjection(reply);
    if(reply?.target_id!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID||typeof reply.visible!=='boolean'||
      !Number.isSafeInteger(reply.revision)||reply.revision<0||!Array.isArray(reply.entries)||reply.entries.length>400)throw invalidNoteSchedule();
    if(reply.collection!==undefined&&!validScheduleId(reply.collection))throw invalidNoteSchedule();
    const ids=new Set();
    const entries=reply.entries.map(row=>{
      if(!validScheduleId(row?.id)||ids.has(row.id)||row.target!==VIRTUAL_NOTE_WORKSPACE_TARGET_ID||row.product!=='Note'||
        !validScheduleLocal(row.local)||!validScheduleRecurrence(row.repeat)||!scheduleStates.has(row.state)||
        typeof row.zone!=='string'||row.zone.length>80||Object.hasOwn(row,'frame'))throw invalidNoteSchedule();
      if(row.series!=null&&!validScheduleId(row.series)||row.reason!=null&&typeof row.reason!=='string')throw invalidNoteSchedule();
      const fingerprint=row.frame_fingerprint;
      if(fingerprint!==undefined&&(typeof fingerprint!=='string'||!/^[0-9a-f]{64}$/.test(fingerprint)))
        throw invalidNoteSchedule();
      const permissions=Object.fromEntries(['private','redacted','own_group','can_edit','can_cancel','can_retime','quiet_conflict','quiet_approved']
        .filter(key=>Object.hasOwn(row,key)).map(key=>{
          if(typeof row[key]!=='boolean')throw invalidNoteSchedule();
          return [key,row[key]];
        }));
      if(permissions.redacted&&(permissions.can_edit||fingerprint!==undefined))throw invalidNoteSchedule();
      ids.add(row.id);
      return {id:row.id,series_id:row.series??row.id,target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:reply.revision,local:row.local,repeat:row.repeat,
        state:row.state,zone:row.zone,reason:permissions.redacted?'':row.reason??'',
        ...permissions,...(fingerprint===undefined?{}:{frame_fingerprint:fingerprint})};
    });
    return {note:true,state:'ready',store_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,generation:reply.revision,entries,
      ...(reply.collection?{collection:reply.collection,time_zone:reply.time_zone,policy_revision:reply.policy_revision}:{}),
      targets:noteScheduleTargets(this.workspace,reply.visible&&reply)};
  }

  readConnectedNoteProjection(reply){
    const generation=Number(reply.generation),ids=new Set();
    if(reply.state!=='ready'||!validScheduleId(reply.collection)||reply.store_id!==VIRTUAL_NOTE_SCHEDULE_STORE_ID||reply.executor!==reply.store_id
      ||!Number.isSafeInteger(generation)||generation<0||reply.generation!==String(generation)
      ||typeof reply.time_zone!=='string'||!reply.time_zone||reply.time_zone.length>80
      ||!Array.isArray(reply.entries)||reply.entries.length>400||!Array.isArray(reply.targets)||reply.targets.length>1)
      throw invalidNoteSchedule();
    const visible=reply.targets.length===1;
    if(visible&&(reply.targets[0]?.id!==reply.store_id||reply.targets[0]?.product!=='Note'||reply.targets[0]?.special_bit!=='Heart'))
      throw invalidNoteSchedule();
    const entries=reply.entries.map(row=>{
      connectedScheduleRow(row,{virtualNote:true});
      if(ids.has(row.id)||row.target_id!==reply.store_id||!scheduleStates.has(row.state)
        ||(row.redacted?row.frame_fingerprint!==undefined:!/^[0-9a-f]{64}$/.test(row.frame_fingerprint)))throw invalidNoteSchedule();
      ids.add(row.id);
      return {...row,target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:generation};
    });
    return {note:true,state:'ready',store_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,generation,entries,
      collection:reply.collection,time_zone:reply.time_zone,policy_revision:reply.policy_revision,
      targets:noteScheduleTargets(this.workspace,reply.targets[0])};
  }

  validateNoteFrame(frame) {
    try {validateMessage(frame,this.values,'Note');}
    catch {throw invalidNoteSchedule();}
    return frame;
  }
}
const ERRORS={
  schedule_publication_pending:'Wait for publication to settle on this board or choose another board.',
  schedule_checkpoint_unavailable:'This tab could not save the recovery reference. No schedule change was sent. Check browser storage before trying again.',
  note_schedule_hidden:'The target Note is hidden. Nothing was scheduled.',note_schedule_conflict:SCHEDULE_CONFLICT_MESSAGE,invalid_schedule_time:'Choose a valid date and time.',schedule_conflict:'That board already has a schedule at that time.',schedule_future_required:'Choose a valid future date and time.',schedule_running:'This occurrence is being processed. Refresh before editing it.',target_unavailable:'The target board is unavailable. Nothing was scheduled.',stale_schedules:'Schedules changed. Refresh and review before saving again.',schedule_limit:'At most 100 active schedules are supported.',quiet_hours:'Quiet hours blocked publication.'};

export const INLINE_SCHEDULE_RECOVERY='The schedule outcome is unresolved. Open Schedule / History to check the original action.';

export class SchedulePanel {
  constructor(workspace,renderer){
    this.workspace=workspace;this.renderer=renderer;this.client=new ScheduleClient(()=>workspace._hass,workspace.values);this.epoch=0;
    this.dialog=document.createElement('dialog');this.dialog.className='schedule-panel';this.dialog.innerHTML='<p>Runs on Home Assistant while it is running. Overdue work is marked missed, not silently replayed. Uncertain delivery requires explicit review.</p><p data-status role="status"></p><div data-rows></div><footer><button data-initialize>Enable scheduling</button><button data-refresh>refresh</button><button data-check-schedule-original hidden>Check original schedule action</button><button data-review-original hidden>Review current schedules</button></footer>';
    this.q('[data-rows]').tabIndex=-1;this.q('[data-rows]').setAttribute('role','listbox');this.q('[data-rows]').setAttribute('aria-label',UI_LABELS.ScheduleHeading);this.q('[data-rows]').setAttribute('aria-multiselectable','true');
    this.cancelSelection=new Set();this.bulkCancel=document.createElement('button');this.bulkCancel.type='button';this.bulkCancel.hidden=true;cancelPublishButton(this.bulkCancel,UI_LABELS.CancelPublish);this.bulkCancel.onclick=()=>this.ask('delete_selected');this.q('footer').append(this.bulkCancel);
    this.edit=document.createElement('dialog');this.edit.className='schedule-editor';this.edit.setAttribute('aria-label','Schedule board');
    this.edit.classList.add('schedule-editor-inline');
    this.edit.innerHTML=`<form>
      <div class="schedule-target-field"><label for="schedule-edit-target">${UI_LABELS.SharedScheduleTarget}</label><select id="schedule-edit-target" data-target aria-label="${UI_LABELS.SharedScheduleTarget}"></select></div>
      <div class="schedule-fields">${timingFields()}</div>
      <label data-quiet-approval-label hidden><input data-quiet-approval type="checkbox">Approve this exact schedule during quiet hours</label>
      <p data-error class="error" role="alert"></p>
      <footer><button type="button" data-cancel>${UI_LABELS.Cancel}</button><button type="button" data-refresh-editor hidden>refresh</button><button class="primary" data-button-family="Primary" data-submit data-schedule-mutation="true">${UI_LABELS.Save}</button></footer></form>`;
    this.confirm=document.createElement('dialog');this.confirm.className='schedule-confirm';this.confirm.setAttribute('aria-label','Review schedule action');this.confirm.innerHTML='<h2 data-title></h2><p data-description></p><label data-override-label><input data-override type="checkbox">Approve this one publication during quiet hours</label><footer><button data-cancel>Cancel</button><button data-confirm>Confirm</button></footer>';
    this.cancelReviewList=document.createElement('ul');this.cancelReviewList.className='record-review-list';this.cancelReviewList.hidden=true;this.confirm.querySelector('[data-description]').after(this.cancelReviewList);
    this.q('[data-rows]').after(this.edit);
    workspace.shadowRoot.append(this.confirm);
    confirmDialogOnEnter(this.confirm);
    this.capturedPreview=document.createElement('div');this.capturedPreview.className='board';this.capturedPreview.setAttribute('role','img');this.capturedPreview.setAttribute('aria-label','Captured schedule board');this.edit.querySelector('footer').before(this.capturedPreview);
    const schedule=workspace.shadowRoot.querySelector('[data-schedule]');
    const now=workspace.shadowRoot.querySelector('[data-now]');
    this.inlineTiming=schedule.closest('.publish-group');
    this.inlineTiming.dataset.scheduleMode='false';
    const suggestedDate=()=>defaultScheduleLocal(new Date(),workspace._hass?.config?.time_zone);
    const locale=()=>workspace._hass?.locale;
    this.inlineFields={now,schedule,suggestedDate,...inlineScheduleControls(schedule,workspace.send,locale,suggestedDate)};
    this.inlineDrafts=new Map();
    this.editCalendar=scheduleCalendar(this.edit.querySelector('[data-local]'),locale,suggestedDate);
    schedule.onclick=()=>this.setInlineMode(true);
    now.onclick=()=>this.setInlineMode(false);
    this.q('[data-refresh]').onclick=()=>this.refresh();this.q('[data-initialize]').onclick=()=>this.ask('initialize');
    this.q('[data-check-schedule-original]').onclick=()=>this.run(()=>this.reconcileScheduleOriginal());
    this.edit.querySelector('[data-refresh-editor]').onclick=()=>this.refresh();
    this.q('[data-review-original]').onclick=async()=>{
      if(this.originalUsesNoteScope||!this.client.connected){
        if(this.page?.originalMissing&&this.schedulePending)this.ask('acknowledge_original');
        return;
      }
      const current=this.scheduleReadCurrent(),pending=this.client.writer.pending;
      await this.refresh();
      if(current()&&pending&&pending===this.client.writer.pending)this.ask('acknowledge_original');
    };
    this.edit.querySelector('[data-cancel]').onclick=()=>this.edit.close();this.edit.querySelector('form').onsubmit=event=>{event.preventDefault();this.save();};this.confirm.querySelector('[data-cancel]').onclick=()=>this.confirm.close();this.confirm.querySelector('[data-confirm]').onclick=()=>this.confirmChoice();
    this.dialog.onclose=()=>{if(!this.dialog.open)this.retireScheduleProjection();};
    this.edit.onclose=()=>{
      if(this.edit.open)return;
      const entryId=this.capture?.id;
      this.q('[data-rows]').inert=false;
      this.quietApproval?.close();this.capture=null;this.capturedPreview.replaceChildren();
      this.edit.querySelector('[data-local]').value='';this.connectedWatch?.poke();
      if(workspace.isConnected&&this.dialog.open){
        const action=this.editAction(entryId);
        (action&&!action.disabled?action:this.refreshFocus()).focus({preventScroll:true});
      }
    };
    this.confirm.onclose=()=>{if(this.confirm.open)return;this.action=null;this.connectedWatch?.poke();if(this.dialog.open)this.refreshFocus().focus();};
    this.connect(workspace._hass);
    dialogChrome(this.edit,'[data-cancel]');dialogChrome(this.confirm,'[data-cancel]');
  }
  q(selector){return this.dialog.querySelector(selector);}
  editAction(id){return [...this.q('[data-rows]').children].find(row=>row.dataset.identity===id)?.querySelector('[data-schedule-action="edit"]');}
  refreshFocus(){return [...this.dialog.querySelectorAll('.schedule-select')].find(button=>button.getAttribute('aria-selected')==='true')||this.manager.refreshFocus();}
  paintFrame(host,message,label){
    const display=this.workspace.capabilities.display;
    renderStoredBoardPreview(host,message,display,label,this.renderer);
  }
  paintContent(host,message,label){
    if(message?.kind==='board'&&message.product==='Note')message=message.frame;
    host.setAttribute('role',message.kind==='rotation'?'group':'img');host.setAttribute('aria-label',label);
    host.classList.toggle('board',message.kind!=='rotation');
    host.classList.remove('rotation-carousel');host.replaceChildren();
    if(message.kind==='rotation'){
      const parameters=document.createElement('p'),cards=document.createElement('div');parameters.className='record-preview-caption';parameters.textContent=rotationTimingCaption(message.definition);host.append(cards,parameters);
      new RotationCarousel(cards,(element,value)=>this.paintFrame(element,value,label)).render(message.definition.entries);
    }else this.paintFrame(host,message,label);
  }
  connect(hass){
    if(this.connection===hass?.connection&&(!this.connection||this.scheduleBrowserAuthority?.(hass)))return;
    if(this.connection)this.disconnect();
    this.connection=hass?.connection;this.scheduleBrowserAuthority=captureBrowserAuthority(hass);
    this.onLost=()=>this.closeDisconnected();
    this.connection?.addEventListener?.('disconnected',this.onLost);
  }
  disconnect(){this.connection?.removeEventListener?.('disconnected',this.onLost);this.connection=null;this.closeDisconnected();}
  closeDisconnected(){
    this.retireScheduleProjection();
    this.client.disconnect();
    this.dialog.close();
  }
  retireScheduleProjection(){
    this.epoch++;
    this.connectedWatch?.stop();this.connectedWatch=null;this.scheduleWatchScope=null;
    this.client.reader?.clear();
    this.page=null;this.selectedId=null;this.capture=null;this.action=null;this.previewRequest=null;
    this.scheduleDisplayAuthority=null;
    this.readFailed=false;
    this.clearScheduleRows();
    this.capturedPreview?.replaceChildren();
    this.quietApproval?.close();
    this.edit.close();
    this.confirm.close();
  }
  get readsNoteBoards(){return this.noteScheduleScope==='virtual-boards';}
  // Quiet Hours always belongs to the installation, including when Note is selected.
  get originalUsesNoteScope(){return this.readsNoteBoards&&Boolean(this.client.pendingNoteSchedule);}
  async reconcileScheduleOriginal(reviewed=null){
    const note=this.originalUsesNoteScope,current=this.scheduleReadCurrent();
    const result=await this.client.reconcile({note,current,reviewed:reviewed&&
      (note?reviewed.boardScope??reviewed:reviewed.rotationScope??reviewed)});
    if(!this.readsNoteBoards||!current())return result;
    const combined=await this.readSchedulePage(undefined,current);
    return result?.originalMissing?{...combined,originalMissing:result.originalMissing,
      ...(note?{boardScope:result}:{rotationScope:result})}:combined;
  }
  handleScheduleListReadFailure(error){this.handleScheduleFailure(error,{listRead:true});}
  handleScheduleActionFailure(error){this.handleScheduleFailure(error);}
  handleScheduleFailure(error,{listRead=false}={}){
    if(error.code==='connected_schedule_read_superseded'&&!error.olderGeneration)return;
    if(!listRead&&['schedule_checkpoint_unavailable','schedule_publication_pending'].includes(error.code)){
      const text=ERRORS[error.code];
      boardFeedback(this.q('[data-status]'),text,'error');
      this.edit.querySelector('[data-error]').textContent=text;
      return;
    }
    if(error.code===retainedScheduleReadCode){
      this.readFailed=true;
      const text='Refresh schedules before saving changes.';
      boardFeedback(this.q('[data-status]'),text,'error');
      this.edit.querySelector('[data-error]').textContent=text;
      return;
    }
    const retireEditor=listRead||scheduleAccessLossCodes.has(error.code);
    if(retireEditor){
      this.capture=null;this.action=null;this.previewRequest=null;this.scheduleDisplayAuthority=null;
      this.edit.close?.();this.confirm.close?.();this.quietApproval?.close();
      this.capturedPreview?.replaceChildren();
    }
    if(this.readsNoteBoards){
      this.page=null;this.clearScheduleRows();this.readFailed=true;
      if(!retireEditor)this.edit.close?.();
      const text=this.schedulePending?'Check the original Note schedule action before making another change.'
        :ERRORS[error.code]||'Note schedules could not be verified. Refresh before making another change.';
      boardFeedback(this.q('[data-status]'),text,'error');
      this.edit.querySelector('[data-error]').textContent=text;
      return;
    }
    this.readFailed=!this.schedulePending;
    if(retireEditor||this.client.connected){this.page=null;this.clearScheduleRows();}
    if(this.client.connected)this.client.reader.clear();
    const text=this.client.connected?'Shared schedules are unavailable on this connection. Retry after reconnecting.':this.schedulePending?'The original action is unresolved. Check it before another change. Never repeat a physical publication blindly.':ERRORS[error.code]||'Schedules unavailable. Retry to reload.';
    boardFeedback(this.q('[data-status]'),text,'error');this.edit.querySelector('[data-error]').textContent=text;
  }
  get schedulePending(){return ScheduleClient.pendingFor(this.client,this.noteScheduleScope);}
  get scheduleWriteBlocked(){return Boolean(this.readFailed||this.schedulePending
    ||this.scheduleDisplayAuthority&&!this.scheduleDisplayAuthority(this.workspace._hass));}
  controls(){
    const focused=this.workspace.shadowRoot?.activeElement;
    for(const control of this.dialog.querySelectorAll('button'))control.disabled=control.dataset.scheduleReadOnly==='true'||control.dataset.scheduleClaimed==='true'||this.scheduleWriteBlocked&&control.dataset.scheduleMutation==='true';
    this.q('[data-initialize]').disabled=this.scheduleWriteBlocked;
    if(this.edit.open){
      const save=this.edit.querySelector('[data-submit]'),retry=this.edit.querySelector('[data-refresh-editor]');
      save.disabled=this.scheduleWriteBlocked||this.capture?.scope!==this.page;
      retry.hidden=!this.readFailed||Boolean(this.schedulePending);
      if(focused===save&&save.disabled&&!retry.hidden)retry.focus?.({preventScroll:true});
      else if(focused===retry&&retry.hidden&&!save.disabled)save.focus?.({preventScroll:true});
    }
    this.q('[data-check-schedule-original]').hidden=!this.schedulePending;
    this.q('[data-review-original]').hidden=this.originalUsesNoteScope||!this.client.connected
      ?!this.page?.originalMissing||!this.schedulePending:!this.client.writer.pending;
    this.syncConnected();this.syncCancelSelection();this.manager?.syncRefresh?.();
    if(focused?.disabled)focused.closest?.('.schedule-row')?.querySelector('.schedule-select')?.focus({preventScroll:true});
    if(this.scheduledMode)this.workspace.update();
  }
  observe(){
    if(this.scheduleObservationBlocked()||this.observation||(!this.page?.connected&&!this.page?.note)||!this.workspace.isConnected)return;
    const page=this.page,selected=this.selectedId;
    const current=recordReadCurrent(this,this.dialog,()=>page===this.page&&selected===this.selectedId&&!this.scheduleObservationBlocked());
    return observeQuietly(this,{current,read:()=>this.readSchedulePage(page,current),
      apply:next=>{
        const recovering=this.readFailed;
        this.adopt(next);
        if(recovering){boardFeedback(this.q('[data-status]'),'','idle');this.controls();}
      },failed:error=>{this.handleScheduleListReadFailure(error);this.controls();}});
  }
  scheduleObservationBlocked(){
    return this.working||(!this.readsNoteBoards&&this.client.busy)||!this.dialog.open||this.edit.open||this.confirm.open||Boolean(this.schedulePending);
  }
  async run(operation,{background=false,retainControls=false,afterAdopt,onFailure=error=>this.handleScheduleActionFailure(error)}={}){
    if(this.working)return;const focused=this.workspace.shadowRoot?.activeElement;this.working=true;
    const current=recordReadCurrent(this,this.dialog);
    let finish;const drain=this.workDrain=new Promise(resolve=>finish=resolve);
    const retained=retainControls?[...this.dialog.querySelectorAll('button:not(:disabled)')]:[];
    for(const control of retained)control.dataset.retainedReadControl='';
    if(!background)for(const control of this.dialog.querySelectorAll('button'))control.disabled=!control.matches('[data-cancel]');
    this.q('[data-refresh]').disabled=true;this.manager?.syncRefresh?.();
    try{if(this.observation)await this.observation;if(!current())return;const page=await operation();if(!current())return;if(page){this.adopt(page);afterAdopt?.();}const error=page?.publication_outcome&&page.publication_outcome!=='published'?page.publication_outcome==='blocked'?'No publication: admission was blocked. The schedule is unchanged.':'Publication outcome: '+page.publication_outcome.replaceAll('_',' ')+'. Review before deciding on another publication.':'';boardFeedback(this.q('[data-status]'),error,error?'error':'idle');}
    catch(error){if(current())onFailure(error);}
    finally{for(const control of retained)delete control.dataset.retainedReadControl;finish();if(this.workDrain===drain)this.workDrain=null;this.working=false;if(current()){this.controls();if(!background&&!this.edit.open&&!this.confirm.open){const target=focused?.isConnected&&this.dialog.contains(focused)&&!focused.disabled?focused:this.refreshFocus();target.focus({preventScroll:true});}}this.connectedWatch?.poke();}
  }
  async refresh({background=false}={}){
    if(!this.dialog.open)return;
    const current=this.scheduleReadCurrent();
    await this.workDrain;
    if(!current()||this.working)return;
    if(!this.page){const rows=this.q('[data-rows]');rows.dataset.listState='loading';rows.textContent=UI_LABELS.ScheduleLoading;this.q('[data-initialize]').hidden=true;}
    // The virtual Note read joins two ledgers. Record one sample only after
    // both have been admitted and the combined page has been adopted.
    const finish=background?null:beginWorkflowTiming('schedule',this.noteMode?'Note':'all');
    try{
      return await this.run(()=>this.readSchedulePage(),{retainControls:Boolean(this.page),
        afterAdopt:()=>finish?.('ready'),
        onFailure:error=>{
          finish?.(error?.code==='connected_schedule_read_superseded'?'superseded':'failed');
          this.handleScheduleListReadFailure(error);
        }});
    }finally{finish?.(this.dialog.open?'superseded':'cancelled');}
  }
  scheduleReadCurrent(page){
    const mode=this.noteMode;
    return recordReadCurrent(this,this.dialog,()=>mode===this.noteMode&&(page===undefined||this.page===page
      &&(!this.scheduleDisplayAuthority||this.scheduleDisplayAuthority(this.workspace._hass))));
  }
  async readSchedulePage(page,current=this.scheduleReadCurrent(page)){
    const retained=page??this.page;
    try{
      const next=await this.client.list({note:this.readsNoteBoards,current});
      if(this.readsNoteBoards&&current()){
        const general=await this.client.list({note:false,current});
        if(next.collection!==undefined)
          require(general.connected&&general.collection===next.collection&&general.policy_revision===next.policy_revision);
        const rotations=filterConnectedNoteSchedules(general,VIRTUAL_NOTE_PLAYBACK_TARGET_ID);
        return current()?combineNoteSchedules(next,rotations):null;
      }
      return current()?next:null;
    }catch(error){
      const stillDisplayed=()=>current()&&this.page===retained;
      if(error.code==='connected_schedule_read_superseded'&&!error.olderGeneration)throw error;
      if(retained&&stillDisplayed()&&!scheduleAccessLossCodes.has(error.code)){
        const scopes=retained.boardScope?[retained.boardScope,retained.rotationScope]:[retained];
        const verified=(await Promise.all(scopes.map(scope=>this.client.verifyScheduleDisplay?.(scope,stillDisplayed).catch(()=>false)))).every(Boolean);
        if(verified&&stillDisplayed())throw fail(retainedScheduleReadCode);
      }
      throw error;
    }
  }
  async readScheduleCapture(page,id,current=this.scheduleReadCurrent(page)){
    const scope=scheduleRowScope(page,id);
    const preview=await this.client.request({op:'get',store_id:scope.store_id,generation:scope.generation,id},{page:scope,current});
    if(!current())throw fail('schedule_read_retired');
    return preview;
  }
  createScheduleRow(page,entry,index,selected){const row=document.createElement('section');row.className='schedule-row';row.dataset.identity=entry.id;row.setAttribute('role','presentation');const label=document.createElement('button');label.type='button';label.className='schedule-select';label.tabIndex=selected?entry.id===selected?0:-1:index===0?0:-1;label.setAttribute('role','option');label.setAttribute('aria-selected',String(entry.id===selected));label.setAttribute('aria-keyshortcuts','ArrowUp ArrowDown Home End PageUp PageDown Delete Control+Space Shift+ArrowUp Shift+ArrowDown Shift+Home Shift+End Control+A');label.setAttribute('aria-expanded','false');label.setAttribute('aria-controls','schedule-preview-'+entry.id);const target=scheduleTarget(page,entry.target_id,this.workspace);
      buttonFamily(label,'Secondary');
      if(page.connected){
        row.classList.add('connected-schedule-row');
        label.setAttribute('aria-description',connectedScheduleOwnership(entry));
      }
      const hasIssue=entry.state==='missed'||entry.state==='uncertain'||(entry.quiet_conflict&&!entry.quiet_approved);
      if(hasIssue)row.classList.add('schedule-row-error');
      const device=recordTargetBit(entry.redacted?null:target?.name,this.renderer,this.workspace.values,this.workspace.capabilities.display);
      device.classList.add('schedule-device-bit');label.append(device);
      const {label:identity}=recordIdentity(entry.redacted?UI_LABELS.PrivateSchedulePlaceholder:target?.name||(page.connected?UI_LABELS.ConnectedScheduleBoard:'Unavailable board'),friendlyScheduleTime(entry.local,undefined,entry.zone),{nameClass:'schedule-board-name',dateClass:'schedule-time',dateTime:entry.local});
      const metadata=document.createElement('span'),repeat=document.createElement('span'),state=document.createElement('span');
      metadata.className='record-row-metadata text-secondary';
      repeat.className='schedule-repeat';repeat.textContent=entry.repeat[0].toUpperCase()+entry.repeat.slice(1);
      state.className='schedule-state';state.textContent=entry.state[0].toUpperCase()+entry.state.slice(1);
      if(!entry.redacted)label.append(authorBadge(entry.author,{accent:entry.author_accent}));
      if((page.connected||page.note)&&entry.private)metadata.append(boardStatusBadge('private'));
      metadata.append(repeat,state);
      if(page.connected)metadata.append(boardStatusBadge('synced'));
      if(page.connected&&hasIssue&&entry.reason){const reason=document.createElement('span');reason.className='schedule-reason';reason.textContent=scheduleReason(entry.reason);metadata.append(reason);}
      label.append(identity,metadata);
      if(entry.quiet_conflict||entry.quiet_approved){const alert=document.createElement('span');alert.className='quiet-hours-badge';alert.textContent=entry.quiet_conflict?(entry.quiet_approved?Q.conflictApproved:Q.conflict):Q.approved;alert.setAttribute('role','status');(page.connected?identity:metadata).append(alert);}
      const actions=document.createElement('div');actions.className='schedule-actions';actions.setAttribute('role','group');actions.setAttribute('aria-label','Scheduled publish actions');appendRecordListFrame(row,label,null,actions,{selectionClass:null});
      const editText=page.connected?EDIT_SCHEDULE:entry.state==='missed'?UI_LABELS.ScheduleReschedule:UI_LABELS.LibraryCategoryEdit;
      const delivery=entry.state==='paused'?['resume','Resume']:['publish_now',UI_LABELS.PublishNow];
      for(const [action,text] of [['edit',editText],...(canPublishScheduleNow(page,entry)||entry.state==='paused'?[delivery]:[]),['delete',UI_LABELS.CancelPublish]]){
        const button=document.createElement('button');button.type='button';button.textContent=text;button.dataset.scheduleAction=action;
        if(action==='delete')cancelPublishButton(button,`${text}: ${entry.local}`);
        else if(action==='edit'){
          if(page.connected)buttonFamily(button,'Secondary');
          else if(entry.state!=='missed')editButton(button,`${text}: ${entry.local}`);
        }else{buttonFamily(button,'Primary');button.classList.add('primary');}
        const claimed=entry.state==='claimed';
        const denied=action==='resume'?!target||!canResumeSchedule(page,entry)
          :action==='edit'?!scheduleEditMode(page,entry):action==='delete'?!canCancelSchedule(page,entry)
          :!canPublishScheduleNow(page,entry);
        const help=claimed?'This occurrence is processing; wait and refresh before changing it.'
          :action==='edit'&&missedSeriesSnapshot(entry)?'This missed occurrence belongs to a recurring schedule. Edit the series instead.'
          :denied?(action==='delete'?'You do not have permission to cancel this schedule.':'Only the creating group can change this schedule.')
          :action==='resume'?'Resume at the next future occurrence. For an overdue one-time schedule, edit the date and time first.'
          :action==='edit'&&entry.can_retime===true?'Edit timing and target':text;
        button.dataset.scheduleMutation='true';button.dataset.scheduleClaimed=String(claimed);button.dataset.scheduleReadOnly=String(denied);
        button.title=help;button.setAttribute('aria-description',help);
        button.disabled=denied||claimed||this.scheduleWriteBlocked;
        actions.append(button);
      }
      if(entry.reason&&!page.connected){const reason=document.createElement('p');reason.className='schedule-reason';reason.textContent=scheduleReason(entry.reason);row.append(reason);}return row;
  }
  clearScheduleRows(){this.scheduleRows=this.scheduleContext=this.scheduleSnapshot=this.scheduleConnection=this.scheduleRenderer=null;this.cancelSelection?.clear();this.cancelAnchor=null;this.q('[data-rows]').replaceChildren();this.syncCancelSelection();}
  patchScheduleRow(row,fresh){
    const choice=row.querySelector('.schedule-select'),next=fresh.querySelector('.schedule-select'),actions=row.querySelector('.schedule-actions'),updated=fresh.querySelector('.schedule-actions');
    row.className=fresh.className;choice.replaceChildren(...next.children);
    const description=next.getAttribute('aria-description');if(description===null)choice.removeAttribute('aria-description');else choice.setAttribute('aria-description',description);
    const controls=[...actions.querySelectorAll('button')],nextControls=[...updated.querySelectorAll('button')];
    if(controls.length!==nextControls.length){actions.replaceChildren(...nextControls);}
    else
    nextControls.forEach((source,index)=>{const target=controls[index];target.disabled=source.disabled;target.title=source.title;
      if(target.dataset.scheduleAction!==source.dataset.scheduleAction){target.dataset.scheduleAction=source.dataset.scheduleAction;target.textContent=source.textContent;}
      target.dataset.scheduleClaimed=source.dataset.scheduleClaimed;target.dataset.scheduleReadOnly=source.dataset.scheduleReadOnly;target.setAttribute('aria-description',source.getAttribute('aria-description'));});
    for(const reason of row.querySelectorAll('.schedule-reason'))if(reason.parentElement===row)reason.remove();
    for(const reason of fresh.querySelectorAll('.schedule-reason'))if(reason.parentElement===fresh)row.append(reason);
    return row;
  }
  bindScheduleRow(row,page,entry,index,selected){
    const scope=scheduleRowScope(page,entry.id);
    const choice=row.querySelector('.schedule-select');choice.tabIndex=selected?entry.id===selected?0:-1:index===0?0:-1;
    choice.setAttribute('aria-selected',String(entry.id===selected));choice.setAttribute('aria-expanded',String(Boolean(row.querySelector('.schedule-inline-preview'))));
    // Retained nodes must own the fresh entry, index, permissions and generation.
    choice.onkeydown=event=>this.key(event,entry,index);
    row.onkeydown=event=>this.key(event,entry,index);
    choice.onclick=event=>{if(canGroupScheduleCancellation(page)&&(event?.ctrlKey||event?.metaKey||event?.shiftKey))return this.toggleCancellation(entry,event);if(this.working)return;choice.previewRead=this.selectEntry(entry,row,choice);return choice.previewRead;};
    row.onclick=event=>{if(this.working||event.target.closest('button,input,select,textarea,a'))return;choice.focus({preventScroll:true});if(!event.target.closest('.schedule-inline-preview'))return choice.onclick(event);};
    choice.ondblclick=async()=>{const epoch=this.epoch;await choice.previewRead;if(epoch===this.epoch&&this.page===page&&this.dialog.open&&row.isConnected&&!this.working&&!this.schedulePending)this.editEntry(entry);};
    for(const button of row.querySelector('.schedule-actions').querySelectorAll('button'))button.onclick=()=>{
      if(this.scheduleWriteBlocked||this.working||this.page!==page)return;
      this.selectedId=entry.id;
      const action=button.dataset.scheduleAction;
      if(action==='edit')return this.editEntry(entry);
      if(action==='resume'){
        if(!canResumeSchedule(scope,entry)||!scheduleTarget(scope,entry.target_id,this.workspace))return;
        // Editing an elapsed one-off only changes its clock. A second, explicit
        // Resume reviews the saved revision. The server owns final admission.
        if(entry.repeat==='once'&&entry.local<=new Date(scheduleWallTime(new Date(),entry.zone)).toISOString().slice(0,16))
          return this.editEntry(entry);
        const review=()=>requireScheduleDestination(this.workspace,scheduleTarget(scope,entry.target_id,this.workspace),scope.collection);
        return this.run(()=>this.changeRow(page,entry.id,'resume',{id:entry.id,revision:entry.revision},
          this.scheduleReadCurrent(page),review));
      }
      return this.ask(action,entry);
    };
  }
  adopt(page){
    if(this.noteScheduleScope==='physical-target'){
      const entry=this.physicalNoteScheduleEntry;
      const match=entry&&workspaceTarget(this.workspace,entry,'Note');
      if(!page.connected&&entry){
        page={...page,entries:(page.entries??[]).filter(row=>row.target_id===entry),
          targets:match?[{...match,id:entry}]:[]};
      }else{
        page=filterConnectedNoteSchedules(page,entry?match?.shared_board??null:VIRTUAL_NOTE_PLAYBACK_TARGET_ID);
      }
    }
    // ISO wall times belong to the scheduled zone. Only a dual-scope page
    // needs an identity tie-break because it has no common ledger order.
    page=chronologicalPage(page,(a,b)=>a.local<b.local?-1:a.local>b.local?1:page.boardScope?a.id.localeCompare(b.id):0);
    if(this.readFailed&&this.edit.open)this.edit.querySelector('[data-error]').textContent='';
    this.readFailed=false;
    this.connectedWatch?.resume();
    const rotationScope=page.rotationScope;
    const context=JSON.stringify([page.note,page.connected,page.collection,page.store_id,page.executor,page.policy_revision,
      rotationScope?.connected,rotationScope?.store_id,rotationScope?.policy_revision,this.epoch,this.client.generation]);
    const scoped=Boolean(page.connected||page.note);
    const hass=this.workspace._hass;
    const sameContext=this.scheduleDisplayAuthority?.(hass)&&this.scheduleContext===context
      &&this.scheduleConnection===hass?.connection&&this.scheduleRenderer===this.renderer;
    const previewKey=JSON.stringify([this.workspace.capabilities?.display,this.workspace.specialBit]);
    const snapshot=JSON.stringify([context,page.state,page.generation,page.policy_generation,page.entries,page.targets,page.note_rotation_available,page.time_zone,page.can_initialize,page.has_existing_data,page.quiet,rotationScope,previewKey]);
    if(sameContext&&this.scheduleSnapshot===snapshot)return;
    const previousIndex=this.page?.entries?.findIndex(entry=>entry.id===this.selectedId)??-1;
    const previousEntry=this.page?.entries?.find(entry=>entry.id===this.selectedId),focused=this.workspace?.shadowRoot?.activeElement;
    const focusedRow=focused?.closest?.('.schedule-row'),focusId=focusedRow?.dataset.identity,focusAction=focused?.dataset?.scheduleAction;
    const prior=this.scheduleRows?.get(this.selectedId),selectedEntry=page.entries?.find(entry=>entry.id===this.selectedId);
    const retainPreview=scoped?retainRecordPreview(prior,sameContext&&Boolean(selectedEntry),
      row=>row.entrySignature===JSON.stringify(selectedEntry)&&row.previewKey===previewKey)
      :previousEntry&&selectedEntry&&matchesProjectionValue(previousEntry,selectedEntry);
    const host=this.q('[data-rows]'),scrollTop=host.scrollTop,scrollLeft=host.scrollLeft;
    const retainedPreview=retainPreview?[...host.children].find(row=>row.dataset.identity===this.selectedId)?.querySelector('.schedule-inline-preview'):null;
    this.reconcileScheduleDraft(page,sameContext);
    this.scheduleDisplayAuthority=captureBrowserAuthority(hass);
    this.page=page;this.cancelSelection=retainRecordSelection((page.entries??[]).filter(entry=>canCancelSchedule(scheduleRowScope(page,entry.id),entry)),this.cancelSelection,sameContext);
    if(!sameContext||!page.entries?.some(entry=>entry.id===this.cancelAnchor&&canCancelSchedule(scheduleRowScope(page,entry.id),entry)))this.cancelAnchor=null;
    this.q('[data-initialize]').hidden=page.state==='ready'||this.readsNoteBoards||Boolean(this.noteMode&&page.connected);
    host.dataset.listState=page.state!=='ready'?'not-enabled':page.entries.length?'populated':'empty';
    if(page.state!=='ready'){this.clearScheduleRows();this.cancelSelection.clear();this.cancelAnchor=null;this.syncCancelSelection();host.textContent=page.connected?(page.has_existing_data?'Existing schedules or receipts need review. Shared scheduling cannot reset them.':'Shared scheduling has not been enabled. Enable it in Home Assistant before transferring local jobs.'):'Scheduling has not been enabled. Existing or damaged stores will not be overwritten.';if(page.connected)this.syncConnected();return;}
    if(!host.children.length)host.textContent='';
    if(!page.entries.length)host.textContent=UI_LABELS.NoScheduledMessages;
    const selected=page.entries.some(entry=>entry.id===this.selectedId)?this.selectedId:previousIndex>=0?page.entries[Math.min(previousIndex,page.entries.length-1)]?.id:null;this.selectedId=selected;
    const records=new Map();
    for(const [index,entry] of page.entries.entries()){
      const scope=scheduleRowScope(page,entry.id);
      const target=scheduleTarget(scope,entry.target_id,this.workspace),signature=JSON.stringify([entry,target,this.workspace.capabilities.display,this.workspace.specialBit,scope.time_zone,scope.note_rotation_available]);
      const prior=retainedProjectionRow(this.scheduleRows,entry.id,host,sameContext);
      const owned=Boolean(prior);
      let row=owned&&prior.signature===signature?prior.row:null;
      if(!row){const fresh=this.createScheduleRow(scope,entry,index,selected);row=owned?this.patchScheduleRow(prior.row,fresh):fresh;}
      for(const preview of row.querySelectorAll('.schedule-inline-preview'))if(preview!==retainedPreview)preview.remove();
      this.bindScheduleRow(row,page,entry,index,selected);
      records.set(entry.id,{row,signature,entrySignature:JSON.stringify(entry),previewKey});
    }
    reconcileCategoryRows(host,[...records.values()].map(record=>record.row),{animate:false});
    this.scheduleRows=scoped?records:null;this.scheduleContext=context;
    this.scheduleConnection=this.workspace._hass?.connection;this.scheduleRenderer=this.renderer;this.scheduleSnapshot=snapshot;
    if(retainedPreview){const row=[...host.children].find(row=>row.dataset.identity===this.selectedId);if(row&&retainedPreview.parentElement!==row)row.append(retainedPreview);row?.querySelector('.schedule-select')?.setAttribute('aria-expanded','true');}
    this.syncCancelSelection();
    if(focusId){const row=[...host.children].find(row=>row.dataset.identity===focusId)||[...host.children].find(row=>row.dataset.identity===selected)||host.children[0];
      const target=row?.querySelector(focusAction?`[data-schedule-action="${focusAction}"]`:'.schedule-select');
      const next=host.contains(focused)&&!focused.disabled?focused:target&&!target.disabled?target:row?.querySelector('.schedule-select');next?.focus({preventScroll:true});}
    if(Number.isFinite(scrollTop))host.scrollTop=scrollTop;if(Number.isFinite(scrollLeft))host.scrollLeft=scrollLeft;
    if(!retainedPreview&&previousEntry&&selectedEntry&&!selectedEntry.redacted&&(!scoped||sameContext)){
      const row=records.get(selectedEntry.id)?.row;
      const choice=row?.querySelector('.schedule-select');
      if(choice)choice.previewRead=this.readEntryPreview(selectedEntry,row,choice,
        !(this.previewRequest?.refreshing&&this.previewRequest.entry.id===selectedEntry.id));
    }
    if(scoped){
      this.syncConnected();
      const scope=page.rotationScope?mixedScheduleRefresh:page.note?'note_schedules':'schedules';
      if(this.scheduleWatchScope&&this.scheduleWatchScope!==scope){this.connectedWatch?.stop();this.connectedWatch=null;}
      this.scheduleWatchScope=scope;
      this.connectedWatch??=watchRefresh(this.workspace,{scope,
        blocked:()=>this.scheduleObservationBlocked(),
        read:()=>this.page?this.observe():this.refresh({background:true}),
        closed:()=>{this.epoch++;this.client.disconnect();this.handleScheduleListReadFailure(fail('schedules_unavailable'));this.controls();}});
      return;
    }
  }
  reconcileScheduleDraft(page,sameContext){
    const draft=this.capture;
    if(!draft||!this.edit.open)return;
    const before=draft.scope.entries?.find(row=>row.id===draft.id),next=page.entries?.find(row=>row.id===draft.id);
    if(!sameContext||!next||next.redacted&&!draft.timingOnly){
      this.capture=null;this.capturedPreview?.replaceChildren();this.edit.close();
      return;
    }
    const nextScope=scheduleRowScope(page,draft.id),priorScope=scheduleRowScope(draft.scope,draft.id);
    if(draft.scope===this.page&&sameScheduleDraftRow(before,next,nextScope.note)&&scheduleEditMode(nextScope,next)
      &&matchesProjectionValue({targets:priorScope.targets},{targets:nextScope.targets})){
      draft.scope=page;
      return;
    }
    this.capturedPreview?.replaceChildren();
    this.edit.querySelector('[data-error]').textContent='This schedule changed. Reopen it before saving.';
  }
  syncConnected(){if(!this.client.connected||this.noteMode)return;this.q('[data-initialize]').hidden=this.page?.state!=='uninitialized'||!this.page?.can_initialize;}
  toggleCancellation(entry,{shiftKey=false,ctrlKey=false,metaKey=false}={}){
    const page=this.page;
    if(this.working||this.schedulePending||!canGroupScheduleCancellation(page)||!page.entries.includes(entry))return;
    const scope=scheduleRowScope(page,entry.id);
    if(!shiftKey&&!canCancelSchedule(scope,entry))return;
    const eligible=row=>sameScheduleScope(page,row.id,entry.id)&&canCancelSchedule(scope,row);
    const anchor=this.cancelAnchor??this.selectedId;
    const current=[...(this.cancelSelection.size?this.cancelSelection:[this.selectedId])]
      .filter(id=>sameScheduleScope(page,id,entry.id));
    const next=recordSelection(page.entries,current,entry.id,{eligible,range:shiftKey,toggle:!shiftKey||ctrlKey||metaKey,
      anchor:shiftKey?(page.entries.some(row=>row.id===anchor)?anchor:entry.id):anchor});
    this.cancelSelection=new Set(next.identities);this.cancelAnchor=next.anchor;
    return this.finishCancellationSelection();
  }
  finishCancellationSelection(){
    if(this.cancelSelection.size<=1)this.selectedId=this.cancelSelection.values().next().value??null;
    this.syncCancelSelection();
    if(this.cancelSelection.size!==1)return;
    const row=[...this.q('[data-rows]').children].find(row=>row.dataset.identity===this.selectedId);
    if(row&&!row.querySelector('.schedule-inline-preview')){
      const entry=this.page.entries.find(entry=>entry.id===this.selectedId);
      if(entry)return this.readEntryPreview(entry,row,row.querySelector('.schedule-select'));
    }
  }
  syncCancelSelection(){
    if(!this.bulkCancel)return;
    const multiple=this.cancelSelection.size>1;
    this.bulkCancel.hidden=!multiple;this.bulkCancel.disabled=this.working||this.scheduleWriteBlocked;
    for(const row of this.q('[data-rows]').querySelectorAll('.schedule-row')){
      const choice=row.querySelector('.schedule-select');
      const selected=this.cancelSelection.size?this.cancelSelection.has(row.dataset.identity):row.dataset.identity===this.selectedId;
      choice.setAttribute('aria-selected',String(selected));
      row.querySelector('.schedule-actions').hidden=multiple;
      const preview=row.querySelector('.schedule-inline-preview');
      if(preview){preview.hidden=multiple||!selected;choice.setAttribute('aria-expanded',String(!preview.hidden));}
    }
  }
  cancelEntries(entries){
    const page=this.page;
    if(this.working||this.scheduleWriteBlocked||!page||!entries.length)return;
    const id=entries[0].id,scope=scheduleRowScope(page,id);
    if(entries.some(entry=>!page.entries.includes(entry)||!sameScheduleScope(page,entry.id,id)||!canCancelSchedule(scope,entry)))return;
    const operation=entries.length===1?'delete':'delete_selected';
    const fields=entries.length===1?{id,confirm:true,...(scope.connected?{confirmed:true}:{})}
      :{entries:entries.map(({id,revision})=>({id,revision})),confirm:true,...(scope.connected?{confirmed:true}:{})};
    return this.run(()=>this.changeRow(page,id,operation,fields));
  }
  scope(op,extra={},page=this.page){if(this.schedulePending)throw fail('schedule_action_pending');require(!this.readFailed&&page?.state==='ready');return Object.freeze({op,store_id:page.store_id,generation:page.generation,request_id:scheduleId(),...extra});}
  async changeRow(page,id,operation,fields,current=this.scheduleReadCurrent(page),review){
    const rowScope=scheduleRowScope(page,id);
    const result=await this.client.change(this.scope(operation,fields,rowScope),{page:rowScope,current,review});
    if(!page.boardScope||!current())return result;
    const combined=await this.readSchedulePage(page,current);
    return result?.publication_outcome?{...combined,publication_outcome:result.publication_outcome}:combined;
  }
  selectCapturedSchedule(identity){
    if(this.working||this.client.pending||!this.scheduleReadCurrent(this.page)())return;
    const entry=this.page?.entries.find(row=>row.id===identity);
    const row=entry&&[...this.q('[data-rows]').children].find(candidate=>candidate.dataset.identity===identity);
    const choice=row?.querySelector('.schedule-select');
    if(!choice)return;
    choice.focus();
    return this.selectEntry(entry,row,choice);
  }
  selectEntry(entry,row,choice){
    if(this.working)return;this.selectedId=entry.id;this.cancelAnchor=entry.id;this.cancelSelection?.clear();this.syncCancelSelection();
    for(const button of this.dialog.querySelectorAll('.schedule-select')){const selected=button===choice;button.setAttribute('aria-selected',String(selected));button.tabIndex=selected?0:-1;}
    choice.focus({preventScroll:true});
    if(entry.redacted){this.clearEntryPreviews();return;}
    return this.readEntryPreview(entry,row,choice);
  }
  clearEntryPreviews(){
    for(const preview of this.dialog.querySelectorAll('.schedule-inline-preview'))preview.remove();
    for(const button of this.dialog.querySelectorAll('.schedule-select'))button.setAttribute('aria-expanded','false');
  }
  readEntryPreview(entry,row,choice,allowRefresh=true){
    const scope=this.page;
    const previous=this.previewRequest?.lifetime() ? this.previewRequest : null;
    if(previous?.scope===scope&&previous.entry===entry)return previous.work;
    const request={scope,entry,lifetime:recordReadCurrent(this,this.dialog)};
    this.previewRequest=request;
    const current=recordReadCurrent(this,this.dialog,()=>this.previewRequest===request&&this.page===scope
      &&this.selectedId===entry.id&&this.cancelSelection.size<=1&&row.isConnected&&!this.edit.open&&!this.confirm.open);
    const read=async()=>{
      if(!current())return;
      this.clearEntryPreviews();
      if(entry.redacted)return;
      const record=await this.readScheduleCapture(scope,entry.id,current);
      if(!current())return;
      const preview=document.createElement('div');preview.className='board schedule-inline-preview';preview.id='schedule-preview-'+entry.id;preview.setAttribute('role','img');
      this.paintContent(preview,record.message,'Scheduled board preview');
      if(record.message.kind==='rotation'){
        preview.classList.add('rotation-preview-attribution');
        appendAuthorPreview(preview,entry);
      }else appendAuthorPreview(preview,entry,{date:entry.local+'Z',dateTimeZone:'UTC'});
      row.append(preview);choice.setAttribute('aria-expanded','true');
    };
    request.work=(async()=>{
      await previous?.work;
      if(this.working)await this.workDrain;
      if(!current()||this.working)return;
      if(!scope.connected&&!scope.note){
        return this.run(async()=>{try{await read();}catch(error){if(current())throw error;}},{background:true});
      }
      try{await read();}
      catch(error){await this.recoverSchedulePoint(error,current,read,request,allowRefresh);}
    })().finally(()=>{if(this.previewRequest===request)this.previewRequest=null;});
    return request.work;
  }
  async recoverSchedulePoint(error,current,read,request,allowRefresh){
    if(!current())return;
    if(scheduleAccessLossCodes.has(error.code)){this.handleScheduleFailure(error);this.controls();return;}
    if(!staleSchedulePointCodes.has(error.code))return;
    this.handleScheduleFailure(fail(retainedScheduleReadCode));this.controls();
    if(!allowRefresh)return;
    // Adoption owns any replacement preview. Retry here only if it kept this
    // exact page and point request, without replaying any mutation.
    request.refreshing=true;
    await this.observe();
    if(!current()||this.readFailed)return;
    try{await read();}
    catch(retryError){
      if(!current())return;
      if(scheduleAccessLossCodes.has(retryError.code))this.handleScheduleFailure(retryError);
      else if(staleSchedulePointCodes.has(retryError.code))this.handleScheduleFailure(fail(retainedScheduleReadCode));
      else return;
      this.controls();
    }
  }
  key(event,entry,index){
    const modifier=event.ctrlKey||event.metaKey||event.shiftKey;
    if(event.target!==event.currentTarget&&event.target.closest?.('.schedule-row')!==event.currentTarget||event.defaultPrevented||event.isComposing||event.altKey||this.working||event.target.matches?.('input,textarea,select')||event.target.closest?.('[contenteditable]:not([contenteditable="false"])'))return;
    if(canGroupScheduleCancellation(this.page)&&recordSelectAllKey(event)){
      event.preventDefault();event.stopPropagation?.();if(this.schedulePending)return;
      this.cancelSelection=new Set(this.page.entries.filter(row=>sameScheduleScope(this.page,row.id,entry.id)
        &&canCancelSchedule(scheduleRowScope(this.page,row.id),row)).map(row=>row.id));this.cancelAnchor=entry.id;return this.finishCancellationSelection();
    }
    if((event.ctrlKey||event.metaKey)&&event.key===' '){event.preventDefault();return this.toggleCancellation(entry);}
    if(event.key==='Delete'){
      if(event.repeat||event.ctrlKey||event.metaKey||event.shiftKey||this.scheduleWriteBlocked||!canCancelSchedule(scheduleRowScope(this.page,entry.id),entry))return;
      event.preventDefault();this.selectedId=entry.id;
      if(this.cancelSelection?.size>1&&this.cancelSelection.has(entry.id))return this.ask('delete_selected');
      return this.ask('delete',entry);
    }
    const host=this.q('[data-rows]'),next=recordNavigationIndex(event.key,index,this.page.entries.length,recordPageSize(host,host.children[index]));
    if(next===null)return;event.preventDefault();const row=host.children[next],choice=row.querySelector('.schedule-select');
    for(const button of this.dialog.querySelectorAll('.schedule-select'))button.tabIndex=button===choice?0:-1;
    choice.focus({preventScroll:true});revealLibraryRecord(host,choice);
    if(canGroupScheduleCancellation(this.page)&&event.shiftKey)this.toggleCancellation(this.page.entries[next],event);else if(!event.ctrlKey&&!event.metaKey)this.selectEntry(this.page.entries[next],row,choice);
  }
  syncInlineMode(){
    if(!this.inlineFields)return;
    const {now,schedule,local,repeat,calendar}=this.inlineFields;
    const product=this.workspace.notePlayground?.active?'Note':'Flagship';
    if(product!==this.inlineProduct){
      if(this.inlineProduct){
        clearSavedFeedback(this.workspace.send);
        this.inlineDrafts.set(this.inlineProduct,{scheduled:this.scheduledMode,local:local.value,repeat:repeat.value});
      }
      const draft=this.inlineDrafts.get(product);
      this.inlineProduct=product;
      this.scheduledMode=draft?.scheduled??false;
      local.value=draft?.local??'';
      repeat.value=draft?.repeat??'once';
      calendar.sync();
    }
    const mode=String(this.scheduledMode),immediate=String(!this.scheduledMode);
    if(this.inlineTiming.dataset.scheduleMode!==mode)this.inlineTiming.dataset.scheduleMode=mode;
    if(schedule.getAttribute('aria-pressed')!==mode)schedule.setAttribute('aria-pressed',mode);
    if(now.getAttribute('aria-pressed')!==immediate)now.setAttribute('aria-pressed',immediate);
    const label=this.scheduledMode?UI_LABELS.ScheduleHeading:UI_LABELS.PublishNow;
    if(this.workspace.send.textContent!==label)this.workspace.send.textContent=label;
  }
  setInlineMode(scheduled){
    const note=this.workspace.notePlayground;
    if(this.working||scheduled&&!inlineScheduleReady(this.workspace,note?.active?note:null))return;
    this.syncInlineMode();
    const {local,calendar,suggestedDate}=this.inlineFields;
    if(scheduled&&!local.value)local.value=suggestedDate();
    calendar.sync();
    this.scheduledMode=scheduled;
    this.syncInlineMode();
    this.workspace.update();
  }
  inlinePending(note){
    return ScheduleClient.pendingFor(this.client,ScheduleClient.scopeFor(note));
  }
  inlineAvailable(note){
    return this.scheduledMode&&!this.inlinePending(note)
      &&inlineScheduleReady(this.workspace,note);
  }
  canSubmitInline(note){return !this.working&&this.inlineAvailable(note);}
  async createInline(){
    const workspace=this.workspace,note=workspace.notePlayground?.active?workspace.notePlayground:null;
    if(!this.canSubmitInline(note))return;
    const {local,repeat}=this.inlineFields;
    if(!local.reportValidity())return;
    const epoch=this.epoch,connection=workspace._hass?.connection,user=workspace._hass?.user?.id;
    const generation=this.client.generation,noteGeneration=note?.generation,draft=workspace.draft,revision=draft.revision;
    const physical=note?.physicalTarget;
    const target=physical?.entry_id??(note?VIRTUAL_NOTE_WORKSPACE_TARGET_ID:workspace.entryId);
    const portable=()=>{
      if(note&&!physical)return VIRTUAL_NOTE_WORKSPACE_TARGET_ID;
      return workspaceTarget(workspace,target,physical?'Note':'Flagship')?.shared_board??null;
    };
    const connectedTarget=portable();
    const currentBoardSource=()=>draft.savedBoardSource??null;
    const boardSource=currentBoardSource();
    const current=()=>epoch===this.epoch&&generation===this.client.generation&&workspace.isConnected
      &&connection===workspace._hass?.connection&&user===workspace._hass?.user?.id&&workspace.draft===draft
      &&(note?note===workspace.notePlayground&&note.active&&note.generation===noteGeneration&&note.canBrowse
        :!workspace.notePlayground?.active&&workspace.entryId===target);
    const focused=Boolean(workspace.send&&workspace.shadowRoot?.activeElement===workspace.send);
    this.working=true;
    workspace.error.textContent='';
    workspace.update();
    try{
      const frame=draft.message();
      const options=()=>note&&!physical?{}:workspace.readTransition();
      const definition={target_id:target,message:physical?{version:1,kind:'board',product:'Note',frame}:frame,options:structuredClone(options()),
        local:local.value,repeat:repeat.value};
      const valid=()=>require(current()&&this.inlineAvailable(note)&&draft.revision===revision
        &&portable()===connectedTarget
        &&currentBoardSource()===boardSource
        &&local.value===definition.local&&repeat.value===definition.repeat
        &&JSON.stringify(options())===JSON.stringify(definition.options));
      const updated=await this.createCapturedInline(definition,valid,connectedTarget,{note:Boolean(note&&!physical),current,boardSource});
      if(updated&&current()){
        if(this.dialog.open&&Boolean(this.noteMode)===Boolean(note))this.adopt(updated);
        await savedFeedback(workspace.send);
      }
    }catch(error){
      if(current())workspace.error.textContent=this.inlinePending(note)
        ?INLINE_SCHEDULE_RECOVERY
        :ERRORS[error.code]||error.message;
    }finally{
      this.working=false;
      workspace.update();
      if(current())restoreActionFocus(workspace.shadowRoot,workspace.send,focused);
    }
  }
  async createCapturedInline(definition,valid,connectedTarget=definition.target_id,{note=false,current=()=>true,savedRotation=null,rotationPrivate=false,boardSource=null}={}){
    valid();const page=await this.client.list({note,current});valid();
    if(page.state==='uninitialized'&&!note&&!page.connected)
      throw new Error('Open Schedule and select Enable scheduling before creating a schedule.');
    if(page.state!=='ready')throw fail('schedules_unavailable');
    if(savedRotation&&!page.connected)throw fail('target_unavailable');
    if(Boolean(page.note)!==note)throw fail('target_unavailable');
    if(page.connected&&!page.note&&definition.target_id!==connectedTarget)definition={...definition,target_id:connectedTarget};
    const reviewed=reviewScheduleChoices(scheduleChoices(this.workspace,page,definition));
    const review=()=>{
      valid();
      requireScheduleChoice(this.workspace,page,definition,definition.target_id,reviewed);
    };
    review();
    let confirmed=false;
    if(page.connected||page.note&&page.collection){
      const quiet=new SharedQuietHoursClient(()=>this.workspace._hass);
      confirmed=await reviewScheduleQuietHours(quiet,definition,{valid:review,review:frozen=>this.reviewQuietSchedule(frozen,page)});
      if(confirmed===null)return null;
      review();
    }
    return this.client.change({op:'create',store_id:page.store_id,generation:page.generation,request_id:scheduleId(),
      id:scheduleId(),definition,...(savedRotation?{savedRotation}:{}),...(page.connected||page.note&&page.collection
        ?{confirmed,...(rotationPrivate?{rotationPrivate:true}:{}),...(boardSource?{source_id:boardSource}:{})}:{})},{page,current,review});
  }
  async createRotationInline(definition,check,feedback,connectedTarget=definition.target_id,savedRotation=null,rotationPrivate=false){
    const workspace=this.workspace;
    if(this.working||this.client.pending)throw fail('schedules_unavailable');
    const epoch=this.epoch,connection=workspace._hass?.connection,generation=this.client.generation;
    const valid=()=>{check();require(epoch===this.epoch&&connection===workspace._hass?.connection
      &&generation===this.client.generation&&workspace.isConnected&&!this.client.pending);};
    valid();this.working=true;workspace.update();
    try{
      const updated=await this.createCapturedInline(definition,valid,connectedTarget,{savedRotation,rotationPrivate});
      if(updated){valid();if(this.dialog.open)this.adopt(updated);await savedFeedback(feedback);}
    }finally{this.working=false;workspace.update();}
  }
  editEntry(entry){const scope=this.page,epoch=this.epoch;if(this.edit.open||!scope||!scope.entries.includes(entry)||this.scheduleWriteBlocked)return;
    const mode=scheduleEditMode(scheduleRowScope(scope,entry.id),entry);
    if(!mode)return;
    return this.run(async()=>{
    if(mode==='retime'){
      if(this.dialog.open)this.beginEdit({id:entry.id,timingOnly:true,definition:{target_id:entry.target_id,local:entry.local,repeat:entry.repeat}});
      return;
    }
    const rowScope=scheduleRowScope(scope,entry.id);
    const binding=()=>scheduleBinding(scheduleTarget(rowScope,entry.target_id,this.workspace));
    const before=binding();
    const record=await this.readScheduleCapture(scope,entry.id);
    if(entry.state==='claimed'||epoch!==this.epoch||this.page!==scope||!this.dialog.open)return;
    if(record.target_id!==entry.target_id||before!==binding())throw fail('target_unavailable');
    this.beginEdit({id:entry.id,definition:{target_id:record.target_id,message:record.message,
      options:record.options,local:record.local,repeat:record.repeat}});
  });}
  beginEdit(capture){
    if(this.edit.open)return;
    const rowScope=scheduleRowScope(this.page,capture.id);
    const title=capture.timingOnly?'Edit schedule timing and target':EDIT_SCHEDULE;
    this.edit.setAttribute('aria-label',title);
    this.capturedPreview.hidden=Boolean(capture.timingOnly);
    if(capture.timingOnly)this.capturedPreview.replaceChildren();
    const renderCapture=target=>{if(capture.timingOnly)return;this.capturedPreview.dataset.specialBit=scheduleTarget(rowScope,target,this.workspace)?.special_bit||'Heart';this.paintContent(this.capturedPreview,capture.definition.message,capture.definition.message.kind==='rotation'?ROTATION_LABELS.RotationSchedulePreview:'Captured schedule board');};renderCapture(capture.definition.target_id);this.edit.querySelector('[data-target]').onchange=event=>renderCapture(event.target.value);
    const root=this.edit,target=root.querySelector('[data-target]');
    const choices=scheduleChoices(this.workspace,rowScope,capture.definition);
    this.capture={...capture,scope:this.page,connection:this.workspace._hass.connection,epoch:this.epoch,
      bindings:reviewScheduleChoices(choices)};
    target.replaceChildren(...choices.map(board=>new Option(boardDisplayName(board,this.workspace.hass),board.id)));
    target.value=capture.definition.target_id;
    this.editBoardPicker?.remove();
    this.editBoardPicker=installBoardTargetPicker(target,this.workspace._hass,{rows:choices,label:UI_LABELS.SharedScheduleTarget});
    root.querySelector('[data-quiet-approval-label]').hidden=true;
    root.querySelector('[data-quiet-approval]').checked=false;
    root.querySelector('[data-local]').value=capture.definition.local;
    this.editCalendar.sync();
    root.querySelector('[data-repeat]').value=capture.definition.repeat;
    root.querySelector('[data-error]').textContent='';
    this.presentEditor();
    this.editCalendar.button.focus();
  }
  presentEditor(){
    const rows=this.q('[data-rows]');
    for(const preview of rows.querySelectorAll('.schedule-inline-preview'))preview.remove();
    for(const choice of rows.querySelectorAll('.schedule-select'))choice.setAttribute('aria-expanded','false');
    rows.inert=true;
    this.edit.show();
  }
  save(){
    const captured=this.capture;if(this.working||this.scheduleWriteBlocked||!captured||captured.connection!==this.workspace._hass.connection||captured.epoch!==this.epoch||captured.scope!==this.page)return;
    const definition={...captured.definition,target_id:this.edit.querySelector('[data-target]').value,local:this.edit.querySelector('[data-local]').value,repeat:this.edit.querySelector('[data-repeat]').value};
    return this.run(async()=>{
      const scope=scheduleRowScope(captured.scope,captured.id);
      const valid=()=>{
        require(captured.connection===this.workspace._hass.connection&&captured.epoch===this.epoch
        &&captured.scope===this.page&&this.capture===captured&&this.edit.open
        &&definition.target_id===this.edit.querySelector('[data-target]').value
        &&definition.local===this.edit.querySelector('[data-local]').value
        &&definition.repeat===this.edit.querySelector('[data-repeat]').value);
        requireScheduleChoice(this.workspace,scope,captured.definition,
          definition.target_id,captured.bindings);
      };
      valid();
      let confirmed=false;
      if(scope.connected||scope.note&&scope.collection){
        const quiet=new SharedQuietHoursClient(()=>this.workspace._hass),row=this.page.entries.find(row=>row.id===captured.id);
        confirmed=await reviewScheduleQuietHours(quiet,definition,{approvedDefinition:row?.quiet_approved?captured.definition:null,valid,review:frozen=>this.reviewQuietSchedule(frozen,scope)});
        if(confirmed===null)return;valid();
      }
      const current=this.scheduleReadCurrent(captured.scope);
      return this.changeRow(captured.scope,captured.id,captured.timingOnly?'retime':'edit',
        {id:captured.id,definition,...(scope.connected||scope.note&&scope.collection?{confirmed}:{})},
        ()=>current()&&this.capture===captured&&this.edit.open,valid);
    },{afterAdopt:()=>{
      if(this.capture!==captured||!this.edit.open)return;
      this.edit.close();
      void savedFeedback(this.editAction(captured.id));
    }});
  }
  reviewQuietSchedule(definition,page=this.page){
    return showCapturedReview(this.workspace.shadowRoot,{
      title:Q.approvalTitle,help:Q.approvalHelp,approve:Q.approve,cancelLabel:Q.cancel,
      details:[sharedScheduleTarget(page,definition.target_id,this.workspace)?.name,definition.local,definition.repeat].join(' · '),
      paint:preview=>{
        preview.className='board';
        preview.hidden=definition.message===undefined;
        if(preview.hidden)return;
        preview.setAttribute('role','img');
        this.paintContent(preview,definition.message,'Captured schedule board');
      },
      track:(dialog,closed)=>{if(dialog||this.quietApproval===closed)this.quietApproval=dialog;},
    });
  }

  ask(op,entry=null){
    if(this.working||this.scheduleWriteBlocked&&op!=='acknowledge_original')return;const root=this.confirm;
    if(root.open||op==='delete'&&(!this.page?.entries?.includes(entry)||!canCancelSchedule(scheduleRowScope(this.page,entry.id),entry)))return;
    const entries=op==='delete'?[entry]:op==='delete_selected'?this.page.entries.filter(row=>this.cancelSelection.has(row.id)&&canCancelSchedule(scheduleRowScope(this.page,row.id),row)):[];
    if(op==='delete_selected'&&(entries.length<2||entries.length!==this.cancelSelection.size))return;
    const original=op==='acknowledge_original'?this.client.pendingOriginal(this.originalUsesNoteScope):null;
    if(op==='acknowledge_original'&&!original)return;
    const cancellation=entries.map(row=>({row,id:row.id,revision:row.revision}));
    this.action={op,entry,cancellation,original,scope:this.page,connection:this.workspace._hass.connection,epoch:this.epoch};
    if(this.cancelReviewList){this.cancelReviewList.hidden=op!=='delete_selected';this.cancelReviewList.replaceChildren(...entries.map(row=>{const item=document.createElement('li'),target=scheduleTarget(scheduleRowScope(this.page,row.id),row.target_id,this.workspace);item.textContent=[target?.name,friendlyScheduleTime(row.local,undefined,row.zone)].filter(Boolean).join(' · ');return item;}));}
    root.querySelector('[data-title]').textContent=op==='acknowledge_original'?'Acknowledge current schedules?':op==='initialize'?'Enable scheduling?':op==='delete'?UI_LABELS.CancelPublishConfirmationTitle:'Publish this captured board now?';
    root.querySelector('[data-description]').textContent=op==='acknowledge_original'?'Review the current schedule list. Acknowledging clears this browser’s unresolved action. It does not establish whether the earlier action committed, resend it, or restart a local schedule.':op==='initialize'?(this.page?.connected?'Enable shared scheduling only for the reviewed missing or empty ledger. Existing jobs and original receipts will never be reset.':'Create a new private schedule store only if missing. Existing data is not reset.'):op==='delete'?UI_LABELS.CancelSinglePublishConfirmation:'This is a new explicit publication. If an earlier delivery was uncertain, the board may receive a duplicate.';
    root.querySelector('[data-cancel]').textContent=op==='delete'?UI_LABELS.KeepPublish:UI_LABELS.Cancel;
    const submit=root.querySelector('[data-confirm]');submit.classList.remove('delete-button');submit.removeAttribute('aria-label');submit.removeAttribute('title');submit.textContent=op==='delete'?UI_LABELS.CancelPublish:'Confirm';if(op==='delete')cancelPublishButton(submit,UI_LABELS.CancelPublish,{iconOnly:false});
    if(op==='delete_selected'){root.querySelector('[data-title]').textContent=UI_LABELS.CancelPublishConfirmationTitle;root.querySelector('[data-description]').textContent=`Cancel the ${entries.length} selected publishes?`;root.querySelector('[data-cancel]').textContent=UI_LABELS.KeepPublish;submit.textContent=UI_LABELS.CancelPublish;cancelPublishButton(submit,UI_LABELS.CancelPublish,{iconOnly:false});}
    root.querySelector('[data-override-label]').hidden=op!=='publish_now';root.querySelector('[data-override]').checked=false;root.showModal();root.querySelector('[data-cancel]').focus();
  }
  confirmChoice(){
    const action=this.action,override=this.confirm.querySelector('[data-override]').checked;
    this.action=null;this.confirm.close();
    if(!action||action.epoch!==this.epoch||action.scope!==this.page||action.connection!==this.workspace._hass.connection)return;
    if(action.op==='acknowledge_original'){
      if(action.original!==this.client.pendingOriginal(this.originalUsesNoteScope))return;
      return this.run(()=>this.reconcileScheduleOriginal(action.scope));
    }
    if(this.scheduleWriteBlocked)return;
    if(action.op==='delete'||action.op==='delete_selected'){
      if(action.cancellation.some(({row,id,revision})=>row.id!==id||row.revision!==revision))return;
      return this.cancelEntries(action.cancellation.map(({row})=>row));
    }
    return this.run(()=>action.op==='initialize'?this.client.request({op:'initialize',confirm:true})
      :this.changeRow(action.scope,action.entry.id,action.op,{id:action.entry.id,confirm:true,
        ...(scheduleRowScope(action.scope,action.entry.id).connected?{confirmed:true}:{}),
        ...(action.op==='publish_now'?{revision:action.entry.revision,override_quiet:override}:{})}));
  }
}
