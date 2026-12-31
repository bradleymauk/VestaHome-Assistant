import test from 'node:test';
import assert from 'node:assert/strict';
import {DEFAULT_PRESENTATION,presentationSettings,presentationPreference,SettingsPanel} from '../../custom_components/vestahome/frontend/settings-panel.js';
import {applicationPreviewTimeline} from '../../custom_components/vestahome/frontend/editor.js';
import {flapIntervalMilliseconds} from '../../custom_components/vestahome/frontend/presentation-settings.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {readFileSync} from 'node:fs';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {SETTINGS_TEXT} from '../../custom_components/vestahome/frontend/settings-text.js';
import {installTabNavigation} from '../../custom_components/vestahome/frontend/tab-theme.js';

test('Presentation settings strictly admit a local boolean and WPF 1–5 speed',()=>{
  for(const animationSpeed of [1,4,5])assert.equal(presentationSettings({...DEFAULT_PRESENTATION,animationSpeed}).animationSpeed,animationSpeed);
  for(const value of [null,[],{}, {...DEFAULT_PRESENTATION,animationSpeed:0},{...DEFAULT_PRESENTATION,animationSpeed:6},{...DEFAULT_PRESENTATION,animationSpeed:1.5},{...DEFAULT_PRESENTATION,animationSpeed:'4'},{...DEFAULT_PRESENTATION,finish:'blue'},{...DEFAULT_PRESENTATION,api_key:'not-a-key'},{...DEFAULT_PRESENTATION,version:3},{...DEFAULT_PRESENTATION,animationEnabled:'false'}])assert.throws(()=>presentationSettings(value));
  assert.ok(Object.isFrozen(presentationSettings(DEFAULT_PRESENTATION)));
});

test('Presentation storage is bounded, fail-safe and never stores board data',()=>{
  let raw=null;const preference=presentationPreference(()=>({getItem:()=>raw,setItem:(_,value)=>raw=value}));
  assert.deepEqual(preference.read(),DEFAULT_PRESENTATION);assert.equal(preference.write({...DEFAULT_PRESENTATION,finish:'White',animationSpeed:2,animationEnabled:false}),true);
  assert.deepEqual(preference.read(),{version:2,finish:'White',animationSpeed:2,animationEnabled:false,previewStyle:'realistic'});assert.deepEqual(Object.keys(JSON.parse(raw)).sort(),['animationEnabled','animationSpeed','finish','previewStyle','version']);
  for(const value of ['bad JSON',' '.repeat(257),JSON.stringify({...DEFAULT_PRESENTATION,extra:true})]){raw=value;assert.deepEqual(preference.read(),DEFAULT_PRESENTATION);}
  const denied=presentationPreference(()=>{throw new Error('denied');});assert.deepEqual(denied.read(),DEFAULT_PRESENTATION);assert.equal(denied.write(DEFAULT_PRESENTATION),false);
  assert.throws(()=>preference.write({...DEFAULT_PRESENTATION,animationSpeed:0}));
});

test('Validation copies settings without mutating its input and rejects nonfinite speeds',()=>{
  const original={...DEFAULT_PRESENTATION},admitted=presentationSettings(original);assert.notEqual(original,admitted);assert.deepEqual(original,DEFAULT_PRESENTATION);
  for(const animationSpeed of [NaN,Infinity,-Infinity])assert.throws(()=>presentationSettings({...original,animationSpeed}));
});

test('Settings validation leaves prior preferences untouched; denied persistence reports session only',()=>{
  const nodes=new Map([['[data-enabled]',{checked:true}],['[data-speed]',{value:'2'}],['[data-error]',{textContent:''}],['[data-status]',{textContent:''}]]),panel=Object.create(SettingsPanel.prototype),applied=[];
  panel.current=DEFAULT_PRESENTATION;panel.q=selector=>nodes.get(selector);panel.preference={write:()=>false};panel.apply=value=>applied.push(value);
  nodes.get('[data-speed]').value='';panel.save();assert.equal(applied.length,0);assert.match(nodes.get('[data-error]').textContent,/1 to 5/);
  nodes.get('[data-speed]').value='2';panel.save();assert.equal(applied.length,1);assert.match(nodes.get('[data-status]').textContent,/session only/);
  nodes.get('[data-speed]').value='6';panel.save();assert.equal(applied.length,1);assert.equal(nodes.get('[data-status]').textContent,'');assert.match(nodes.get('[data-error]').textContent,/1 to 5/);
});

