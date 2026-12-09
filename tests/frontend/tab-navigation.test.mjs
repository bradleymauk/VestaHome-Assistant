import test from 'node:test';
import assert from 'node:assert/strict';
import {installTabNavigation} from '../../custom_components/vestahome/frontend/tab-theme.js';

function fixture(){
  const handlers={},attributes={},tabs=['boards','rotations','saved','advanced','deleted'].map(name=>({name,hidden:false,disabled:false,attributes:{},setAttribute(key,value){this.attributes[key]=value;},getAttribute(key){return this.attributes[key];},focus(){root.focused=this;handlers.focusin({target:this});}}));
  const root={setAttribute(key,value){attributes[key]=value;},querySelectorAll:()=>tabs,addEventListener(key,handler){handlers[key]=handler;}};
  let selected=tabs[0];const navigation=installTabNavigation(root,'tabs',tab=>tab===selected,'Library');
  const key=(name,target=root.focused||tabs[0],extra={})=>{const event={key:name,target,preventDefault(){this.prevented=true;},stopPropagation(){this.stopped=true;},...extra};handlers.keydown(event);return event;};
  return {tabs,root,attributes,navigation,key,select(tab){selected=tab;navigation.sync();}};
}

test('Library tabs expose one stop and manual arrows wrap without activating another view',()=>{
  const {tabs,root,attributes,key}=fixture();assert.equal(attributes.role,'tablist');assert.equal(attributes['aria-label'],'Library');
  assert.deepEqual(tabs.map(tab=>tab.tabIndex),[0,-1,-1,-1,-1]);
  assert.equal(key('ArrowLeft').prevented,true);assert.equal(root.focused,tabs[4]);
  key('ArrowRight');assert.equal(root.focused,tabs[0]);key('End');assert.equal(root.focused,tabs[4]);key('Home');assert.equal(root.focused,tabs[0]);
  assert.equal(tabs[0].attributes['aria-selected'],'true');assert.equal(tabs[4].attributes['aria-selected'],'false');
});

test('Hidden disabled and aria-disabled tabs are skipped; busy selection remains truthful',()=>{
  const {tabs,root,navigation,key}=fixture();tabs[1].hidden=true;tabs[2].disabled=true;tabs[3].attributes['aria-disabled']='true';
  key('ArrowRight');assert.equal(root.focused,tabs[4]);tabs[0].disabled=true;navigation.sync();
  assert.equal(tabs[0].attributes['aria-selected'],'true');assert.equal(tabs[0].tabIndex,-1);
  tabs[4].hidden=true;navigation.sync();assert.equal(key('ArrowRight',tabs[0]).prevented,undefined);
  assert.equal(tabs.every(tab=>tab.tabIndex===-1),true);
});

test('Native activation, text input, composition and modified shortcuts retain their owners',()=>{
  const {tabs,key}=fixture();for(const name of ['Enter',' ','Tab','ArrowDown','Escape'])assert.equal(key(name).prevented,undefined);
  for(const modifier of ['ctrlKey','altKey','metaKey','shiftKey','isComposing','defaultPrevented'])assert.equal(key('ArrowRight',tabs[0],{[modifier]:true}).prevented,undefined);
  assert.equal(key('ArrowRight',{}).prevented,undefined);
});

test('Selection synchronization updates semantics without moving keyboard focus or activating a tab',()=>{
  const {tabs,root,key,select,navigation}=fixture();key('ArrowRight');select(tabs[3]);
  assert.equal(root.focused,tabs[1]);assert.equal(tabs[3].attributes['aria-selected'],'true');assert.equal(tabs[1].tabIndex,0);
  tabs[1].hidden=true;navigation.sync();assert.equal(tabs[3].tabIndex,0);
});

test('Shared panels retain stable controls and follow the activated tab label',()=>{
  const {tabs,root}=fixture(),panel={attributes:{},setAttribute(key,value){this.attributes[key]=value;}};
  let selected=tabs[0];const navigation=installTabNavigation(root,'tabs',tab=>tab===selected,'Source modes',()=>panel);
  const identity=panel.id;assert.equal(panel.attributes.role,'tabpanel');assert.equal(panel.attributes['aria-labelledby'],tabs[0].id);
  selected=tabs[2];navigation.sync();assert.equal(panel.id,identity);assert.equal(panel.attributes['aria-labelledby'],tabs[2].id);
  assert.equal(tabs.every(tab=>tab.attributes['aria-controls']===identity),true);
});
