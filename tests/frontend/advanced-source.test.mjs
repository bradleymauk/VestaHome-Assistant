import test from 'node:test';
import assert from 'node:assert/strict';
import {AdvancedSource,SOURCE_LIMIT} from '../../custom_components/vestahome/frontend/advanced-source.js';
import {AdvancedPanel} from '../../custom_components/vestahome/frontend/advanced-panel.js';
import {captureEditorSession} from '../../custom_components/vestahome/frontend/session.js';
import {Draft} from '../../custom_components/vestahome/frontend/editor.js';

test('Advanced follows the active product original and shared category owner through recovery',()=>{
  const catalog={unresolved:true,pending:{reviewScope:'boards'}},records={client:{unresolved:false}};
  const owner={client:catalog},panel=Object.assign(Object.create(AdvancedPanel.prototype),{owner});
  assert.equal(panel.recoveryBlocksEditor,true);
  owner.catalogClient=catalog;owner.client=records.client;
  assert.equal(panel.recoveryBlocksEditor,false);
  catalog.pending.reviewScope='boardCategories';
  assert.equal(panel.recoveryBlocksEditor,true);
  catalog.unresolved=false;
  records.client.unresolved=true;
  assert.equal(panel.recoveryBlocksEditor,true);
  owner.client=catalog;
  assert.equal(panel.recoveryBlocksEditor,false);
});

const blank=()=>({version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))});
const reply=()=>({message:blank(),warning_count:0});
const held=()=>{let resolve,reject;const promise=new Promise((ok,no)=>{resolve=ok;reject=no;});return {promise,resolve,reject};};
const model=call=>new AdvancedSource(call,new Set(['Blank','A']));

test('Advanced reports the admitted geometry and distinguishes clean frames, replacements and invalid input',async()=>{
  const panel=Object.assign(Object.create(AdvancedPanel.prototype),{active:true});
  const source=panel.session=model(async()=>reply());
  source.open(blank());
  await source.run();
  assert.equal(panel.validationText(true),'valid Flagship message · 6 rows × 22 columns\nno unsupported values');

  const note=new Draft({},'Note').message();
  source.open(note,'Note');
  source.call=async()=>({message:note,warning_count:1});
  await source.run();
  assert.equal(panel.validationText(true),'valid Note message · 3 rows × 15 columns\nunsupported characters replaced');
  assert.equal(source.valid,true);
  for(const [mode,code,description] of [
    ['logical_json','invalid_logical_message',/complete 3 × 15 logical message/],
    ['vbml','vbml_dimensions',/3 × 15 VBML root style for Note/],
  ]){
    source.select(mode);source.edit('bad source');
    source.call=async()=>{throw {code};};
    await source.run();
    assert.match(panel.validationText(true),description);
    assert.equal(source.message,null);
    assert.equal(source.valid,false);
  }
  assert.match(panel.validationText(false),/Playground changed/);
});

test('Note Advanced starts with the exact nonblank draft in Logical JSON',async()=>{
  const note=new Draft({},'Note').message();
  note.bits[0][1]='Heart';
  const calls=[],source=new AdvancedSource(async command=>{
    calls.push(command);return {message:JSON.parse(command.source),warning_count:0};
  },new Set(['Blank','Heart']));
  source.open(note,'Note');await source.run();
  assert.equal(source.mode,'logical_json');
  assert.deepEqual(source.message,note);
  assert.equal(source.valid,true);
  assert.equal(calls[0].product,'Note');
});

test('Template data stays in the Advanced session and a stale preview cannot become applicable',async()=>{
  const first=held(),second=held(),calls=[];
  const note=new Draft({},'Note').message(),latest=structuredClone(note);latest.bits[0][0]='Heart';
  const source=new AdvancedSource(command=>{calls.push(command);return calls.length===1?first.promise:second.promise;},new Set(['Blank','Heart']));
  source.open(note,'Note');source.select('template');source.edit('{{status}}');source.setTemplateData('{"status":"A"}');
  const validating=source.run();
  source.setTemplateData('{"status":"♥"}');
  first.resolve({message:note,warning_count:0});await Promise.resolve();
  assert.equal(source.valid,false);
  second.resolve({message:latest,warning_count:0});await validating;
  assert.equal(calls[0].template_data,'{"status":"A"}');
  assert.equal(calls[1].template_data,'{"status":"♥"}');
  assert.equal(calls[1].product,'Note');
  assert.deepEqual(source.message,latest);
  source.close();assert.equal(source.templateData,'');assert.equal(source.valid,false);
});

