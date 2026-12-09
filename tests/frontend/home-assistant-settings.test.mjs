import test from 'node:test';
import assert from 'node:assert/strict';
import {activitySnapshot,automationStatus,HomeAssistantSettings,triggerCodeBlock,TRIGGER_EXAMPLE} from '../../custom_components/vestahome/frontend/home-assistant-settings.js';
import {automationReferences,discoverAutomations} from '../../custom_components/vestahome/frontend/automation-discovery.js';
import {ACTIVITY_ROWS} from '../../custom_components/vestahome/frontend/home-assistant-settings-text.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
const preferences=()=>Object.fromEntries(ACTIVITY_ROWS.map(([key])=>[key,key!=='rotation_member']));
const snapshot=()=>({version:1,defaults:preferences(),boards:['one','two'].map(entry_id=>({entry_id,baseline:'a'.repeat(64),preferences:preferences()}))});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};

test('Automation sections share themed summaries, only discovery opens initially, and its link stays with the help note',()=>withRecordDom(()=>{
  const value=Object.create(HomeAssistantSettings.prototype),panel=recordNode();value.panels=new Map([['automation',panel]]);value.workspace={isConnected:true};value.settings={dialog:{open:true},pageName:'home-assistant'};value.buildAutomation();
  assert.equal(panel.children[0].className,'ha-settings-subtext');assert.equal(panel.children[1].tag,'hr');assert.equal(panel.children[1].className,'settings-section-divider');
  const details=panel.querySelectorAll('details');assert.equal(details.length,3);assert.deepEqual(details.map(section=>section.open),[false,false,true]);
  assert.ok(details.every(section=>section.querySelector('summary').className==='settings-expander-summary'));assert.ok(details.every(section=>section.children[1].className==='ha-automation-content'));
  assert.equal(panel.querySelector('a').parentElement.className,'ha-settings-help-footer');assert.equal(value.automationFooter.querySelector('a'),null);assert.equal(details[1].querySelector('pre').textContent,TRIGGER_EXAMPLE);
}));

test('Calendars explains the read-only publication view using the shared help footer and native link',()=>withRecordDom(()=>{
  const value=Object.create(HomeAssistantSettings.prototype),panel=recordNode();
  value.panels=new Map([['calendars',panel]]);value.buildCalendars();
  assert.equal(panel.children[0].className,'ha-settings-subtext');
  assert.match(panel.children[0].textContent,/read-only/);
  assert.equal(panel.children[1].className,'settings-section-divider');
  assert.match(panel.children[2].textContent,/Private publications appear as busy time slots.*with the content hidden/);
  assert.match(panel.children[2].textContent,/Public and private events show “Scheduled by” when the scheduler’s display name is known/);
  const link=panel.querySelector('a');assert.equal(link.href,'/calendar');
  assert.equal(link.textContent,'open calendars');
  assert.equal(link.parentElement.className,'ha-settings-help-footer');
}));

test('Trigger copy writes exactly the public example and reports success only after the clipboard accepts it',()=>withRecordDom(async()=>{
  const copies=[],block=triggerCodeBlock(async text=>{copies.push(text);return true;});await block.querySelector('button').onclick();
  assert.deepEqual(copies,[TRIGGER_EXAMPLE]);assert.equal(block.querySelector('textarea').hidden,true);assert.equal(block.querySelector('button').getAttribute('aria-label'),'Copied');
}));

test('An unavailable or refused clipboard exposes a selected readonly example without claiming success',()=>withRecordDom(async()=>{
  for(const reject of [false,true]){
    const block=triggerCodeBlock(async()=>{if(reject)throw Error('Synthetic private clipboard refusal');return false;}),manual=block.querySelector('textarea');manual.select=()=>manual.selected=true;
    await block.querySelector('button').onclick();assert.equal(manual.readOnly,true);assert.equal(manual.value,TRIGGER_EXAMPLE);assert.equal(manual.hidden,false);assert.equal(manual.selected,true);assert.equal(block.querySelector('button').getAttribute('aria-label'),'Copy trigger example');assert.match(block.querySelector('[role="status"]').textContent,/Ctrl\+C/);
  }
}));

test('A retired copy reply cannot reveal manual copying or steal focus after a tab generation changes',()=>withRecordDom(async()=>{
  const held=deferred();let generation=1;const block=triggerCodeBlock(()=>held.promise,()=>generation),manual=block.querySelector('textarea');manual.select=()=>manual.selected=true;
  const task=block.querySelector('button').onclick();generation=2;held.resolve(false);await task;assert.equal(manual.hidden,true);assert.notEqual(manual.focused,true);assert.notEqual(manual.selected,true);
}));

