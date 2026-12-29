// Only a same-tab original lookup reference survives reload. No saved content,
// prepared request, board command or automatic mutation replay is retained.
import {unpackBoardDetailFrame,validateMessage} from './editor.js';
import {OwnedLibraryWriter,ownsPreparedReview} from './owned-library-writer.js';
import {beginLibraryTiming,beginLibraryReadTiming,libraryTurnTiming} from './library-timing.js';
import {ROTATION_BLANK_ID,ROTATION_COLOR_FIELD_ID,validateRotationBlank} from './rotation-blank-source.js';
import {libraryBoardEditFloor,libraryMoveFloor,libraryRotationChangeFloor,onlyLibraryMovesSince,peerGenerationGap,verifiedBoardEditRows,verifiedBoardRenameRows,verifiedMoveRows,verifiedRotationPeerRows} from './library-move-projection.js';
import {captureBrowserAuthority,compareLibraryProjection,libraryReadFailure} from './record-read-scope.js';
import {BrowserOriginals,browserOriginalActor} from './original-checkpoint.js';
import {readRotationReview} from './rotation-metadata.js';

const MAX_BYTES=256*1024;
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const COUNTER=/^(0|[1-9][0-9]{0,18})$/;
const CATALOG_COLORS=['Red','Orange','Yellow','Green','Blue','Violet','White','Black'];
const ROLLED_BACK=new Set(['invalid_library_request','invalid_operation','operation_too_large','invalid_identity','invalid_message','invalid_library_name','duplicate_name','duplicate_category','stale_revision','stale_generation','protected_category','category_not_empty','invalid_disposition','invalid_order','item_missing','item_gone','category_missing']);
const CODES=new Set([...ROLLED_BACK,'operation_mismatch','invalid_operation_token','library_busy','library_not_ready','library_closed','library_unavailable','invalid_library_store','unsupported_library_schema','operation_expired','stale_page','invalid_page_cursor','unauthorized','library_session_changed','library_action_pending','invalid_library_response','library_prepare_unconfirmed']);
CODES.add('owned_read_only');
CODES.add('unsupported_connected_library');
for(const code of ['owned_cancelled','connected_unauthorized','stale_policy','stale_collection','connected_warning_required'])CODES.add(code);
for(const code of ['protected_name','catalog_confirmation_required','catalog_reconciliation_required','stale_catalog_review','invalid_catalog_review','original_missing','original_gone','invalid_lifecycle','invalid_recovery_selection','invalid_deleted_selection','invalid_saved_selection']){ROLLED_BACK.add(code);CODES.add(code);}
export function libraryError(code) {
  if(code==='connected_policy_changed')code='stale_policy';
  const error=new Error(CODES.has(code)?code:'library_unavailable');error.code=error.message;return error;
}
function boardCursorKey(cursor){
  return JSON.stringify(cursor?.identity?[cursor.collection_id,cursor.generation,cursor.identity,cursor.position]:cursor);
}
function validateBoardCursors(page,scope,positive){
  for(const cursor of [page.next_cursor??null,page.previous_cursor??null]){
    if(cursor===null)continue;
    require(object(cursor)&&id(cursor.collection_id)&&cursor.generation===page.generation&&
      count(cursor.position,positive)&&id(cursor.identity)&&Array.isArray(cursor.scope)&&
      cursor.scope.length===scope.length&&scope.every((part,index)=>cursor.scope[index]===part));
  }
}
export async function openLibraryPresentation(client,check,authority=null){
  check();
  const policy=await client.ownedPolicy(false,check);check();
  if(authority&&(policy.collection!==authority.collection||policy.policy_revision!==authority.policy_revision))
    throw libraryError('connected_unauthorized');
  if(authority?.generation!=null&&BigInt(policy.generation)<BigInt(authority.generation))
    throw libraryError('stale_page');
  return policy;
}
export async function verifyLibraryPresentation(client,policy,pages,check,{requireClosing=false,closing=null}={}){
  // Note page replies already carry their product and authority revision.
  // A second policy round trip would delay adoption of its verified pages.
  closing??=client.product==='Note'&&!requireClosing?policy:await client.ownedPolicy(false,check);check();
  const result=compareLibraryProjection(policy,{closing,pages,product:client.product});
  if(result==='authority')throw libraryError('connected_unauthorized');
  if(result==='stale')throw libraryError('stale_page');
}

// Rows and counts are one admitted window. Each source can reuse an embedded
// category page or read counts separately, but it must prove the same revision.
export async function readLibraryBoardEnvelope(readWindow,readCategories,check,{generation=null,policyRevision=null,verifyCounts=true}={}){
  check();
  const window=await readWindow();
  check();
  const {page}=window;
  if(generation!==null&&page.generation!==generation)throw libraryError('stale_page');
  const categories=await readCategories(page);
  check();
  if(policyRevision!==null&&categories?.policy_revision!==policyRevision)
    throw libraryError('connected_unauthorized');
  if(verifyCounts&&categories?.generation!==page.generation)throw libraryError('stale_page');
  return {...window,categories};
}

// A product can choose its page position and supply catalog-only supplements.
// The projection is admitted as one unit before the caller paints any rows.
export async function readLibraryBoardProjection(client,policy,check,{readPage,readCategories,readCatalog,position={},overlaps=null}){
  const window=await readLibraryBoardEnvelope(
    ()=>readPositionedBoardWindow(readPage,position,check,overlaps),page=>readCategories(page.category_page),check,
    {verifyCounts:false});
  const {page,categories}=window;
  // A stale metadata window cannot justify fetching optional catalog frames.
  const pages=[page,categories];
  const catalog=readCatalog&&compareLibraryProjection(policy,{pages,product:client.product})==='current'
    ?await readCatalog(page,window):null;check();
  await verifyLibraryPresentation(client,policy,
    [...pages,...[catalog?.originals,catalog?.blank].filter(Boolean)],check);
  check();
  return {...window,categories,catalog};
}
// An editor supplies its exact read scope and receipt adopter. Only this
// boundary turns a reviewed name collision into an overwrite command.
export async function submitLibraryBoard({client,name,category,message,page,check,write,confirm}){
  const {generation:connection,product}=client;
  const authority=captureBrowserAuthority(client.hass);
  const options={expectedGeneration:page?.generation,expectedCollection:page?.collection,
    expectedPolicyRevision:page?.revision,checkCurrent:current};
  // The form supplies its display lifetime. The same authority must own the
  // lookup, confirmation and dispatch, even if the dialog survives reconnect.
  function current(){
    check();
    if(connection!==client.generation||product!==client.product||!authority(client.hass)||client.hass?.connection?.connected===false
      ||page?.connection!==undefined&&connection!==page.connection)throw libraryError('library_session_changed');
  }
  current();
  if(client.unresolved)throw libraryError('owned_cancelled');
  const existing=await client.find(name,current,options.expectedGeneration);
  current();
  if(client.unresolved)throw libraryError('owned_cancelled');
  if(!existing)return write('create',{name,category_id:category,message},options);
  // Overwrite keeps the exact row's destination and privacy. Only Create
  // uses the category chosen in the form.
  options.review=createBoardOverwriteReview(existing,descriptor=>{
    current();
    // Prepare records its own pending intent before entering confirmation.
    if(client.unresolved&&!ownsPreparedReview(client,descriptor))throw libraryError('owned_cancelled');
  },confirm);
  return write('overwrite',{identity:existing.id,revision:existing.revision,message},options,existing);
}

