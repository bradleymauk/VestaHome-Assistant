import test from 'node:test';
import assert from 'node:assert/strict';
import {LibraryClient} from '../../custom_components/vestahome/frontend/library-client.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationTargetPreview} from '../../custom_components/vestahome/frontend/rotation-target-preview.js';
import {CAPTURED_BOARD_SOURCE_ID} from '../../custom_components/vestahome/frontend/rotation-blank-source.js';

const collection='10000000-1111-4111-8111-111111111111',board='20000000-1111-4111-8111-111111111111';
const permit='30000000-1111-4111-8111-111111111111',other='40000000-1111-4111-8111-111111111111';
function prepared({name,target,operation},active_run=null){
  return {collection,operation,target,permit,name:'Playground',zone:'UTC',rotation_name:name,
    quiet_blocked:false,active_run,fingerprint:'f'.repeat(64),state:'prepared',first_acknowledged:false};
}
function original(reference){return {...reference,state:'active',revision:'1',publisher:null,archived:false,acknowledged_slots:1};}

function fixture(storage=new Map()){
  globalThis.sessionStorage={getItem:key=>storage.get(key)??null,setItem:(key,v)=>storage.set(key,v),removeItem:key=>storage.delete(key)};
  let review;
  const calls=[],capture={id:'saved',revision:'7',name:'Saved name',available:true,definition:{entries:[{id:'saved-one'},{id:'saved-two'}]}},status={textContent:'',setAttribute(){}},editor=Object.assign(Object.create(RotationEditor.prototype),{owner:{working:false,workspace:{_hass:{user:{id:'alice'}}},pageScope:{authority:{collection}}},entries:[{id:'draft-one'}],target:{value:board},savedSelect:{value:capture.id},host:{querySelector:()=>status},browser:{current:row=>row===capture},
    async run(action){this.owner.working=true;try{await action(()=>{if(this.retired)throw Error('retired');});}finally{this.owner.working=false;}},sync(){},definition(){assert.fail('Saved publication consumed editable draft');},async discoverPending(){},async activateTarget(){return this.target.value;},
    async request(op,args){calls.push({op,args});if(op==='schedules')return {collection,targets:[{id:board}]};if(op==='rotation_publish_prepare')return review=prepared(args);if(op==='rotation_publish_execute')return {...review,state:'running',first_acknowledged:true};}});
  Object.assign(editor.owner.workspace,{entryId:'native',session:{entryId:'native',canSchedule:true},
    capabilities:{boards:[{entry_id:'native',shared_board:board}]}});
  editor.targetPreview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor});
  return {editor,capture,calls};
}

test('Saved-row Publish uses its name/definition through the existing prepare/execute owner without replacing the draft',async()=>{
  const {editor,capture,calls}=fixture(),draft=editor.entries;await editor.publish(capture);const prepare=calls.find(call=>call.op==='rotation_publish_prepare');assert.equal(prepare.args.name,'Saved name');assert.deepEqual(prepare.args.definition,capture.definition);assert.equal(editor.entries,draft);assert.equal(calls.filter(call=>call.op==='rotation_publish_execute').length,1);
});

test('Saved publication captures before awaits and override review previews the same captured occurrences',async()=>{
  const {editor,capture,calls}=fixture();let release,receipt;editor.request=async(op,args)=>{calls.push({op,args});if(op==='schedules'){await new Promise(resolve=>{release=resolve;});return {collection,targets:[{id:board}]};}if(op==='rotation_publish_prepare')return receipt=prepared(args,other);return {...receipt,state:'running',first_acknowledged:true};};let reviewed;editor.reviewPublication=async(_prepared,entries)=>{reviewed=entries;return true;};const pending=editor.publish(capture);for(let i=0;i<4;i++)await Promise.resolve();capture.name='Changed';capture.definition.entries=[];release();await pending;assert.equal(calls.find(call=>call.op==='rotation_publish_prepare').args.name,'Saved name');assert.deepEqual(reviewed,[{id:'saved-one'},{id:'saved-two'}]);
});