test('Note Advanced applies a typed Template frame through the draft undo path and retires on a product switch',async()=>{
  const selectedBoard={generation:1,canBrowse:true},connection={connected:true};
  const draft=new Draft({},'Note'),values=new Set(['Blank','A','Heart']);
  const message=draft.message();message.bits[0][1]='Heart';
  const requests=[];
  const source=new AdvancedSource(async request=>{requests.push(request);return {message,warning_count:0};},values);
  source.open(draft.message(),'Note');
  source.select('template');assert.equal(source.mode,'template');
  source.edit('{{status}}');source.setTemplateData('{"status":"A♥"}');
  await source.run();
  assert.equal(source.valid,true);
  assert.equal(requests[0].mode,'template');
  assert.equal(requests[0].template_data,'{"status":"A♥"}');
  assert.equal(requests[0].product,'Note');
  assert.equal(draft.message().bits[0][1],'Blank');

  let closed=0;
  const workspace={draft,values,selectedBoard,_hass:{connection,user:{id:'local'}},loadGeneration:1,
    stopPreview(){},edit(operation){operation();},input:{focus(){}}};
  const panel=Object.assign(Object.create(AdvancedPanel.prototype),{
    workspace,active:true,session:source,use:{},
    capture:{current:captureEditorSession(workspace).current,revision:draft.revision,load:1},
    owner:{library:{close(){closed++;}}},
    sync(){this.use.disabled=!this.isDraftCurrent()||!this.session.valid;}
  });
  panel.apply();
  assert.equal(closed,1);
  assert.equal(draft.message().bits[0][1],'Heart');
  draft.history();
  assert.equal(draft.message().bits[0][1],'Blank');
  workspace.draft=new Draft({},'Flagship');
  panel.apply();
  assert.equal(closed,1);
  assert.equal(workspace.draft.message().bits[0][1],'Blank');
});

for(const product of ['Flagship','Note'])test(`${product} Advanced rejects the other geometry and cannot publish after reopening`,async()=>{
  const pending=held(),source=model(()=>pending.promise),draft=new Draft({},product);
  source.open(draft.message(),product);
  const validation=source.run();pending.resolve({message:new Draft({},product==='Note'?'Flagship':'Note').message(),warning_count:0});await validation;
  assert.equal(source.valid,false);
  const next=held();source.call=()=>next.promise;
  source.edit('New');const heldValidation=source.run();
  source.close();
  const replacement=new Draft({},product);replacement.cells[1]='A';
  const fresh=held(),started=held();source.call=()=>{started.resolve();return fresh.promise;};
  source.open(replacement.message(),product);
  next.resolve({message:draft.message(),warning_count:0});await started.promise;
  assert.equal(source.message,null);
  fresh.resolve({message:replacement.message(),warning_count:0});
  await heldValidation;assert.deepEqual(source.message,replacement.message());
});

test('Advanced Text captures centered defaults and explicit alignment/policy independently of caller changes',async()=>{
  const calls=[],source=model(async request=>{calls.push(request);return reply();});source.open(blank());source.edit('A');await source.run();
  assert.deepEqual(calls[0].text_options,{horizontal_alignment:'Center',vertical_alignment:'Center',unsupported_character_policy:'AutoReplace'});
  const options={horizontal_alignment:'Right',vertical_alignment:'Bottom',unsupported_character_policy:'Reject'};source.configureText(options);options.horizontal_alignment='Left';await source.run();
  assert.equal(calls[1].text_options.horizontal_alignment,'Right');assert.equal(calls[1].text_options.unsupported_character_policy,'Reject');
  assert.throws(()=>source.configureText({...options,vertical_alignment:'Unknown'}));
  source.select('logical_json');await source.run();assert.equal(calls.at(-1).text_options,undefined);
});