test('Editing Settings clears obsolete feedback; application failures are redacted and never persisted',()=>{
  const nodes=new Map([['[data-enabled]',{checked:true}],['[data-speed]',{value:'2'}],['[data-error]',{textContent:'old error'}],['[data-status]',{textContent:'old saved'}]]),panel=Object.create(SettingsPanel.prototype);
  panel.current=DEFAULT_PRESENTATION;panel.q=selector=>nodes.get(selector);panel.clearFeedback();assert.equal(nodes.get('[data-error]').textContent,'');assert.equal(nodes.get('[data-status]').textContent,'');
  panel.preference={write:()=>assert.fail('Failed application must not persist preferences')};panel.apply=()=>{throw new Error('synthetic internal endpoint detail');};panel.save();
  assert.equal(nodes.get('[data-error]').textContent,'Settings could not be applied. Reopen Settings and try again.');assert.equal(nodes.get('[data-status]').textContent,'');
});

test('Deferred Templates cannot be activated through Library navigation',()=>{
  const panel=Object.create(LibraryPanel.prototype);panel.view='boards';panel.client={unresolved:false};panel.run=()=>assert.fail('Deferred navigation must not start reads');
  assert.equal(panel.switchLibraryView('templates'),undefined);assert.equal(panel.view,'boards');
});

test('Applying presentation settings cancels motion without editing or publishing a board',()=>{
  const calls=[],panel=Object.create(SettingsPanel.prototype);
  panel.workspace={stopPreview:()=>calls.push('preview'),stopCurrentMotion:()=>calls.push('current'),setAttribute:(name,value)=>calls.push([name,value]),startCurrentMotion:()=>calls.push('start'),update:()=>calls.push('update'),renderPreview:()=>calls.push('render')};
  const value=presentationSettings({...DEFAULT_PRESENTATION,finish:'White',animationSpeed:3});panel.apply(value);
  assert.equal(panel.current,value);assert.equal(panel.workspace.animationSpeed,3);
  assert.deepEqual(calls,['preview','current',['preview-style','realistic'],['finish','White'],'start','update','render']);
});

test('Settings tabs and panels have complete stable accessible relationships',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  assert.match(source,/role="tablist"[^>]*aria-orientation="vertical"/);
  for(const page of ['general','boards','scheduling']){
    assert.ok(source.includes(`role="tab" id="settings-tab-${page}" data-page="${page}" aria-controls="settings-${page}"`));
    assert.ok(source.includes(`id="settings-${page}" role="tabpanel" aria-labelledby="settings-tab-${page}"`));
  }
  assert.ok(source.includes('${S.help1IsSlowest5IsFastestTurning}'));
  assert.match(SETTINGS_TEXT.help1IsSlowest5IsFastestTurning,/Automatic Live board animations respect reduced-motion/);
  assert.ok(source.includes('${S.automaticReadsUseHomeAssistantListenersWith}'));
  assert.match(SETTINGS_TEXT.automaticReadsUseHomeAssistantListenersWith,/Enable or disable them in the board editor/);
  assert.match(source,/oninput=\(\)=>\{this.clearFeedback\(\);this.syncEnabled\(\);\}/);
});

test('Settings uses pinned WPF navigation and appearance names but not incompatible autosave or speed claims',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  assert.equal(UI_LABELS.SettingsApplication,'Application');assert.equal(UI_LABELS.SettingsVestaboards,'Vestaboards');assert.equal(UI_LABELS.SettingsDescription,'Manage your Vestaboards and application preferences.');
  for(const name of ['SettingsApplication','SettingsVestaboards','UseFlapAnimationLabel','FlapAnimationSpeedLabel','Save','Cancel','Close'])assert.ok(source.includes('UI_LABELS.'+name));
  assert.doesNotMatch(source,/UI_LABELS.SettingsDescription/);
  assert.equal(UI_LABELS.ColorBlack,'Black');assert.equal(UI_LABELS.ColorWhite,'White');
  assert.doesNotMatch(source,/>General</);assert.doesNotMatch(source,/Changes save automatically|Animation speed \(%\)|data-finish/);
});