test('Uncertain saved publication retains its original and a second action cannot execute another publication',async()=>{
  const {editor,capture,calls}=fixture(),request=editor.request;editor.request=async(op,args)=>op==='rotation_publish_execute'?{...await request(op,args),state:'uncertain',first_acknowledged:false}:request(op,args);await editor.publish(capture);assert.ok(editor.pending);await editor.publish(capture);assert.equal(calls.filter(call=>call.op==='rotation_publish_execute').length,1);
});

test('The retained Rotation original follows the same HA user and collection across reconnects',async()=>{
  const {editor}=fixture();
  editor.owner.workspace._hass={user:{id:'alice'}};
  editor.owner.pageScope={authority:{collection:'collection'}};
  const retained={collection:'collection',target:'board',operation:'original'};
  editor.pending=retained;
  editor.owner.workspace._hass={user:{id:'bob'}};
  assert.equal(editor.pending,null);
  editor.owner.workspace._hass={user:{id:'alice'}};
  editor.owner.pageScope={authority:{collection:'other'}};
  assert.equal(editor.pending,null);
  editor.owner.pageScope={authority:{collection:'collection'}};
  assert.equal(editor.pending,retained);
});

test('Changing authority before Execute cancels review. A changed grant after dispatch keeps only the scoped hold',async()=>{
  for(const phase of ['review','dispatched']){
    const {editor,capture,calls}=fixture(),request=editor.request;
    const user=editor.owner.workspace._hass.user;
    const change=()=>{user.is_admin=false;};
    editor.reviewPublication=async()=>{change();return true;};
    editor.request=async(op,args)=>{
      const reply=await request(op,args);
      if(phase==='review'&&op==='rotation_publish_prepare')return {...reply,quiet_blocked:true};
      if(op==='rotation_publish_execute')change();
      return reply;
    };
    await assert.rejects(editor.publish(capture),{code:'library_session_changed'});
    assert.equal(calls.some(row=>row.op==='rotation_publish_execute'),phase==='dispatched');
    assert.equal(Boolean(editor.pending),phase==='dispatched');
  }
});

test('A retired or unavailable saved row cannot publish or schedule',async()=>{
  for(const mode of ['retired','unavailable']){const {editor,capture,calls}=fixture();if(mode==='retired')editor.browser.current=()=>false;else capture.available=false;await editor.publish(capture);await editor.schedule(capture);assert.deepEqual(calls,[]);}
});

test('Retiring a saved revision during publication review prevents execute',async()=>{
  const {editor,capture,calls}=fixture();
  const request=editor.request;
  editor.request=async(op,args)=>op==='rotation_publish_prepare'
    ?(calls.push({op,args}),prepared(args,other)):request(op,args);
  editor.reviewPublication=async()=>{capture.revision='8';return true;};
  await assert.rejects(editor.publish(capture),{code:'library_session_changed'});
  assert.equal(calls.find(({op})=>op==='rotation_publish_prepare').args.source_id,capture.id);
  assert.equal(calls.find(({op})=>op==='rotation_publish_prepare').args.revision,'7');
  assert.equal(calls.some(({op})=>op==='rotation_publish_execute'),false);
});