export function createBoardOverwriteReview(existing,check,confirm){
  return async descriptor=>{
    const {arguments:args}=descriptor;
    if(existing.id!==args.identity||existing.revision!==args.revision)return false;
    check(descriptor);
    if(!await confirm(existing.name,existing.message,args.message))return false;
    check(descriptor);
    return true;
  };
}

export async function readLibraryBoardPage(client,args,check,policy=null){
  check();
  const page=await client.page('page_items',args,check);
  check();
  if(policy){
    const outcome=compareLibraryProjection(policy,{pages:[page],product:client.product});
    if(outcome==='authority')throw libraryError('connected_unauthorized');
    if(outcome==='stale')throw libraryError('stale_page');
  }
  verifyBoardWindowMembership(page,args);
  return page;
}

function verifyBoardWindowMembership(page,args){
  // Minimal rows can omit lifecycle fields. Category membership and any
  // present lifecycle fields must still agree with the request.
  const wrongLifecycle=row=>Object.hasOwn(row,'trashed')?row.trashed!==args.trashed
    :Object.hasOwn(row,'hidden')?Boolean(row.hidden||row.purged)!==args.trashed:false;
  if(page.entries.some(row=>typeof args.trashed==='boolean'&&wrongLifecycle(row)
    ||args.category_id&&row.category_id!==args.category_id))
    throw libraryError('stale_page');
}

// An admitted page can extend the visible window only once.
export function admitLibraryBoardPage(page,identities,cursor,limit,{boundaries,rowError='stale_page',cursorError='stale_page'}={}){
  if(page.entries.length>limit||page.entries.some(row=>identities.has(row.id)||!identities.add(row.id)))
    throw libraryError(rowError);
  if(page.next_cursor){
    const key=boardCursorKey(page.next_cursor);
    if(!page.entries.length||key===boardCursorKey(cursor)||boundaries?.has(key))
      throw libraryError(cursorError);
    boundaries?.add(key);
  }
}

// Every page is admitted before the caller can retain rows or consume permission hints.
export async function walkLibraryBoardPages(read,accept,{cursor=null,limit=32,allowEmptyAnchor=false,rowError,cursorError}={}){
  const identities=new Set(),boundaries=new Set(cursor?[boardCursorKey(cursor)]:[]);
  let first=null,next=cursor;
  do{
    const page=await read(next);
    // An empty positional hint lets its caller restart at the first page.
    if(!first&&allowEmptyAnchor&&cursor&&!page.entries.length)return {first:page,next:page.next_cursor};
    first??=page;
    admitLibraryBoardPage(page,identities,next,limit,{boundaries,rowError,cursorError});
    next=page.next_cursor;
    if(accept(page)===false)break;
  }while(next);
  return {first,next};
}

// Rebuild the loaded window from admitted pages. A newer head never proves
// that rows or cursors retained from the preceding generation are still valid.
export async function readLibraryBoardWindow(client,args,check,policy,extent=0,{allowEmptyAnchor=false}={}){
  const entries=[];
  const {first,next}=await walkLibraryBoardPages(
    cursor=>readLibraryBoardPage(client,{...args,cursor},check,policy),
    page=>{entries.push(...page.entries);return entries.length<extent;},
    {cursor:args.cursor,limit:args.limit,allowEmptyAnchor},
  );
  return entries.length===first.entries.length&&next===first.next_cursor?first:{...first,entries,next_cursor:next};
}

// A cursor is a positional hint. Restart only this window when the carrier
// rejects it or the caller's previous window no longer overlaps.
export async function readPositionedBoardWindow(read,{cursor=null,backwards=false},check,overlaps=null){
  let page;
  try{page=await read({cursor,backwards});check();}
  catch(error){
    check();
    if(!cursor||error.code!=='invalid_page_cursor')throw error;
  }
  if(page&&(!overlaps||overlaps(page)))return {page,cursor,backwards,restarted:false};
  if(!page||cursor||backwards){page=await read({cursor:null,backwards:false});check();}
  return {page,cursor:null,backwards:false,restarted:true};
}

export function matchesLibraryBoardRecord(row,item,{trashed,product}={}){
  const original=Boolean(row.is_original);
  const itemTrashed=original?(item?.purged===true?true:item?.hidden):item?.trashed;
  return Boolean(item&&item.id===row.id&&item.revision===row.revision&&item.category_id===row.category_id
    &&Boolean(item.is_original)===original&&(!product||item.device_type===product)
    &&(typeof trashed!=='boolean'||itemTrashed===trashed));
}

export function verifyLibraryBoardRecord(row,item,options){
  if(!matchesLibraryBoardRecord(row,item,options))throw libraryError('stale_revision');
  return item;
}

export async function readVerifiedLibraryBoard(client,row,check,options={},detail=null){
  check();
  const requestOptions={...options,expectedRevision:row.revision};
  const item=await (detail?detail(client,row,check,requestOptions)
    :client.get(row.id,row.is_original===true?'get_original':'get',check,requestOptions));
  check();
  return verifyLibraryBoardRecord(row,item,options);
}

// Display callers can use exact point reads if a bounded batch was overtaken.
// A retired view or changed authority never falls through to another read.
async function readLibraryBoardPreviewBatch(client,rows,generation,authority,check,scope){
  check();
  try{
    const items=await client.boardDetails(rows,generation,check,{visible:true});check();
    const verified=rows.map((row,index)=>verifyLibraryBoardRecord(row,items[index],scope));
    await openLibraryPresentation(client,check,authority);
    return verified;
  }catch(error){
    check();
    if(['stale_page','stale_generation','stale_revision','item_gone','item_missing'].includes(error.code))return null;
    throw error;
  }
}

export function createLibraryBoardFrameReader(client,rows,generation,authority,check,scope){
  const identities=client.owned&&rows.length>1?new Set(rows.map(row=>row.id)):null;
  let pending;
  return async (row,readPoint)=>{
    if(!identities?.has(row.id))return readPoint();
    check();
    pending??=readLibraryBoardPreviewBatch(client,rows,generation,authority,check,scope)
      .then(items=>new Map(items?.map(item=>[item.id,item])));
    const items=await pending;
    check();
    return items.get(row.id)??readPoint();
  };
}