test('Changing Settings tabs resets the shared scroller so every heading starts at the same top position',()=>{
  const value=Object.create(SettingsPanel.prototype),body={scrollTop:180},sections=new Map(),tabs=['boards','about'].map(page=>({dataset:{page},setAttribute(){}}));
  for(const tab of tabs)sections.set('#settings-'+tab.dataset.page,{});
  value.dialog={open:false,querySelectorAll:()=>tabs};value.q=selector=>selector==='.settings-body'?body:sections.get(selector);value.pageName='boards';
  value.page('about');assert.equal(body.scrollTop,0);assert.equal(sections.get('#settings-about').hidden,false);
  body.scrollTop=80;value.page('about');assert.equal(body.scrollTop,80);
});

test('Workspace adjacent Settings actions use pinned names without obsolete not-implemented tooltips',()=>{
  const source=['index.js','board-view.js'].map(file=>readFileSync(new URL('../../custom_components/vestahome/frontend/'+file,import.meta.url),'utf8')).join('\n');
  assert.equal(UI_LABELS.LiveBoardHeading,'Live board');assert.equal(UI_LABELS.WorkspaceBoardLabel,'Board');
  for(const name of ['LiveBoardHeading','WorkspaceBoardLabel','OpenLibraryTooltip','SaveBoardHeading','OpenManage','Close'])assert.ok(source.includes('UI_LABELS.'+name));
  assert.doesNotMatch(source,/Permanent Library (UI|saving) is not connected yet|Schedules and history are not implemented/);
});

test('Settings keyboard navigation moves one tab stop without applying or discarding drafts',()=>{
  const handlers={},buttons=['general','boards','scheduling'].map(page=>({dataset:{page},attributes:{},setAttribute(name,value){this.attributes[name]=value;},getAttribute(name){return this.attributes[name];},focus(){handlers.focusin({target:this});}}));
  const root={setAttribute(){},querySelectorAll:()=>buttons,addEventListener(name,handler){handlers[name]=handler;}};
  installTabNavigation(root,'[data-page]',tab=>tab===buttons[0],'Settings pages',null,{orientation:'vertical'});
  for(const [index,key,expected] of [[0,'ArrowUp',2],[2,'Home',0],[0,'End',2],[2,'ArrowDown',0]]){
    let prevented=false;handlers.keydown({key,target:buttons[index],preventDefault(){prevented=true;},stopPropagation(){}});assert.equal(prevented,true);assert.equal(buttons[expected].tabIndex,0);assert.equal(buttons[0].attributes['aria-selected'],'true');
    assert.equal(buttons.filter(button=>button.tabIndex===0).length,1);
  }
});

test('WPF flap cadence matches all five simulated intervals and retains transition timing when flaps are off',()=>{
  for(const [speed,expected] of [[1,157.5],[2,128.75625],[3,100.0125],[4,71.26875],[5,42.525]])assert.ok(Math.abs(flapIntervalMilliseconds(speed)-expected)<1e-8);
  for(const speed of [0,6,1.5,'4',NaN])assert.throws(()=>flapIntervalMilliseconds(speed));
  const recipes=JSON.parse(readFileSync(new URL('../../contracts/spec/test-vectors/animation-v1.json',import.meta.url),'utf8'));
  const order=['A',...recipes.bits.find(item=>item.source==='Violet'&&item.target==='Blue').expected.slice(1),'Violet'],cells=value=>Array(132).fill(value);
  const options={strategy:'row',step_size:1,step_interval_ms:100},before=structuredClone(options);
  const off=applicationPreviewTimeline(cells('Blank'),cells('A'),order,'Black',options,4,false);
  assert.deepEqual(off.map(frame=>frame.at),[0,125,250,375,500,625]);
  assert.equal(off.flatMap(frame=>frame.changes).length,132);assert.ok(off.flatMap(frame=>frame.changes).every(([,value])=>value==='A'));
  assert.deepEqual(off,applicationPreviewTimeline(cells('Blank'),cells('A'),order,'Black',options,1,false));
  const slow=applicationPreviewTimeline(cells('Blank'),cells('A'),order,'Black',options,1);
  const fast=applicationPreviewTimeline(cells('Blank'),cells('A'),order,'Black',options,5);
  assert.ok(slow.at(-1).at>fast.at(-1).at);assert.deepEqual(options,before);
  assert.throws(()=>applicationPreviewTimeline(cells('Blank'),cells('A'),order,'Black',options,4,'false'));
});