for(const product of ['Flagship','Note'])for(const saved of [true,false])
test(product+' '+(saved?'Saved':'draft')+' rejects malformed receipts and recovers only the exact original after reload',async()=>{
  for(const fault of ['prepare','empty','permit','operation','target','fingerprint','state','extra','lost','retired']){
    const store=new Map(),writes=[];
    const setup=()=>{
      const {editor,capture}=fixture(store);
      if(product==='Note'){
        editor.owner.noteLibraryOpener={};
        editor.owner.boardPresentation={pageScope:editor.owner.pageScope,client:{ownedPolicy:async()=>({collection})}};
        editor.target.value=VIRTUAL_NOTE_PLAYBACK_TARGET_ID;
      }
      editor.entries=capture.definition.entries;editor.definition=()=>capture.definition;
      editor.host.querySelector().value='Draft';
      const request=editor.request;
      editor.request=async(op,args)=>{
        const reply=await request(op,args);
        if(op==='schedules')return reply;
        writes.push(op);
        if(op==='rotation_publish_prepare')return fault==='prepare'?{...reply,operation:other}:reply;
        if(fault==='empty')return {};
        if(fault==='lost')throw Error('lost');
        if(fault==='retired'){editor.retired=true;return reply;}
        return {...reply,[fault]:fault==='fingerprint'?'a'.repeat(64):other};
      };
      return {editor,publish:()=>editor.publish(saved?capture:null)};
    };
    const first=setup();
    await assert.rejects(first.publish());
    const reference=first.editor.pending;
    assert.deepEqual(Object.keys(reference).sort(),['collection','operation','target']);
    assert.deepEqual(JSON.parse([...store.values()][0]),reference);
    const next=setup();
    await next.publish();
    assert.deepEqual(writes,fault==='prepare'?['rotation_publish_prepare']:['rotation_publish_prepare','rotation_publish_execute']);
    const reads=[];
    next.editor.request=async(op,args)=>{reads.push([op,args]);return original(reference);};
    await next.editor.original();
    assert.deepEqual(reads,[['rotation_publish_original',{operation:reference.operation}]]);
    assert.equal(next.editor.pending,null);assert.equal(store.size,0);
  }
});

test('Only verified definitive Rotate outcomes retire checkpoints, including reviewed cancellation and known-unsent requests',async()=>{
  for(const fault of ['unavailable','cancel','unsent','original','archived','publishing']){
    const {editor,capture,calls}=fixture(),request=editor.request;
    editor.request=async(op,args)=>{
      const reply=await request(op,args);
      if(op==='rotation_publish_prepare'&&fault==='cancel')return {...reply,quiet_blocked:true};
      if(op!=='rotation_publish_execute')return reply;
      if(fault==='unsent')throw Object.assign(Error('unsent'),{localUndispatched:true});
      return {...reply,state:'publishing',first_acknowledged:false};
    };
    editor.reviewPublication=async()=>false;
    if(fault==='unavailable')delete globalThis.sessionStorage;
    if(['unsent','unavailable'].includes(fault))await assert.rejects(editor.publish(capture));
    else await editor.publish(capture);
    if(['cancel','unavailable'].includes(fault))assert.ok(!calls.some(row=>row.op==='rotation_publish_execute'));
    if(['cancel','unavailable','unsent'].includes(fault)){assert.equal(editor.pending,null);continue;}
    const pending=editor.pending;assert.ok(pending);
    editor.request=async()=>fault==='archived'?{...original(pending),state:'completed',archived:true,acknowledged_slots:null}
      :fault==='publishing'?null:{...original(pending),operation:other};
    if(fault==='original')await assert.rejects(editor.original());else await editor.original();
    assert.equal(editor.pending,fault==='archived'?null:pending);
  }
});

