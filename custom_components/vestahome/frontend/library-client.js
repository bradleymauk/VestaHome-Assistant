// Private authenticated Library client. No browser persistence, board commands or
// automatic mutation replay. One unresolved action survives modal close/reconnect.
import {validateMessage} from './editor.js';

const MAX_BYTES=256*1024;
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const COUNTER=/^(0|[1-9][0-9]{0,18})$/;
const ROLLED_BACK=new Set(['invalid_library_request','invalid_operation','operation_too_large','invalid_identity','invalid_message','invalid_library_name','duplicate_name','duplicate_category','stale_revision','stale_generation','protected_category','category_not_empty','invalid_disposition','invalid_order','item_missing','item_gone','category_missing']);
const CODES=new Set([...ROLLED_BACK,'operation_mismatch','invalid_operation_token','library_busy','library_not_ready','library_closed','library_unavailable','invalid_library_store','unsupported_library_schema','operation_expired','stale_page','invalid_page_cursor','unauthorized','library_session_changed','library_action_pending','invalid_library_response','library_prepare_unconfirmed']);
export function libraryError(code) {const error=new Error(CODES.has(code)?code:'library_unavailable');error.code=error.message;return error;}
function require(value) {if(!value)throw libraryError('invalid_library_response');}
function object(value) {return value!==null&&typeof value==='object'&&!Array.isArray(value);}
function id(value) {return typeof value==='string'&&UUID.test(value)&&value!=='00000000-0000-0000-0000-000000000000';}
function count(value,positive=false) {return typeof value==='string'&&COUNTER.test(value)&&BigInt(value)<=9223372036854775807n&&(!positive||value!=='0');}
function name(value) {return typeof value==='string'&&value.length>0&&value.length<=80;}
function identity(value) {require(object(value)&&id(value.id)&&count(value.revision,true));}
function token(value) {require(object(value)&&id(value.collection_id)&&count(value.sequence,true)&&id(value.nonce));return Object.freeze({...value});}
function result(value) {require(object(value)&&['committed','pending'].includes(value.status));if(value.status==='committed'){require(count(value.generation)&&Array.isArray(value.references)&&value.references.length<=2&&(value.affected===null||count(value.affected)));value.references.forEach(identity);}return value;}
function bytes(value) {return new TextEncoder().encode(value).length;}
function freeze(value) {if(value&&typeof value==='object'){Object.values(value).forEach(freeze);Object.freeze(value);}return value;}

