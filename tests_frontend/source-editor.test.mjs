import test from 'node:test';
import assert from 'node:assert/strict';
import {sourcePosition} from '../custom_components/vestahome/frontend/source-editor.js';

test('source caret coordinates retain one-based logical lines and columns',()=>{
  assert.deepEqual(sourcePosition('',0),{line:1,column:1});
  assert.deepEqual(sourcePosition('HELLO\nHOME',10),{line:2,column:5});
  assert.deepEqual(sourcePosition('A\n',2),{line:2,column:1});
  assert.deepEqual(sourcePosition('A',100),{line:1,column:2});
  assert.deepEqual(sourcePosition('A',-1),{line:1,column:1});
});
