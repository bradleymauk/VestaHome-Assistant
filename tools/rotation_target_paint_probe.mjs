import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
import {readFileSync} from 'node:fs';
import {RotationTargetPreview} from '../custom_components/vestahome/frontend/rotation-target-preview.js';
import {renderBoard} from '../custom_components/vestahome/frontend/board-renderer.js';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
import {recordNode,withRecordDom} from '../tests/frontend/record-test-dom.mjs';

if(process.version!=='v'+readFileSync(new URL('../.node-version',import.meta.url),'utf8').trim())throw Error('Use the pinned Node runtime.');
const samples=[];
for(let sample=0;sample<11;sample++)await withRecordDom(async document=>{
  let created=0,paints=0;
  const create=document.createElement;document.createElement=tag=>{created++;return create(tag);};
  const library=recordNode('dialog');library.open=true;
  const label=recordNode('label'),target=recordNode('select');target.append(new Option('Playground','shared'));target.value='shared';label.append(target);library.append(label);
  const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
  const workspace={isConnected:true,entryId:'native',specialBit:'Heart',values:new Set(['Blank','P']),capabilities:{boards:[{entry_id:'native',shared_board:'shared',name:'Playground'}]},session:{entryId:'native',ready:true,state:{current:message,stale:false}}};
  const owner={library,workspace,metadata:{display:{Blank:'',P:'P'}},renderer:(...args)=>{paints++;renderBoard(...args);},board:LibraryPanel.prototype.board};
  const editor={active:true,target,owner},preview=new RotationTargetPreview(editor);preview.update();
  const initial=preview.preview.children[0];created=paints=0;const start=performance.now();
  for(let i=0;i<30;i++)preview.update();
  if(sample)samples.push({ms:performance.now()-start,created,paints,retained:preview.preview.children[0]===initial});
  assert.equal(preview.preview.children.length,132);assert.equal(preview.dot.dataset.state,'connected');
});
const median=key=>samples.map(row=>row[key]).toSorted((a,b)=>a-b)[5];
process.stdout.write(JSON.stringify({boundary:'Production RotationTargetPreview, LibraryPanel.board and renderBoard; synthetic DOM/session, thirty unchanged control passes. No HA or browser layout latency.',samples:10,board_and_initial_paints:median('paints'),created_cells:median('created'),retained_first_cell:samples[0].retained,median_ms:+median('ms').toFixed(3)},null,2)+'\n');
