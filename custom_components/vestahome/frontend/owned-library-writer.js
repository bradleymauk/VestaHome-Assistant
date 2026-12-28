// Native HA UI writes on the existing authenticated carrier. Reload recovery
// retains the reservation, its expected receipt and a non-replayable review scope.
// Authority and outcome remain server-owned.
import {beginLibraryTiming} from './library-timing.js';
import {createUuid,readOriginalCheckpoint,retainOriginalCheckpoint,forgetOriginalCheckpoint} from './original-checkpoint.js';
const directEdits=new Set(['rename','move','edit','rotation_rename','rotation_move']);

export function ownsPreparedReview(client,descriptor){
  const pending=client.pending;
  return pending?.owned===true&&pending.phase==='prepared'&&pending.descriptor===descriptor
    &&Object.isFrozen(descriptor)&&!client.externalPending?.();
}
const directRefusals=new Set(['stale_generation','stale_revision','duplicate_name','protected_name',
  'connected_unauthorized','connected_policy_changed','unavailable_rotation_source','connected_confirmation_required']);
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const COUNTER=/^(0|[1-9][0-9]{0,18})$/;
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const id=value=>typeof value==='string'&&UUID.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const count=value=>typeof value==='string'&&COUNTER.test(value)&&BigInt(value)<=9223372036854775807n;
const validScope=value=>['boards','boardMembership','rotations','boardCategories','rotationCategories'].includes(value);
function reviewScope(command){
  if(command.startsWith('rotation_'))return command.endsWith('_category')?'rotationCategories':'rotations';
  if(['move','move_original','edit','reorder_items'].includes(command))return 'boardMembership';
  return command.endsWith('_category')||command==='reorder_categories'?'boardCategories':'boards';
}
const validExpectation=value=>object(value)&&count(value.generation)&&(
  Object.keys(value).length===2&&['empty','members'].includes(value.kind)
  ||Object.keys(value).length===3&&value.kind==='empty'&&value.unchanged===true
  ||Object.keys(value).length===2&&count(value.removedRevision)&&value.removedRevision!=='0'
  ||Object.keys(value).length===2&&Number.isInteger(value.affected)&&value.affected>=1&&value.affected<=64
  ||(Object.keys(value).length===3||Object.keys(value).length===4&&id(value.identity)&&value.revision!=='0'
    &&(value.archived===true||value.unchanged===true||value.newCategory===true))&&count(value.revision)
    &&(value.identity===null?value.revision==='0':id(value.identity)));
function receiptExpectation(generation,command,args,archive){
  const {identity,revision}=args;
  switch(command){
    case 'create':case 'copy':case 'add_category':return {generation,identity:null,revision:'0'};
    case 'rotation_add_category':case 'rotation_update_category':case 'rotation_delete_category':return {generation,affected:1};
    case 'delete_selected':case 'restore_selected':case 'purge_selected':return {generation,affected:args.identities.length};
    case 'rotation_delete_selected':case 'rotation_restore_selected':case 'rotation_purge_selected':return {generation,affected:args.targets.length};
    case 'purge':return {generation,kind:'empty'};
    case 'reorder_items':case 'reorder_categories':return {generation,kind:'empty',unchanged:true};
    case 'delete_category':return {generation,kind:'members'};
    case 'move_to_new_category':case 'move_graphic_to_new_category':
      return {generation,identity,revision,newCategory:true};
    case 'rotation_purge':return {generation,removedRevision:revision};
    case 'replace_original':return args.review.target_id===null?{generation,identity:null,revision:'0'}
      :{generation,identity:args.review.target_id,revision:args.review.linked_revision,archived:true};
    case 'overwrite':return {generation,identity,revision,archived:true};
    case 'rotation_save':return {generation,identity,revision,...(archive===true?{archived:true}:{})};
    case 'rename':case 'move':case 'edit':case 'set_privacy':case 'rename_category':
    case 'move_original':case 'hide_original':case 'restore_original':case 'purge_original':
      return {generation,identity,revision,unchanged:true};
    default:return {generation,identity,revision};
  }
}
const freeze=value=>{if(value&&typeof value==='object'){Object.values(value).forEach(freeze);Object.freeze(value);}return value;};

