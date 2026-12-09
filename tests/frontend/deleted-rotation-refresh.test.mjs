import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {refreshFixture,refreshId,withRefreshClock} from './rotation-refresh-fixture.mjs';
import {LibraryRecordRotations} from '../../custom_components/vestahome/frontend/library-record-rotations.js';

async function fixture(action){return withRecordDom(()=>withRefreshClock(async()=>{
  const base=await refreshFixture({active:false}),{panel,client,root,state,editor}=base;panel.view='deleted';
  const sidebar=recordNode('aside'),rail=panel.library.querySelector('[data-category-rail]'),content=recordNode(),footer=recordNode(),tab=recordNode('button');sidebar.dataset.librarySidebar='';content.dataset.libraryContent='';footer.dataset.libraryFooterActions='';tab.dataset.view='deleted';sidebar.append(rail);panel.library.append(sidebar,content,footer,tab);
  const identity=refreshId(80),entry={id:identity,name:'Deleted',revision:'3',category_id:root,trashed:true,can_edit:true,deleted_utc:'2026-11-04T12:00:00Z'},definition=editor.definition(),original=client.hass;
  client.connect({...original,async callWS(frame){
    if(frame.action==='request'){const request=JSON.parse(frame.payload);let result;
      if(request.op==='deleted_originals')result={generation:state.generation,entries:[]};
      else if(request.op==='rotation_items'&&request.trashed){
        result={format:1,generation:state.generation,entries:[entry],next:null};
        if(request.observation_policy_revision!==undefined){
          result.observation_policy_revision=state.revision;
          result.categories={format:1,generation:state.generation,entries:[{id:root,name:'Rotations',revision:'1',parent:null}],next:null};
        }
      }
      else if(request.op==='rotation_get'&&request.identity===identity){if(state.retireDeleted)state.revision='8';result={...entry,definition};}
      if(result!==undefined){state.requests.push(request);return {payload:JSON.stringify({version:2,result})};}
    }
    return original.callWS(frame);
  }});
  const add=recordNode('button');add.dataset.addCategory='';sidebar.append(add);
  panel.recordRotations=new LibraryRecordRotations(panel);const before=editor.draftSnapshot();
  try{await action({...base,identity,before});}finally{panel.policyWatch?.cancel();}
}));}

test('The Library admits Deleted Boards before requesting any rotation definition and retains the inactive draft',()=>fixture(async({panel,editor,state,identity,before})=>{
  await panel.items(null,()=>{});assert.equal(panel.recordRotations.scope,null);assert.equal(panel.recordRotations.payloads.size,0);assert.equal(panel.pageScope.authority.policy_revision,'7');
  assert.equal(state.requests.filter(row=>row.op==='items'&&row.include_categories===true).length,1);
  assert.equal(state.requests.some(row=>row.op==='categories'),false);
  assert.equal(state.requests.some(row=>['rotation_items','rotation_categories'].includes(row.op)),false);
  assert.equal(state.requests.some(row=>row.op.startsWith('rotation_get')),false);
  await panel.recordRotations.selectSection('rotations');assert.equal(panel.recordRotations.payloads.has(identity),true);
  assert.equal(editor.draftSnapshot(),before);assert.equal(state.requests.some(row=>['prepare','execute'].includes(row.op)),false);
}));

test('Authority changes during Deleted preview loading retire the previously verified metadata and draft captures',()=>fixture(async({panel,state,editor})=>{
  panel.recordRotations.section='rotations';state.retireDeleted=true;await panel.items(null,()=>{});await panel.recordRotations.windowTask;
  assert.equal(panel.recordRotations.scope,null);assert.equal(panel.recordRotations.rows.size,0);assert.equal(panel.recordRotations.payloads.size,0);assert.equal(editor.entries.length,0);assert.equal(panel.pageScope,null);
}));

test('Deferred rotation expansion can verify a newer generation while the hidden Board page stays in place',()=>fixture(async({panel,state,identity})=>{
  await panel.items(null,()=>{});state.generation='3';
  await panel.recordRotations.selectSection('rotations');
  assert.equal(panel.pageScope?.generation,'2');assert.equal(panel.recordRotations.scope?.generation,'3');assert.equal(panel.recordRotations.payloads.has(identity),true);
  assert.equal(panel.library.querySelector('[data-error]').textContent,'');assert.equal(state.requests.some(row=>['prepare','execute'].includes(row.op)),false);
}));
