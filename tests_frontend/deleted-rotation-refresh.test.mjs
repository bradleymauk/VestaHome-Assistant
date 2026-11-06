import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {refreshFixture,refreshId,withRefreshClock} from './rotation-refresh-fixture.mjs';
import {DeletedRotations} from '../custom_components/vestahome/frontend/deleted-rotations.js';

async function fixture(action){return withRecordDom(()=>withRefreshClock(async()=>{
  const base=await refreshFixture({active:false}),{panel,client,root,state,editor}=base;panel.view='deleted';
  const sidebar=recordNode('aside'),rail=panel.library.querySelector('[data-category-rail]'),content=recordNode(),footer=recordNode();sidebar.dataset.librarySidebar='';content.dataset.libraryContent='';footer.dataset.libraryFooterActions='';sidebar.append(rail);panel.library.append(sidebar,content,footer);
  const identity=refreshId(80),entry={id:identity,name:'Deleted',revision:'3',category_id:root,trashed:true,can_edit:true,deleted_utc:'2026-11-04T12:00:00Z'},definition=editor.definition(),original=client.hass;
  client.connect({...original,async callWS(frame){
    if(frame.action==='request'){const request=JSON.parse(frame.payload);let result;
      if(request.op==='deleted_originals')result={generation:state.generation,entries:[]};
      else if(request.op==='rotation_items'&&request.trashed)result={format:1,generation:state.generation,entries:[entry],next:null};
      else if(request.op==='rotation_get'&&request.identity===identity){if(state.retireDeleted)state.revision='8';result={...entry,definition};}
      if(result!==undefined){state.requests.push(request);return {payload:JSON.stringify({version:2,result})};}
    }
    return original.callWS(frame);
  }});
  panel.deletedRotations=new DeletedRotations(panel);const before=editor.draftSnapshot();
  try{await action({...base,identity,before});}finally{panel.policyWatch?.cancel();}
}));}

test('The actual Library refresh stages Deleted first-batch previews under its collection/policy proof and retains the inactive draft',()=>fixture(async({panel,editor,state,identity,before})=>{
  await panel.items(null,()=>{});assert.equal(panel.deletedRotations.scope.generation,'2');assert.equal(panel.deletedRotations.payloads.has(identity),true);assert.equal(panel.pageScope.authority.policy_revision,'7');assert.equal(editor.draftSnapshot(),before);assert.equal(state.requests.some(row=>['prepare','execute'].includes(row.op)),false);
}));

test('Authority changes while Deleted payloads are staged cannot reveal rows or leave prior draft captures',()=>fixture(async({panel,state,editor})=>{
  state.retireDeleted=true;await assert.rejects(panel.items(null,()=>{}),{code:'connected_unauthorized'});assert.equal(panel.deletedRotations.scope,null);assert.equal(panel.deletedRotations.rows.size,0);assert.equal(panel.deletedRotations.payloads.size,0);assert.equal(editor.entries.length,0);assert.equal(panel.pageScope,null);
}));
