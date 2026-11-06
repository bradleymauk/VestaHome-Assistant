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
