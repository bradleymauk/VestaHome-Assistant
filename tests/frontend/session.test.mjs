import test from 'node:test';
import {browserUser} from './library-session.mjs';
import assert from 'node:assert/strict';
import { Draft } from '../../custom_components/vestahome/frontend/editor.js';
import { BoardSession,canUseCurrent,publishBoardDraft } from '../../custom_components/vestahome/frontend/session.js';

const values=new Set(['Blank','A']);
const draft=()=>new Draft({'A':'A'});
const state=()=>({current:draft().message(),read_success:true,stale:false,publish_status:'idle',readback_status:'idle'});
const deferred=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return{promise,resolve,reject};};
function fake() {
  const handlers=new Map(),callbacks=[],commands=[]; let removed=0;
  const connection={connected:true,addEventListener:(n,f)=>handlers.set(n,f),removeEventListener:(n,f)=>{if(handlers.get(n)===f)handlers.delete(n);},subscribeMessage:async cb=>{callbacks.push(cb);return()=>{removed++;};}};
  const hass={connection,user:{...browserUser(),is_admin:true},callWS:async command=>{commands.push(command);return{publish_status:'acknowledged',operation:command.operation};}};
  return{hass,handlers,callbacks,commands,get removed(){return removed;}};
}

test('late subscription resolution and stale callback are released/fenced',async()=>{
  const f=fake(), pending=deferred(); let removed=0;
  f.hass.connection.subscribeMessage=async cb=>{f.callbacks.push(cb);return pending.promise;};
  const session=new BoardSession(()=>{}); const loading=session.connect(f.hass,'old',values);
  session.disconnect(); pending.resolve(()=>{removed++;}); await loading;
  f.callbacks[0]({sequence:1,state:state()}); assert.equal(session.state,null); assert.equal(removed,1); assert.equal(f.handlers.size,0);
});

test('First accepted state clears obsolete setup availability notices while preserving uncertain-send feedback',async()=>{
  for(const [notice,expected] of [['No selected board is loaded. Check integration settings, then Reconnect.',''],['Unable to load boards. Administrator access is required.',''],['Delivery uncertain. Check the original outcome.','Delivery uncertain. Check the original outcome.']]){
    const f=fake(),session=new BoardSession(()=>{});session.notice=notice;
    try{await session.connect(f.hass,'board',values);assert.equal(session.notice,notice);f.callbacks[0]({sequence:1,state:state()});assert.equal(session.notice,expected);assert.equal(session.ready,true);assert.deepEqual(f.commands,[]);}
    finally{session.disconnect();}
  }
});

test('ordered events, malformed content and terminal closure gate sending',async()=>{
  const f=fake(), session=new BoardSession(()=>{});await session.connect(f.hass,'board',values);
  f.callbacks[0]({sequence:2,state:state()}); assert.ok(canUseCurrent(session));
  f.callbacks[0]({sequence:1,state:{current:null}});assert.ok(canUseCurrent(session));
  f.callbacks[0]({sequence:3,state:{current:null}});assert.equal(session.ready,false);
  f.callbacks[0]({closed:true});assert.equal(canUseCurrent(session),false);session.disconnect();
});

test('Terminal closure retires its callback and releases a late subscription without replay',async()=>{
  const f=fake(),held=deferred();let disposed=0;
  f.hass.connection.subscribeMessage=async cb=>{f.callbacks.push(cb);return held.promise;};
  const session=new BoardSession(()=>{}),connecting=session.connect(f.hass,'board',values);
  f.callbacks[0]({closed:true,code:'unauthorized'});f.callbacks[0]({sequence:1,state:state()});
  assert.equal(session.ready,false);assert.equal(canUseCurrent(session),false);
  held.resolve(()=>disposed++);await connecting;assert.equal(disposed,1);assert.deepEqual(f.commands,[]);session.disconnect();
});

test('Repeated ready events do not replace an already pending read subscription',async()=>{
  const f=fake(),held=deferred();f.hass.connection.subscribeMessage=async cb=>{f.callbacks.push(cb);return held.promise;};
  const session=new BoardSession(()=>{}),connecting=session.connect(f.hass,'board',values);
  for(let index=0;index<100;index++)f.handlers.get('ready')();
  assert.equal(f.callbacks.length,1);held.resolve(()=>{});await connecting;session.disconnect();
});