test('source modes retain separate drafts and compile only through the read-only command',async()=>{
  const calls=[],source=model(async request=>{calls.push(request);return reply();});source.open(blank());
  source.edit('first');await source.run();assert.equal(source.valid,true);
  source.select('vbml');source.edit('{}');source.select('text');assert.equal(source.source,'first');
  await source.run();assert.equal(calls.length,2);assert.ok(calls.every(call=>call.type==='vestahome/source_preview'&&call.action==='preview'));
  source.close();assert.deepEqual(source.sources,{});assert.equal(source.message,null);assert.equal(source.valid,false);
});

test('at most one request is in flight and only the latest edit is compiled next',async()=>{
  const pending=held(),calls=[];
  const source=model(async request=>{calls.push(request);return calls.length===1?pending.promise:reply();});source.open(blank());source.edit('old');
  const operation=source.run();source.edit('intermediate');await source.run();source.edit('latest');await source.run();
  assert.equal(calls.length,1);pending.resolve(reply());await operation;
  assert.deepEqual(calls.map(call=>call.source),['old','latest']);assert.equal(source.valid,true);
});

test('closing rejects late results and makes no queued requests',async()=>{
  const pending=held();let calls=0;const source=model(()=>{calls++;return pending.promise;});source.open(blank());
  const operation=source.run();source.edit('queued');source.close();pending.resolve(reply());await operation;
  assert.equal(calls,1);assert.equal(source.message,null);assert.deepEqual(source.sources,{});
});

test('a reopened session waits for old work and validates only its fresh draft',async()=>{
  const pending=held();let calls=0;const source=model(async()=>++calls===1?pending.promise:reply());source.open(blank());source.edit('retained');
  const operation=source.run();source.close();source.open(blank());source.edit('fresh');await source.run();assert.equal(calls,1);
  pending.resolve(reply());await operation;assert.equal(source.source,'fresh');assert.equal(calls,2);assert.equal(source.valid,true);
});

test('format results cannot overwrite source edited while the request was pending',async()=>{
  const pending=held();let calls=0;const source=model(async()=>++calls===1?pending.promise:reply());source.open(blank());source.select('vbml');source.edit('{}');
  const operation=source.run('format');source.edit('latest');pending.resolve({source:'formatted old'});await operation;
  assert.equal(source.source,'latest');assert.equal(source.valid,true);assert.equal(calls,2);
});

test('formatting requires a new successful preview before Use can be admitted',async()=>{
  const requests=[];const source=model(async request=>{requests.push(request);return request.action==='format'?{source:'{}'}:reply();});source.open(blank());source.select('vbml');source.edit('{ }');
  await source.run('format');assert.equal(source.source,'{}');assert.equal(source.valid,true);assert.deepEqual(requests.map(request=>request.action),['format','preview']);
});

test('invalid replies and read failures clear preview and do not retain private error text',async()=>{
  for(const result of [{message:{},warning_count:0},{...reply(),warning_count:-1},null]){
    const source=model(async()=>result);source.open(blank());await source.run();assert.equal(source.valid,false);assert.equal(source.message,null);assert.equal(source.error,'source_unavailable');
  }
  const source=model(async()=>{throw Object.assign(new Error('private source marker'),{code:'text_overflow'});});source.open(blank());await source.run();
  assert.equal(source.error,'text_overflow');assert.equal(source.valid,false);assert.ok(!JSON.stringify(source).includes('private source marker'));
  const unknown=model(async()=>{throw {code:'private upstream error marker'};});unknown.open(blank());await unknown.run();assert.equal(unknown.error,'source_unavailable');assert.ok(!JSON.stringify(unknown).includes('private upstream error marker'));
});

test('oversized source is rejected before transport',async()=>{
  let calls=0;const source=model(async()=>{calls++;return reply();});source.open(blank());source.edit('A'.repeat(SOURCE_LIMIT+1));await source.run();
  assert.equal(calls,0);assert.equal(source.error,'source_too_large');assert.equal(source.valid,false);
});

