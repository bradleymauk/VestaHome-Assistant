import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {withRecordDom} from './record-test-dom.mjs';
import {boardIdentity,installBoardTargetPicker} from '../../custom_components/vestahome/frontend/board-identity.js';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/shared-labels.js';
import {ACTION_ICON_PATHS,actionIcon} from '../../custom_components/vestahome/frontend/action-icons.js';
import {publishActionCard} from '../../custom_components/vestahome/frontend/publish-action-cards.js';
test('Shared board identity uses the board initial, preserves finish and never substitutes the product V',()=>withRecordDom(()=>{
 for(const [name,initial] of [['Playground Assistant','P'],['Living Room','L'],['office','O'],['💡 room',''],['ß room','']]){const identity=boardIdentity({name,appearance:'White'},null),bit=identity.querySelector('.board-identity-bit');assert.equal(bit.textContent,initial);assert.equal(bit.dataset.finish,'White');assert.equal(identity.querySelector('.brand-mark'),null);}
}));
test('Script cards keep their state badge and primary action without last-start subtext',()=>withRecordDom(()=>{
 const selection={registry_id:'one',entity_id:'script.one'},card=publishActionCard({entry_id:'board',name:'Board',available:true,selection,outcome:'accepted'},[{...selection,name:'Selected script',available:true,state:'ready'}],{choose(){},inspect(){},remove(){},text:{missing:'Missing',unsupported:'Unsupported',remove:'remove',replace:'replace script',attach:'attach script'},hass:null});
 assert.equal(card.querySelector('.publish-action-outcome'),null);assert.equal(card.querySelector('.publish-action-name').textContent,'Selected script');assert.equal(card.querySelector('.script-state-badge').getAttribute('aria-label'),'Ready');assert.equal(card.querySelector('.publish-action-card-actions').children[1].dataset.buttonFamily,'Primary');
}));