export class OwnedLibraryWriter {
  #writing=false;
  #reviewing=false;
  #completedReviews=new WeakSet();
  constructor(client,error,rolledBack){this.client=client;this.error=error;this.rolledBack=rolledBack;}
  require(value){if(!value)throw this.error('invalid_library_response');}
  current(generation){if(!this.client.owned||!this.client.currentConnection(generation))throw this.error('library_session_changed');}
  currentOriginal(pending,phase){if(this.client.pending!==pending||pending.phase!==phase)throw this.error('library_action_pending');}
  captureOriginal(pending,admitted){
    const generation=this.client.generation,phase=pending.phase;
    return ()=>{this.current(generation);this.currentOriginal(pending,phase);admitted?.();};
  }
  wireProduct(){return {version:2,...(this.client.product==='Note'?{product:'Note'}:{})};}
  receiptKey(collection){
    const user=this.client.hass?.user?.id;
    const namespace=this.client.product==='Note'?'vestahome.library.note.original.v1':'vestahome.library.original.v1';
    return typeof user==='string'&&user.length>0?`${namespace}:${encodeURIComponent(user)}:${collection}`:null;
  }
  restoreOriginal(policy){
    // A verified collection change switches the active original without
    // discarding the previous collection's retained operation.
    this.client.originalCollection=policy.collection;
    if(this.client.pending)return;
    const key=this.receiptKey(policy.collection);
    if(!key)return;
    const original=readOriginalCheckpoint(key,512);
    const reserved=original?.reserved;
    if(!object(reserved)||Object.keys(reserved).length!==3||reserved.collection_id!==policy.collection
      ||!id(reserved.nonce)||!(reserved.direct===true||count(reserved.sequence)&&reserved.sequence!=='0'))return;
    this.client.pending={owned:true,descriptor:{command:'recovered_original',arguments:{}},reserved:freeze(reserved),
      phase:'unknown',outcome:null,receiptKey:key,reviewScope:original.scope,
      receiptExpectation:freeze(validExpectation(original.expectation)?original.expectation:{})};
  }
  persistOriginal(pending){
    const key=this.receiptKey(pending.reserved.collection_id);
    this.require(validScope(pending.reviewScope)&&validExpectation(pending.receiptExpectation));
    const original={reserved:pending.reserved,expectation:pending.receiptExpectation,scope:pending.reviewScope};
    if(!retainOriginalCheckpoint(key,original,{exclusive:true}))throw this.error('library_checkpoint_unavailable');
    pending.receiptKey=key;
  }
  forgetOriginal(pending){
    forgetOriginalCheckpoint(pending.receiptKey,value=>value?.reserved?.nonce,pending.reserved.nonce);
  }
  outcome(value){
    this.require(object(value)&&Object.keys(value).length===3&&count(value.generation)&&Array.isArray(value.references)&&value.references.length<=64&&(value.affected===null||Number.isSafeInteger(value.affected)&&value.affected>=0));
    const references=value.references.map(reference=>{this.require(Array.isArray(reference)&&reference.length===2&&id(reference[0])&&count(reference[1])&&reference[1]!=='0');return Object.freeze({id:reference[0],revision:reference[1]});});
    return freeze({status:'committed',generation:value.generation,references,affected:value.affected===null?null:String(value.affected)});
  }
  async mutate(command,args,options={}){
    if(this.#writing||this.client.unresolved)throw this.error('library_action_pending');
    this.#writing=true;
    try{return await this.#mutate(command,args,options);}
    finally{this.#writing=false;}
  }
  async #mutate(command,input,options,requireReview=false){
    let {expectedGeneration,expectedCollection,expectedPolicyRevision,removalDelta=false,requestDelta=false,checkCurrent=null,savedMove=false,expectedArchive,review=null}=options;
    requestDelta ||= removalDelta;
    if(expectedGeneration!==undefined&&!count(expectedGeneration))throw this.error('invalid_library_request');
    if(expectedCollection!==undefined&&!id(expectedCollection)||expectedPolicyRevision!==undefined&&!count(expectedPolicyRevision))throw this.error('invalid_library_request');
    const moveLane=savedMove&&['move','rotation_move'].includes(command);
    const transport=payload=>moveLane?this.client.savedMoveTransport(payload):this.client.transport('request',payload);
    const generation=this.client.generation,descriptor=freeze(JSON.parse(JSON.stringify({command,arguments:input})));
    const args=descriptor.arguments,policy=await this.client.ownedPolicy(false,null,'write-policy',moveLane);this.current(generation);
    // The panel owns view retirement; the writer owns transport and reservation checks.
    checkCurrent?.();
    if(this.client.unresolved)throw this.error('library_action_pending');
    // A reviewed collection snapshot can fence prepare as well as execute. In
    // particular, an empty-category shortcut cannot adopt newly added content.
    if(expectedGeneration!==undefined&&expectedGeneration!==policy.generation)throw this.error('stale_generation');
    if(expectedCollection!==undefined&&expectedCollection!==policy.collection||expectedPolicyRevision!==undefined&&expectedPolicyRevision!==policy.policy_revision)throw this.error('library_session_changed');
    const matchingFence=expectedGeneration===policy.generation&&expectedCollection===policy.collection&&expectedPolicyRevision===policy.policy_revision;
    const removingCategory=command==='rotation_delete_category';
    if(removingCategory&&(!matchingFence||typeof review!=='function'||typeof checkCurrent!=='function'))
      throw this.error('invalid_library_request');
    const validMove=object(args)&&id(args.identity)&&count(args.revision)&&args.revision!=='0'&&id(args.category_id);
    const boundedMove=savedMove&&['move','rotation_move'].includes(command)&&typeof checkCurrent==='function'&&matchingFence&&validMove;
    if(command==='rotation_save'&&args.revision!=='0'&&typeof expectedArchive!=='boolean')
      throw this.error('invalid_library_request');
    const request=freeze({...this.wireProduct(),op:'prepare',collection:policy.collection,generation:policy.generation,...descriptor,
      policy_revision:expectedPolicyRevision??policy.policy_revision});
    const owner=this.client.originalOwner;
    const direct=!requireReview&&!review&&directEdits.has(command);
    let prepared,reserved;
    if(direct){
      reserved=freeze({collection_id:policy.collection,nonce:createUuid(),direct:true});
    }else{
      const finishPrepare=beginLibraryTiming('prepare');
      try{prepared=await transport(request);}finally{finishPrepare();}
      this.current(generation);
      checkCurrent?.();
      if(this.client.originalOwner!==owner||this.client.unresolved)throw this.error('library_session_changed');
      this.require(object(prepared)&&Object.keys(prepared).length===2&&typeof prepared.confirmation_required==='boolean'&&object(prepared.token)&&Object.keys(prepared.token).length===3);
      reserved=freeze({...prepared.token});this.require(reserved.collection_id===policy.collection&&id(reserved.nonce)&&count(reserved.sequence)&&reserved.sequence!=='0');
    }
    const warning=!direct&&prepared.confirmation_required;
    const note=this.client.product==='Note';
    const noteBatch=note&&['delete_selected','restore_selected','purge_selected'].includes(command);
    const expectation=freeze(receiptExpectation(policy.generation,command,args,expectedArchive));
    this.require(validExpectation(expectation));
    const pending={owned:true,descriptor,reserved,policy,generation,request,phase:'prepared',outcome:null,receiptExpectation:expectation,reviewScope:reviewScope(command)};this.client.pending=pending;
    let immediateIntent=false;
    try{
      if(!direct&&(review||warning||noteBatch&&command!=='restore_selected')){
        // Only the current synchronous prepared-intent owner can mark this handoff.
        // A dialog or delayed callback retains the additional client policy read.
        let accepting=true,decision;
        try{decision=review?review(descriptor,warning):this.client.confirmOwnedChange?.(descriptor,()=>{
          if(accepting&&this.client.pending===pending&&pending.phase==='prepared')immediateIntent=true;
        });}finally{accepting=false;}
        if(!await decision)throw this.error('owned_cancelled');
        this.current(generation);
      }
      // A no-dialog bounded action already captures all three page fences. Execute
      // rechecks the reservation's policy revision, generation and item access
      // in its transaction. A separate round trip cannot close that race better.
      const fencedDelete=command==='delete'&&requestDelta&&!warning
        &&expectedGeneration===policy.generation&&expectedCollection===policy.collection
        &&expectedPolicyRevision===policy.policy_revision
        &&id(args.identity)&&count(args.revision)&&args.revision!=='0';
      const bulkBoards=['delete_selected','restore_selected','purge_selected'].includes(command)
        &&args.generation===policy.generation&&Array.isArray(args.identities)
        &&args.identities.length>=1&&args.identities.length<=64&&args.identities.every(id)
        &&new Set(args.identities).size===args.identities.length;
      const bulkRotations=['rotation_delete_selected','rotation_restore_selected','rotation_purge_selected'].includes(command)
        &&Array.isArray(args.targets)&&args.targets.length>=1&&args.targets.length<=64
        &&args.targets.every(row=>object(row)&&id(row.identity)&&count(row.revision)&&row.revision!=='0')
        &&new Set(args.targets.map(row=>row.identity)).size===args.targets.length;
      const fencedBulk=requestDelta&&!warning&&(bulkBoards||bulkRotations)
        &&expectedGeneration===policy.generation&&expectedCollection===policy.collection
        &&expectedPolicyRevision===policy.policy_revision;
      const deltaRotationMove=command==='rotation_move'&&requestDelta&&matchingFence&&validMove;
      const fencedMove=boundedMove&&!warning
        ||deltaRotationMove&&(!warning||immediateIntent);
      if(!direct&&!fencedDelete&&!fencedBulk&&!fencedMove){
        const live=await this.client.ownedPolicy(false,null,'execute-policy',moveLane);this.current(generation);
        if(live.collection!==policy.collection||live.generation!==policy.generation||live.policy_revision!==policy.policy_revision)throw this.error('stale_generation');
      }
      // Wait only before dispatch. The reservation is still checked by the server
      // against current generation and authority when execute reaches it.
      const finishAdmission=beginLibraryTiming('execute-admission');
      try{while(!moveLane&&this.client.busy)await this.client.waitForIdle();}finally{finishAdmission();}
      this.current(generation);
      checkCurrent?.();
      if(this.client.pending!==pending||!ownsPreparedReview(this.client,descriptor))throw this.error('library_action_pending');
      // Preparation cannot change content. Without a readable same-tab checkpoint
      // stop here, before Execute, and release the definitely unsent intent.
      this.persistOriginal(pending);
    }catch(error){if(pending.phase==='prepared')this.client.clearPendingOriginal(owner,pending);throw error;}
    pending.phase='executing';
    const finishExecute=beginLibraryTiming('execute-receipt');
    try{
      let value;const finishWire=beginLibraryTiming('execute-wire');
      try{value=await transport({...this.wireProduct(),collection:policy.collection,generation:policy.generation,
        ...descriptor,...(direct?{op:'direct',nonce:reserved.nonce,policy_revision:policy.policy_revision,rejections:2}
          :{op:'execute',token:reserved,confirmed:warning}),...(requestDelta?{delta:1}:{})});}
      finally{finishWire();}
      const finishVerify=beginLibraryTiming('receipt-verify');
      try{
        this.current(generation);
        this.currentOriginal(pending,'executing');
        if(direct&&object(value)&&Object.hasOwn(value,'rejection')){
          this.require(Object.keys(value).length===2&&value.nonce===reserved.nonce&&directRefusals.has(value.rejection));
          this.forgetOriginal(pending);
          this.client.clearPendingOriginal(owner,pending);
          // Only a verified rollback may lead to a new, confirmed request.
          if(value.rejection==='connected_confirmation_required'){
            checkCurrent?.();
            return this.#mutate(command,args,{...options,expectedGeneration:policy.generation,
              expectedCollection:policy.collection,expectedPolicyRevision:policy.policy_revision},true);
          }
          throw this.error(value.rejection==='protected_name'?'duplicate_name':value.rejection);
        }
        const {delta,...receipt}=value ?? {};
        this.require(requestDelta||delta===undefined);
        const result=this.verifyOutcome(this.outcome(receipt),pending);
        if(this.client.discardBulkReply?.(descriptor)===true)throw this.error('library_unavailable');
        // Match Windows at exact receipt verification, before local journal cleanup and projection.
        if(savedMove)try{options.onReceiptVerified?.(delta!=null);}catch{/* Diagnostics cannot retain a settled original. */}
        pending.phase='committed';pending.outcome=result;
        this.forgetOriginal(pending);
        return requestDelta?freeze({...result,delta}):result;
      }finally{finishVerify();}
    }catch(error){
      // A typed validation rejection proves rollback; transport/authority or
      // malformed-result failures still retain the original without replay.
      const sameReview=this.client.generation===generation&&this.client.pending===pending;
      if(error.localAdmissionBusy===true||error.localUndispatched===true||sameReview&&this.rolledBack(error.code)){
        this.forgetOriginal(pending);
        this.client.clearPendingOriginal(owner,pending);
      }else pending.phase='unknown';
      throw error;
    }finally{finishExecute();}
  }
  async reconcile(admitted=null){return this.#lookupOriginal(admitted,null,false);}
  async #lookupOriginal(admitted,expected,review){
    // On reconnect the policy must establish which retained original is visible.
    if(!this.client.originalCollection&&!this.client.pending)await this.client.ownedPolicy(false,admitted);
    const pending=this.client.pending;if(this.#writing||!pending?.owned)throw this.error('library_action_pending');
    const current=this.captureOriginal(pending,admitted);
    current();
    const policy=await this.client.ownedPolicy(false,current);current();
    if(policy.collection!==pending.reserved.collection_id)throw this.error('library_session_changed');
    if(expected&&(expected.collection!==policy.collection||expected.revision!==policy.policy_revision))
      throw this.error('connected_unauthorized');
    this.require(validScope(pending.reviewScope)&&validExpectation(pending.receiptExpectation));
    let value;
    const lookup=pending.reserved.direct===true?{op:'reconcile_direct',collection:pending.reserved.collection_id,
      generation:pending.receiptExpectation.generation,nonce:pending.reserved.nonce}:{op:'reconcile',token:pending.reserved};
    try{value=await this.client.transport('request',{...this.wireProduct(),...lookup});}
    catch(error){
      // Only this exact lookup can classify a pruned receipt as reviewable.
      // Policy, token and transport failures must still keep the original.
      if(!review||error.code!=='operation_expired')throw error;
      value=null;
    }
    current();
    if(value===null){pending.phase='unknown';return Object.freeze({status:'pending'});}
    const result=this.verifyOutcome(this.outcome(value),pending);pending.phase='committed';pending.outcome=result;this.forgetOriginal(pending);return result;
  }
  verifyOutcome(result,pending){
    const expected=pending.receiptExpectation;
    this.require(validExpectation(expected));
    const unchanged=expected.unchanged===true&&result.generation===expected.generation;
    this.require(unchanged||BigInt(result.generation)===BigInt(expected.generation)+1n);
    const [reference,archive]=result.references;
    const affected=expected.removedRevision??expected.affected;
    // A compound move returns the newly created category first, then the
    // reviewed board. The same evidence must survive a lost Execute reply.
    if(expected.newCategory===true){
      this.require(result.affected===null&&result.references.length===2
        &&reference.id!==expected.identity&&reference.revision==='1'
        &&archive.id===expected.identity&&BigInt(archive.revision)===BigInt(expected.revision)+1n);
    }
    else if(expected.kind==='empty')this.require(!reference&&result.affected===null);
    else if(expected.kind==='members')this.require(!reference&&result.affected!==null);
    else if(affected!==undefined)this.require(!reference&&result.affected===String(affected));
    else{
      this.require(result.affected===null&&result.references.length>=1&&result.references.length<=2
        &&Boolean(archive)===(expected.archived===true));
      this.require(BigInt(reference.revision)===BigInt(expected.revision)+(unchanged?0n:1n)
        &&(expected.identity===null||reference.id===expected.identity));
      if(archive)this.require(archive.id!==reference.id&&archive.revision==='1');
    }
    return result;
  }
  async reviewAndRecoverOriginal({expected=null,admitted=null,confirm}){
    const pending=this.client.pending;
    if(this.#reviewing||!pending?.owned||pending.phase!=='unknown')throw this.error('library_action_pending');
    const current=this.captureOriginal(pending,admitted);
    this.#reviewing=true;
    try{
      const existing=await this.#lookupOriginal(current,expected,true);
      if(existing.status!=='pending')return existing;
      current();
      const review=await this.review({expected,admitted:current});
      current();
      if(!await confirm(review))return null;
      return await this.acknowledge(review,current);
    }finally{this.#reviewing=false;}
  }
  async review({expected=null,admitted=null}={}){
    const pending=this.client.pending;if(!pending?.owned||pending.phase!=='unknown')throw this.error('library_action_pending');
    const generation=this.client.generation,current=this.captureOriginal(pending,admitted);
    current();
    const policy=await this.client.ownedPolicy(false,current);current();
    if(policy.collection!==pending.reserved.collection_id)throw this.error('library_session_changed');
    if(expected&&(expected.collection!==policy.collection||expected.generation!==policy.generation
      ||expected.revision!==policy.policy_revision))throw this.error('stale_generation');
    this.require(validScope(pending.reviewScope)&&validExpectation(pending.receiptExpectation));
    const content=await this.client.readOriginalReview(policy,current,pending.reviewScope);current();
    const live=await this.client.ownedPolicy(false,current);current();
    if(live.collection!==policy.collection||live.generation!==policy.generation||live.policy_revision!==policy.policy_revision)throw this.error('stale_generation');
    const review=Object.freeze({pending,collection:policy.collection,generation:policy.generation,revision:policy.policy_revision,
      connection:generation,...freeze(content)});
    this.#completedReviews.add(review);
    return review;
  }
  async acknowledge(review,admitted=null){
    if(!this.#completedReviews.has(review)||review.pending!==this.client.pending||review.pending.phase!=='unknown')throw this.error('library_action_pending');
    const current=()=>{this.current(review.connection);this.currentOriginal(review.pending,'unknown');admitted?.();};
    // Admission to discard an original requires its own authoritative lookup.
    // Prefer a verified receipt that arrived during confirmation.
    const original=await this.#lookupOriginal(current,review,true);
    if(original.status!=='pending')return original;
    const live=await this.client.ownedPolicy(false,current);current();
    if(live.collection!==review.collection||live.generation!==review.generation||live.policy_revision!==review.revision)throw this.error('stale_generation');
    this.forgetOriginal(review.pending);
    this.client.pending=null;
    return Object.freeze({status:'acknowledged'});
  }
}