export class LibraryClient {
  constructor(values) {this.values=values;this.hass=null;this.generation=0;this.busy=false;this.pending=null;}
  connect(hass) {if(this.hass?.connection!==hass?.connection){this.generation++;}this.hass=hass;}
  disconnect() {this.generation++;this.hass=null;}
  get unresolved() {return this.pending!==null&&this.pending.phase!=='committed';}
  async transport(action,payload) {
    if(!this.hass?.callWS||this.hass.connection?.connected===false||this.busy)throw libraryError(this.busy?'library_busy':'library_unavailable');
    const generation=this.generation,hass=this.hass;this.busy=true;
    try {
      const request={type:'vestahome/library',action};
      if(payload!==undefined){request.payload=JSON.stringify(payload);if(bytes(request.payload)>MAX_BYTES)throw libraryError('operation_too_large');}
      const reply=await hass.callWS(request);
      if(generation!==this.generation||hass.connection!==this.hass?.connection)throw libraryError('library_session_changed');
      if(action!=='request'){require(object(reply)&&['new','starting','ready','failed','closing','closed'].includes(reply.state)&&(reply.error===null||typeof reply.error==='string'));return reply;}
      require(object(reply)&&typeof reply.payload==='string'&&bytes(reply.payload)<=MAX_BYTES);
      try{return JSON.parse(reply.payload);}catch{throw libraryError('invalid_library_response');}
    } catch(error) {throw libraryError(error?.code);} finally {this.busy=false;}
  }
  status(retry=false) {return this.transport(retry?'retry':'status');}
  async page(op,options={}) {
    if(!['page_items','page_categories'].includes(op))throw libraryError('invalid_library_request');
    const page=await this.transport('request',{op,...options});
    require(object(page)&&count(page.generation)&&Array.isArray(page.entries)&&page.entries.length<=64);
    page.entries.forEach(entry=>{identity(entry);require(name(entry.name)&&(entry.category_id===null||id(entry.category_id)));});
    if(op==='page_categories'&&options.include_counts){require(object(page.counts)&&['active','deleted','saved_active','saved_deleted'].every(key=>count(page.counts[key])));page.entries.forEach(entry=>require(count(entry.active_count)&&count(entry.deleted_count)));}
    if(page.next_cursor!==null){const cursor=page.next_cursor;require(object(cursor)&&id(cursor.collection_id)&&count(cursor.generation)&&cursor.generation===page.generation&&count(cursor.position)&&id(cursor.identity)&&Array.isArray(cursor.scope)&&cursor.scope.length===3&&['items','categories'].includes(cursor.scope[0])&&(cursor.scope[1]===null||id(cursor.scope[1]))&&typeof cursor.scope[2]==='boolean');}
    return page;
  }
  async get(identity,op='get') {
    if(!id(identity)||!['get','get_category'].includes(op))throw libraryError('invalid_identity');
    const value=await this.transport('request',{op,identity});
    this.validateItem(value,op==='get_category');return value;
  }
  validateItem(value,category=false) {
    identity(value);require(name(value.name));
    if(!category){require(id(value.category_id)&&typeof value.trashed==='boolean'&&value.device_type==='Flagship'&&typeof value.captured_utc==='string'&&(value.deleted_utc===null||typeof value.deleted_utc==='string'));try{validateMessage(value.message,this.values);}catch{throw libraryError('invalid_library_response');}}
  }
  async find(name) {const value=await this.transport('request',{op:'find_name',name});if(value!==null)this.validateItem(value);return value;}
  async mutate(command,args) {
    if(this.unresolved)throw libraryError('library_action_pending');
    // Clone before the first await: changing the dialog/draft cannot alter the
    // prepared request. This private snapshot is never logged or persisted here.
    let descriptor;
    try {const encoded=JSON.stringify({command,arguments:args});if(bytes(encoded)>MAX_BYTES)throw libraryError('operation_too_large');descriptor=freeze(JSON.parse(encoded));}
    catch(error){throw libraryError(error?.code||'invalid_library_request');}
    let reserved;
    try {reserved=token(await this.transport('request',{op:'prepare',...descriptor}));}
    catch(error){throw libraryError(error.code==='library_session_changed'?error.code:error.code==='invalid_library_response'?'library_prepare_unconfirmed':error.code);}
    this.pending={descriptor,reserved,phase:'prepared',outcome:null};
    return this.executeOriginal();
  }
  async executeOriginal() {
    const pending=this.pending;
    if(!pending||pending.phase!=='prepared')throw libraryError('library_action_pending');
    pending.phase='executing';
    try {
      const reply=result(await this.transport('request',{op:'execute',token:pending.reserved,...pending.descriptor}));
      require(reply.status==='committed');pending.phase='committed';pending.outcome=reply;return reply;
    } catch(error) {
      if(ROLLED_BACK.has(error.code))this.pending=null;
      else pending.phase='unknown';
      throw error;
    }
  }
  async reconcile() {
    const pending=this.pending;
    if(!pending)throw libraryError('library_action_pending');
    const reply=result(await this.transport('request',{op:'reconcile',token:pending.reserved}));
    if(reply.status==='committed'){pending.phase='committed';pending.outcome=reply;}
    else pending.phase='prepared';
    return reply;
  }
  // The caller must explicitly reconcile first. A pending receipt permits only
  // another explicit execution of this exact original descriptor and token.
  retryOriginal() {return this.executeOriginal();}
}
