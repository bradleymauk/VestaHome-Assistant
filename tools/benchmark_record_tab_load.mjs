// Offline production-path projection benchmark. No credentials/origin/data paths.
import {withRecordDom} from '../tests/frontend/record-test-dom.mjs';
import {recordTabLoadFixture} from '../tests/frontend/record-tab-load-fixture.mjs';
import '../tests/frontend/isolation.mjs';

for(const size of [32,129,500])for(const saved of [false,true])for(const mode of ['eager','deferred'])await withRecordDom(async document=>{
  const create=document.createElement;let created=0;document.createElement=tag=>{created++;return create(tag);};
  try{
    const f=await recordTabLoadFixture(document,{count:size,saved});created=0;
    f.state.hook=async request=>{if(['rotation_items','rotation_categories'].includes(request.op))await new Promise(resolve=>setTimeout(resolve,25));};
    const start=performance.now();if(mode==='eager')await f.initialize();else await f.admit();
    console.log(JSON.stringify({size,view:saved?'Saved':'Deleted',mode,elapsedMs:performance.now()-start,injectedMetadataWireMs:25,requests:f.state.requests.map(request=>request.op),created,rotationRows:f.view.rows.size,executions:f.state.executions}));
  }finally{document.createElement=create;}
});