test('Virtual identity uses the hardware model and a separate theme color from sync and physical finishes',()=>withRecordDom(()=>{
  for(const appearance of ['Black','White'])for(const product of ['Flagship','Note']){
    const virtual=boardIdentity({name:'Playground Assistant Note',virtual:true,product,appearance},null);
    const physical=boardIdentity({name:'Vestaboard',product,appearance},null);
    assert.equal(virtual.querySelector('.board-identity-details').textContent,`${product}\n${appearance}`);
    assert.equal(virtual.querySelector('.board-identity-bit').dataset.virtual,'true');
    assert.equal(physical.querySelector('.board-identity-bit').dataset.virtual,undefined);
  }
  assert.match(styles,/\.board-identity-bit\[data-virtual="true"\]\{color:var\(--vh-virtual-identity-color,#18bcf2\)/);
  assert.match(styles,/\.area-picker \.board-identity-bit\[data-virtual="true"\]\+span>strong,\s*\.board-identity-bit/);
  assert.match(styles,/\[data-board-status="synced"\]\{color:var\(--vh-library-sync-color,#18bcf2\)/);
  for(const token of ['--vh-virtual-identity-color','--vh-library-sync-color'])assert.equal(styles.split(token).length-1,1);
}));

test('Board pickers separate delivery groups without changing a virtual favorite or inserting a keyboard stop',()=>withRecordDom(document=>{
  const rows=['virtual','physical','virtual','physical'].map((kind,i)=>({
    id:String(i),entry_id:'entry'+i,name:'Board '+i,virtual:kind==='virtual',product:i<2?'Note':'Flagship'
  }));
  const mount=(items,options={})=>{
    const select=document.createElement('select');document.createElement('label').append(select);
    select.value=items[0].id;
    return installBoardTargetPicker(select,null,{label:'Board',rows:items,...options});
  };
  for(const options of [{},{pickerClass:'rotation-target-picker',optionsClass:null}]){
    const picker=mount(rows,options),popup=picker.querySelector('.area-options'),choices=popup.querySelectorAll('[data-area-value]');
    assert.deepEqual(choices.map(row=>row.dataset.areaValue),['1','3','0','2']);
    assert.deepEqual(rows.map(row=>row.id),['0','1','2','3']);
    assert.equal(popup.querySelectorAll('.area-action-divider').length,1);
    assert.equal(popup.children[1].getAttribute('role'),'presentation');
    const trigger=picker.querySelector('.area-trigger');
    assert.equal(trigger.querySelector('strong').textContent,'Board 0');
    assert.equal(trigger.querySelector('.board-identity-bit').dataset.virtual,'true');
    trigger.onclick();assert.equal(choices[2].focused,true);
    popup.onkeydown({target:choices[2],key:'ArrowUp',preventDefault(){}});
    assert.equal(choices[1].focused,true);
  }
  for(const virtual of [true,false]){
    const single=mount(rows.filter(row=>row.virtual===virtual));
    assert.equal(single.querySelectorAll('.area-action-divider').length,0);
  }
}));

test('Empty Schedule/History text is read from the authenticated WPF label subset without local overrides',()=>{
 const source=readFileSync(new URL('../../contracts/src/VestaHome.Wpf/Resources/Text/AppText.Playground.cs',import.meta.url),'utf8');
 for(const key of ['NoScheduledMessages','NoHistoryMessages'])assert.equal(UI_LABELS[key],JSON.parse(source.match(new RegExp(`public const string ${key} = ("[^"\\n]*");`))[1]));
 assert.equal(UI_LABELS.NoScheduledMessages,'no scheduled publishes');assert.equal(UI_LABELS.NoHistoryMessages,'no board publishes yet');
});
test('Action icons retain reviewed WPF geometry and portable information/settings counterparts',()=>{
 assert.equal(ACTION_ICON_PATHS.addDashboard,'M3 11 12 3 21 11 M5 10v11h14V10 M12 12v6 M9 15h6');
 assert.match(actionIcon('addDashboard'),/data-action-icon="addDashboard" aria-hidden="true"/);
 assert.equal(ACTION_ICON_PATHS.save,'M2,2 L19,2 22,5 22,22 2,22 Z M7,2 L7,9 17,9 17,2 M7,22 L7,14 17,14 17,22');
 assert.equal(ACTION_ICON_PATHS.history,'M12,3 A9,9 0 1 1 5.5,5.8 M3,3 L3,9 9,9 M12,7 L12,12 16,15');
 assert.equal(ACTION_ICON_PATHS.manage,'M3,5 L21,5 21,21 3,21 Z M7,2 L7,8 M17,2 L17,8 M3,10 L21,10 M7,14 L10,17 16,12');
 assert.equal(ACTION_ICON_PATHS.about,'M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18 M12 10v7 M12 7v.2');
 assert.match(actionIcon('settings'),/data-action-icon="settings"/);assert.ok(Object.isFrozen(ACTION_ICON_PATHS));
});

test('The main dashboard icon shares the live action rail above Favorite and Refresh',()=>{
 const source=readFileSync(new URL('../../custom_components/vestahome/frontend/index.js',import.meta.url),'utf8');
 const rail=source.match(/<nav class="board-action-rail" aria-label="Live board actions">(.*?)<\/nav>/s)?.[1];
 assert.ok(rail);assert.ok(rail.indexOf('data-add-dashboard')<rail.indexOf('data-favorite-board'));
 assert.ok(rail.indexOf('data-favorite-board')<rail.indexOf('data-refresh'));
 assert.match(rail,/data-add-dashboard[^>]*aria-label="\$\{DASHBOARD_ACTION_LABEL\}"[^>]*>\$\{actionIcon\('addDashboard'\)\}<\/button>/);
 assert.doesNotMatch(source,/<div class="heading live-heading">(?:(?!<\/div>).)*data-add-dashboard/s);
});
