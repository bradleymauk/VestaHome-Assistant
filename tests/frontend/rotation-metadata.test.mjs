import test from 'node:test';
import assert from 'node:assert/strict';
import {rotationMetadataPages,rotationCategoryOptions} from '../../custom_components/vestahome/frontend/rotation-metadata.js';
const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
const collection=id(999),scope='rotations';
test('Only the category tree may drain its metadata pages',async()=>{
  const rows=Array.from({length:257},(_,i)=>({id:id(i+1)}));let calls=0,checks=0;
  const result=await rotationMetadataPages(async(op,args)=>{
    assert.equal(op,'rotation_categories');assert.equal(args.limit,100);calls++;
    const start=args.cursor?rows.findIndex(row=>row.id===args.cursor.last)+1:0;
    const entries=rows.slice(start,start+100);
    return {format:1,generation:'7',entries,next:start+100<rows.length?{collection,scope,generation:'7',last:entries.at(-1).id}:null};
  },()=>checks++,'rotation_categories');
  assert.equal(result.entries.length,257);assert.equal(calls,3);assert.equal(checks,6);
  await assert.rejects(rotationMetadataPages(()=>assert.fail('No unbounded item reader'),()=>{},'rotation_items'),{code:'invalid_library_request'});
});
test('Rotation metadata refuses changed generations, repeated cursors and cancelled views',async()=>{
  let calls=0;
  await assert.rejects(rotationMetadataPages(async()=>({format:1,generation:String(++calls),entries:[{id:id(calls)}],next:{collection,scope,generation:String(calls),last:id(calls)}}),()=>{},'rotation_categories'));
  await assert.rejects(rotationMetadataPages(async()=>({format:1,generation:'1',entries:[{id:id(1)}],next:{collection,scope,generation:'1',last:id(1)}}),()=>{},'rotation_categories'));
  await assert.rejects(rotationMetadataPages(()=>assert.fail('Invalidated view issued a read'),()=>{throw Error('closed');},'rotation_categories'),/closed/);
});
test('Rotation category paths include all ancestors and reject broken or cyclic trees',()=>{
  const rows=[{id:id(1),name:'Rotations',parent:null},{id:id(2),name:'Family',parent:id(1)},{id:id(3),name:'Birthdays',parent:id(2)}];
  assert.equal(rotationCategoryOptions(rows).find(row=>row.id===id(3)).label,'Saved / Family / Birthdays');
  assert.equal(rows[0].name,'Rotations','Presentation must not rename protocol metadata');
  assert.throws(()=>rotationCategoryOptions(rows.slice(1)));
  assert.throws(()=>rotationCategoryOptions([{...rows[0],parent:id(3)},...rows.slice(1)]));
});
