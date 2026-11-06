import test from 'node:test';
import assert from 'node:assert/strict';
import {authorBadge} from '../custom_components/vestahome/frontend/author-badge.js';
test('Known authors use a filled initial; unknown retains V with no tooltip',()=>{
  const previous=globalThis.document;
  globalThis.document={createElement:()=>({children:[],attributes:{},setAttribute(name,value){this.attributes[name]=value;},append(...children){this.children.push(...children);}})};
  try{
    const unknown=authorBadge(null,{date:'2026-10-27T12:00:00Z'});
    assert.equal(unknown.textContent,'V');assert.match(unknown.className,/author-unknown/);assert.equal(unknown.title,undefined);assert.equal(unknown.children.length,0);
    const known=authorBadge('VestaHome Assistant',{date:'2026-10-27T12:00:00Z'});
    assert.equal(known.textContent,'V');assert.doesNotMatch(known.className,/author-unknown/);
    assert.equal(known.children[0].attributes.role,'tooltip');assert.equal(known.children[0].children[0].textContent,'V');assert.match(known.children[0].children[1].textContent,/2026/);
    assert.doesNotMatch(known.children[0].children[1].textContent,/\d:\d|T12|UTC|GMT/);
    assert.equal(known.attributes['aria-label'],'VestaHome Assistant');
    const datedUnknown=authorBadge(null,{date:'2026-10-27T12:00:00Z',dateForUnknown:true});
    assert.match(datedUnknown.className,/author-unknown/);assert.equal(datedUnknown.attributes['aria-label'],'Unknown author');assert.match(datedUnknown.children[0].children[1].textContent,/2026/);assert.doesNotMatch(datedUnknown.children[0].children[1].textContent,/\d:\d/);
    const simple=authorBadge('VestaHome Assistant');assert.equal(simple.title,undefined);assert.equal(simple.children[0].attributes.role,'tooltip');assert.equal(simple.children[0].children[1].textContent,'VestaHome Assistant');
  }finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}
});