for(const product of ['Note','Flagship'])test(`A direct ${product} uses captured draft and Current slots without activating a portable binding`,async()=>{
  const {editor}=fixture();
  const [rows,columns]=product==='Note'?[3,15]:[6,22];
  const frame={version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill('Blank'))};
  const target={entry_id:'native-'+product,product,publication_mode:'direct'};
  editor.entries=[];editor.active=true;editor.scheduleMode=true;editor.render=()=>{};
  editor.owner.noteLibraryOpener=product==='Note'?{}:null;editor.owner.boardPresentation={client:{}};
  const note={isDirectPhysical:true,scheduleReady:true,physicalTarget:target,
    draft:{message:()=>frame},snapshot:{visible:true,bits:frame.bits.flat()}};
  editor.owner.library={open:true};
  Object.assign(editor.owner.workspace,{notePlayground:note,entryId:target.entry_id,capabilities:{boards:[target]},
    values:new Set(['Blank']),draft:{message:()=>frame},session:{ready:true,canSchedule:true,entryId:target.entry_id,state:{current:frame}}});
  editor.target.value=target.entry_id;
  editor.targetPreview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor,updateVisual(){}});
  editor.targetPreview.update();
  Object.defineProperty(editor,'localDraftBlocked',{value:false});
  editor.definition=()=>({...product==='Note'?{version:2,product}:{version:1},frequency_minutes:5,duration_minutes:20,
    entries:editor.entries.map(({name,...row})=>row)});
  editor.addNativeBoard(false);editor.addNativeBoard(true);
  assert.deepEqual(editor.entries.map(row=>row.board),[CAPTURED_BOARD_SOURCE_ID,CAPTURED_BOARD_SOURCE_ID]);
  assert.notEqual(editor.entries[0].message,frame);
  assert.deepEqual(editor.entries[1].message,frame);
  if(product==='Note')note.snapshot={...note.snapshot};
  else editor.owner.workspace.session.state.current=structuredClone(frame);
  editor.addNativeBoard(true);
  assert.equal(editor.entries.length,2);
  editor.activateTarget=()=>assert.fail('Native Schedule attempted to activate portable execution');
  editor.layout={scheduleTiming:{local:{value:'2027-01-01T12:00',reportValidity:()=>true},repeat:{value:'once'}}};
  let captured;
  editor.owner.workspace.schedulePanel={async createRotationInline(definition,check){check();captured=definition;}};
  await editor.schedule();
  assert.equal(captured.target_id,target.entry_id);
  assert.equal(captured.message.definition.product??'Flagship',product);
  editor.owner.workspace.schedulePanel={async createRotationInline(_definition,check){
    if(product==='Note')target.visible=false;
    else editor.targetSelectionRevision=1;
    check();
  }};
  await assert.rejects(editor.schedule(),{code:'library_session_changed'});
});

test('Rotation publication mode changes the primary action label without opening Schedule',()=>{
  const controls=new Map();for(const key of ['[data-mode-now]','[data-mode-schedule]','[data-submit-rotation]'])controls.set(key,{attributes:{},setAttribute(name,value){this.attributes[name]=value;}});
  const {editor}=fixture();editor.host.querySelector=selector=>controls.get(selector);
  editor.setPublicationMode(true);assert.equal(editor.scheduleMode,true);assert.equal(controls.get('[data-submit-rotation]').textContent,'Schedule');assert.equal(controls.get('[data-mode-schedule]').attributes['aria-pressed'],'true');
  editor.setPublicationMode(false);assert.equal(controls.get('[data-submit-rotation]').textContent,'Publish');assert.equal(controls.get('[data-mode-now]').attributes['aria-pressed'],'true');
});

test('Inline rotation modes retain timing and fill the shared publication area without opening a dialog',()=>{
  const {editor}=fixture(),controls=new Map();
  for(const key of ['[data-mode-now]','[data-mode-schedule]','[data-submit-rotation]','[data-publication]'])controls.set(key,{dataset:{},setAttribute(){}});
  editor.host.querySelector=selector=>controls.get(selector);
  let syncs=0;const local={value:''};editor.layout={scheduleTiming:{local,calendar:{sync(){syncs++;}}},suggestedDate:()=> '2027-01-01T12:00'};
  editor.setPublicationMode(true);assert.equal(local.value,'2027-01-01T12:00');assert.equal(controls.get('[data-publication]').dataset.scheduleMode,'true');
  local.value='2027-01-02T12:00';editor.setPublicationMode(false);editor.setPublicationMode(true);
  assert.equal(local.value,'2027-01-02T12:00');assert.equal(syncs,3);
  editor.owner.working=true;editor.setPublicationMode(false);assert.equal(editor.scheduleMode,true);
});

test('Inline schedules retain the privacy of a saved Rotation, loaded draft or included Board',async()=>{
  for(const kind of ['saved','draft','occurrence','public']){
    const {editor,capture}=fixture();editor.scheduleMode=true;
    editor.layout={scheduleTiming:{local:{value:'2027-01-01T12:00',reportValidity:()=>true},repeat:{value:'once'}}};
    editor.entries=[{id:'first'},{id:'second'}];
    editor.definition=()=>({version:1,entries:editor.entries});
    capture.private=kind==='saved';
    editor.saved={private:kind==='draft'};
    editor.occurrencePresentation=new Map([['second',{private:kind==='occurrence'}]]);
    let sent;
    editor.owner.workspace.schedulePanel={async createRotationInline(_definition,valid,_feedback,_target,source,privacy){
      valid();sent={source,privacy};
    }};
    await editor.schedule(kind==='saved'?capture:null);
    assert.deepEqual(sent,{source:kind==='saved'?{identity:capture.id,revision:capture.revision}:null,privacy:kind!=='public'});
  }
});