CODES.add('library_review_limit');
CODES.add('library_checkpoint_unavailable');
export const checkpointFailure='The Library could not keep a recovery reference in this tab. This request was not sent. Check browser storage before trying again.';
CODES.add('bulk_selection_limit');
const READ_OPERATIONS=new Set(['policy','library_peer_delta','page_categories','page_items','get','get_boards','get_original','get_category','deleted_originals','get_original_variant','find_name','rotation_categories','rotation_category_counts','rotation_category_review','rotation_items','rotation_metadata','rotation_metadata_batch','rotation_find_name','rotation_get','rotation_get_batch','rotation_blank_source']);
READ_OPERATIONS.add('board_category_counts');
const libraryReadLanes=new WeakMap();
function require(value) {if(!value)throw libraryError('invalid_library_response');}
function object(value) {return value!==null&&typeof value==='object'&&!Array.isArray(value);}
function id(value) {return typeof value==='string'&&UUID.test(value)&&value!=='00000000-0000-0000-0000-000000000000';}
function count(value,positive=false) {return typeof value==='string'&&COUNTER.test(value)&&BigInt(value)<=9223372036854775807n&&(!positive||value!=='0');}
function name(value) {return typeof value==='string'&&value.length>0&&value.length<=80;}
export function capturedTime(value) {
  if(typeof value!=='string'||! /^(?!0000)\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.(?!000000)\d{6})?Z$/.test(value))return false;
  const date=new Date(value);return Number.isFinite(date.valueOf())&&date.toISOString().slice(0,19)===value.slice(0,19);
}
// Retained records can originate in .NET or Python. Keep their original precision;
// accepting ticks must not normalize dates or admit shorter/longer fractions.
export function retainedCapturedTime(value){
  if(typeof value!=='string')return false;
  const match=/^(?!0000)\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.(\d{6,7}))?Z$/.exec(value);
  if(!match||match[1]==='000000')return false;
  const date=new Date(value);return Number.isFinite(date.valueOf())&&date.toISOString().slice(0,19)===value.slice(0,19);
}
export const historyCapturedTime=retainedCapturedTime;

export function savedBoardEdit({identity,revision,originalName,originalCategory},name,category_id){
  const rename=name!==originalName,move=category_id!==originalCategory;
  if(!rename&&!move)return null;
  return {command:rename&&move?'edit':rename?'rename':'move',
    args:{identity,revision,...(rename?{name}:{}),...(move?{category_id}:{})}};
}
function identity(value) {require(object(value)&&id(value.id)&&count(value.revision,true));}
function bytes(value) {return new TextEncoder().encode(value).length;}
function controllerOwnership(value){
  require(object(value)&&Object.keys(value).sort().join()==='creator_computer,lineage,owner_group,private'&&typeof value.private==='boolean'&&id(value.lineage));
  require(value.owner_group===null?value.creator_computer===null&&!value.private:id(value.owner_group)&&typeof value.creator_computer==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(value.creator_computer));
}

// Explicit read activation; owned writes use a separate retained v2 owner.
export function ownedLibraryRead(request){
  const {op,...options}=request;
  if(op==='page_categories'){const {include_counts,...page}=options;return {version:2,op:'categories',...page,presentation:true};}
  if(op==='page_items')return {version:2,op:'items',...options,presentation:true};
  if(op==='get'||op==='get_original')return {version:2,op:'get',...options,presentation:true};
  if(['get_category','get_original_variant','deleted_originals','policy','get_boards','board_category_counts'].includes(op))return {version:2,op,...options};
  throw libraryError('owned_read_only');
}

