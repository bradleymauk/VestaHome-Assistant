import test from 'node:test';
import assert from 'node:assert/strict';
import {sortLibraryRotationRecords} from '../../custom_components/vestahome/frontend/library-record-rotation-reader.js';

test('Saved and Deleted chronology preserve submillisecond precision, UTC-equivalent ties and undated-last identity order',()=>{
  for(const deleted of [false,true]){
    const field=deleted?'deleted_utc':'created_utc',rows=[
      {id:'b',[field]:'2026-11-24T10:00:00.1234560Z'},
      {id:'c',[field]:'2026-11-24T10:00:00.1234567Z'},
      {id:'a',[field]:'2026-11-24T11:00:00.1234560+01:00'},
      {id:'d',[field]:null},
      {id:'e',[field]:'1969-12-31T23:59:59.9999999Z'},
    ];
    assert.deepEqual(sortLibraryRotationRecords(rows,deleted).map(row=>row.id),['c','a','b','e','d']);
  }
});
