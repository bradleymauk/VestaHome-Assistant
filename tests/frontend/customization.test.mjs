import test from 'node:test';
import assert from 'node:assert/strict';
import {ProfilePanel,PROFILE_TEXT} from '../../custom_components/vestahome/frontend/profile-panel.js';
import {DEFAULT_PRESENTATION,presentationPreference,presentationSettings} from '../../custom_components/vestahome/frontend/presentation-settings.js';
import {withRecordDom} from './record-test-dom.mjs';

test('Existing preferences default to realistic without a write, while Simple persists independently of finish',()=>{
  let raw=JSON.stringify({version:2,finish:'White',animationEnabled:false,animationSpeed:2}),writes=0;
  const preference=presentationPreference(()=>({getItem:()=>raw,setItem:(_,value)=>{raw=value;writes++;}}));
  assert.equal(preference.read().previewStyle,'realistic');assert.equal(writes,0);
  preference.write({...preference.read(),previewStyle:'simple'});
  assert.deepEqual(preference.read(),{version:2,finish:'White',animationEnabled:false,animationSpeed:2,previewStyle:'simple'});
  for(const previewStyle of ['',null,'Simple',true,[]])assert.throws(()=>presentationSettings({...DEFAULT_PRESENTATION,previewStyle}));
});

test('Customization changes only preview style; denied storage restores prior rendering and reports a redacted error',()=>withRecordDom(()=>{
  const feedback=document.createElement('p');feedback.classList.toggle=()=>{};
  const panel={current:{...DEFAULT_PRESENTATION,finish:'White'},apply(value){this.current=value;},preference:{write(){return false;}}};
  const profile=Object.create(ProfilePanel.prototype);Object.assign(profile,{panel,draft:'simple',feedback});
  const previous=panel.current;profile.save();assert.equal(panel.current,previous);assert.equal(feedback.textContent,PROFILE_TEXT.failed);
  assert.equal(feedback.getAttribute('role'),'alert');
  profile.buttons=[];profile.open();assert.equal(profile.draft,'realistic');assert.equal(feedback.textContent,'');
}));