test('Restart keeps reconnect visible across a failed subscription and resumes only the read stream',async()=>{
  const original=globalThis.setTimeout,clear=globalThis.clearTimeout,timers=[];
  globalThis.setTimeout=(callback,delay)=>{timers.push({callback,delay});return timers.length;};globalThis.clearTimeout=()=>{};
  const f=fake(),session=new BoardSession(()=>{}),subscribe=f.hass.connection.subscribeMessage;
  try{
    await session.connect(f.hass,'board',values);f.callbacks[0]({sequence:1,state:state()});
    f.handlers.get('disconnected')();
    assert.equal(session.reconnecting,true);assert.equal(canUseCurrent(session),false);
    f.hass.connection.subscribeMessage=async()=>{throw Error('Home Assistant still starting');};
    f.handlers.get('ready')();await Promise.resolve();
    assert.equal(session.reconnecting,true);assert.equal(timers[0].delay,1000);
    f.hass.connection.subscribeMessage=subscribe;timers[0].callback();await Promise.resolve();
    f.callbacks[1]({sequence:1,state:state()});
    assert.equal(session.reconnecting,false);assert.equal(session.ready,true);assert.deepEqual(f.commands,[]);
  }finally{session.disconnect();globalThis.setTimeout=original;globalThis.clearTimeout=clear;}
});

test('Native reload silently reattaches only the cached stream; no notifications, reads or sends',async()=>{
  const original=globalThis.setTimeout,clear=globalThis.clearTimeout,timers=[];
  globalThis.setTimeout=(callback,delay)=>{timers.push({callback,delay});return timers.length;};globalThis.clearTimeout=()=>{};
  const f=fake(),session=new BoardSession(()=>{});
  try{
    await session.connect(f.hass,'board',values);f.callbacks[0]({sequence:1,state:state()});const previous=session.state;
    f.callbacks[0]({closed:true,code:'board_unavailable'});assert.equal(session.ready,false);assert.equal(timers[0].delay,1000);timers[0].callback();await Promise.resolve();
    assert.equal(f.callbacks.length,2);assert.equal(session.state,previous);f.callbacks[1]({sequence:1,state:state()});assert.equal(session.ready,true);assert.equal(session.notice,'');assert.deepEqual(f.commands,[]);
    f.callbacks[1]({closed:true,code:'unauthorized'});assert.equal(timers.length,1);session.disconnect();
  }finally{session.disconnect();globalThis.setTimeout=original;globalThis.clearTimeout=clear;}
});

for(const product of ['Note','Flagship'])for(const permits of [false,true]){
  test(product+' physical streams retire held consent on peer changes, permits='+permits,async()=>{
    const f=fake(),session=new BoardSession(()=>{}),editor=new Draft({A:'A'},product);
    const current={...state(),current:editor.message()};
    let sequence=0,preparations=0,executions=0,confirmations=0;
    const emit=changes=>f.callbacks[0]({sequence:++sequence,state:{...current,...changes}});
    const prepare=permits?async()=>{preparations++;return {execute(){executions++;}};}:null;
    try{
      await session.connect(f.hass,'board',values,{product});
      for(const change of [{publish_status:'sending'},{readback_status:'pending'}]){
        emit({publish_status:'delivery_uncertain'});
        assert.equal(canUseCurrent(session),true);
        const confirm=review=>{
          assert.equal(review.uncertain,true);
          confirmations++;
          emit(change);
          return true;
        };
        assert.equal(await publishBoardDraft(session,editor,'',{}, {confirm,prepare}),false);
        assert.equal(canUseCurrent(session),false);
        assert.equal(await publishBoardDraft(session,editor,'',{}, {confirm,prepare}),false);
      }
      assert.equal(confirmations,2);
      assert.equal(preparations,permits?2:0);
      assert.equal(executions,0);
      assert.equal(f.callbacks.length,1);
      assert.deepEqual(f.commands,[]);
    }finally{session.disconnect();}
  });
}

test('Note and Flagship clear Current on visibility or authority loss and retain it during a native reload',async()=>{
  for(const product of ['Note','Flagship']){
    for(const code of ['board_visibility_changed','unauthorized','board_unavailable']){
      const f=fake(),session=new BoardSession(()=>{});
      f.hass.user={id:'admin',is_admin:true};
      try{
        await session.connect(f.hass,'board',values,{product});
        const current={...state(),current:new Draft({'A':'A'},product).message()};
        f.callbacks[0]({sequence:1,state:current});
        assert.equal(session.state,current);
        f.callbacks[0]({closed:true,code});
        f.callbacks[0]({sequence:2,state:current});
        assert.equal(session.state,code==='board_unavailable'?current:null);
        assert.equal(session.ready,false);
      }finally{session.disconnect();}
    }
  }
});

