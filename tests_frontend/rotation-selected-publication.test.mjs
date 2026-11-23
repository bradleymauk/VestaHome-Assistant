import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationEditor} from '../custom_components/vestahome/frontend/rotation-editor.js';

function fixture(){
  const calls=[],capture={id:'saved',name:'Saved name',available:true,definition:{entries:[{id:'saved-one'},{id:'saved-two'}]}},status={textContent:'',setAttribute(){}},editor=Object.assign(Object.create(RotationEditor.prototype),{owner:{working:false,workspace:{}},entries:[{id:'draft-one'}],target:{value:'board'},host:{querySelector:()=>status},browser:{current:row=>row===capture},
    async run(action){this.owner.working=true;try{await action(()=>{if(this.retired)throw Error('retired');});}finally{this.owner.working=false;}},sync(){},definition(){assert.fail('Saved publication consumed editable draft');},async discoverPending(){},async activateTarget(){return this.target.value;},
    async request(op,args){calls.push({op,args});if(op==='schedules')return {collection:'collection',targets:[{id:'board'}]};if(op==='rotation_publish_prepare')return {permit:'permit',active_run:false,quiet_blocked:false};if(op==='rotation_publish_execute')return {state:'running'};}});
  return {editor,capture,calls};
}

test('Saved-row Publish uses its name/definition through the existing prepare/execute owner without replacing the draft',async()=>{
  const {editor,capture,calls}=fixture(),draft=editor.entries;await editor.publish(capture);const prepare=calls.find(call=>call.op==='rotation_publish_prepare');assert.equal(prepare.args.name,'Saved name');assert.deepEqual(prepare.args.definition,capture.definition);assert.equal(editor.entries,draft);assert.equal(calls.filter(call=>call.op==='rotation_publish_execute').length,1);
});

test('Saved publication captures before awaits and override review previews the same captured occurrences',async()=>{
  const {editor,capture,calls}=fixture();let release;editor.request=async(op,args)=>{calls.push({op,args});if(op==='schedules'){await new Promise(resolve=>{release=resolve;});return {collection:'collection',targets:[{id:'board'}]};}if(op==='rotation_publish_prepare')return {permit:'permit',active_run:true};return {state:'running'};};let reviewed;editor.review=async(_prepared,entries)=>{reviewed=entries;return true;};const pending=editor.publish(capture);for(let i=0;i<4;i++)await Promise.resolve();capture.name='Changed';capture.definition.entries=[];release();await pending;assert.equal(calls.find(call=>call.op==='rotation_publish_prepare').args.name,'Saved name');assert.deepEqual(reviewed,[{id:'saved-one'},{id:'saved-two'}]);
});

test('Uncertain saved publication retains its original and a second action cannot execute another publication',async()=>{
  const {editor,capture,calls}=fixture(),request=editor.request;editor.request=async(op,args)=>op==='rotation_publish_execute'?(calls.push({op,args}),{state:'uncertain'}):request(op,args);await editor.publish(capture);assert.ok(editor.pending);await editor.publish(capture);assert.equal(calls.filter(call=>call.op==='rotation_publish_execute').length,1);
});

test('Saved-row Schedule hands its captured definition to the existing editor and refuses changed targets or retired authority',async()=>{
  for(const mode of ['success','target','retired']){const {editor,capture}=fixture(),draft=editor.entries;let scheduled;editor.owner.workspace.schedulePanel={epoch:1,dialog:{open:true},page:{state:'ready',connected:true,targets:[{id:'board'}]},async open(){if(mode==='target')editor.target.value='another';if(mode==='retired')editor.retired=true;},beginEdit(value){scheduled=value;}};
    if(mode==='retired')await assert.rejects(editor.schedule(capture),/retired/);else await editor.schedule(capture);assert.equal(editor.entries,draft);if(mode==='success')assert.deepEqual(scheduled.definition.message.definition,capture.definition);else assert.equal(scheduled,undefined);
  }
});