test('oversized model edits never enter current source or undo history and recover on an admitted edit',async()=>{
  let calls=0;const source=model(async()=>{calls++;return reply();});source.open(blank());source.edit('retained');
  const undo=[...source.histories.text.undo];source.edit('A'.repeat(SOURCE_LIMIT+1));await source.run();
  assert.equal(source.source,'retained');assert.deepEqual(source.histories.text.undo,undo);assert.equal(calls,0);
  source.edit('fresh');await source.run();assert.equal(calls,1);assert.equal(source.valid,true);
});

test('explicit Validate can re-admit retained source after a rejected insertion without replaying the oversized edit',async()=>{
  const calls=[],source=model(async request=>{calls.push(request.source);return reply();});source.open(blank());source.edit('retained');
  source.edit('A'.repeat(SOURCE_LIMIT+1));await source.run();assert.deepEqual(calls,[]);
  await AdvancedPanel.prototype.validateNow.call({active:true,session:source,timer:undefined},true);
  assert.deepEqual(calls,['retained']);assert.equal(source.valid,true);assert.equal(source.source,'retained');
});

test('a rejected oversized insertion retires an in-flight preview without changing source',async()=>{
  const pending=held();const source=model(()=>pending.promise);source.open(blank());source.edit('retained');const operation=source.run();
  source.rejectOversizedEdit();pending.resolve(reply());await operation;assert.equal(source.source,'retained');assert.equal(source.valid,false);assert.equal(source.error,'source_too_large');
});

test('empty VBML is a normal noncompiling state rather than a failed read',async()=>{
  let calls=0;const source=model(async()=>{calls++;return reply();});source.open(blank());source.select('vbml');await source.run();
  assert.equal(calls,0);assert.equal(source.emptyVbml,true);assert.equal(source.error,null);assert.equal(source.valid,false);
});

test('source Undo/Redo is per mode, bounded, and discarded on close',async()=>{
  const source=model(async()=>reply());source.open(blank());source.edit('one');source.edit('two');source.history();assert.equal(source.source,'one');
  source.history(true);assert.equal(source.source,'two');source.select('vbml');assert.equal(source.canUndo,false);source.select('text');
  for(let i=0;i<50;i++)source.edit(String(i));assert.equal(source.histories.text.undo.length,25);
  source.history();source.edit('new');assert.equal(source.canRedo,false);source.close();assert.deepEqual(source.histories,{});
});

test('presentation notification faults cannot strand admission or retain exception payloads',async()=>{
  for(const phase of ['entry','completion']){
    let fail=false,calls=0;const source=new AdvancedSource(async()=>{calls++;return reply();},new Set(['Blank']),()=>{if(fail&&(phase==='entry'?source.busy:!source.busy))throw new Error('private presentation marker');});
    source.open(blank());fail=true;await source.run();assert.equal(source.busy,false);assert.equal(source.valid,false);assert.equal(source.failureStage,'presentation');assert.equal(calls,phase==='entry'?0:1);assert.ok(!JSON.stringify(source).includes('private presentation marker'));
    assert.doesNotThrow(()=>source.close());assert.equal(source.message,null);assert.deepEqual(source.sources,{});
  }
});

test('admission notification retirement prevents a request from starting',async()=>{
  let close=false,calls=0;const source=new AdvancedSource(async()=>{calls++;return reply();},new Set(['Blank']),()=>{if(close&&source.busy){close=false;source.close();}});
  source.open(blank());close=true;await source.run();assert.equal(calls,0);assert.equal(source.busy,false);assert.equal(source.opened,false);
});

test('sustained latest-source changes drain iteratively with one request at a time',async()=>{
  let calls=0,active=0,peak=0;const source=model(async()=>{active++;peak=Math.max(peak,active);await Promise.resolve();if(++calls<100)source.edit(String(calls));active--;return reply();});
  source.open(blank());await source.run();assert.equal(calls,100);assert.equal(peak,1);assert.equal(source.source,'99');assert.equal(source.valid,true);assert.equal(source.busy,false);
});

test('an exception code getter is never invoked while handling a failed read',async()=>{
  let touched=false;const error={get code(){touched=true;throw new Error('private getter marker');}};
  const source=model(async()=>{throw error;});source.open(blank());await source.run();assert.equal(touched,false);assert.equal(source.error,'source_unavailable');assert.equal(source.failureStage,'request');assert.equal(source.busy,false);
});