test('A stream cannot repaint after an administrator change on the same HA facade',async()=>{
  const f=fake(),session=new BoardSession(()=>{});
  f.hass.user={id:'admin',is_admin:true};
  await session.connect(f.hass,'board',values);
  f.callbacks[0]({sequence:1,state:state()});
  f.hass.user.id='another-admin';
  f.callbacks[0]({sequence:2,state:state()});
  assert.equal(session.state,null);
  assert.equal(canUseCurrent(session),false);
  session.disconnect();
});

test('Reload reattachment has a finite retry budget and old targets cannot resume',async()=>{
  const original=globalThis.setTimeout,clear=globalThis.clearTimeout,timers=[];
  globalThis.setTimeout=(callback,delay)=>{timers.push({callback,delay});return timers.length;};globalThis.clearTimeout=()=>{};
  const f=fake(),session=new BoardSession(()=>{});
  try{
    await session.connect(f.hass,'board',values);f.hass.connection.subscribeMessage=async()=>{throw new Error('unavailable');};f.callbacks[0]({closed:true,code:'board_unavailable'});
    for(let index=0;index<5;index++){timers[index].callback();await Promise.resolve();await Promise.resolve();}
    assert.deepEqual(timers.map(timer=>timer.delay),[1000,2000,4000,8000,15000]);assert.equal(session.ready,false);assert.deepEqual(f.commands,[]);
    const count=timers.length;session.disconnect();timers[0].callback();await Promise.resolve();assert.equal(timers.length,count);
  }finally{session.disconnect();globalThis.setTimeout=original;globalThis.clearTimeout=clear;}
});

test('virtual Playground status is explicit and does not claim physical readback',async()=>{
  const f=fake(),session=new BoardSession(()=>{});await session.connect(f.hass,'playground',values);
  f.callbacks[0]({sequence:1,state:{...state(),virtual:true}});
  await publishBoardDraft(session,draft(),'');
  assert.match(session.notice,/Published locally to Playground/);assert.doesNotMatch(session.notice,/observed readback/);
  f.hass.callWS=async()=>{throw new Error('synthetic');};await publishBoardDraft(session,draft(),'');assert.match(session.notice,/Refresh local Current/);assert.doesNotMatch(session.notice,/Delivery/);
  f.callbacks[0]({sequence:2,state:{...state(),virtual:'true'}});assert.equal(session.ready,false);session.disconnect();
});

test('Virtual transition hints admit existing bounded options, never malformed or physical hints',async()=>{
  const f=fake(),session=new BoardSession(()=>{});await session.connect(f.hass,'playground',values);
  let sequence=0;
  for(const hint of [null,{}, {strategy:'row',step_size:2}, {strategy:'column',step_interval_ms:2147483647}]){f.callbacks[0]({sequence:++sequence,state:{...state(),virtual:true,playground_transition:hint}});assert.equal(session.ready,true);}
  for(const hint of [[],true,{extra:'private'},{strategy:''},{step_size:2},{strategy:'row',step_size:0},{strategy:'row',step_size:true},{strategy:'row',step_interval_ms:-1},{strategy:'row',step_interval_ms:2147483648}]){f.callbacks[0]({sequence:++sequence,state:{...state(),virtual:true,playground_transition:hint}});assert.equal(session.ready,false);}
  f.callbacks[0]({sequence:++sequence,state:{...state(),playground_transition:{strategy:'row'}}});assert.equal(session.ready,false);session.disconnect();
});

for(const virtual of [false,true])for(const change of ['draft','authority','cancel']){
  test(`Flagship direct Quiet Hours review checks the same draft and actor before dispatch, virtual=${virtual}, change=${change}`,async()=>{
    const f=fake(),session=new BoardSession(()=>{}),message=draft(),held=deferred(),shown=deferred();
    try{
      await session.connect(f.hass,'board',values);
      f.callbacks[0]({sequence:1,state:{...state(),virtual}});
      session.quietBlocked=true;
      const attempt=publishBoardDraft(session,message,null,{}, {confirm:review=>{shown.resolve(review);return held.promise;}});
      assert.equal((await shown.promise).quiet,true);
      if(change==='draft')message.type('A');
      if(change==='authority')f.hass.user.id='replaced';
      held.resolve(change!=='cancel');
      assert.equal(await attempt,false);
      assert.deepEqual(f.commands,[]);
      assert.equal(session.pendingPublication,undefined);
    }finally{session.disconnect();}
  });
}