export class LibraryClient {
  #policyRequest=0;
  #authority=captureBrowserAuthority(null);
  #acceptedPolicy=null;
  constructor(values,product=null) {this.values=values;this.product=product;this.hass=null;this.generation=0;this.busy=false;this.originals=new BrowserOriginals();this.catalog=false;this.owned=false;this.reads=new Map();this.readEpoch=0;this.cancelReads();this.ownedWriter=new OwnedLibraryWriter(this,libraryError,code=>ROLLED_BACK.has(code));}
  get originalOwner(){return this.originalCollection?JSON.stringify([this.actor,this.originalCollection]):this.actor;}
  get pending(){return this.originals.read(this.originalOwner);}
  set pending(value){this.originals.write(this.originalOwner,value);}
  clearPendingOriginal(owner,expected){
    if(this.originals.read(owner)===expected)this.originals.write(owner,null);
  }
  cancelReads(){this.readEpoch++;this.retireRead?.();this.reads.clear();this.readRetirement=new Promise(resolve=>{this.retireRead=resolve;});}
  retire(){this.generation++;}
  connect(hass) {
    // The host can update its user object in place while consent is open.
    if(!this.#authority(hass))this.resetConnectionScope();
    this.#authority=captureBrowserAuthority(hass);
    this.actor=browserOriginalActor(hass);this.hass=hass;
  }
  disconnect() {this.resetConnectionScope();this.hass=null;this.#authority=captureBrowserAuthority(null);}
  currentConnection(generation){
    return generation===this.generation&&this.#authority(this.hass)&&this.hass?.connection?.connected!==false;
  }
  resetConnectionScope(){
    this.generation++;this.cancelReads();this.catalog=false;this.owned=false;
    this.#acceptedPolicy=null;this.originalCollection=null;
  }
  async waitForIdle() {
    const generation=this.generation;
    do{const idle=this.idleTask;if(this.busy&&!idle)throw libraryError('library_busy');await idle;
      if(!this.currentConnection(generation))throw libraryError('library_session_changed');
    }while(this.busy);
  }
  async statusWhenIdle(valid){
    for(let attempt=0;attempt<16;attempt++){await this.waitForIdle();valid();try{return await this.status();}catch(error){if(error?.localAdmissionBusy!==true)throw error;}}
    throw libraryError('library_busy');
  }
  get unresolved() {return this.pending!==null&&this.pending.phase!=='committed'||this.externalPending?.()===true;}
  savedMoveTransport(payload){
    if(!this.owned||!['policy','prepare','execute','direct'].includes(payload.op))throw libraryError('invalid_library_request');
    // The owned writer serializes this lane. Native socket admission and the
    // server's exact-generation transaction checks still apply.
    return this.transport('request',payload,true,true);
  }
  async transport(action,payload,readAdmitted=false,concurrent=false) {
    if(!readAdmitted&&action==='request'&&READ_OPERATIONS.has(payload?.op))return this.readRequest(payload);
    if(!concurrent&&this.busy){const error=libraryError('library_busy');error.localAdmissionBusy=true;throw error;}
    if(!this.hass?.callWS||this.hass.connection?.connected===false){const error=libraryError('library_unavailable');error.localUndispatched=true;throw error;}
    const generation=this.generation,hass=this.hass;
    if(!this.currentConnection(generation))throw libraryError('library_session_changed');
    let release,finishResponse=()=>{};const idleTask=new Promise(resolve=>{release=resolve;});
    if(!concurrent){this.busy=true;this.idleTask=idleTask;}
    try {
      const request={type:'vestahome/library',action};
      if(payload!==undefined){request.payload=JSON.stringify(this.owned&&payload.version!==2?ownedLibraryRead(payload):payload);if(bytes(request.payload)>MAX_BYTES)throw libraryError('operation_too_large');}
      const stage=payload?.command==='delete'&&['prepare','execute'].includes(payload.op)?`delete-${payload.op}-wire`:null;
      const finishWire=stage?beginLibraryTiming(stage):beginLibraryReadTiming(payload?.op);
      if(stage||payload?.op==='policy')libraryTurnTiming();
      let reply;try{reply=await hass.callWS(request);}finally{finishWire();}
      if(payload?.command==='delete')finishResponse=beginLibraryTiming('delete-response');
      if(!this.currentConnection(generation))throw libraryError('library_session_changed');
      if(action!=='request'){require(object(reply)&&['new','starting','ready','failed','closing','closed'].includes(reply.state)&&(reply.error===null||typeof reply.error==='string')&&(reply.catalog===undefined||typeof reply.catalog==='boolean')&&(reply.connected===undefined||typeof reply.connected==='boolean')&&(!this.owned||reply.connected===true));this.catalog=reply.catalog===true;this.owned=reply.connected===true;return reply;}
      require(object(reply)&&typeof reply.payload==='string'&&bytes(reply.payload)<=MAX_BYTES);
      const finishDecode=beginLibraryTiming('response-decode');
      try{const decoded=JSON.parse(reply.payload);if(this.owned){require(object(decoded)&&Object.keys(decoded).length===2&&decoded.version===2&&Object.hasOwn(decoded,'result'));return decoded.result;}return decoded;}catch{throw libraryError('invalid_library_response');}finally{finishDecode();}
    } catch(error) {
      if(!this.currentConnection(generation))throw libraryError('library_session_changed');
      throw libraryError(error?.code);
    } finally {finishResponse();if(!concurrent){this.busy=false;if(this.idleTask===idleTask)this.idleTask=null;}release();}
  }
  status(retry=false) {return this.transport(retry?'retry':'status');}
  rotationProduct(payload){
    return this.product==='Note'&&(payload?.op==='rotation_publish_prepare'||READ_OPERATIONS.has(payload?.op)&&payload.op.startsWith('rotation_')&&!payload.op.startsWith('rotation_publish_'))
      ?{...payload,product:'Note'}:payload;
  }
  async readRequest(payload,check=null,{preview=false}={}){
    let request,captured;
    try{captured=JSON.stringify(this.rotationProduct(payload));request=JSON.parse(captured);}
    catch{throw libraryError('invalid_library_request');}
    if(bytes(captured)>MAX_BYTES)throw libraryError('operation_too_large');
    const noteRead=this.product==='Note'&&(request?.op==='policy'||request?.version===2&&request.product==='Note'&&['categories','items','get','get_boards','find_name','rotation_categories','rotation_items','rotation_find_name','rotation_get','rotation_get_batch','rotation_metadata'].includes(request.op));
    if(!noteRead&&!READ_OPERATIONS.has(request?.op))throw libraryError('invalid_library_request');
    if(check!==null&&typeof check!=='function')throw libraryError('invalid_library_request');
    // A view-owned guard cannot be shared with an unrelated read owner. The
    // normal unguarded path still coalesces identical in-flight requests.
    const key=check?Symbol():JSON.stringify([this.generation,this.readEpoch,captured]);
    let reading=this.reads.get(key);
    if(!reading){
      if(this.reads.size>=32)throw libraryError('library_busy');
      const observedRotation=request.op==='rotation_items'||request.op==='rotation_categories';
      const exactPreview=request.op==='rotation_get'&&Object.hasOwn(request,'preview_revision');
      const pointPreview=preview&&this.owned&&['get','get_original'].includes(request.op);
      const boardPresentation=this.owned&&['policy','page_items','page_categories','get_boards'].includes(request.op);
      const previewRead=pointPreview||exactPreview||request.op==='get_boards'||noteRead&&['get','rotation_get','rotation_get_batch'].includes(request.op);
      reading=check&&(pointPreview||boardPresentation||noteRead||observedRotation||exactPreview||['board_category_counts','library_peer_delta','rotation_find_name','rotation_category_counts','rotation_category_review'].includes(request.op))
        ?this.readLibraryPresentation(request,this.readEpoch,this.readRetirement,check,
          previewRead?'libraryPreviewExchange':'libraryMetadataExchange')
        :this.readOperation(request,this.readEpoch,this.readRetirement,check);
      this.reads.set(key,reading);
    }
    try{return structuredClone(await reading);}
    finally{if(this.reads.get(key)===reading)this.reads.delete(key);}
  }
  readLibraryPresentation(request,epoch,retired,check,slot){
    // Both products share the native socket. A held preview owns its lane until
    // drained without blocking metadata. Only admission is shared, never replies.
    const connection=this.hass?.connection;
    let lanes=connection&&libraryReadLanes.get(connection);
    if(!lanes){
      lanes={};
      if(connection)libraryReadLanes.set(connection,lanes);
    }
    return this.readOperation(request,epoch,retired,check,async payload=>{
      while(lanes[slot]){
        await Promise.race([lanes[slot].drained,retired]);
        if(epoch!==this.readEpoch||connection!==this.hass?.connection)throw libraryError('owned_cancelled');
        check();
      }
      // Reserve before callWS can synchronously admit another read.
      let release;
      const exchange={drained:new Promise(resolve=>{release=resolve;})};
      lanes[slot]=exchange;
      const response=this.transport('request',payload,true,true);
      try{return await response;}
      finally{delete lanes[slot];release();}
    });
  }
  async readOperation(request,epoch,retired,check=null,exchange=null){
    const generation=this.generation,connection=this.hass?.connection;
    const delays=[50,100,200,400,600,800,800];
    for(let attempt=0;;attempt++){
      if(!exchange&&this.busy){const finish=beginLibraryTiming('read-admission');try{await Promise.race([this.waitForIdle(),retired]);}finally{finish();}}
      if(generation!==this.generation||connection!==this.hass?.connection)throw libraryError('library_session_changed');
      if(epoch!==this.readEpoch)throw libraryError('owned_cancelled');
      check?.();
      try{
        const result=await Promise.race([exchange?exchange(request):this.transport('request',request,true),retired]);
        if(generation!==this.generation)throw libraryError('library_session_changed');
        if(epoch!==this.readEpoch)throw libraryError('owned_cancelled');
        check?.();
        return result;
      }
      catch(error){
        // Only explicitly selected, idempotent reads enter this path. Prepare,
        // execute, setup retry and original writes retain one dispatch attempt.
        if(error?.code!=='library_busy'||attempt===delays.length)throw error;
        let timer;const finishBackoff=beginLibraryTiming('read-backoff');
        try{await Promise.race([new Promise(resolve=>{timer=setTimeout(resolve,delays[attempt]);}),retired]);}
        finally{clearTimeout(timer);finishBackoff();}
      }
    }
  }
  async ownedPolicy(categoryPermissions=false,check=null,phase='policy-total',savedMove=false){
    if(!this.owned)throw libraryError('library_unavailable');
    const sequence=++this.#policyRequest,connectionGeneration=this.generation;
    const finish=beginLibraryTiming(phase);
    try{
    const request={op:'policy',...(categoryPermissions?{category_permissions:1}:{})};
    const value=await (savedMove?this.readOperation(request,this.readEpoch,this.readRetirement,check,payload=>this.savedMoveTransport(payload)):this.readRequest(request,check));
    if(connectionGeneration!==this.generation)throw libraryError('library_session_changed');
    require(object(value)&&id(value.collection)&&count(value.generation)&&count(value.policy_revision)&&value.group===null&&value.role===null&&object(value.aliases));
    if(categoryPermissions)require(typeof value.manage_categories==='boolean');
    const accepted=this.#acceptedPolicy;
    if(accepted&&sequence<accepted.sequence){
      if(value.collection!==accepted.collection||value.policy_revision!==accepted.policy_revision
        ||value.generation!==accepted.generation)throw libraryError('stale_generation');
    }else{
      const {collection,generation,policy_revision}=value;
      this.#acceptedPolicy={sequence,collection,generation,policy_revision};
    }
    this.ownedWriter.restoreOriginal(value);
    return value;
    }finally{finish();}
  }
  async boardCategoryCounts(authority,check){
    if(!this.owned||!id(authority?.collection)||!count(authority.policy_revision))throw libraryError('connected_unauthorized');
    const {collection,policy_revision}=authority;
    const value=await this.readRequest({op:'board_category_counts',collection,policy_revision},check);
    require(object(value)&&Object.keys(value).length===6&&count(value.generation)
      &&count(value.active)&&count(value.saved_active)&&object(value.entries));
    if(value.collection!==collection||value.policy_revision!==policy_revision)throw libraryError('connected_unauthorized');
    const entries=Object.entries(value.entries);
    require(entries.length<=2048&&entries.every(([key,total])=>id(key)&&count(total)&&BigInt(total)<=BigInt(value.active))
      &&BigInt(value.saved_active)<=BigInt(value.active));
    return value;
  }
  async readPeerChanges(policy,kind,base,check,{usersOnly}={}){
    const note=this.product==='Note';
    const withCounts=kind==='boards'&&(note||typeof usersOnly==='boolean');
    const gap=peerGenerationGap(policy,base);
    const renames=kind==='boards'&&gap>=1n&&gap<=128n
      &&onlyLibraryMovesSince(policy,note?'note_renames':'board_renames',base);
    const edits=kind==='boards'&&!renames&&gap>=1n&&gap<=128n
      &&onlyLibraryMovesSince(policy,libraryBoardEditFloor(this.product),base);
    if(!renames&&!edits&&!onlyLibraryMovesSince(policy,libraryMoveFloor(this.product,kind),base))return null;
    const {collection,policy_revision,generation}=policy;
    try{
      const reply=await this.readRequest({version:2,op:'library_peer_delta',collection,policy_revision,
        generation,base_generation:base,compact_moves:true,...(note?{product:'Note'}:{}),
        ...(edits?{board_metadata:true,users_only:usersOnly??note}:typeof usersOnly==='boolean'&&withCounts?{users_only:usersOnly}:{})},check);
      check();
      if(renames&&Object.hasOwn(reply?.delta??{},'board_renames')){
        const rows=verifiedBoardRenameRows(reply.delta,base,policy,{note});
        return rows?.every(row=>id(row.id)&&id(row.category_id)&&name(row.name))?{renames:rows}:null;
      }
      if(!edits&&!reply?.delta?.moves)return null;
      const rows=edits?verifiedBoardEditRows(reply?.delta,base,policy,{note})
        :verifiedMoveRows(reply?.delta,kind,base,policy,{note,withCounts});
      if(!rows||!rows.every(row=>id(row.id)&&id(row.category_id)))return null;
      if(edits&&!rows.every(row=>name(row.name)))return null;
      if(!withCounts&&!edits)return {rows};
      const counts=reply.delta.active_counts;
      if(!object(counts)||Object.keys(counts).length!==3||!count(counts.active)||!count(counts.saved_active)||!object(counts.entries))return null;
      const entries=Object.entries(counts.entries);
      if(entries.length>2048||!entries.every(([key,total])=>id(key)&&count(total))
        ||entries.reduce((sum,[,total])=>sum+BigInt(total),0n)!==BigInt(counts.active))return null;
      return edits?{edits:rows,counts}:{rows,counts};
    }catch(error){
      check();
      if(['authority','retired'].includes(libraryReadFailure(error.code)))throw error;
      return null;
    }
  }
  async readRotationPeerChanges(policy,base,check){
    if(!onlyLibraryMovesSince(policy,libraryRotationChangeFloor(this.product),base))return null;
    const note=this.product==='Note';
    const {collection,policy_revision,generation}=policy;
    try{
      const reply=await this.readRequest({version:2,op:'library_peer_delta',collection,policy_revision,
        generation,base_generation:base,compact_moves:true,rotation_metadata:true,...(note?{product:'Note'}:{})},check);
      check();
      const delta=verifiedRotationPeerRows(reply?.delta,base,policy,{note});
      if(!delta)return null;
      if(!delta.categories.every(row=>Object.keys(row).length===4&&id(row.id)&&id(row.parent)&&name(row.name)))return null;
      if(!delta.rotations.every(row=>id(row.id)&&id(row.category_id)&&name(row.name)&&row.kind==='rotation'
        &&['available','private','can_edit','trashed'].every(key=>typeof row[key]==='boolean')
        &&['can_restore','can_purge'].every(key=>!Object.hasOwn(row,key)||typeof row[key]==='boolean')
        &&typeof row.created_utc==='string'&&Number.isFinite(Date.parse(row.created_utc))
        &&(row.trashed?typeof row.deleted_utc==='string'&&Number.isFinite(Date.parse(row.deleted_utc)):row.deleted_utc===null)
        &&Array.isArray(row.tags)&&row.tags.length<=5&&row.tags.every(name)
        &&object(row.ownership)&&Object.keys(row.ownership).length===4
        &&id(row.ownership.owner_group)&&id(row.ownership.creator_computer)&&id(row.ownership.lineage)
        &&row.ownership.private===row.private
        &&['definition','occurrences','frame','message'].every(key=>!Object.hasOwn(row,key))))return null;
      return delta;
    }catch(error){
      check();
      if(['authority','retired'].includes(libraryReadFailure(error.code)))throw error;
      return null;
    }
  }
  async boardObservationPage(category,observation,{limit=32,previewCount=0,recent=previewCount===0,usersOnly=false,trashed=false,includePermissions=false,rotationSources=false,includeOriginals=false}={},check){
    check?.();
    const page=await this.page('page_items',{limit,category_id:category,trashed,include_categories:true,observation,
      ...(previewCount?{preview_count:previewCount}:{}),...(recent?{recent:true,include_details:true}:{}),...(usersOnly?{users_only:true}:{}),
      ...(includePermissions?{include_permissions:true}:{}),...(rotationSources?{rotation_sources:true}:{}),...(includeOriginals?{include_originals:true}:{})},check);
    if(page.observation?.collection!==observation.collection||page.observation?.policy_revision!==observation.policy_revision)
      throw libraryError('connected_unauthorized');
    const policy={...observation,generation:page.generation};
    if(compareLibraryProjection(policy,{pages:[page],product:this.product})==='authority')
      throw libraryError('connected_unauthorized');
    verifyBoardWindowMembership(page,{category_id:category,trashed});
    if(rotationSources){
      try{require(validateRotationBlank(page.rotation_blank).generation===page.generation);}
      catch{throw libraryError('invalid_library_response');}
    }
    check?.();
    this.ownedWriter.restoreOriginal(page.observation);
    return page;
  }
  async page(op,options={},check=null) {
    if(!['page_items','page_categories'].includes(op))throw libraryError('invalid_library_request');
    const limit=options.limit===undefined?32:options.limit;
    if(!Number.isInteger(limit)||limit<1||limit>64)throw libraryError('invalid_library_request');
    if(options.recent!==undefined&&(typeof options.recent!=='boolean'||op!=='page_items'))throw libraryError('invalid_library_request');
    if(options.backwards!==undefined&&(op!=='page_items'||typeof options.backwards!=='boolean'))throw libraryError('invalid_library_request');
    if(this.product==='Note'){
      if(options.include_permissions!==undefined&&(!this.owned||op!=='page_items'||typeof options.include_permissions!=='boolean'))
        throw libraryError('invalid_library_request');
      const request={version:2,product:'Note',op:op==='page_items'?'items':'categories',limit,
        cursor:options.cursor??null,...(options.include_originals?{include_originals:true}:{}),...(op==='page_items'?{trashed:options.trashed===true,
          category_id:options.category_id??null,
          ...(options.recent?{recent:true}:{}),
          ...(options.backwards?{backwards:true}:{}),
          ...(options.include_details||options.recent?{include_details:true}:{}),
          ...(options.include_categories&&!options.cursor?{include_categories:true}:{}),
          ...(options.observation?{observation:options.observation}:{}),
          ...(options.include_permissions?{include_permissions:true}:{})}:{})};
      const page=await this.readRequest(request,check);
      if(page?.product==='Note'&&page.status==='stale'&&Object.keys(page).length===2)throw libraryError('stale_page');
      require(page?.product==='Note'&&count(page.generation)&&Array.isArray(page.entries)&&
        page.entries.length<=limit);
      const items=op==='page_items';
      const prefix=request.include_originals?'catalog-':'';
      validateBoardCursors(page,[prefix+(items?(request.recent?'items-recent':'items'):'categories'),request.category_id??null,request.trashed??false,'Note'],items);
      if(page.category_page!=null){
        const rail=page.category_page;
        require(request.include_categories&&rail.product==='Note'&&Array.isArray(rail.entries)&&rail.entries.length<=128);
        if(rail.policy_revision!==page.policy_revision)throw libraryError('connected_unauthorized');
        if(rail.generation!==page.generation)throw libraryError('stale_page');
        validateBoardCursors(rail,[prefix+'categories',null,false,'Note'],false);
      }
      if(options.include_permissions){
        require(count(page.policy_revision));
        page.entries.forEach(entry=>require((entry.is_original===false||request.include_originals&&entry.id===ROTATION_COLOR_FIELD_ID&&entry.is_original===true)&&
          ['can_delete','can_restore','can_purge'].every(key=>typeof entry[key]==='boolean')));
      }
      return page;
    }
    if(options.preview_count!==undefined&&(!this.owned||op!=='page_items'||!options.include_categories||options.trashed
      ||!Number.isInteger(options.preview_count)||options.preview_count<1||options.preview_count>4))throw libraryError('invalid_library_request');
    if(options.include_permissions!==undefined&&(!this.owned||op!=='page_items'||typeof options.include_permissions!=='boolean'))throw libraryError('invalid_library_request');
    if(options.include_categories!==undefined&&(!this.owned||op!=='page_items'||typeof options.include_categories!=='boolean'))throw libraryError('invalid_library_request');
    if(options.users_only!==undefined&&(!this.catalog||typeof options.users_only!=='boolean'))throw libraryError('invalid_library_request');
    const usersOnly=options.users_only===true;
    if(options.include_details!==undefined&&(typeof options.include_details!=='boolean'||op!=='page_items'||options.include_details&&this.catalog&&!usersOnly&&options.trashed!==true))throw libraryError('invalid_library_request');
    const page=await this.readRequest({op,...options},check);
    this.validatePage(op,page,options,limit);
    if(options.include_categories){
      require(Object.hasOwn(page,'category_page'));
      if(page.category_page!==null){this.validatePage('page_categories',page.category_page,{include_counts:true,users_only:usersOnly},options.observation?128:64);require(page.category_page.generation===page.generation);}
    }
    if(options.preview_count){
      const expected=page.entries.filter(row=>!options.rotation_sources||row.id!==ROTATION_COLOR_FIELD_ID).slice(0,options.preview_count);
      require(Array.isArray(page.previews)&&page.previews.length===expected.length);
      page.previews.forEach((row,index)=>{
        if(row?.is_original===true)this.validateOriginal(row);else this.validateItem(row);
        const entry=expected[index];
        require(row.id===entry.id&&row.revision===entry.revision&&Boolean(row.is_original)===entry.is_original&&row.category_id===entry.category_id);
      });
    }
    return page;
  }
  validatePage(op,page,options={},limit=64) {
    const usersOnly=options.users_only===true;
    require(object(page)&&(page.product===undefined||page.product==='Flagship')
      &&count(page.generation)&&Array.isArray(page.entries)&&page.entries.length<=limit);
    page.entries.forEach(entry=>{identity(entry);require(name(entry.name)&&(entry.category_id===null||id(entry.category_id)));});
    if(op==='page_items')page.entries.forEach(entry=>require(this.catalog?typeof entry.is_original==='boolean':entry.is_original===undefined));
    if(this.owned&&op==='page_items')page.entries.forEach(entry=>{if(entry.is_original)require(entry.ownership===null);else controllerOwnership(entry.ownership);});
    if(op==='page_items'&&usersOnly)page.entries.forEach(entry=>require(entry.is_original===false));
    if(options.include_details){const timestamp=this.owned?retainedCapturedTime:capturedTime;page.entries.forEach(entry=>require((options.trashed===true||timestamp(entry.captured_utc))&&(!Object.hasOwn(entry,'deleted_utc')||timestamp(entry.deleted_utc))&&name(entry.category_name)&&!Object.hasOwn(entry,'message')));}
    if(options.include_permissions)page.entries.forEach(entry=>require(['can_delete','can_restore','can_purge'].every(key=>typeof entry[key]==='boolean')));
    if(op==='page_categories'&&options.include_counts){require(object(page.counts)&&['active','deleted','saved_active','saved_deleted'].every(key=>count(page.counts[key])));page.entries.forEach(entry=>require(count(entry.active_count)&&count(entry.deleted_count)));}
    const items=op==='page_items';
    const scope=(this.catalog?(usersOnly?'catalog-user-':'catalog-'):'')+(items?(options.recent?'items-recent':'items'):'categories');
    validateBoardCursors(page,[scope,items?options.category_id??null:null,items?options.trashed??false:false],items);
    return page;
  }
  async get(identity,op='get',check=null,{preview=false,expectedRevision}={}) {
    const exact=this.owned&&expectedRevision!==undefined&&['get','get_original'].includes(op);
    if(exact&&!count(expectedRevision,true))throw libraryError('invalid_library_request');
    const revision=exact?{expected_revision:expectedRevision}:{};
    if(this.product==='Note'){
      if(!['get','get_original'].includes(op)||!id(identity))throw libraryError('invalid_identity');
      const item=await this.readRequest({version:2,product:'Note',op:'get',identity,...revision},check);
      this.validateNoteItem(item,identity);
      return item;
    }
    if(!id(identity)||!['get','get_category',...(this.catalog?['get_original']:[])].includes(op))throw libraryError('invalid_identity');
    const value=await this.readRequest({op,identity,...revision},check,{preview});
    if(op==='get_original')this.validateOriginal(value);else this.validateItem(value,op==='get_category');require(value.id===identity);return value;
  }
  detail(entry) {return this.get(entry.id,entry.is_original===true?'get_original':'get');}
  validateNoteItem(item,identity){
    require(item?.device_type==='Note'&&item.id===identity);
    try{validateMessage(item.message,this.values,'Note');}
    catch{throw libraryError('invalid_library_response');}
  }
  async boardDetails(entries,generation,check=null,{visible=false,metadataOnly=false}={}){
    if(!this.owned||!count(generation)||!Array.isArray(entries)||entries.length<1||entries.length>(visible?4:16)
      ||entries.some(row=>!id(row?.id))||new Set(entries.map(row=>row.id)).size!==entries.length)throw libraryError('invalid_library_request');
    const expected=entries.map(row=>({id:row.id,is_original:metadataOnly?row.is_original:Boolean(row.is_original)}));
    const reply=await this.readRequest({...this.ownedWriter.wireProduct(),op:'get_boards',identities:expected.map(row=>row.id),generation,
      ...(metadataOnly?{metadata_only:true}:{frame_format:'palette-runs-v1'}),...(visible?{presentation:true}:{})},check);
    check?.();
    if(visible&&reply?.status==='stale'&&Object.keys(reply).length===1)throw libraryError('stale_page');
    require(object(reply)&&count(reply.generation)&&Array.isArray(reply.entries)&&reply.entries.length===expected.length);
    if(Object.hasOwn(reply,'remaining_ids'))require(Array.isArray(reply.remaining_ids)&&!reply.remaining_ids.length);
    if(reply.generation!==generation)throw libraryError('stale_page');
    return reply.entries.map((wire,index)=>{
      if(metadataOnly)return this.validateBoardMetadata(wire,expected[index]);
      let row;
      try{row={...wire,message:unpackBoardDetailFrame(wire.message,this.product??'Flagship')};}
      catch{throw libraryError('invalid_library_response');}
      if(this.product==='Note')this.validateNoteItem(row,expected[index].id);
      else if(row.is_original===true)this.validateOriginal(row);else this.validateItem(row);
      require(row.id===expected[index].id&&Boolean(row.is_original)===expected[index].is_original);
      return row;
    });
  }
  async readOriginalReview(policy,check,scope){
    // Share one request, byte and time budget across both products and every
    // affected row. A partial review can never authorize acknowledgment.
    const deadline=performance.now()+30000,encoder=new TextEncoder();
    let requests=0,bytes=0;
    const read=async operation=>{
      check();
      if(++requests>1024||performance.now()>deadline)throw libraryError('library_review_limit');
      const value=await operation();
      check();
      bytes+=encoder.encode(JSON.stringify(value)).length;
      if(bytes>32*1024*1024||performance.now()>deadline)throw libraryError('library_review_limit');
      return value;
    };
    const clients=[this],shared=scope.endsWith('Categories');
    if(shared){
      // Never borrow the peer's selection, cached rail or pending write.
      require(policy.note_library_version===1);
      const peer=new LibraryClient(this.values,this.product==='Note'?null:'Note');
      peer.connect(this.hass);peer.owned=peer.catalog=true;
      clients.push(peer);
    }
    const items=[],rotations=[];
    let categories;
    for(const client of clients){
      const product=client.product??'Flagship';
      let folders;
      if(scope.startsWith('rotation')){
        const review=await readRotationReview(client,check,policy,read);
        rotations.push(...review.rotations);
        folders=review.categories;
      }else{
        const review=await client.readBoardReview(policy,check,read,shared||scope==='boardMembership');
        for(const item of review.items)items.push({...item,product});
        folders=review.categories;
      }
      if(categories&&JSON.stringify(categories)!==JSON.stringify(folders))throw libraryError('stale_page');
      categories=folders;
    }
    return {scope,items,boards:items.length,rotations,categories:shared?categories:[]};
  }
  async readBoardReview(policy,check,read,withMembership){
    // A single category page proves both visibility-filtered totals. For a
    // category mutation also show the entire current rail, including empty rows.
    const categories=[];
    let totals;
    await walkLibraryBoardPages(async cursor=>{
      const page=await read(()=>this.page('page_categories',{limit:withMembership?64:1,include_counts:true,cursor},check));
      const proof=compareLibraryProjection(policy,{pages:[page],product:this.product});
      if(proof==='authority')throw libraryError('connected_unauthorized');
      if(proof==='stale')throw libraryError('stale_generation');
      if(totals)require(totals.active===page.counts?.active&&totals.deleted===page.counts?.deleted);
      totals=page.counts;
      return page;
    },page=>{
      if(!withMembership)return false;
      if(page.next_cursor)require(page.next_cursor.identity===page.entries.at(-1)?.id);
      for(const row of page.entries){
        identity(row);require(name(row.name));
        categories.push({id:row.id,name:row.name,revision:row.revision});
      }
    },{limit:64});
    const labels=new Map(categories.map(row=>[row.id,row.name]));
    if(withMembership)require(labels.size>0);
    require(count(totals?.active)&&count(totals?.deleted));
    const items=[],identities=new Set(),limit=64,product=this.product??'Flagship';
    for(const trashed of [false,true]){
      let cursor=null,remaining=BigInt(trashed?totals.deleted:totals.active);
      do{
        const page=await read(()=>readLibraryBoardPage(this,{trashed,limit,cursor,include_details:withMembership&&trashed},check,policy));
        admitLibraryBoardPage(page,identities,cursor,limit,{rowError:'invalid_library_response',cursorError:'invalid_page_cursor'});
        remaining-=BigInt(page.entries.length);
        // A valid cursor shape alone cannot prove that the server returned
        // every row. Reject a gap before reading or presenting its frames.
        if(remaining===0n)require(page.next_cursor===null);
        else require(remaining>0n&&page.entries.length>0&&page.next_cursor?.identity===page.entries.at(-1).id);
        if(cursor||page.previous_cursor)require(cursor&&page.previous_cursor?.identity===page.entries[0]?.id);
        for(let offset=0;offset<page.entries.length;offset+=16){
          const rows=page.entries.slice(offset,offset+16);
          for(const row of rows){
            identity(row);
            require(name(row.name)&&id(row.category_id));
            if(product==='Note')require(row.is_original===undefined||row.is_original===false);
          }
          const details=await read(()=>this.boardDetails(rows,policy.generation,check));
          require(Array.isArray(details)&&details.length===rows.length);
          for(const [index,item] of details.entries()){
            const row=rows[index];
            if(item?.revision!==row.revision)throw libraryError('stale_revision');
            require(matchesLibraryBoardRecord(row,item,{trashed,product})&&item.name===row.name&&!item.purged);
            if(row.ownership)require(Object.keys(row.ownership).every(key=>item.ownership?.[key]===row.ownership[key]));
            const categoryName=labels.get(row.category_id)??(trashed?row.category_name:null);
            if(withMembership)require(name(categoryName));
            items.push(withMembership?{...item,categoryName}:item);
          }
        }
        cursor=page.next_cursor;
      }while(cursor);
    }
    return {items,categories};
  }
  async rotationBlankSource(check=null,policy=null){
    const {collection}=policy??await this.ownedPolicy(false,check);
    const value=await this.readRequest({version:2,op:'rotation_blank_source',collection},check);
    try{return validateRotationBlank(value);}catch{throw libraryError('invalid_library_response');}
  }
  validateBoardMetadata(row,expected){
    identity(row);
    const product=this.product??'Flagship';
    require(row.id===expected.id&&typeof row.is_original==='boolean'&&
      (expected.is_original===undefined||row.is_original===expected.is_original)&&
      row.device_type===product&&name(row.name)&&id(row.category_id)&&
      typeof row.can_move==='boolean'&&!Object.hasOwn(row,'message'));
    if(row.is_original){
      require(product==='Flagship'&&typeof row.hidden==='boolean'&&typeof row.purged==='boolean'&&
        (!row.purged||row.hidden)&&(row.replacement_id===null||id(row.replacement_id)));
    }else{
      controllerOwnership(row.ownership);
      require(typeof row.trashed==='boolean'&&typeof row.captured_utc==='string'&&
        (row.deleted_utc===null||typeof row.deleted_utc==='string'));
    }
    return row;
  }
  async validateRotationSources(identities,policy,check=null){
    if(!this.owned||(!this.catalog&&this.product!=='Note')||!Array.isArray(identities)||
      identities.some(value=>!id(value)||value===ROTATION_COLOR_FIELD_ID))throw libraryError('invalid_identity');
    check?.();
    const unique=[...new Set(identities)];
    if(unique.includes(ROTATION_BLANK_ID)&&this.product!=='Note')await this.rotationBlankSource(check,policy);
    const stored=unique.filter(identity=>identity!==ROTATION_BLANK_ID);
    for(let offset=0;offset<stored.length;offset+=16){
      const rows=await this.boardDetails(stored.slice(offset,offset+16).map(id=>({id})),policy.generation,check,{metadataOnly:true});
      if(rows.some(row=>row.is_original?row.purged||row.hidden&&!row.replacement_id:row.trashed))throw libraryError('connected_unauthorized');
    }
    check?.();
  }
  async deletedOriginals(check=null) {
    if(!this.catalog)throw libraryError('invalid_library_request');
    return this.validateDeletedOriginals(await this.readRequest({op:'deleted_originals'},check));
  }
  validateDeletedOriginals(value) {
    require(object(value)&&count(value.generation)&&Array.isArray(value.entries)&&value.entries.length<=30);
    const seen=new Set();for(const entry of value.entries){identity(entry);require(name(entry.name)&&id(entry.category_id)&&entry.is_original===true&&!Object.hasOwn(entry,'message')&&!seen.has(entry.id));seen.add(entry.id);}return value;
  }
  async variant(identity,color) {
    if(!this.catalog||!id(identity)||!CATALOG_COLORS.includes(color))throw libraryError('invalid_library_request');
    const value=await this.readRequest({op:'get_original_variant',identity,color});
    this.validateOriginal(value);require(value.id===identity&&value.color===color&&value.colors?.includes(color));return value;
  }
  validateOriginal(value) {
    identity(value);require(name(value.name)&&value.is_original===true&&id(value.category_id)&&value.device_type==='Flagship'&&typeof value.hidden==='boolean'&&typeof value.purged==='boolean'&&(!value.purged||value.hidden)&&(value.replacement_id===null||id(value.replacement_id)));this.validateMessage(value.message);
    if(['colors','color','color_pattern'].some(key=>Object.hasOwn(value,key))){require(Array.isArray(value.colors)&&(value.colors.length===0||value.colors.length===8)&&value.colors.every((color,index)=>color===CATALOG_COLORS[index])&&typeof value.color_pattern==='boolean'&&(!value.color_pattern||value.colors.length===8)&&(value.colors.length?value.colors.includes(value.color):value.color===null));}
  }
  validateMessage(value) {try{validateMessage(value,this.values);}catch{throw libraryError('invalid_library_response');}}
  validateReview(value) {
    require(object(value)&&id(value.original_id)&&count(value.catalog_revision,true)&&count(value.overlay_revision,true)&&count(value.generation)&&(value.linked_id===null||id(value.linked_id))&&(value.linked_revision===null||count(value.linked_revision,true))&&((value.linked_id===null)===(value.linked_revision===null))&&(value.target_id===null||id(value.target_id))&&(value.target_id===null||value.target_id===value.linked_id));this.validateMessage(value.message);
  }
  async originalReview(value,byName=false) {
    if(!this.catalog)throw libraryError('invalid_library_request');
    if(this.owned){const review=await this.transport('request',{version:2,op:byName?'find_original':'review_original',...(byName?{name:value}:{identity:value})});if(review!==null){this.validateReview(review);if(!byName)require(review.original_id===value);}else require(byName);return review;}
    const review=await this.transport('request',byName?{op:'find_original',name:value}:{op:'review_original',identity:value});
    if(review!==null){this.validateReview(review);if(!byName)require(review.original_id===value);}else require(byName);
    return review;
  }
  validateItem(value,category=false) {
    identity(value);require(name(value.name));
    if(this.owned&&!category)controllerOwnership(value.ownership);
    if(!category){require((this.catalog?value.is_original===false:value.is_original===undefined)&&id(value.category_id)&&typeof value.trashed==='boolean'&&value.device_type==='Flagship'&&typeof value.captured_utc==='string'&&(value.deleted_utc===null||typeof value.deleted_utc==='string'));this.validateMessage(value.message);}
  }
  async find(name,check=null,expectedGeneration=null) {
    if(!this.owned)throw libraryError('connected_unauthorized');
    const reply=await this.readRequest({...this.ownedWriter.wireProduct(),op:'find_name',name,include_detail:true},check);
    check?.();
    require(object(reply)&&Object.keys(reply).length===2&&count(reply.generation)&&Object.hasOwn(reply,'entry'));
    if(expectedGeneration!==null&&reply.generation!==expectedGeneration)throw libraryError('stale_page');
    const entry=reply.entry;
    if(entry===null)return null;
    require(object(entry)&&entry.is_original===false&&entry.trashed===false);
    if(this.product==='Note'){identity(entry);require(id(entry.category_id)&&typeof entry.name==='string');this.validateNoteItem(entry,entry.id);}
    else this.validateItem(entry);
    return entry;
  }
  async mutate(command,args,options={}) {
    if(!this.owned)throw libraryError('connected_unauthorized');
    return this.ownedWriter.mutate(command,command==='overwrite'?{...args,transfer_ownership:true}:args,options);
  }
  async reconcile() {
    if(!this.owned)throw libraryError('connected_unauthorized');
    return this.ownedWriter.reconcile();
  }
}