test('A retired or unavailable saved row cannot publish or schedule',async()=>{
  for(const mode of ['retired','unavailable']){const {editor,capture,calls}=fixture();if(mode==='retired')editor.browser.current=()=>false;else capture.available=false;await editor.publish(capture);await editor.schedule(capture);assert.deepEqual(calls,[]);}
});

test('First Schedule open may advance the panel epoch without discarding the captured rotation',async()=>{
  const {editor,capture}=fixture();let scheduled;
  editor.owner.workspace.schedulePanel={epoch:1,dialog:{open:false},page:{state:'ready',connected:true,targets:[{id:'board'}]},async open(){this.epoch++;this.dialog.open=true;},beginEdit(value){scheduled=value;}};
  await editor.schedule(capture);assert.deepEqual(scheduled.definition.message.definition,capture.definition);
});

test('Rotation publication mode changes the primary action label without opening Schedule',()=>{
  const controls=new Map();for(const key of ['[data-mode-now]','[data-schedule]','[data-now]'])controls.set(key,{attributes:{},setAttribute(name,value){this.attributes[name]=value;}});
  const editor=Object.assign(Object.create(RotationEditor.prototype),{host:{querySelector:selector=>controls.get(selector)}});
  editor.setPublicationMode(true);assert.equal(editor.scheduleMode,true);assert.equal(controls.get('[data-now]').textContent,'Schedule');assert.equal(controls.get('[data-schedule]').attributes['aria-pressed'],'true');
  editor.setPublicationMode(false);assert.equal(controls.get('[data-now]').textContent,'Publish');assert.equal(controls.get('[data-mode-now]').attributes['aria-pressed'],'true');
});

test('Inline rotation modes retain timing and fill the shared publication area without opening a dialog',()=>{
  const {editor}=fixture(),controls=new Map();
  for(const key of ['[data-mode-now]','[data-schedule]','[data-now]','[data-publication]'])controls.set(key,{dataset:{},setAttribute(){}});
  editor.host.querySelector=selector=>controls.get(selector);
  let syncs=0;const local={value:''};editor.layout={scheduleTiming:{local,calendar:{sync(){syncs++;}}},suggestedDate:()=> '2027-01-01T12:00'};
  editor.setPublicationMode(true);assert.equal(local.value,'2027-01-01T12:00');assert.equal(controls.get('[data-publication]').dataset.scheduleMode,'true');
  local.value='2027-01-02T12:00';editor.setPublicationMode(false);editor.setPublicationMode(true);
  assert.equal(local.value,'2027-01-02T12:00');assert.equal(syncs,3);
  editor.owner.working=true;editor.setPublicationMode(false);assert.equal(editor.scheduleMode,true);
});

test('Inline rotation schedule owns the captured draft and rejects changed draft, timing, mode, target or retired editor',async()=>{
  for(const mode of ['success','draft','date','repeat','mode','target','retired','invalid']){
    const {editor}=fixture();editor.entries=[{id:'one'},{id:'two'}];editor.definition=()=>({version:1,entries:editor.entries});editor.scheduleMode=true;
    const local={value:'2027-01-01T12:00',reportValidity:()=>mode!=='invalid'},repeat={value:'weekly'};editor.layout={scheduleTiming:{local,repeat}};
    let calls=0,created;
    editor.owner.workspace.schedulePanel={async createRotationInline(definition,valid){
      if(mode==='draft')editor.entries.push({id:'three'});if(mode==='date')local.value='2027-01-02T12:00';if(mode==='repeat')repeat.value='once';
      if(mode==='mode')editor.scheduleMode=false;if(mode==='target')editor.target.value='other';if(mode==='retired')editor.retired=true;
      valid();calls++;created=definition;
    }};
    if(['success','invalid'].includes(mode))await editor.schedule();else await assert.rejects(editor.schedule());
    assert.equal(calls,mode==='success'?1:0,mode);
    if(created){assert.equal(created.target_id,'board');assert.equal(created.message.kind,'rotation');assert.deepEqual(created.message.definition.entries,[{id:'one'},{id:'two'}]);assert.equal(created.repeat,'weekly');}
  }
});
