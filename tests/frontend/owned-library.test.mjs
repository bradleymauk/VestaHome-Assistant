import test from 'node:test';
import {observationConnection,observe} from './rotation-refresh-fixture.mjs';
import assert from 'node:assert/strict';
import {LibraryClient,ownedLibraryRead} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

const id='11111111-1111-4111-8111-111111111111';
const entry={id,name:'Public board',revision:'1',category_id:id,is_original:false,ownership:{owner_group:null,creator_computer:null,private:false,lineage:id}};

test('Merged Saved and Deleted pages preserve seven-digit timestamps and still reject malformed dates',async()=>{
  for(const trashed of [false,true]){
    let row={...entry,category_name:'Saved',captured_utc:'2026-11-05T12:00:00.0000000Z',...(trashed?{deleted_utc:'2026-11-06T12:00:00.1234567Z'}:{})};
    const {client}=fixture(()=>({version:2,result:{generation:'1',entries:[row],next_cursor:null}}));await client.status();
    const options={trashed,include_details:true,...(!trashed?{users_only:true}:{})};
    assert.equal((await client.page('page_items',options)).entries[0].captured_utc,row.captured_utc);
    for(const stamp of ['2026-02-30T12:00:00.1234567Z','2026-11-06T12:00:00.123Z','2026-11-06T12:00:00.12345678Z']){
      row={...row,[trashed?'deleted_utc':'captured_utc']:stamp};await assert.rejects(client.page('page_items',options),{code:'invalid_library_response'});
    }
  }
});
function fixture(handler){
  const calls=[],client=new LibraryClient(new Set(['Blank']));
  client.connect({connection:{connected:true},async callWS(message){calls.push(message);if(message.action!=='request')return {state:'ready',error:null,catalog:true,connected:true};return {payload:JSON.stringify(await handler(JSON.parse(message.payload)))};}});
  return {client,calls};
}

test('Owned reads opt into projected v2 pages and block legacy wire writes before sending',async()=>{
  const {client,calls}=fixture(()=>({version:2,result:{generation:'1',entries:[entry],next_cursor:null}}));
  await client.status();assert.equal(client.owned,true);
  assert.equal((await client.page('page_items')).entries[0].name,'Public board');
  assert.deepEqual(JSON.parse(calls[1].payload),{version:2,op:'items',presentation:true,users_only:false});
  await assert.rejects(client.transport('request',{op:'prepare',command:'set_privacy',arguments:{identity:id,revision:'1',private:true}}),{code:'owned_read_only'});
  assert.equal(calls.length,2);assert.equal(client.pending,null);
  assert.deepEqual(ownedLibraryRead({op:'get_original',identity:id}),{version:2,op:'get',identity:id,presentation:true});
});

test('Controller projection rejects private or incomplete ownership and refuses a legacy downgrade',async()=>{
  for(const ownership of [{...entry.ownership,private:true},undefined]){
    const {client}=fixture(()=>({version:2,result:{generation:'1',entries:[{...entry,ownership}],next_cursor:null}}));
    await client.status();await assert.rejects(client.page('page_items'),{code:'invalid_library_response'});
  }
  const {client}=fixture(()=>({version:1,result:{}}));await client.status();
  await assert.rejects(client.transport('request',{op:'policy'}),{code:'invalid_library_response'});
  client.hass.callWS=async()=>({state:'ready',error:null,catalog:true});
  await assert.rejects(client.status(),{code:'invalid_library_response'});assert.equal(client.owned,false);
});

test('Owned policy changes erase visible rows previews hover and counts; late closed replies cannot touch the view',async()=>{
    for(const mode of ['changed','failed','closed']){
      const events=[],nodes=new Map(),connection=observationConnection();
      let finish,started;const reply=new Promise(resolve=>{finish=resolve;}),reading=new Promise(resolve=>{started=resolve;});
      const panel=Object.create(LibraryPanel.prototype);
      Object.assign(panel,{epoch:1,librarySession:1,pageScope:{generation:'1'},pageEntries:[entry],categoryPage:{counts:'old'},railReady:true,galleryReady:true,working:false,
        workspace:{isConnected:true,_hass:{connection},capabilities:{observation_version:1}},
        client:{owned:true,busy:false,ownedPolicy:mode==='failed'?async()=>{started();throw Error('revoked');}:()=>{started();return reply;}},
        library:{open:true,dataset:{libraryLoading:'true'},removeAttribute(name){events.push(name);},querySelector(selector){if(!nodes.has(selector))nodes.set(selector,{replaceChildren(){events.push(selector);}});return nodes.get(selector);}},
        cancelLibraryHover:()=>events.push('hover'),hoverTitle:{replaceChildren:()=>events.push('hover-name')},clearInlineLibraryPreview:()=>events.push('inline'),clearSelection:()=>events.push('selection'),buttons:()=>events.push('buttons')});
      panel.watchOwnedLibrary();const task=observe(panel);await reading;
      if(mode==='closed')panel.library.open=false;
      finish({generation:'2'});await task;
      if(mode==='closed'){assert.deepEqual(events,[]);assert.equal(panel.pageEntries.length,1);}
      else{assert.equal(panel.pageScope,null);assert.equal(panel.categoryPage,null);assert.deepEqual(panel.pageEntries,[]);assert.ok(events.includes('hover-name'));assert.ok(events.includes('[data-items]'));assert.equal(panel.galleryReady,false);assert.equal(panel.library.dataset.libraryLoading,'false');assert.ok(events.includes('aria-busy'));}
      panel.policyWatch.cancel();
    }
});
