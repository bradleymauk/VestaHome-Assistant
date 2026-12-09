import test from 'node:test';
import assert from 'node:assert/strict';
import {boardCategoryProjection,rotationCategoryProjection} from '../../custom_components/vestahome/frontend/category-delta.js';

const scope={collection:'collection',policyRevision:'7',generation:'9'};
const receipt=(fields,{affected=null,references=[]}={})=>({status:'committed',generation:'10',affected,references,
  delta:{format:1,collection:'collection',base_generation:'9',generation:'10',policy_revision:'7',entries:[],category_order:null,...fields}});

test('Board rename verifies receipt identity, revision and order while preserving counts',()=>{
  const categories=[{id:'first',name:'First',revision:'3',active_count:'9'},{id:'saved',name:'Saved',revision:'1'}];
  const args={identity:'first',revision:'3',name:'Renamed'};
  const valid=receipt({category:{id:'first',name:'Renamed',revision:'4',position:0}},{references:[{id:'first',revision:'4'}]});
  assert.deepEqual(boardCategoryProjection(valid,scope,categories,'rename_category',args),[{...categories[0],name:'Renamed',revision:'4'},categories[1]]);
  assert.equal(boardCategoryProjection({...valid,delta:{...valid.delta,category:{...valid.delta.category,position:1}}},scope,categories,'rename_category',args),null);
  assert.equal(boardCategoryProjection(valid,{...scope,policyRevision:'8'},categories,'rename_category',args),null);
});

test('Board reorder verifies the complete receipt order matches the submitted permutation',()=>{
  const categories=[{id:'first'},{id:'second'},{id:'saved'}],ids=['second','first','saved'];
  assert.deepEqual(boardCategoryProjection(receipt({category_order:ids}),scope,categories,'reorder_categories',{identities:ids}),[categories[1],categories[0],categories[2]]);
  assert.equal(boardCategoryProjection(receipt({category_order:['second','second','saved']}),scope,categories,'reorder_categories',{identities:ids}),null);
});

test('Rotation rename and removal verify exact folder and member revisions with a complete tree',()=>{
  const categories=[{id:'root',parent:null,revision:'1',name:'Rotations'},{id:'folder',parent:'root',revision:'2',name:'Folder'},{id:'child',parent:'folder',revision:'3',name:'Child'}];
  const items=[{id:'rotation',category_id:'folder',revision:'4'}],rename={identity:'folder',revision:'2',name:'Renamed',parent:'root'};
  const scopeArgs=[scope,categories,items],revised={id:'folder',parent:'root',revision:'3',name:'Renamed'};
  assert.deepEqual(rotationCategoryProjection(receipt({rotation_category:revised},{affected:'1'}),...scopeArgs,'rotation_update_category',rename).categories,[categories[0],revised,categories[2]]);
  const remove={identity:'folder',revision:'2'};
  const result=rotationCategoryProjection(receipt({rotation_category_counts:{folders:1,rotations:1}},{affected:'1'}),...scopeArgs,'rotation_delete_category',remove);
  assert.deepEqual(result.categories,[categories[0],{...categories[2],parent:'root',revision:'4'}]);
  assert.deepEqual(result.items,[{...items[0],category_id:'root',revision:'5'}]);
  assert.equal(rotationCategoryProjection(receipt({rotation_category_counts:{folders:1,rotations:2}},{affected:'1'}),...scopeArgs,'rotation_delete_category',remove),null);
});