test('Legacy preferences convert to nearest WPF cadence without writing until explicit Save',()=>{
  const key='vestahome.presentation.v2',legacy='vestahome.presentation.v1',data=new Map(),writes=[];
  const preference=presentationPreference(()=>({getItem:name=>data.get(name)??null,setItem:(name,value)=>{writes.push(name);data.set(name,value);}}));
  for(const [percentage,speed] of [[25,1],[100,1],[125,2],[150,2],[200,3],[400,5]]){
    data.set(legacy,JSON.stringify({version:1,finish:'White',animationSpeed:percentage}));
    assert.deepEqual(preference.read(),{version:2,finish:'White',animationEnabled:true,animationSpeed:speed,previewStyle:'realistic'});
  }
  assert.deepEqual(writes,[]);const converted=preference.read();assert.equal(preference.write(converted),true);assert.deepEqual(writes,[key]);
  data.set(legacy,JSON.stringify({version:1,finish:'Black',animationSpeed:100}));assert.deepEqual(preference.read(),converted);
  data.set(key,'invalid');assert.deepEqual(preference.read(),DEFAULT_PRESENTATION);
  data.delete(key);
  for(const speed of [24,401,1.5,'100']){data.set(legacy,JSON.stringify({version:1,finish:'White',animationSpeed:speed}));assert.deepEqual(preference.read(),DEFAULT_PRESENTATION);}
});

test('Disabling flap animation keeps its speed draft while disabling the input and stepper arrows',()=>{
  const enabled={checked:false},speed={value:'3'},arrows=[{},{}],panel=Object.create(SettingsPanel.prototype);
  panel.q=selector=>selector==='[data-enabled]'?enabled:speed;panel.dialog={querySelectorAll:()=>arrows};
  panel.syncEnabled();assert.equal(speed.value,'3');assert.equal(speed.disabled,true);assert.ok(arrows.every(button=>button.disabled));
  enabled.checked=true;panel.syncEnabled();assert.equal(speed.disabled,false);assert.ok(arrows.every(button=>!button.disabled));
});

test('Rendering failure restores committed preferences and cannot report persistence success',()=>{
  const panel=Object.create(SettingsPanel.prototype),nodes=new Map([['[data-enabled]',{checked:false}],['[data-speed]',{value:'1'}],['[data-error]',{textContent:''}],['[data-status]',{textContent:''}]]);
  panel.current=DEFAULT_PRESENTATION;panel.q=selector=>nodes.get(selector);let updates=0;
  panel.workspace={stopPreview(){},stopCurrentMotion(){},setAttribute(){},startCurrentMotion(){},update(){if(updates++===0)throw new Error('synthetic internal error');}};
  panel.preference={write:()=>assert.fail('Failed render must not persist')};panel.save();
  assert.equal(panel.current,DEFAULT_PRESENTATION);assert.equal(panel.workspace.animationEnabled,true);assert.equal(panel.workspace.animationSpeed,4);
  assert.equal(nodes.get('[data-status]').textContent,'');assert.equal(nodes.get('[data-error]').textContent,'Settings could not be applied. Reopen Settings and try again.');
});

test('Saved local flap preferences reach both preview consumers and use authenticated WPF wording',()=>{
  assert.equal(UI_LABELS.UseFlapAnimationLabel,'Use physical flap animation for previews');
  assert.equal(UI_LABELS.FlapAnimationSpeedLabel,'Flap animation speed (1–5)');
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/index.js',import.meta.url),'utf8');
  const live=readFileSync(new URL('../../custom_components/vestahome/frontend/board-view.js',import.meta.url),'utf8');
  assert.match(live,/useFlaps:this.animationEnabled!==false/);
  assert.match(source,/this\.readTransition\(\),this\.animationSpeed\?\?4,this\.animationEnabled!==false/);
  assert.doesNotMatch(source,/previewPlayback\(/);
});

test('Every Application settings text binding resolves to nonempty domain-owned copy',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  for(const [,key] of source.matchAll(/\$\{S\.(\w+)\}/g))assert.ok(typeof SETTINGS_TEXT[key]==='string'&&SETTINGS_TEXT[key].trim(),key);
  assert.match(SETTINGS_TEXT.previewPreferencesHelp,/only to this browser profile/);
});