test('Activity snapshots reject malformed baselines, identities, booleans and duplicate boards',()=>{
  assert.deepEqual(activitySnapshot(snapshot()),snapshot());
  for(const change of [value=>value.version=2,value=>value.boards.push(value.boards[0]),value=>value.boards[0].baseline='bad',value=>value.boards[0].preferences.publication=1,value=>value.defaults.private=true]){
    const value=snapshot();change(value);assert.throws(()=>activitySnapshot(value));
  }
});

test('Automation detection recognizes only direct enabled event triggers, including nested legacy declarations',()=>{
  const result=automationReferences({triggers:[{trigger:'event',event_type:'vestahome_published'},{triggers:[{platform:'event',event_type:['unrelated','vestahome_publish_failed']}]},{trigger:'event',event_type:'vestahome_publish_blocked',enabled:false}],actions:[{event:'vestahome_publish_blocked'}]});
  assert.deepEqual(result,{events:['vestahome_published','vestahome_publish_failed'],incomplete:false});
  assert.equal(automationReferences({use_blueprint:{path:'example'}}).incomplete,true);
  assert.equal(automationReferences({trigger:{platform:'event',event_type:'{{ example }}'}}).incomplete,true);
});

test('Automation discovery is bounded, preserves disabled status and reports unreadable references',async()=>{
  const calls=[],hass={states:{'automation.one':{state:'off',attributes:{friendly_name:'Example'}},'automation.two':{state:'on'},'light.other':{}},callWS:async command=>{calls.push(command);if(command.entity_id==='automation.two')throw Error('PRIVATE');return {config:{triggers:{trigger:'event',event_type:'vestahome_published'}}};}};
  assert.deepEqual(await discoverAutomations(hass,()=>true),{rows:[{id:'automation.one',name:'Example',events:['vestahome_published'],state:'off'}],incomplete:true});assert.equal(calls.length,2);assert.ok(calls.every(command=>command.type==='automation/config'));
});

test('A retired discovery reply cannot populate its replacement page',async()=>{
  const held=deferred();let active=true;const task=discoverAutomations({states:{'automation.one':{}},callWS:()=>held.promise},()=>active);active=false;held.resolve({config:{trigger:{platform:'event',event_type:'vestahome_published'}}});assert.equal(await task,null);
});

test('Enabled and Disabled automation statuses are distinct glyphs with accessible tooltip labels',()=>withRecordDom(()=>{
  const enabled=automationStatus('on'),disabled=automationStatus('off'),unknown=automationStatus('unavailable');
  assert.equal(enabled.getAttribute('aria-label'),'Enabled');assert.equal(enabled.children[0].getAttribute('icon'),'mdi:check-circle-outline');
  assert.equal(disabled.getAttribute('aria-label'),'Disabled');assert.equal(disabled.children[0].getAttribute('icon'),'mdi:minus-circle-outline');assert.equal(unknown.getAttribute('aria-label'),'Unavailable');
}));

function owner(){
  const value=Object.create(HomeAssistantSettings.prototype);value.workspace={isConnected:true,hass:{connection:{connected:true},user:{is_admin:true},callWS:async()=>snapshot()}};value.settings={pageName:'home-assistant',dialog:{open:true}};value.epoch=0;value.busy=false;value.dirty=new Map();value.value=snapshot();value.panels=new Map([['activities',recordNode()]]);value.buildActivities();value.scope.value='';value.drawPreferences();return value;
}

test('Activity names use native labels for their checkbox and preserve mixed-checkbox controls',()=>withRecordDom(()=>{
  const value=owner(),panel=value.panels.get('activities');
  for(const [key,box] of value.boxes){
    const label=panel.querySelectorAll('label').find(label=>label.getAttribute('for')===box.id);
    assert.ok(label,key);assert.ok(label.textContent);assert.equal(box.type,'checkbox');
  }
}));

test('Activities rehosts the retained controls outside the page scroller and keeps the column header separate from row scrolling',()=>withRecordDom(()=>{
  const value=owner(),section=recordNode(),header=recordNode(),scroller=recordNode(),footer=recordNode(),feedback=recordNode();header.className='settings-page-header';scroller.className='settings-page-content';section.append(header,scroller);scroller.append(value.panels.get('activities'));
  value.section=section;value.name='activities';value.tabs=recordNode();value.automationFooter=recordNode('footer');value.actions={feedback:recordNode(),close(){}};value.settings.q=selector=>selector.includes('actions')?footer:feedback;
  const box=value.boxes.get('publication');value.attachFooter();
  assert.equal(value.panels.get('activities').parentElement,header);assert.equal(scroller.contains(box),false);assert.equal(section.contains(box),true);
  const table=value.panels.get('activities').querySelector('table');assert.equal(table.children[0].tag,'thead');assert.equal(table.children[1].tag,'tbody');assert.equal(table.children[1].getAttribute('aria-label'),'Activity choices');
  box.checked=false;box.onchange();assert.equal(value.dirty.get('one').preferences.publication,false);
}));

