import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {catalogBoardName,catalogCategoryName} from '../../custom_components/vestahome/frontend/catalog-display-text.js';
import {libraryCategoryRows} from '../../custom_components/vestahome/frontend/library-category-rail.js';
const catalog=JSON.parse(readFileSync(new URL('../../custom_components/vestahome/graphic-catalog-v1.json',import.meta.url),'utf8'));

test('catalog display resources cover every identity without altering logical names or user rows',()=>{
  for(const asset of catalog.assets){
    const row={...asset,is_original:true},before=structuredClone(row);
    assert.equal(catalogBoardName(row),asset.presetKey==='FullColorSolid'?'Color Field':asset.name);
    assert.deepEqual(row,before);
    assert.equal(catalogBoardName({...row,name:'User label',is_original:false}),'User label');
    assert.equal(catalogBoardName({...row,id:'unrecognized',name:'Unrecognized'}),'Unrecognized');
  }
});
test('catalog category text preserves renamed and unrelated categories in the actual rail',()=>{
  for(const category of catalog.categories){
    assert.equal(catalogCategoryName(category),category.name);
    assert.equal(catalogCategoryName({...category,name:'Renamed'}),'Renamed');
    assert.equal(catalogCategoryName({...category,id:'unrecognized'}),category.name);
    const rows=libraryCategoryRows({entries:[{...category,active_count:1}],counts:{active:1,saved_active:0}},null,'saved');
    assert.equal(rows[1].name,category.name);
    assert.equal(rows[1].id,category.id);
  }
});
