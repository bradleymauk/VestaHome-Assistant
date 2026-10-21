import test from 'node:test';
import assert from 'node:assert/strict';
import {DEFAULT_PRESENTATION,presentationSettings,presentationPreference,SettingsPanel} from '../custom_components/vestahome/frontend/settings-panel.js';
import {previewPlayback,PREVIEW_SLOWDOWN} from '../custom_components/vestahome/frontend/editor.js';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
import {readFileSync} from 'node:fs';
import {UI_LABELS} from '../custom_components/vestahome/frontend/shared-labels.js';

test('Presentation settings strictly admit only local finish and integer animation speed',()=>{
  for(const animationSpeed of [25,100,400])assert.equal(presentationSettings({...DEFAULT_PRESENTATION,animationSpeed}).animationSpeed,animationSpeed);
  for(const value of [null,[],{}, {...DEFAULT_PRESENTATION,animationSpeed:24},{...DEFAULT_PRESENTATION,animationSpeed:401},{...DEFAULT_PRESENTATION,animationSpeed:1.5},{...DEFAULT_PRESENTATION,animationSpeed:'100'},{...DEFAULT_PRESENTATION,finish:'blue'},{...DEFAULT_PRESENTATION,api_key:'not-a-key'},{...DEFAULT_PRESENTATION,version:2}])assert.throws(()=>presentationSettings(value));
  assert.ok(Object.isFrozen(presentationSettings(DEFAULT_PRESENTATION)));
});

test('Presentation storage is bounded, fail-safe and never stores board data',()=>{
  let raw=null;const preference=presentationPreference(()=>({getItem:()=>raw,setItem:(_,value)=>raw=value}));
  assert.deepEqual(preference.read(),DEFAULT_PRESENTATION);assert.equal(preference.write({...DEFAULT_PRESENTATION,finish:'White',animationSpeed:125}),true);
  assert.deepEqual(preference.read(),{version:1,finish:'White',animationSpeed:125});assert.deepEqual(Object.keys(JSON.parse(raw)).sort(),['animationSpeed','finish','version']);
  for(const value of ['bad JSON',' '.repeat(257),JSON.stringify({...DEFAULT_PRESENTATION,extra:true})]){raw=value;assert.deepEqual(preference.read(),DEFAULT_PRESENTATION);}
  const denied=presentationPreference(()=>{throw new Error('denied');});assert.deepEqual(denied.read(),DEFAULT_PRESENTATION);assert.equal(denied.write(DEFAULT_PRESENTATION),false);
  assert.throws(()=>preference.write({...DEFAULT_PRESENTATION,animationSpeed:0}));
});

test('Local speed scales timing only and preserves complete frames and publication options',()=>{
  const events=[{at:10,changes:[{index:1,value:'Orange'}]}],before=structuredClone(events);
  assert.equal(previewPlayback(events,125)[0].at,10*PREVIEW_SLOWDOWN/1.25);
  assert.deepEqual(previewPlayback(events),previewPlayback(events,100));assert.deepEqual(events,before);
  assert.deepEqual(previewPlayback(events,400)[0].changes,events[0].changes);
  for(const speed of [0,NaN,Infinity,24,401,125.5,'125'])assert.throws(()=>previewPlayback(events,speed));
});

test('Settings validation leaves prior preferences untouched; denied persistence reports session only',()=>{
  const nodes=new Map([['[data-finish]',{value:'White'}],['[data-speed]',{value:'125'}],['[data-error]',{textContent:''}],['[data-status]',{textContent:''}]]),panel=Object.create(SettingsPanel.prototype),applied=[];
  panel.q=selector=>nodes.get(selector);panel.preference={write:()=>false};panel.apply=value=>applied.push(value);
  nodes.get('[data-speed]').value='';panel.save();assert.equal(applied.length,0);assert.match(nodes.get('[data-error]').textContent,/25 to 400/);
  nodes.get('[data-speed]').value='125';panel.save();assert.equal(applied.length,1);assert.match(nodes.get('[data-status]').textContent,/session only/);
  nodes.get('[data-speed]').value='24';panel.save();assert.equal(applied.length,1);assert.equal(nodes.get('[data-status]').textContent,'');assert.match(nodes.get('[data-error]').textContent,/25 to 400/);
});

test('Editing Settings clears obsolete feedback; application failures are redacted and never persisted',()=>{
  const nodes=new Map([['[data-finish]',{value:'White'}],['[data-speed]',{value:'125'}],['[data-error]',{textContent:'old error'}],['[data-status]',{textContent:'old saved'}]]),panel=Object.create(SettingsPanel.prototype);
  panel.q=selector=>nodes.get(selector);panel.clearFeedback();assert.equal(nodes.get('[data-error]').textContent,'');assert.equal(nodes.get('[data-status]').textContent,'');
  panel.preference={write:()=>assert.fail('Failed application must not persist preferences')};panel.apply=()=>{throw new Error('synthetic internal endpoint detail');};panel.save();
  assert.equal(nodes.get('[data-error]').textContent,'Settings could not be applied. Reopen Settings and try again.');assert.equal(nodes.get('[data-status]').textContent,'');
});

