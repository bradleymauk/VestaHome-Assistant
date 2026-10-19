import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';

// Metadata/control routing only; not a browser or installed HA verification.
function fixture(catalog=true) {
  const calls=[],nodes=new Map(),tabs=['saved','graphics','deleted'].map(view=>({dataset:{view},setAttribute(){}}));
  const select={value:'',options:[],replaceChildren(...values){this.options=values;},get selectedOptions(){return this.options.filter(option=>option.value===this.value);}};
  const library={open:true,querySelector:key=>{if(key==='[data-category]')return select;if(!nodes.has(key))nodes.set(key,{replaceChildren(){}});return nodes.get(key);},querySelectorAll:()=>tabs};
  const category=()=>({id:'category',name:'Birthday',revision:'1',category_id:null});
  const item={id:'user',name:'Saved board',revision:'1',category_id:'category',...(catalog?{is_original:false}:{})};
  const value=Object.assign(Object.create(LibraryPanel.prototype),{library,view:'saved',savedId:'saved',categoryUsersOnly:false,categoryPage:{generation:'9'},client:{catalog,
    async page(op,options){calls.push({op,options});const users=options.users_only===true,active=users?'1':'31';return op==='page_items'?{generation:'9',entries:options.trashed?[]:[...(catalog&&!users?[{...item,id:'original',is_original:true}]:[]),item],next_cursor:null}:{generation:'9',entries:[{...category(),active_count:active,deleted_count:'0'}],next_cursor:null,counts:{active,deleted:'0',saved_active:'0',saved_deleted:'0'}};}}});
  value.drawCategoryRail=()=>{};value.clearSelection=()=>{value.selected=null;};value.drawItems=async()=>{};value.mutation=()=>assert.fail('Read-only projection');
  return {value,calls,library};
}
async function options(operation) {
  const previous=globalThis.Option;globalThis.Option=class {constructor(text,value){this.textContent=text;this.value=value;}};
  try{await operation();}finally{if(previous===undefined)delete globalThis.Option;else globalThis.Option=previous;}
}

test('Tab switching reloads counts for the requested projection even when generation has not changed',()=>options(async()=>{
  const {value,calls}=fixture();
  await value.items(null,()=>{});assert.deepEqual(value.pageEntries.map(entry=>entry.id),['user']);assert.equal(value.pageScope.users_only,true);assert.equal(value.categoryPage.counts.active,'1');
  assert.equal(calls[0].options.users_only,true);assert.equal(calls[1].options.users_only,true);
  assert.equal(calls[0].options.include_details,true);assert.equal(calls[1].options.include_details,undefined);
  calls.length=0;value.view='graphics';await value.items(null,()=>{});assert.deepEqual(value.pageEntries.map(entry=>entry.id),['original','user']);assert.equal(value.categoryPage.counts.active,'31');assert.equal(value.categoryUsersOnly,false);assert.equal(calls.length,2);assert.equal(calls.every(call=>call.options.users_only===undefined),true);
  assert.equal(calls.every(call=>call.options.include_details===undefined),true);
  value.view='saved';await value.items(null,()=>{});calls.length=0;value.view='deleted';await value.items(null,()=>{});assert.equal(value.pageScope.trashed,true);assert.equal(calls.every(call=>call.options.users_only===undefined),true);assert.equal(calls.length,2);
}));

test('Legacy Saved does not send catalog-only flags, while a stale count projection cannot be adopted',()=>options(async()=>{
  const legacy=fixture(false);await legacy.value.items(null,()=>{});assert.equal(legacy.calls.every(call=>call.options.users_only===undefined),true);
  const {value}=fixture();value.categories=async()=>{};
  await assert.rejects(value.items(null,()=>{}),{code:'stale_page'});assert.deepEqual(value.pageEntries,[]);assert.equal(value.pageScope,null);
}));

test('Saved context and inline-edit admission probes keep the captured user-only projection',async()=>{
  const {value,calls}=fixture(),row={isConnected:true},item={id:'user',revision:'1',category_id:'category',is_original:false,trashed:false};
  Object.assign(value,{workspace:{isConnected:true},epoch:1,librarySession:2,pageScope:{generation:'9',category_id:null,users_only:true},categoryPage:{generation:'9'}});
  value.client.get=async(_id,op)=>op==='get_category'?{id:'category',revision:'1'}:item;
  for(const kind of ['item','category']){
    const target={...item,kind,id:kind==='item'?'user':'category',revision:'1',row,epoch:1,session:2,view:'saved',generation:'9',scope:null,users_only:true};
    await value.readLibraryContext(target,()=>{});assert.equal(calls.at(-1).options.users_only,true);
    await assert.rejects(value.readLibraryContext({...target,users_only:false},()=>{}),{code:'stale_generation'});
  }
});
