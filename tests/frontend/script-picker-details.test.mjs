import test from 'node:test';
import assert from 'node:assert/strict';
import {scriptPickerMetadata,scriptGroups} from '../../custom_components/vestahome/frontend/script-picker-details.js';
const actions=[{entity_id:'script.one',registry_id:'one',name:'One',available:true},{entity_id:'script.two',registry_id:'two',name:'Two',available:false}];
test('Native script categories, configured icons and direct/device Areas decorate only admitted script identities',async()=>{
 const requests=[],hass={areas:{room:{name:'Studio'}},devices:{device:{area_id:'room'}},callWS:async request=>{requests.push(request);return request.scope?[{category_id:'cat',name:'Lighting'}]:{'script.one':{entity_id:'script.one',categories:{script:'cat'},icon:'mdi:lightbulb',device_id:'device'},'script.two':{entity_id:'script.two',area_id:'room'}};}};
 const metadata=await scriptPickerMetadata(hass,actions,()=>true),groups=scriptGroups(actions,hass,metadata,'');
 assert.deepEqual(requests,[{type:'config/category_registry/list',scope:'script'},{type:'config/entity_registry/get_entries',entity_ids:['script.one','script.two']}]);
 assert.deepEqual(groups.map(group=>group.name),['Lighting','Scripts']);assert.equal(groups[0].rows[0].icon,'mdi:lightbulb');assert.equal(groups[0].rows[0].area,'Studio');assert.equal(groups[1].rows[0].available,false);
 assert.equal(scriptGroups(actions,hass,metadata,'lighting')[0].rows.length,1);
});
test('Retired metadata read stops before the next registry request and cannot project stale decoration',async()=>{
 let calls=0;const metadata=await scriptPickerMetadata({callWS:async()=>{calls++;return [];}},actions,()=>false);
 assert.equal(metadata,null);assert.equal(calls,1);
});