test('Deferred Templates cannot be activated through Library navigation',()=>{
  const panel=Object.create(LibraryPanel.prototype);panel.view='graphics';panel.client={unresolved:false};panel.run=()=>assert.fail('Deferred navigation must not start reads');
  assert.equal(panel.switchLibraryView('templates'),undefined);assert.equal(panel.view,'graphics');
});

test('Applying presentation settings cancels motion without editing or publishing a board',()=>{
  const calls=[],panel=Object.create(SettingsPanel.prototype);
  panel.workspace={stopPreview:()=>calls.push('preview'),stopCurrentMotion:()=>calls.push('current'),setAttribute:(name,value)=>calls.push([name,value]),startCurrentMotion:()=>calls.push('start'),update:()=>calls.push('update'),renderPreview:()=>calls.push('render')};
  const value=presentationSettings({...DEFAULT_PRESENTATION,finish:'White',animationSpeed:150});panel.apply(value);
  assert.equal(panel.current,value);assert.equal(panel.workspace.animationSpeed,150);
  assert.deepEqual(calls,['preview','current',['finish','White'],'start','update','render']);
});

test('Settings tabs and panels have complete stable accessible relationships',()=>{
  const source=readFileSync(new URL('../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  assert.match(source,/role="tablist"[^>]*aria-orientation="vertical"/);
  for(const page of ['general','boards','scheduling']){
    assert.ok(source.includes(`role="tab" id="settings-tab-${page}" data-page="${page}" aria-controls="settings-${page}"`));
    assert.ok(source.includes(`id="settings-${page}" role="tabpanel" aria-labelledby="settings-tab-${page}"`));
  }
  assert.match(source,/Automatic Live board animations respect reduced-motion/);
  assert.match(source,/Enable polling system option/);
  assert.match(source,/oninput=\(\)=>this.clearFeedback\(\)/);
});

test('Settings uses pinned WPF navigation and appearance names but not incompatible autosave or speed claims',()=>{
  const source=readFileSync(new URL('../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  assert.equal(UI_LABELS.SettingsApplication,'Application');assert.equal(UI_LABELS.Boards,'Boards');assert.equal(UI_LABELS.SettingsDescription,'Manage your boards and application preferences.');
  for(const name of ['SettingsApplication','SettingsDescription','Boards','BoardAppearanceLabel','ColorBlack','ColorWhite','Save','Cancel','Close'])assert.ok(source.includes('UI_LABELS.'+name));
  assert.equal(UI_LABELS.ColorBlack,'Black');assert.equal(UI_LABELS.ColorWhite,'White');
  assert.doesNotMatch(source,/>General</);assert.doesNotMatch(source,/Changes save automatically|Flap animation speed \(1/);
});

test('Workspace adjacent Settings actions use pinned names without obsolete not-implemented tooltips',()=>{
  const source=readFileSync(new URL('../custom_components/vestahome/frontend/index.js',import.meta.url),'utf8');
  assert.equal(UI_LABELS.LiveBoardHeading,'Live board');assert.equal(UI_LABELS.WorkspaceBoardLabel,'Board');
  for(const name of ['LiveBoardHeading','WorkspaceBoardLabel','OpenLibraryTooltip','SaveBoardHeading','OpenManage','Close'])assert.ok(source.includes('UI_LABELS.'+name));
  assert.doesNotMatch(source,/Permanent Library (UI|saving) is not connected yet|Schedules and history are not implemented/);
});

test('Settings keyboard navigation moves one tab stop without applying or discarding drafts',()=>{
  const buttons=['general','boards','scheduling'].map(page=>({dataset:{page},attributes:{},setAttribute(name,value){this.attributes[name]=value;},focus(){this.focused=true;}})),panels=new Map(buttons.map(button=>['#settings-'+button.dataset.page,{hidden:false}]));
  const value=Object.create(SettingsPanel.prototype);value.dialog={querySelectorAll:()=>buttons};value.q=selector=>panels.get(selector)||buttons.find(button=>selector===`[data-page="${button.dataset.page}"]`);value.apply=()=>assert.fail('Navigation must not apply a draft');
  for(const [index,key,expected] of [[0,'ArrowUp',2],[2,'Home',0],[0,'End',2],[2,'ArrowDown',0]]){
    let prevented=false;value.navigate({key,preventDefault(){prevented=true;}},buttons[index]);assert.equal(prevented,true);assert.equal(buttons[expected].tabIndex,0);assert.equal(buttons[expected].attributes['aria-selected'],'true');assert.equal([...panels.values()].filter(panel=>!panel.hidden).length,1);
    assert.equal(buttons.filter(button=>button.tabIndex===0).length,1);
  }
});