test('one send binds a complete snapshot and suppresses duplicates',async()=>{
  const f=fake(), pending=deferred(), session=new BoardSession(()=>{});await session.connect(f.hass,'board',values);
  f.callbacks[0]({sequence:1,state:state()});
  f.hass.callWS=command=>{f.commands.push(command);return pending.promise;};
  const board=draft();board.write('A');const sending=publishBoardDraft(session,board,'row');
  await publishBoardDraft(session,board,'row');board.select(2);board.write('A');
  pending.resolve({publish_status:'acknowledged',operation:f.commands[0].operation});await sending;
  assert.equal(f.commands.length,1);assert.equal(JSON.parse(f.commands[0].message).bits[0][2],'Blank');
  assert.match(session.notice,/Newer edits/);assert.equal(session.state.current.bits[0][0],'Blank');session.disconnect();
});

test('send snapshots explicit tuning and omits every option for Classic',async()=>{
  for(const strategy of ['', 'column']) {
    const f=fake(),pending=deferred(),session=new BoardSession(()=>{});await session.connect(f.hass,'board',values);
    f.callbacks[0]({sequence:1,state:state()});f.hass.callWS=command=>{f.commands.push(command);return pending.promise;};
    const tuning={step_size:2,step_interval_ms:100};const work=publishBoardDraft(session,draft(),strategy,tuning);tuning.step_size=99;
    pending.resolve({publish_status:'acknowledged',operation:f.commands[0].operation});await work;
    if(strategy) {assert.equal(f.commands[0].step_size,2);assert.equal(f.commands[0].step_interval_ms,100);}
    else for(const field of ['strategy','step_size','step_interval_ms'])assert.equal(Object.hasOwn(f.commands[0],field),false);
    session.disconnect();
  }
});

test('target replacement fences old acknowledgement and refresh responses',async()=>{
  for(const action of ['send','refresh']) {
    const f=fake(), pending=deferred(),session=new BoardSession(()=>{});await session.connect(f.hass,'old',values);
    f.callbacks[0]({sequence:1,state:state()});f.hass.callWS=()=>pending.promise;
    const work=action==='send'?publishBoardDraft(session,draft(),'row'):session.refresh();
    await session.connect(f.hass,'new',values);pending.resolve(state());await work;
    assert.equal(session.state,null);assert.equal(session.entryId,'new');session.disconnect();
  }
});

test('A send retired by stream loss leaves the reconnect notice and releases its action slot',async()=>{
  const f=fake(),held=deferred(),session=new BoardSession(()=>{});
  try{
    await session.connect(f.hass,'board',values);
    f.callbacks[0]({sequence:1,state:state()});
    f.hass.callWS=command=>{f.commands.push(command);return held.promise;};
    const sending=publishBoardDraft(session,draft(),'row');
    f.hass.connection.connected=false;
    f.handlers.get('disconnected')();
    held.resolve({publish_status:'acknowledged'});
    await sending;
    assert.match(session.notice,/Connection lost/);
    assert.equal(session.busy,false);
    assert.equal(canUseCurrent(session),false);
    assert.equal(f.commands.length,1);
    f.hass.connection.connected=true;
    f.handlers.get('ready')();
    f.callbacks[1]({sequence:1,state:state()});
    assert.equal(canUseCurrent(session),false);
    assert.equal(f.commands.length,1);
    const operation=f.commands[0].operation;
    f.hass.callWS=async command=>{
      f.commands.push(command);
      return command.operation?{operation,entry_id:'board',state:'published'}:state();
    };
    assert.equal(await session.refresh(),true);
    assert.equal(canUseCurrent(session),true);
    assert.deepEqual(f.commands.map(c=>c.type),['vestahome/send','vestahome/current','vestahome/refresh']);
    assert.equal(f.commands[1].operation,operation);
  }finally{session.disconnect();}
});

