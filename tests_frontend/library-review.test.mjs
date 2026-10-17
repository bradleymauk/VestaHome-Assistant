import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { ReviewNames, ReviewLibrary } from '../custom_components/vestahome/frontend/library-review.js';
import { Draft } from '../custom_components/vestahome/frontend/editor.js';

const rules=JSON.parse(readFileSync(new URL('../contracts/spec/library-naming-v1.json',import.meta.url),'utf8'));
const identities=JSON.parse(readFileSync(new URL('../contracts/spec/library-identities-v1.json',import.meta.url),'utf8'));
const metadata={library_names:{...rules,...identities},logical_values:['Blank','A','Red']};
const blank=()=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))});

test('demo drag sorting and moves preserve payloads, identities and protected category order',()=>{
  const model=new ReviewLibrary(metadata),category=model.category('Birthday'),other=model.category('Events');
  const first=model.create('First',model.savedId,blank()),second=model.create('Second',model.savedId,blank()),third=model.create('Third',model.savedId,blank());
  model.reorder('item',first.id,first.revision,third.id,false,model.generation);
  assert.deepEqual(model.list().map(item=>item.name),['First','Third','Second']);
  assert.deepEqual(model.get(first.id,first.revision+1).message,first.message);
  const generation=model.generation;assert.throws(()=>model.reorder('item',first.id,first.revision+1,second.id,true,generation-1),/stale_revision/);assert.equal(model.generation,generation);
  const moved=model.move(first.id,first.revision+1,category.id);assert.equal(moved.id,first.id);assert.deepEqual(moved.message,first.message);
  model.reorder('category',other.id,null,category.id,false,model.generation);assert.deepEqual(model.categories.map(item=>item.name),['Events','Birthday','Saved']);
  assert.throws(()=>model.reorder('category',model.savedId,null,category.id,false,model.generation),/protected_category/);
});

test('demo new-category move validates source/name before creating either visible change',()=>{
  const model=new ReviewLibrary(metadata),first=model.create('First',model.savedId,blank()),before=structuredClone(model.categories),generation=model.generation;
  for(const [revision,name] of [[99,'Events'],[first.revision,'saved'],[first.revision,'  ']]){assert.throws(()=>model.moveNew(first.id,revision,name));assert.deepEqual(model.categories,before);assert.equal(model.generation,generation);}
  const result=model.moveNew(first.id,first.revision,' Events ');assert.equal(model.generation,generation+1);assert.equal(result.category.name,'Events');assert.equal(result.item.id,first.id);assert.equal(result.item.categoryId,result.category.id);assert.deepEqual(result.item.message,first.message);
});

test('review name checks independently consume shared Unicode and length vectors',()=>{
  const names=new ReviewNames(rules),vectors=JSON.parse(readFileSync(new URL('../contracts/spec/test-vectors/library-naming-v1.json',import.meta.url),'utf8'));
  for(const item of vectors.normalization){if(item.valid){assert.equal(names.normalize(item.input),item.normalized);assert.equal(names.key(item.input),item.comparisonKey);}else assert.throws(()=>names.normalize(item.input));}
  for(const item of vectors.comparisons)assert.equal(names.key(item.left)===names.key(item.right),item.equal);
  for(const input of [null,1,'\ud800','\udc00'])assert.throws(()=>names.normalize(input));
});

test('synthetic adapter demonstrates cross-category collision, recoverable overwrite and stale revision fences',()=>{
  const model=new ReviewLibrary(metadata),category=model.category(' Birthday '),message=blank();message.bits[0][0]='Red';
  const item=model.create(' Candle ',category.id,message);message.bits[0][0]='Blank';assert.equal(model.list()[0].message.bits[0][0],'Red');
  assert.throws(()=>model.create('CANDLE',model.savedId,blank()),/duplicate_name/);
  const replacement=model.overwrite(item.id,item.revision,blank());assert.equal(replacement.id,item.id);assert.equal(replacement.categoryId,category.id);
  const backup=model.list(true)[0];assert.equal(backup.message.bits[0][0],'Red');assert.notEqual(backup.id,item.id);
  assert.throws(()=>model.overwrite(item.id,item.revision,blank()),/stale_revision/);
  const restored=model.restore(backup.id,backup.revision);assert.equal(restored.name,'Candle (restored 1)');
  const deleted=model.delete(restored.id,restored.revision);model.purge(deleted.id,deleted.revision);assert.throws(()=>model.restore(deleted.id,deleted.revision),/stale_revision/);
  assert.equal(model.list().length,1);
});

test('shared recovery cases independently exercise the browser adapter restore path',()=>{
  const vectors=JSON.parse(readFileSync(new URL('../contracts/spec/test-vectors/library-recovery-v1.json',import.meta.url),'utf8'));
  const expand=parts=>parts.map(([text,count])=>text.repeat(count)).join('');
  for(const item of vectors.cases){
    const model=new ReviewLibrary(metadata),category=model.category('Original category');
    const original=model.create(expand(item.name),category.id,blank()),deleted=model.delete(original.id,original.revision);
    const occupied=item.occupied.map(parts=>model.create(expand(parts),model.savedId,blank()));
    const restored=model.restore(original.id,deleted.revision);
    assert.equal(restored.name,expand(item.expected),item.id);assert.equal(restored.id,original.id);
    assert.equal(restored.categoryId,category.id);assert.deepEqual(restored.message,original.message);
    assert.equal(model.names.normalize(restored.name),restored.name);
    for(const prior of occupied)assert.deepEqual(model.get(prior.id,prior.revision),prior);
  }
});

test('loading a complete logical Library item is defensive, undoable and rejects malformed input atomically',()=>{
  const draft=new Draft({a:'A'});draft.write('a');const before=draft.snapshot(),message=blank();message.bits[2][4]='Red';
  draft.load(message,new Set(metadata.logical_values));message.bits[2][4]='A';assert.equal(draft.cells[48],'Red');assert.equal(draft.caret,0);
  draft.history();assert.deepEqual(draft.snapshot(),before);draft.history(true);assert.equal(draft.cells[48],'Red');
  const loaded=draft.snapshot();assert.throws(()=>draft.load({bits:[[1]]},new Set(metadata.logical_values)));assert.deepEqual(draft.snapshot(),loaded);
  const steps=draft.undoStack.length;draft.load(draft.message(),new Set(metadata.logical_values));assert.equal(draft.undoStack.length,steps);
});
