import test from 'node:test';
import assert from 'node:assert/strict';
import {specialBitChoices,choiceField} from '../../custom_components/vestahome/frontend/special-bit.js';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';

test('Bit choices retain literal Heart and Degree previews and red Heart on either finish',()=>{
  const original=globalThis.document;
  globalThis.document={createElement:tag=>({tag,children:[],dataset:{},setAttribute(key,value){this[key]=value;},append(...children){this.children.push(...children);}})};
  try{
    let selection;const choices=specialBitChoices('Heart',value=>selection=value,'White');
    assert.equal(choices.dataset.finish,'White');
    const field=choiceField('Bit',choices);assert.equal(field.tag,'div');assert.equal(field.role,'group');assert.equal(field['aria-label'],'Bit');assert.equal(field.children[1],choices);
    assert.deepEqual(choices.children.map(button=>button.children[0].textContent),['♥','°']);
    assert.equal(choices.children[0].children[0].dataset.color,'Heart');
    choices.children[1].onclick();assert.equal(selection,'Degree');assert.equal(choices.children[1]['aria-pressed'],'true');
    assert.match(styles,/\.cell\[data-color="Heart"\],:host\(\[finish="White"\]\) \.cell\[data-color="Heart"\] \{ color:#c83034;/);
  }finally{if(original===undefined)delete globalThis.document;else globalThis.document=original;}
});
