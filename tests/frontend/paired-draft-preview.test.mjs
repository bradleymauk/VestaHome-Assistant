import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {applicationPreviewTimeline,boardTransitionOptions,Draft} from '../../custom_components/vestahome/frontend/editor.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {LibraryClient} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryBoardPresentation} from '../../custom_components/vestahome/frontend/library-board-presentation.js';
import {LibraryCategoryRail} from '../../custom_components/vestahome/frontend/library-category-rail.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

const collection='11111111-1111-4111-8111-111111111111';
const category='22222222-2222-4222-8222-222222222222';
const id='33333333-3333-4333-8333-333333333333';
const vectors=JSON.parse(readFileSync(new URL('../../contracts/spec/test-vectors/animation-v1.json',import.meta.url),'utf8'));
const flapOrder=['A',...vectors.bits.find(row=>row.source==='Violet'&&row.target==='Blue').expected.slice(1),'Violet'];

for(const product of ['Flagship','Note'])test(`A verified ${product} Library frame supplies the admitted transition preview`,()=>withRecordDom(async()=>{
  const draft=new Draft({},product),values=new Set(['Blank','A','Red','Heart']);
  const bits=Array.from({length:draft.rows},()=>Array(draft.columns).fill('Blank'));
  bits[0][0]='A';bits.at(-1)[draft.columns-1]=product==='Note'?'Heart':'Red';
  const message={version:1,rows:draft.rows,columns:draft.columns,bits};
  const entry={id,category_id:category,revision:'1',trashed:false,is_original:false,device_type:product,message};
  const root=recordNode(),nodes=new Map();
  root.querySelector=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  const transport={get:async key=>{assert.equal(key,id);return entry;},
    ownedPolicy:async()=>({collection,generation:'1',policy_revision:'1'})};

  if(product==='Note'){
    const library=new LibraryBoardPresentation(),rail=new LibraryCategoryRail({host:recordNode()});
    library.bindTypedRecords(root,new LibraryClient(values,product),{},category,rail);
    rail.activate(library.railSource);
    Object.assign(library.client,transport);
    library.previewRecord=entry;
    library.rowBindings=new Map([[id,{row:recordNode(),record:entry,epoch:library.epoch}]]);
    library.selected=new Set([id]);
    library.reviewPage={collection,generation:'1',revision:'1'};
    library.load=frame=>draft.load(frame,values);
    await library.loadSelected();
  }else{
    const library=Object.create(LibraryPanel.prototype);
    Object.assign(library,{library:root,selected:entry,view:'boards',client:transport,
      pageScope:{category_id:category,generation:'1',authority:{collection,policy_revision:'1'}},
      workspace:{draft,values,edit:action=>action()},run:(_dialog,action)=>action(()=>{})});
    await library.loadSelected();
  }

  const target=bits.flat(),source=Array(target.length).fill('Blank');
  assert.deepEqual(draft.cells,target);
  const options=boardTransitionOptions('reverse-column',2,40,product);
  const frames=applicationPreviewTimeline(source,draft.cells,flapOrder,'Black',options,4,false,product);
  assert.deepEqual(frames[0].changes,[[target.length-1,target.at(-1)]]);
  assert.deepEqual(frames.at(-1).changes,[[0,'A']]);
  assert.deepEqual(draft.cells,target);
}));
