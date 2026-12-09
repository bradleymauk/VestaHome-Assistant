import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

// Presentation/transport boundaries only; no native DOM or live Library.
function fixture(kind) {
  const status={textContent:''},error={textContent:''},retry={hidden:true},outcome={hidden:true};
  const controls=new Map([['[data-status]',status],['[data-error]',error],['[data-retry-library]',retry],['.outcome',outcome],['[data-category]',{value:'first'}]]);
  const categoryFocus={dataset:{categoryId:'first'},disabled:false,focused:0,focus(){this.focused++;}};
  const library={open:true,dataset:{},querySelector:selector=>controls.get(selector)||{focus(){}},querySelectorAll:selector=>selector==='[data-category-id]'?[categoryFocus]:[]};
  const value=Object.create(LibraryPanel.prototype),calls=[];
  Object.assign(value,{library,workspace:{isConnected:true},view:'boards',epoch:1,working:false,savedId:'saved',selected:{id:'first',revision:'1'},
    client:{unresolved:false,page:async operation=>{
      assert.equal(operation,kind==='category'?'page_categories':'page_items');
      return {generation:'9',entries:[{id:'first',revision:'1'},{id:'second',revision:'1'}],next_cursor:null};
    }}});
  value.cancelLibraryHover=value.closeLibraryContext=value.clearDrag=value.buttons=value.markNameError=()=>{};
  value.categories=async()=>calls.push('categories');value.items=async()=>calls.push('items');
  value.mutation=async(command,args)=>calls.push({command,args});
  value.changeBoardCategory=async(command,args)=>{calls.push({command,args});return false;};
  return {value,status,error,retry,outcome,calls,categoryFocus};
}

test('Verified category and item reorder completions show no routine success notice',async()=>{
  for(const kind of ['category','item']){
    const {value,status,error,calls}=fixture(kind);
    assert.equal(await value.reorder(kind,1),true);
    assert.equal(status.textContent,'');assert.equal(error.textContent,'');
    assert.deepEqual(calls,[{command:kind==='category'?'reorder_categories':'reorder_items',args:{...(kind==='item'?{category_id:'first'}:{}),identities:['second','first'],generation:'9'}},...(kind==='category'?['categories']:[]),'items']);
  }
});

test('Verified category delta completion stays silent and retains category focus',async()=>{
  const {value,status,error,calls,categoryFocus}=fixture('category');
  value.changeBoardCategory=async()=>true;
  assert.equal(await value.reorder('category',1),true);
  assert.equal(status.textContent,'');assert.equal(error.textContent,'');assert.deepEqual(calls,[]);assert.equal(categoryFocus.focused,1);
});

test('Rejected reorder retains the error and pending-original recovery controls',async()=>{
  for(const kind of ['category','item']){
    const {value,status,error,retry,outcome,calls}=fixture(kind);
    const original={phase:'executing',descriptor:{command:'reorder_items'}};
    value.mutation=value.changeBoardCategory=async()=>{
      value.client.pending=original;value.client.unresolved=true;
      throw {code:'synthetic_unconfirmed'};
    };
    assert.equal(await value.reorder(kind,1),undefined);
    assert.equal(status.textContent,'');assert.match(error.textContent,/not confirmed.*check the original outcome/);
    value.syncRecoveryControls(value.library);
    assert.equal(retry.hidden,false);assert.equal(outcome.hidden,false);assert.equal(value.client.pending,original);assert.deepEqual(calls,[]);
  }
});
