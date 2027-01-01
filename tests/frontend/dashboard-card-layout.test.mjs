import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {boardIdentity,boardRoom} from '../../custom_components/vestahome/frontend/board-identity.js';
import {BoardSession} from '../../custom_components/vestahome/frontend/session.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';
import {VIRTUAL_NOTE_DISPLAY_NAME,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';

test('The existing dashboard card paints and retires only the admitted Note frame',async t=>{
  const registry=new Map();
  for(const [name,value] of Object.entries({
    HTMLElement:class {},
    customElements:{get:name=>registry.get(name),define:(name,value)=>registry.set(name,value)},
    window:{},
  })){
    const previous=Object.getOwnPropertyDescriptor(globalThis,name);
    Object.defineProperty(globalThis,name,{value,configurable:true,writable:true});
    t.after(()=>previous?Object.defineProperty(globalThis,name,previous):delete globalThis[name]);
  }
  const {VestaHomeCard,VestaHomeCardEditor}=await import('../../custom_components/vestahome/frontend/dashboard-card.js');
  await withRecordDom(async()=>{
    const card=Object.create(VestaHomeCard.prototype);
    const connection={connected:true},reloads=[];
    const changing=Object.assign(Object.create(VestaHomeCard.prototype),{
      _hass:{connection,user:{id:'old',is_admin:true}},config:{entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID},
      isConnected:true,loadGeneration:1,load(){reloads.push(this.loadGeneration);},
      retireConnectionViews(){},stopCurrentMotion(){},session:{disconnect(){}},
    });
    changing.hass={connection,user:{id:'replacement',is_admin:true}};
    assert.deepEqual(reloads,[2]);
    const calls=[];
    const frame={version:1,rows:3,columns:15,bits:Array.from({length:3},()=>Array(15).fill('A'))};
    const reply={target_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID,revision:1,visible:true,frame,
      profile:{appearance:'White',area_id:'office'}};
    const hass={connection:{connected:true},user:{id:'admin',is_admin:true},areas:{office:{name:'Office'}},callWS:async request=>{
      calls.push(request);
      return reply;
    }};
    let stream,reads=0,observers=0;
    Object.assign(hass.connection,{
      async subscribeMessage(callback){observers++;stream=callback;return ()=>observers--;},
      async sendMessagePromise(){},
    });
    Object.assign(card,{_hass:hass,isConnected:true,loadGeneration:1,config:{entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID},
      values:new Set(['Blank','A']),capabilities:{display:{A:'A'},observation_version:1},
      current:recordNode(),name:recordNode(),cardRoom:recordNode(),health:recordNode(),
      notice:recordNode(),refresh:recordNode(),compose:recordNode()});
    assert.equal(card.dashboardTarget(card.capabilities,VIRTUAL_NOTE_WORKSPACE_TARGET_ID).entry_id,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    card.session=new BoardSession(()=>card.update());
    card.stopCurrentMotion=card.applyBoardAppearance=card.updateLiveBoardAction=()=>{};
    await card.connectStartupBoard(card.dashboardTarget(card.capabilities,VIRTUAL_NOTE_WORKSPACE_TARGET_ID));
    assert.deepEqual(calls,[{type:'vestahome/current',product:'Note',entry_id:VIRTUAL_NOTE_WORKSPACE_TARGET_ID}]);
    assert.equal(card.name.textContent,VIRTUAL_NOTE_DISPLAY_NAME);
    const devices={note:{identifiers:[['vestahome',VIRTUAL_NOTE_WORKSPACE_TARGET_ID]],name_by_user:'Studio'}};
    card.hass={...hass,devices};
    assert.equal(card.name.textContent,'Studio');
    assert.equal(card.config.entry_id,VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    card.hass=hass;
    assert.equal(card.name.textContent,VIRTUAL_NOTE_DISPLAY_NAME);
    const editor=Object.assign(Object.create(VestaHomeCardEditor.prototype),{_hass:hass,capabilities:{boards:[]},boards:[],status:{},render(){}});
    editor.adoptChoices({...reply,name:'Before'});
    editor.adoptChoices({...reply,name:'After'});
    assert.equal(editor.boards[0].name,'After');
    editor.adoptChoices({...reply,visible:false});
    assert.deepEqual(editor.boards,[]);
    assert.equal(card.current.dataset.finish,'White');
    assert.equal(card.cardRoom.children[0].children[1].textContent,'Office');
    assert.equal(card.current.children.length,45);
    assert.equal(card.current.children[0].textContent,'A');
    assert.equal(card.compose.hidden,false);
    assert.equal(new URL(card.compose.href,'https://ha.invalid').searchParams.get('entry_id'),VIRTUAL_NOTE_WORKSPACE_TARGET_ID);
    const held=Promise.withResolvers(),latest=Promise.withResolvers();
    hass.callWS=()=> (++reads===1?held:latest).promise;
    const pendingInitial=card.currentSession.connect();
    await new Promise(setImmediate);
    assert.equal(observers,1);
    stream({version:1,subscription:17,sequence:'1',scopes:['note_current']});
    held.resolve({...reply,revision:2});
    assert.equal(await pendingInitial,false);
    assert.equal(card.currentSession.visibleSnapshot.revision,1);
    latest.resolve({...reply,revision:3,visible:false});
    await card.currentSession.watch.drain();
    assert.equal(card.currentSession.visibleSnapshot,null);

    let release;
    hass.callWS=()=>new Promise(resolve=>{release=resolve;});
    const pending=card.currentSession.refresh();
    card.retireConnectionViews();
    card._hass={...hass,user:{id:'admin',is_admin:false}};
    release(reply);
    await pending;
    assert.equal(card.current.children[0].textContent,'');
    assert.equal(card.cardRoom.children.length,0);
    assert.equal(card.compose.hidden,true);
    assert.equal(await card.currentSession.refresh(),false);
    assert.equal(observers,0);
  });
});

test('A configured Flagship card suspends when hidden and reloads only its exact target on Show',async t=>{
  const registry=new Map();
  for(const [name,value] of Object.entries({
    HTMLElement:class {},
    customElements:{get:name=>registry.get(name),define:(name,value)=>registry.set(name,value)},
    window:{},
  })){
    const previous=Object.getOwnPropertyDescriptor(globalThis,name);
    Object.defineProperty(globalThis,name,{value,configurable:true,writable:true});
    t.after(()=>previous?Object.defineProperty(globalThis,name,previous):delete globalThis[name]);
  }
  const {VestaHomeCard}=await import('../../custom_components/vestahome/frontend/dashboard-card.js');
  const card=Object.create(VestaHomeCard.prototype);
  const target={entry_id:'configured',product:'Flagship'},other={entry_id:'other',product:'Flagship'};
  const loaded=[],notices=[];
  let boards=[other],stops=0;
  const hass={connection:{connected:true},user:{id:'admin',is_admin:true},async callWS(){
    return {boards};
  }};
  Object.assign(card,{_hass:hass,isConnected:true,config:{entry_id:target.entry_id},
    capabilities:{boards:[target,other]},loadGeneration:1,update(){},stopCurrentMotion(){},
    observation:{release(){stops++;}},session:{setNotice(notice){notices.push(notice);}},
    load(result){loaded.push(result);this.capabilities=result;},
  });
  await card.refreshBoardEligibility();
  assert.equal(stops,1);
  assert.match(notices[0],/hidden or unavailable/);
  assert.deepEqual(card.capabilities.boards,[other]);
  await card.refreshBoardEligibility();
  assert.equal(stops,1);
  assert.deepEqual(loaded,[]);
  assert.equal(card.config.entry_id,target.entry_id);
  boards=[other,target];
  await card.refreshBoardEligibility();
  assert.equal(loaded.length,1);
  assert.equal(card.dashboardTarget(loaded[0],card.config.entry_id),target);
});

test('Dashboard actions use the same visible, authorized target for either stream',async t=>{
  const registry=new Map();
  for(const [name,value] of Object.entries({
    HTMLElement:class {},
    customElements:{get:name=>registry.get(name),define:(name,value)=>registry.set(name,value)},
    window:{},
  })){
    const previous=Object.getOwnPropertyDescriptor(globalThis,name);
    Object.defineProperty(globalThis,name,{value,configurable:true,writable:true});
    t.after(()=>previous?Object.defineProperty(globalThis,name,previous):delete globalThis[name]);
  }
  const {VestaHomeCard}=await import('../../custom_components/vestahome/frontend/dashboard-card.js');
  await withRecordDom(async()=>{
    for(const product of ['Flagship','Note']){
      const board={entry_id:'selected',product};
      const session={entryId:board.entry_id,product,state:null,ready:false};
      const hass={connection:{connected:true},user:{id:'owner',is_admin:true}};
      const card=Object.assign(Object.create(VestaHomeCard.prototype),{
        _hass:hass,isConnected:true,config:{entry_id:board.entry_id},entryId:board.entry_id,cardProduct:product,
        capabilities:{boards:[board],display:{}},
        current:recordNode(),name:recordNode(),cardRoom:recordNode(),health:recordNode(),notice:recordNode(),
        refresh:recordNode(),compose:recordNode(),getAttribute(){},currentVisual:{accept(){}},session,
        updateLiveBoardAction(){this.refresh.disabled=false;},
      });
      card.update();
      assert.equal(card.compose.hidden,true);
      assert.equal(card.refresh.disabled,false);
      session.state={history_status:'failed',current:{bits:Array.from({length:product==='Note'?3:6},()=>Array(product==='Note'?15:22).fill('Blank'))}};
      session.ready=true;card.update();
      assert.match(card.notice.textContent,/History save was not confirmed/);
      assert.equal(card.compose.hidden,false);
      assert.equal(card.compose.href,'/vestahome?entry_id=selected');
      session.entryId='other';card.update();
      assert.equal(card.compose.hidden,true);
      assert.equal(card.notice.textContent,'');
      session.entryId=board.entry_id;session.ready=false;card.update();
      assert.equal(card.compose.hidden,true);
      assert.equal(card.refresh.disabled,false);
      session.ready=true;
      for(const revoke of [()=>hass.connection.connected=false,()=>hass.user.is_admin=false,()=>board.visible=false]){
        hass.user.is_admin=true;hass.connection.connected=true;revoke();card.update();
        assert.equal(card.compose.hidden,true);
        assert.equal(card.refresh.disabled,true);
      }
    }
  });
});

test('The picker, live stream, Refresh and Compose follow the same exact physical Note',async t=>{
  const registry=new Map();
  for(const [name,value] of Object.entries({
    HTMLElement:class {},
    customElements:{get:name=>registry.get(name),define:(name,value)=>registry.set(name,value)},
    window:{},
  })){
    const previous=Object.getOwnPropertyDescriptor(globalThis,name);
    Object.defineProperty(globalThis,name,{value,configurable:true,writable:true});
    t.after(()=>previous?Object.defineProperty(globalThis,name,previous):delete globalThis[name]);
  }
  const {VestaHomeCard,VestaHomeCardEditor}=await import('../../custom_components/vestahome/frontend/dashboard-card.js');
  await withRecordDom(async()=>{
    const other={entry_id:'flagship',name:'Flagship',product:'Flagship'},target={entry_id:'physical-note',product:'Note',name:'Desk Note',appearance:'White'};
    let noteBoards=[target],retired=0;
    const subscriptions=[],requests=[];
    const frame=(rows,columns)=>({version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill('A'))});
    const state={current:frame(3,15),stale:false,read_success:true,publish_status:'idle',readback_status:'idle'};
    const caps=()=>({boards:[other,...noteBoards],display:{A:'A'},logical_values:['Blank','A']});
    const hass={user:{id:'owner',is_admin:true},devices:{device:{config_entries:['physical-note'],area_id:'office'}},
      areas:{office:{name:'Office'}},connection:{connected:true,addEventListener(){},removeEventListener(){},
        async subscribeMessage(callback,request){subscriptions.push({callback,request});return()=>retired++;}
      },async callWS(request){
        requests.push(request);
        if(request.type==='vestahome/capabilities')return caps();
        if(request.entry_id===VIRTUAL_NOTE_WORKSPACE_TARGET_ID)return null;
        assert.equal(request.type,'vestahome/refresh');
        return state;
      }};
    const picker=Object.assign(Object.create(VestaHomeCardEditor.prototype),{_hass:hass,boards:[],status:{},render(){}});
    await picker.loadBoards(hass);
    assert.deepEqual(picker.boards,[other,target]);

    const card=Object.assign(Object.create(VestaHomeCard.prototype),{
      _hass:hass,isConnected:true,config:{entry_id:target.entry_id},loadGeneration:1,
      values:new Set(['Blank','A']),capabilities:{boards:[other,target],display:{A:'A'}},stopCurrentMotion(){},updateLiveBoardAction(){},
      current:recordNode(),name:recordNode(),cardRoom:recordNode(),health:recordNode(),notice:recordNode(),
      refresh:recordNode(),compose:recordNode(),applyBoardAppearance(){},
    });
    card.session=new BoardSession(()=>card.update());
    await card.connectStartupBoard(card.dashboardTarget(card.capabilities,target.entry_id));
    const first=subscriptions[0];
    assert.deepEqual(first.request,{type:'vestahome/subscribe',product:'Note',entry_id:target.entry_id});
    first.callback({sequence:1,state:{...state,current:frame(6,22)}});
    assert.equal(card.compose.hidden,true);
    first.callback({sequence:2,state});
    assert.equal(card.name.textContent,'Desk Note');
    assert.equal(card.current.dataset.finish,'White');
    assert.equal(card.cardRoom.children[0].children[1].textContent,'Office');
    assert.equal(card.current.children.length,45);
    assert.equal(card.current.children[0].textContent,'A');
    assert.equal(new URL(card.compose.href,'https://ha.invalid').searchParams.get('entry_id'),target.entry_id);
    assert.equal(await card.session.refresh(),true);
    assert.deepEqual(requests.at(-1),{type:'vestahome/refresh',product:'Note',entry_id:target.entry_id});
    first.callback({closed:true,code:'board_unavailable'});
    assert.equal(card.current.children[0].textContent,'A');
    assert.match(card.health.textContent,/last observed board/);

    noteBoards=[{...target,appearance:'Black'}];
    await card.refreshBoardEligibility();
    assert.equal(card.current.dataset.finish,'Black');
    assert.equal(subscriptions.length,1);
    noteBoards=[];
    await card.refreshBoardEligibility();
    first.callback({sequence:3,state});
    assert.equal(retired,1);
    assert.equal(card.current.children[0].textContent,'');
    assert.equal(card.cardRoom.children.length,0);
    assert.equal(card.refresh.disabled,true);
    assert.equal(card.compose.hidden,true);
    await picker.loadBoards(hass);
    assert.deepEqual(picker.boards,[other]);

    card.load=async result=>{card.capabilities=result;await card.connectStartupBoard(card.dashboardTarget(result,target.entry_id));};
    noteBoards=[target];await card.refreshBoardEligibility();
    subscriptions[1].callback({sequence:1,state});
    assert.equal(card.compose.hidden,false);
    card.retireConnectionViews();
    subscriptions[1].callback({sequence:2,state});
    assert.equal(card.current.children[0].textContent,'');
    assert.equal(card.compose.hidden,true);
  });
});

test('The workspace Compose deep link opens the physical Note even when another board is hidden',async t=>{
  const previous=Object.getOwnPropertyDescriptor(globalThis,'location');
  Object.defineProperty(globalThis,'location',{value:{search:'?entry_id=desk-note'},configurable:true});
  t.after(()=>previous?Object.defineProperty(globalThis,'location',previous):delete globalThis.location);
  const {VestaHomeCard}=await import('../../custom_components/vestahome/frontend/dashboard-card.js');
  const base=Object.getPrototypeOf(VestaHomeCard.prototype);
  const physical={entry_id:'desk-note',product:'Note'},flagship={entry_id:'another-board'};
  const capabilities={boards:[flagship,physical],has_hidden_boards:true,logical_values:[],glyphs:{}};
  const connected=[];
  const workspace={
    _hass:{},isConnected:true,loadGeneration:0,draft:{},
    hasAttribute:name=>name==='workspace',
    currentSession:{ready:true},updateLiveBoardAction(){},build(){},startCurrentMotion(){},
    connectStartupBoard:target=>connected.push(target),
    update(){},settingsLinkHandler(){},syncBoardHeading(){},applyBoardAppearance(){},
    nativeRoomRefresh:{refresh:async()=>{}},initialRoomSetup:{check(){}},metadataWatch:{resume(){}},
  };
  await base.load.call(workspace,capabilities);
  assert.deepEqual(connected,[physical]);
  globalThis.location.search='';
  const preferred={entry_id:'preferred-note',product:'Note'};
  for(const has_hidden_boards of [false,true]){
    connected.length=0;
    await base.load.call(workspace,{
      ...capabilities,boards:[flagship,physical,preferred],preferred_entry_id:preferred.entry_id,has_hidden_boards,
    });
    assert.deepEqual(connected,[preferred]);
  }
});

test('A replaced workspace load cannot resume room or metadata work',async t=>{
  const previous=Object.getOwnPropertyDescriptor(globalThis,'location');
  Object.defineProperty(globalThis,'location',{value:{search:''},configurable:true});
  t.after(()=>previous?Object.defineProperty(globalThis,'location',previous):delete globalThis.location);
  const {VestaHomeCard}=await import('../../custom_components/vestahome/frontend/dashboard-card.js');
  const base=Object.getPrototypeOf(VestaHomeCard.prototype);
  let release;
  const requests=[],read=new Promise(resolve=>{release=resolve;});
  const workspace={
    _hass:{},isConnected:true,loadGeneration:0,draft:{},
    hasAttribute:name=>name==='workspace',
    currentSession:{ready:true},
    updateLiveBoardAction(){},build(){},startCurrentMotion(){},applyBoardAppearance(){},syncBoardHeading(){},
    connectStartupBoard(){requests.push('read');return read;},
    update(){requests.push('render');},settingsLinkHandler(){requests.push('links');},
    nativeRoomRefresh:{refresh:async()=>requests.push('rooms')},metadataWatch:{resume(){requests.push('watch');}},
  };
  const held=base.load.call(workspace,{boards:[{entry_id:'one'}],logical_values:[],glyphs:{}});
  await Promise.resolve();
  assert.deepEqual(requests,['read']);
  ++workspace.loadGeneration;
  release();
  await held;
  assert.deepEqual(requests,['read']);
});

test('Dashboard card keeps compact compose before the refresh divider and omits redundant current label',()=>{
  const index=readFileSync(new URL('../../custom_components/vestahome/frontend/dashboard-card.js',import.meta.url),'utf8');
  const card=index.slice(index.indexOf('class VestaHomeCard extends'));
  assert.match(card,/class="card-board-actions"><a data-compose class="primary">compose<\/a><nav class="board-action-rail"/);
  assert.doesNotMatch(card,/>Current board</);
  const styles=readFileSync(new URL('../../custom_components/vestahome/frontend/styles.js',import.meta.url),'utf8');
  assert.match(styles,/card-board-actions \[data-compose\][^}]*height:36px;min-height:36px/);
  assert.match(styles,/\.card-shell>\.foot\{align-items:center;min-block-size:36px;/);
  assert.match(styles,/\.card-shell>\.foot \[data-health\]\{font-size:12\.6px;/);
  assert.match(styles,/\.card-shell>\.foot \[data-compose\]\{font-size:14\.7px;/);
});

test('Card room and board identity share native icon/name metadata and preserve explicit No room',()=>withRecordDom(()=>{
  const board={entry_id:'one',name:'Board'},hass={devices:{one:{config_entries:['one'],area_id:'kitchen'}},areas:{kitchen:{name:'Kitchen',icon:'mdi:faucet'}}};
  const room=boardRoom(board,hass);assert.equal(room.children[0].getAttribute('icon'),'mdi:faucet');assert.equal(room.children[1].textContent,'Kitchen');
  assert.equal(boardIdentity(board,hass).querySelector('.board-identity-room').children[1].textContent,'Kitchen');
  const unassigned=boardRoom({...board,area_id:null},hass);assert.notEqual(unassigned.children[1].textContent,'Kitchen');assert.equal(unassigned.children[0].getAttribute('icon'),'mdi:map-marker-outline');
}));

test('Card room refresh uses current public area names/icons and text-only labels',()=>withRecordDom(()=>{
  const board={entry_id:'one',area_id:'room'},hass={areas:{room:{name:'Office',icon:'mdi:laptop'}}};
  assert.equal(boardRoom(board,hass).children[1].textContent,'Office');
  const next=boardRoom(board,{areas:{room:{name:'<Kitchen>',icon:'mdi:faucet'}}});
  assert.equal(next.children[1].textContent,'<Kitchen>');assert.equal(next.children[0].getAttribute('icon'),'mdi:faucet');assert.equal(next.children[0].getAttribute('aria-hidden'),'true');
}));

test('Cards source the room and alias from the same device when both Playgrounds share an entry',()=>withRecordDom(()=>{
  const device=(target,area_id,name_by_user)=>({identifiers:[['vestahome',target]],config_entries:['shared'],area_id,name_by_user});
  const devices={note:device(VIRTUAL_NOTE_WORKSPACE_TARGET_ID,'office','Desk'),flagship:device('shared','lounge','Wall')};
  const hass={devices,areas:{office:{name:'Office'},lounge:{name:'Lounge'}}};
  const room=id=>boardIdentity({entry_id:id},hass).querySelector('.board-identity-room').children[1].textContent;
  assert.equal(room('shared'),'Lounge');
  assert.equal(room(VIRTUAL_NOTE_WORKSPACE_TARGET_ID),'Office');
  delete devices.flagship;
  assert.equal(room('shared'),boardRoom({entry_id:'missing'},hass).children[1].textContent);
}));