test('Mixed all-board preferences preserve untouched differences and save only the explicit changes',()=>withRecordDom(async()=>{
  const value=owner();value.value.boards[1].preferences.observation=false;value.drawPreferences();assert.equal(value.boxes.get('observation').indeterminate,true);value.boxes.get('publication').checked=false;value.boxes.get('publication').onchange();
  const calls=[];value.workspace.hass.callWS=async command=>{calls.push(command);return snapshot();};await value.savePreferences();
  assert.equal(calls.length,1);const rows=calls[0].boards;assert.equal(rows[0].preferences.publication,false);assert.equal(rows[1].preferences.publication,false);assert.equal(rows[0].preferences.observation,true);assert.equal(rows[1].preferences.observation,false);
}));

test('Lost settings replies disable saving and never replay; a fresh read restores the verified baseline',()=>withRecordDom(async()=>{
  const value=owner();value.editPreference('publication',false);let calls=0;value.workspace.hass.callWS=async()=>{calls++;throw Error('PRIVATE');};await value.savePreferences();assert.equal(calls,1);assert.equal(value.save.disabled,true);assert.equal(value.value,null);assert.equal(value.error.textContent.includes('PRIVATE'),false);await value.savePreferences();assert.equal(calls,1);
  value.workspace.hass.callWS=async()=>snapshot();await value.readActivities();assert.notEqual(value.value,null);assert.equal(value.save.disabled,true);
}));

test('Connection replacement and page closure fence delayed reads and saves',()=>withRecordDom(async()=>{
  for(const mode of ['read','save']){
    const value=owner(),held=deferred();value.workspace.hass.callWS=()=>held.promise;if(mode==='save')value.editPreference('publication',false);
    const task=mode==='save'?value.savePreferences():value.readActivities();value.workspace.hass.connection={connected:true};held.resolve(snapshot());await task;
    assert.equal(value.error.textContent,'');if(mode==='read')assert.equal(value.value,null);else assert.equal(value.dirty.size,2);
  }
}));

test('Board switching preserves overlapping drafts and saving one scope leaves other edits pending',()=>withRecordDom(async()=>{
  const value=owner();value.editPreference('publication',false);value.scope.value='one';value.scope.onchange();value.editPreference('observation',false);
  value.scope.value='two';value.scope.onchange();assert.equal(value.boxes.get('publication').checked,false);assert.equal(value.boxes.get('observation').checked,true);
  value.scope.value='';value.scope.onchange();assert.equal(value.boxes.get('observation').indeterminate,true);assert.match(value.boxes.get('observation').title,/some boards/);assert.match(value.scope.title,/all currently configured/);
  value.scope.value='one';value.scope.onchange();const calls=[];value.workspace.hass.callWS=async command=>{calls.push(command);const reply=snapshot();reply.boards[0].preferences={...command.boards[0].preferences};reply.boards[0].baseline='b'.repeat(64);return reply;};await value.savePreferences();
  assert.deepEqual(calls[0].boards.map(row=>row.entry_id),['one']);assert.equal(calls[0].boards[0].preferences.observation,false);assert.equal(value.dirty.has('one'),false);assert.equal(value.dirty.has('two'),true);assert.equal(value.save.disabled,true);
  value.scope.value='two';value.scope.onchange();assert.equal(value.save.disabled,false);assert.equal(value.boxes.get('publication').checked,false);assert.match(value.scope.title,/keeps unsaved/);assert.match(value.save.title,/selected boards/);
}));

test('Defaults and reverting a checkbox affect only the selected boards and retain the original revision fence',()=>withRecordDom(async()=>{
  const value=owner();value.editPreference('publication',false);value.scope.value='one';value.scope.onchange();value.defaults.onclick();assert.equal(value.dirty.has('one'),false);assert.equal(value.dirty.has('two'),true);
  value.scope.value='two';value.scope.onchange();value.editPreference('publication',true);assert.equal(value.dirty.size,0);assert.equal(value.save.disabled,true);
  value.editPreference('publication',false);value.value.boards[1].baseline='c'.repeat(64);let command;value.workspace.hass.callWS=async request=>{command=request;throw Error('Synthetic revision conflict');};await value.savePreferences();assert.equal(command.boards[0].baseline,'a'.repeat(64));assert.equal(value.save.disabled,true);assert.equal(value.value,null);
}));
