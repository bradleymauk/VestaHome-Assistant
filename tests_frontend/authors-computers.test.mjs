import test from 'node:test';
import assert from 'node:assert/strict';
import {authorBadge} from '../custom_components/vestahome/frontend/author-badge.js';
import {computerState} from '../custom_components/vestahome/frontend/computer-panel.js';

test('Known authors use a filled initial; unknown retains V with no tooltip',()=>{
  const previous=globalThis.document;
  globalThis.document={createElement:()=>({children:[],attributes:{},setAttribute(name,value){this.attributes[name]=value;},append(...children){this.children.push(...children);}})};
  try{
    const unknown=authorBadge(null,{date:'2026-10-27T12:00:00Z'});
    assert.equal(unknown.textContent,'V');assert.match(unknown.className,/author-unknown/);assert.equal(unknown.title,undefined);assert.equal(unknown.children.length,0);
    const known=authorBadge('VestaHome Assistant',{date:'2026-10-27T12:00:00Z'});
    assert.equal(known.textContent,'V');assert.doesNotMatch(known.className,/author-unknown/);
    assert.equal(known.children[0].attributes.role,'tooltip');assert.equal(known.children[0].children[0].textContent,'V');assert.match(known.children[0].children[1].textContent,/2026/);
    assert.equal(authorBadge('VestaHome Assistant').title,'VestaHome Assistant');
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});

test('Computer presentation requires mandatory Shared Library and independent boolean choices',()=>{
  const state={revision:'1',auto_approve:false,restore_pending:false,ready:true,computers:[{client:'desktop',approved:true,shared_library:true,publishing:false,scheduling:true}]};
  assert.equal(computerState(state),state);
  for(const change of [{shared_library:false},{publishing:1},{scheduling:null}])assert.throws(()=>computerState({...state,computers:[{...state.computers[0],...change}]}));
  assert.throws(()=>computerState({...state,revision:'01'}));
  assert.throws(()=>computerState({...state,computers:[...state.computers,...state.computers]}));
});
