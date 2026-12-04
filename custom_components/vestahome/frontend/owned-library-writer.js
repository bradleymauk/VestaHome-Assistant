// Native HA UI writes on the existing authenticated carrier. Reload recovery
// retains the reservation and Note receipt expectations. Authority and outcome remain server-owned.
import {beginLibraryTiming} from './library-timing.js';
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const COUNTER=/^(0|[1-9][0-9]{0,18})$/;
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const id=value=>typeof value==='string'&&UUID.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const count=value=>typeof value==='string'&&COUNTER.test(value)&&BigInt(value)<=9223372036854775807n;
const validNoteExpectation=value=>object(value)&&count(value.generation)&&(
  Object.keys(value).length===2&&Number.isInteger(value.affected)&&value.affected>=1&&value.affected<=64
  ||Object.keys(value).length===3&&count(value.revision)
    &&(value.identity===null?value.revision==='0':id(value.identity)&&value.revision!=='0'));
const freeze=value=>{if(value&&typeof value==='object'){Object.values(value).forEach(freeze);Object.freeze(value);}return value;};

export class OwnedLibraryWriter {
  #writing=false;
  constructor(client,error,rolledBack){this.client=client;this.error=error;this.rolledBack=rolledBack;this.originals=[];}
  require(value){if(!value)throw this.error('invalid_library_response');}
  current(generation){if(!this.client.owned||this.client.generation!==generation||this.client.hass?.connection?.connected===false)throw this.error('library_session_changed');}
  currentOriginal(pending,phase){if(this.client.pending!==pending||pending.phase!==phase)throw this.error('library_action_pending');}
  wireProduct(){return this.client.product==='Note'?{version:3,product:'Note'}:{version:2};}
  receiptKey(collection){
    const user=this.client.hass?.user?.id;
    const namespace=this.client.product==='Note'?'vestahome.library.note.original.v1':'vestahome.library.original.v1';
    return typeof user==='string'&&user.length>0?`${namespace}:${encodeURIComponent(user)}:${collection}`:null;
  }
  restoreOriginal(policy){
    if(this.client.pending)return;
    const key=this.receiptKey(policy.collection);
    if(!key)return;
    try{
      const stored=globalThis.sessionStorage?.getItem(key);
      const note=this.client.product==='Note';
      if(!stored||stored.length>(note?512:256))return;
      const original=JSON.parse(stored);
      const hasExpectation=note&&object(original)&&Object.hasOwn(original,'reserved');
      const reserved=hasExpectation?original.reserved:original;
      if(!object(reserved)||Object.keys(reserved).length!==3||reserved.collection_id!==policy.collection
        ||!id(reserved.nonce)||!count(reserved.sequence)||reserved.sequence==='0')return;
      this.client.pending={owned:true,descriptor:{command:'recovered_original',arguments:{}},reserved:freeze(reserved),
        phase:'unknown',outcome:null,receiptKey:key,noteExpectation:hasExpectation?freeze(validNoteExpectation(original.expectation)?original.expectation:{}):null};
    }catch{/* Storage may be unavailable in a restricted browser. */}
  }
  persistOriginal(pending){
    const key=this.receiptKey(pending.reserved.collection_id);
    if(!key)return;
    try{
      const original=pending.noteExpectation
        ?{reserved:pending.reserved,expectation:pending.noteExpectation}:pending.reserved;
      globalThis.sessionStorage?.setItem(key,JSON.stringify(original));
      pending.receiptKey=key;
    }catch{/* Keep in-memory recovery available. */}
  }
  forgetOriginal(pending){
    if(!pending.receiptKey)return;
    try{
      const stored=globalThis.sessionStorage?.getItem(pending.receiptKey);
      const original=stored&&JSON.parse(stored);
      if((original?.reserved??original)?.nonce===pending.reserved.nonce)globalThis.sessionStorage.removeItem(pending.receiptKey);
    }catch{/* Reopening can safely check the same receipt again. */}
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
  async #mutate(command,args,{expectedGeneration,expectedCollection,expectedPolicyRevision,removalDelta=false,requestDelta=false,checkCurrent=null,savedMove=false}){
    requestDelta ||= removalDelta;
    if(expectedGeneration!==undefined&&!count(expectedGeneration))throw this.error('invalid_library_request');
    if(expectedCollection!==undefined&&!id(expectedCollection)||expectedPolicyRevision!==undefined&&!count(expectedPolicyRevision))throw this.error('invalid_library_request');
    const moveLane=savedMove&&['move','rotation_move'].includes(command);
    const transport=payload=>moveLane?this.client.savedMoveTransport(payload):this.client.transport('request',payload);
    const generation=this.client.generation,descriptor=freeze(JSON.parse(JSON.stringify({command,arguments:args}))),policy=await this.client.ownedPolicy(false,null,'write-policy',moveLane);this.current(generation);
    // The panel owns view retirement; the writer owns transport and reservation checks.
    checkCurrent?.();
    if(this.client.unresolved)throw this.error('library_action_pending');
    // A reviewed collection snapshot can fence prepare as well as execute. In
    // particular, an empty-category shortcut cannot adopt newly added content.
    if(expectedGeneration!==undefined&&expectedGeneration!==policy.generation)throw this.error('stale_generation');
    if(expectedCollection!==undefined&&expectedCollection!==policy.collection||expectedPolicyRevision!==undefined&&expectedPolicyRevision!==policy.policy_revision)throw this.error('library_session_changed');
    const move=descriptor.arguments;
    const matchingFence=expectedGeneration===policy.generation&&expectedCollection===policy.collection&&expectedPolicyRevision===policy.policy_revision;
    const validMove=object(move)&&id(move.identity)&&count(move.revision)&&move.revision!=='0'&&id(move.category_id);
    const boundedMove=savedMove&&['move','rotation_move'].includes(command)&&typeof checkCurrent==='function'&&matchingFence&&validMove;
    const request=freeze({...this.wireProduct(),op:'prepare',collection:policy.collection,generation:policy.generation,...descriptor,
      ...(boundedMove||this.client.product==='Note'&&matchingFence&&['rename','move'].includes(command)
        ?{policy_revision:expectedPolicyRevision}:{})});
    const finishPrepare=beginLibraryTiming('prepare');let prepared;
    try{prepared=await transport(request);}finally{finishPrepare();}
    this.current(generation);
    checkCurrent?.();
    this.require(object(prepared)&&Object.keys(prepared).length===2&&typeof prepared.confirmation_required==='boolean'&&object(prepared.token)&&Object.keys(prepared.token).length===3);
    const reserved=freeze({...prepared.token});this.require(reserved.collection_id===policy.collection&&id(reserved.nonce)&&count(reserved.sequence)&&reserved.sequence!=='0');
    const note=this.client.product==='Note';
    const noteBatch=note&&['delete_selected','restore_selected','purge_selected'].includes(command);
    const noteExpectation=note?freeze(noteBatch
      ?{generation:policy.generation,affected:descriptor.arguments.identities.length}
      :{generation:policy.generation,identity:command==='create'?null:descriptor.arguments.identity,
        revision:command==='create'?'0':descriptor.arguments.revision}):null;
    if(noteExpectation)this.require(validNoteExpectation(noteExpectation));
    const pending={owned:true,descriptor,reserved,policy,generation,request,phase:'prepared',outcome:null,noteExpectation};this.client.pending=pending;
    let immediateIntent=false;
    try{
      if(prepared.confirmation_required||noteBatch&&command!=='restore_selected'){
        // Only the current synchronous prepared-intent owner can mark this handoff.
        // A dialog or delayed callback retains the additional client policy read.
        let accepting=true,review;
        try{review=this.client.confirmOwnedChange?.(descriptor,()=>{
          if(accepting&&this.client.pending===pending&&pending.phase==='prepared')immediateIntent=true;
        });}finally{accepting=false;}
        if(!await review)throw this.error('owned_cancelled');
        this.current(generation);
      }
      // A no-dialog bounded action already captures all three page fences. Execute
      // rechecks the reservation's policy revision, generation and item access
      // in its transaction. A separate round trip cannot close that race better.
      const fencedDelete=command==='delete'&&requestDelta&&!prepared.confirmation_required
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
      const fencedBulk=requestDelta&&!prepared.confirmation_required&&(bulkBoards||bulkRotations)
        &&expectedGeneration===policy.generation&&expectedCollection===policy.collection
        &&expectedPolicyRevision===policy.policy_revision;
      const deltaRotationMove=command==='rotation_move'&&requestDelta&&matchingFence&&validMove;
      const fencedMove=boundedMove&&!prepared.confirmation_required
        ||deltaRotationMove&&(!prepared.confirmation_required||immediateIntent);
      if(!fencedDelete&&!fencedBulk&&!fencedMove){
        const live=await this.client.ownedPolicy(false,null,'execute-policy',moveLane);this.current(generation);
        if(live.collection!==policy.collection||live.generation!==policy.generation||live.policy_revision!==policy.policy_revision)throw this.error('stale_generation');
      }
      // Wait only before dispatch. The reservation is still checked by the server
      // against current generation and authority when execute reaches it.
      const finishAdmission=beginLibraryTiming('execute-admission');
      try{while(!moveLane&&this.client.busy)await this.client.waitForIdle();}finally{finishAdmission();}
      this.current(generation);
      checkCurrent?.();
      if(this.client.pending!==pending)throw this.error('library_action_pending');
    }catch(error){if(pending.phase==='prepared'&&this.client.pending===pending)this.client.pending=null;throw error;}
    pending.phase='executing';
    this.persistOriginal(pending);
    const finishExecute=beginLibraryTiming('execute-receipt');
    try{
      let value;const finishWire=beginLibraryTiming('execute-wire');
      try{value=await transport({...this.wireProduct(),op:'execute',collection:policy.collection,generation:policy.generation,
        ...descriptor,token:reserved,confirmed:prepared.confirmation_required,...(requestDelta?{delta:1}:{})});}
      finally{finishWire();}
      const finishVerify=beginLibraryTiming('receipt-verify');
      try{
        this.current(generation);
        const {delta,...receipt}=value ?? {};
        this.require(requestDelta||delta===undefined);
        const result=this.verifyOutcome(this.outcome(receipt),pending);
        if(this.client.discardBulkReply?.(descriptor)===true)throw this.error('library_unavailable');
        pending.phase='committed';pending.outcome=result;
        this.forgetOriginal(pending);
        return requestDelta?freeze({...result,delta}):result;
      }finally{finishVerify();}
    }catch(error){
      // A typed validation rejection proves rollback; transport/authority or
      // malformed-result failures still retain the original without replay.
      if(error.localAdmissionBusy===true||error.localUndispatched===true||this.rolledBack(error.code)){
        this.forgetOriginal(pending);
        if(this.client.pending===pending)this.client.pending=null;
      }else pending.phase='unknown';
      throw error;
    }finally{finishExecute();}
  }
  async reconcile(){
    const pending=this.client.pending;if(this.#writing||!pending?.owned)throw this.error('library_action_pending');
    const phase=pending.phase;
    const generation=this.client.generation,policy=await this.client.ownedPolicy();this.current(generation);
    this.currentOriginal(pending,phase);
    if(policy.collection!==pending.reserved.collection_id)throw this.error('library_session_changed');
    const value=await this.client.transport('request',{...this.wireProduct(),op:'reconcile',token:pending.reserved});this.current(generation);
    this.currentOriginal(pending,phase);
    if(value===null){pending.phase='unknown';return Object.freeze({status:'pending'});}
    const result=this.verifyOutcome(this.outcome(value),pending);pending.phase='committed';pending.outcome=result;this.forgetOriginal(pending);return result;
  }
  verifyOutcome(result,pending){
    const {command,arguments:args}=pending.descriptor;
    if(this.client.product==='Note'){
      const expected=pending.noteExpectation;
      if(expected)this.require(validNoteExpectation(expected)&&BigInt(result.generation)===BigInt(expected.generation)+1n);
      if(expected?.affected!==undefined){
        this.require(result.references.length===0&&result.affected===String(expected.affected));
      }else{
        this.require(result.references.length===1&&result.affected===null);
        const reference=result.references[0];
        if(expected)this.require(BigInt(reference.revision)===BigInt(expected.revision)+1n
          &&(expected.identity===null||reference.id===expected.identity));
      }
    }
    if(command==='rotation_save')this.require(result.references[0]?.id===args.identity&&result.references.length<=2&&result.references[1]?.id!==args.identity);
    if(command==='rotation_move')this.require(result.references.length===1&&result.references[0].id===args.identity
      &&BigInt(result.references[0].revision)===BigInt(args.revision)+1n&&result.affected===null
      &&BigInt(result.generation)===BigInt(pending.policy.generation)+1n);
    const targets=['rotation_purge_selected','rotation_delete_selected','rotation_restore_selected'].includes(command)?args.targets:
      ['purge_selected','delete_selected','restore_selected'].includes(command)?args.identities:null;
    if(targets)this.require(result.references.length===0&&result.affected===String(targets.length)&&BigInt(result.generation)>BigInt(pending.policy.generation));
    return result;
  }
  async review(){
    const pending=this.client.pending;if(!pending?.owned||pending.phase!=='unknown')throw this.error('library_action_pending');
    const generation=this.client.generation,policy=await this.client.ownedPolicy();this.current(generation);
    this.currentOriginal(pending,'unknown');
    if(policy.collection!==pending.reserved.collection_id)throw this.error('library_session_changed');
    const deadline=performance.now()+30000,items=[];let requests=0,bytes=0,boards=0;
    const check=value=>{this.current(generation);this.currentOriginal(pending,'unknown');bytes+=new TextEncoder().encode(JSON.stringify(value)).length;if(++requests>1024||bytes>32*1024*1024||performance.now()>deadline)throw this.error('library_review_limit');};
    for(const options of [{op:'page_categories'},{op:'page_items',trashed:false},{op:'page_items',trashed:true}]){
      let cursor=null;const seen=new Set();
      do{
        const {op,...filters}=options,page=await this.client.page(op,{...filters,limit:64,cursor});check(page);
        if(page.generation!==policy.generation)throw this.error('stale_generation');
        if(op==='page_items')for(let offset=0;offset<page.entries.length;offset+=16){
          const rows=page.entries.slice(offset,offset+16),payloads=await this.client.boardDetails(rows,policy.generation);check(payloads);
          this.require(Array.isArray(payloads)&&payloads.length===rows.length);
          for(const [index,item] of payloads.entries()){
            const row=rows[index];this.require(item.id===row.id&&Boolean(item.is_original)===Boolean(row.is_original)&&item.category_id===row.category_id);
            if(item.revision!==row.revision)throw this.error('stale_revision');
            items.push(freeze(structuredClone(item)));boards++;
          }
        }
        cursor=page.next_cursor;if(cursor){const key=JSON.stringify(cursor);if(seen.has(key))throw this.error('invalid_page_cursor');seen.add(key);}
      }while(cursor);
    }
    const live=await this.client.ownedPolicy();this.current(generation);
    this.currentOriginal(pending,'unknown');
    if(live.collection!==policy.collection||live.generation!==policy.generation||live.policy_revision!==policy.policy_revision)throw this.error('stale_generation');
    return Object.freeze({pending,collection:policy.collection,generation:policy.generation,revision:policy.policy_revision,connection:generation,boards,items:Object.freeze(items)});
  }
  async acknowledge(review){
    if(!review||review.pending!==this.client.pending||review.pending.phase!=='unknown')throw this.error('library_action_pending');
    this.current(review.connection);const live=await this.client.ownedPolicy();this.current(review.connection);
    this.currentOriginal(review.pending,'unknown');
    if(live.collection!==review.collection||live.generation!==review.generation||live.policy_revision!==review.revision)throw this.error('stale_generation');
    this.originals.push(freeze({token:review.pending.reserved,state:'acknowledged'}));this.forgetOriginal(review.pending);this.client.pending=null;
  }
}