for(const virtual of [false,true])test('A lost direct reply on reload checks one original, without resend, virtual='+virtual,async()=>{
  const f=fake(),first=new BoardSession(()=>{}),reopened=new BoardSession(()=>{});
  try{
    await first.connect(f.hass,'board',values);
    f.callbacks[0]({sequence:1,state:{...state(),virtual}});
    f.hass.callWS=async command=>{f.commands.push(command);throw new Error('lost');};
    await publishBoardDraft(first,draft(),'');
    first.disconnect();
    await reopened.connect(f.hass,'board',values);
    f.callbacks[1]({sequence:1,state:{...state(),virtual}});
    assert.equal(canUseCurrent(reopened),false);
    const {operation}=f.commands[0];
    assert.equal(reopened.pendingPublication,operation);
    f.hass.callWS=async command=>{
      f.commands.push(command);
      return command.operation?{operation,entry_id:'board',state:'published'}:{...state(),virtual};
    };
    assert.ok(await reopened.refresh());
    assert.equal(canUseCurrent(reopened),true);
    assert.deepEqual(f.commands.map(c=>c.type),['vestahome/send','vestahome/current','vestahome/refresh']);
    assert.equal(f.commands[1].operation,operation);
  }finally{first.disconnect();reopened.disconnect();}
});

test('Matching Current cannot retire an uncertain original without review and a second exact check',async()=>{
  const f=fake(),session=new BoardSession(()=>{});
  try{
    await session.connect(f.hass,'board',values);f.callbacks[0]({sequence:1,state:state()});
    f.hass.callWS=async command=>{
      f.commands.push(command);
      if(command.type==='vestahome/send')throw new Error('lost');
      return command.operation?{operation:command.operation,entry_id:'board',state:'uncertain'}:state();
    };
    await publishBoardDraft(session,draft(),'');
    assert.equal(await session.refresh(async()=>false),false);
    assert.equal(canUseCurrent(session),false);
    assert.ok(await session.refresh(async()=>true));
    assert.equal(canUseCurrent(session),true);
    assert.equal(f.commands.filter(c=>c.type==='vestahome/send').length,1);
    assert.deepEqual(f.commands.filter(c=>c.type==='vestahome/current').map(c=>c.operation),Array(3).fill(f.commands[0].operation));
  }finally{session.disconnect();}
});

test('Blocked, occupied and unreadable tab storage each prevent direct dispatch',async()=>{
  const f=fake(),session=new BoardSession(()=>{}),previous=globalThis.sessionStorage;
  try{
    await session.connect(f.hass,'board',values);f.callbacks[0]({sequence:1,state:state()});
    for(const getItem of [()=>{throw new Error('denied');},()=>'{invalid',()=>null]){
      globalThis.sessionStorage={getItem,setItem(){}};
      await publishBoardDraft(session,draft(),'');
      assert.match(session.notice,/No change was sent/);
    }
    assert.deepEqual(f.commands,[]);
  }finally{session.disconnect();globalThis.sessionStorage=previous;}
});

test('disconnect prevents send, reconnect resubscribes only, errors never retry',async()=>{
  const f=fake(),session=new BoardSession(()=>{});await session.connect(f.hass,'board',values);
  f.callbacks[0]({sequence:1,state:state()});f.hass.connection.connected=false;f.handlers.get('disconnected')();
  await publishBoardDraft(session,draft(),'row');assert.equal(f.commands.length,0);
  f.hass.connection.connected=true;f.handlers.get('ready')();await Promise.resolve();
  f.callbacks[1]({sequence:1,state:state()});
  f.hass.callWS=async command=>{f.commands.push(command);throw new Error('private upstream text');};
  await publishBoardDraft(session,draft(),'row');assert.equal(f.commands.length,1);assert.doesNotMatch(session.notice,/private upstream/);
  session.disconnect();assert.equal(f.handlers.size,0);
});

test('unsubscribe failures are consumed and do not retain handlers',async()=>{
  const f=fake();f.hass.connection.subscribeMessage=async()=>()=>Promise.reject(new Error('already removed'));
  const session=new BoardSession(()=>{});await session.connect(f.hass,'board',values);session.disconnect();await Promise.resolve();assert.equal(f.handlers.size,0);
});

test('refresh reply cannot overwrite a newer stream observation',async()=>{
  const f=fake(),pending=deferred(),session=new BoardSession(()=>{});await session.connect(f.hass,'board',values);
  f.callbacks[0]({sequence:1,state:state()});f.hass.callWS=()=>pending.promise;
  const refresh=session.refresh();const newer=state();newer.current.bits[0][0]='A';
  f.callbacks[0]({sequence:2,state:newer});pending.resolve(state());await refresh;
  assert.equal(session.state.current.bits[0][0],'A');session.disconnect();
});
