import test from 'node:test';
import assert from 'node:assert/strict';
import {openScheduleLink,openSettingsLink} from '../../custom_components/vestahome/frontend/workspace-link.js';

test('Calendar links select an exact schedule only in a connected VestaHome workspace',()=>{
  const id='12345678-1234-1234-1234-123456789abc',calls=[];
  const workspace={isConnected:true,managePanel:{openCapturedSchedule:(...args)=>calls.push(args)}};
  const location={pathname:'/vestahome',hash:'#schedule='+id};
  assert.equal(openScheduleLink(workspace,{...location,hash:'#schedule=invalid'}),false);
  assert.equal(openScheduleLink(workspace,location),true);
  assert.equal(openScheduleLink(workspace,location),false);
  assert.equal(calls[0][0],id);
  assert.equal(calls[0][1](),true);
  assert.equal(openScheduleLink(workspace,{...location,hash:''}),false);
  assert.equal(calls[0][1](),false);
});

test('The exact Assistant settings link opens VestaHome once, after the actual settings owner exists',()=>{
  const calls=[],workspace={isConnected:true};const location={pathname:'/vestahome',hash:'#settings/vestahome'};
  assert.equal(openSettingsLink(workspace,location),false);
  workspace.settingsPanel={open:page=>calls.push(page)};
  assert.equal(openSettingsLink(workspace,location),true);assert.deepEqual(calls,['vestahome']);
  assert.equal(openSettingsLink(workspace,location),false);assert.equal(calls.length,1);
});
test('Unrecognized route, section or disconnected context cannot trigger settings navigation',()=>{
  for(const change of [{pathname:'/'},{hash:'#settings/other'},{hash:''}]){const workspace={isConnected:true,settingsPanel:{open:()=>assert.fail('No navigation')}};assert.equal(openSettingsLink(workspace,{pathname:'/vestahome',hash:'#settings/vestahome',...change}),false);}
  assert.equal(openSettingsLink({isConnected:false,settingsPanel:{open:()=>assert.fail('Disconnected')}},{pathname:'/vestahome',hash:'#settings/vestahome'}),false);
});

test('A handled link preserves router state and allows a later notification to open the same page',()=>{
  const calls=[],routerState={route:'workspace'},location={pathname:'/vestahome',search:'?test=1',hash:'#settings/vestahome'};
  const workspace={isConnected:true,settingsPanel:{open:page=>calls.push(page)}};
  const history={state:routerState,replaceState(state,_title,url){
    assert.equal(state,routerState);assert.equal(url,'/vestahome?test=1');location.hash='';
  }};
  assert.equal(openSettingsLink(workspace,location,history),true);
  assert.equal(openSettingsLink(workspace,location,history),false);
  location.hash='#settings/vestahome';
  assert.equal(openSettingsLink(workspace,location,history),true);
  assert.deepEqual(calls,['vestahome','vestahome']);
});

test('Paired Note Edit opens only the exact Boards settings link for the browser administrator',()=>{
  const location={pathname:'/vestahome',hash:'#settings/boards/note'};
  const calls=[];
  const workspace={isConnected:true,hass:{user:{is_admin:false}},
    settingsPanel:{openNoteBoard:()=>calls.push('Note')}};
  assert.equal(openSettingsLink(workspace,location),false);
  workspace.hass.user.is_admin=true;
  assert.equal(openSettingsLink(workspace,{...location,hash:location.hash+'/other'}),false);
  assert.equal(openSettingsLink(workspace,location),true);
  assert.equal(openSettingsLink(workspace,location),false);
  assert.deepEqual(calls,['Note']);
});