test('Inline rotation schedule owns the captured draft and rejects changed draft, timing, mode, target or retired editor',async()=>{
  for(const mode of ['success','draft','date','repeat','mode','target','retired','panel','invalid']){
    const {editor}=fixture();editor.entries=[{id:'one'},{id:'two'}];editor.definition=()=>({version:1,entries:editor.entries});editor.scheduleMode=true;
    const local={value:'2027-01-01T12:00',reportValidity:()=>mode!=='invalid'},repeat={value:'weekly'};editor.layout={scheduleTiming:{local,repeat}};
    let calls=0,created;
    editor.owner.workspace.schedulePanel={async createRotationInline(definition,valid){
      if(mode==='draft')editor.entries.push({id:'three'});if(mode==='date')local.value='2027-01-02T12:00';if(mode==='repeat')repeat.value='once';
      if(mode==='mode')editor.scheduleMode=false;if(mode==='target')editor.target.value='other';if(mode==='retired')editor.retired=true;if(mode==='panel')editor.owner.workspace.schedulePanel={};
      valid();calls++;created=definition;
    }};
    if(['success','invalid'].includes(mode))await editor.schedule();else await assert.rejects(editor.schedule());
    assert.equal(calls,mode==='success'?1:0,mode);
    if(created){assert.equal(created.target_id,board);assert.equal(created.message.kind,'rotation');assert.deepEqual(created.message.definition.entries,[{id:'one'},{id:'two'}]);assert.equal(created.repeat,'weekly');}
  }
});

test('Note Rotation uses the existing publication permit and keeps the original scoped to its product',async()=>{
  const {editor,capture,calls}=fixture(),flagship=editor.owner.client={};
  const original={collection:'flagship',operation:'old',target:'other'};
  editor.pending=original;
  const client=new LibraryClient(new Set(),'Note');
  client.ownedPolicy=async()=>({collection});
  editor.owner.noteLibraryOpener={};
  editor.owner.boardPresentation={client,pageScope:editor.owner.pageScope};
  editor.target.value=VIRTUAL_NOTE_PLAYBACK_TARGET_ID;
  capture.definition.product='Note';capture.definition.version=2;
  assert.equal(editor.pending,null);
  editor.request=async(op,args)=>{
    calls.push(client.rotationProduct({op,...args}));
    if(op==='rotation_publish_prepare')return prepared(args);
    if(op==='rotation_publish_execute')throw Object.assign(Error('Lost reply'),{code:'library_unavailable'});
    if(op==='rotation_publish_original')return {state:'active',revision:'1',collection,operation:args.operation,target:editor.target.value,publisher:null,archived:false,acknowledged_slots:1};
  };
  await assert.rejects(editor.publish(capture),{code:'library_unavailable'});
  const pending=editor.pending;
  assert.equal(pending.target,VIRTUAL_NOTE_PLAYBACK_TARGET_ID);
  await editor.publish(capture);
  assert.deepEqual(calls.map(call=>[call.op,call.product]),[
    ['rotation_publish_prepare','Note'],['rotation_publish_execute',undefined],
  ]);
  assert.equal(client.rotationProduct({op:'rotation_get'}).product,'Note');
  assert.equal(client.rotationProduct({op:'rotation_categories'}).product,'Note');
  assert.equal(client.rotationProduct({op:'rotation_publish_original'}).product,undefined);
  await editor.original();
  assert.equal(calls.at(-1).operation,pending.operation);
  assert.equal(editor.pending,null);
  editor.owner.noteLibraryOpener=null;
  editor.target.value=board;
  assert.equal(editor.client,flagship);
  assert.equal(editor.pending,original);
});
