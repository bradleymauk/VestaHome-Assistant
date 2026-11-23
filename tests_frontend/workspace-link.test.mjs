import test from 'node:test';
import assert from 'node:assert/strict';
import {openSettingsLink} from '../custom_components/vestahome/frontend/workspace-link.js';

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
