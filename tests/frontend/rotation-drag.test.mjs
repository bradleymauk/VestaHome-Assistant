import test from 'node:test';
import './library-session.mjs';
import assert from 'node:assert/strict';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationTargetPreview} from '../../custom_components/vestahome/frontend/rotation-target-preview.js';
import {LibraryBoardPresentation} from '../../custom_components/vestahome/frontend/library-board-presentation.js';
import {CAPTURED_BOARD_SOURCE_ID} from '../../custom_components/vestahome/frontend/rotation-blank-source.js';

const id='00000000-0000-4000-8000-000000000001';
const frame=(product,value)=>{
  const [rows,columns]=product==='Note'?[3,15]:[6,22];
  return {version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill(value))};
};

function fixture(product){
  const note=product==='Note',requests=[],button={setAttribute(){}},library={open:true,querySelectorAll:()=>[]};
  const board={id,revision:'7',category_id:'saved',can_move:false};
  const item={...board,device_type:product,trashed:false,name:'Private source',
    message:frame(product,'B'),ownership:{private:true},last_saver:{name:'Alice'}};
  const workspace={isConnected:true,values:new Set(['A','B','Blank']),_hass:{user:{id:'alice',is_admin:true},connection:{connected:true}}};
  const client={product,generation:1,hass:workspace._hass,async get(...args){requests.push(args);return item;}};
  const pageScope={generation:'8',connection:1},binding={record:board,item};
  const presentation=Object.assign(Object.create(LibraryBoardPresentation.prototype),{
    view:'boards',client,host:{hidden:false},reviewPage:pageScope,selected:new Set([id]),
    rowBindings:new Map([[id,binding]]),visibleEntries:()=>[board],
  });
  const owner={working:false,library,workspace,client,view:'boards',galleryReady:true,pageScope,thumbnailScope:pageScope,
    selected:{...item,message:frame(product,'A')},pageEntries:[board],thumbnailPayloads:new Map([[id,item]]),
    noteLibraryOpener:note,boardPresentation:presentation,run:(_,action)=>action(()=>{})};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{active:true,boardsNav:{open:true},
    host:{hidden:false,querySelector:()=>button},owner,entries:[],render(){},target:{value:'scheduled-target'},
    layout:{draftTiming:{frequency:5,duration:20},setAddSourceMode(){},clearDrag(){}},carousel:{host:{querySelectorAll:()=>[]}}});
  return {editor,owner,client,workspace,requests,board,item,binding,button,row:{dataset:{item:id}}};
}

test('Rotation source dragging owns a copy before the Library move gesture can clear it',()=>{
  const {editor,row,owner}=fixture('Flagship'),data=new Map([['application/x-vestahome-library','old']]);
  let stopped=false;
  const event={target:{closest:()=>row},stopPropagation(){stopped=true;},dataTransfer:{clearData(){data.clear();},setData(key,value){data.set(key,value);}}};
  assert.equal(editor.startSourceDrag(event),true);
  assert.equal(stopped,true);assert.equal(event.dataTransfer.effectAllowed,'copy');assert.deepEqual([...data],[['text/vestahome-board',id]]);
  owner.working=true;stopped=false;assert.equal(editor.startSourceDrag(event),false);assert.equal(stopped,false);
  owner.working=false;owner.isCarouselMutationPending=()=>true;
  assert.equal(editor.canDragSource(row),false);
  owner.isCarouselMutationPending=()=>false;owner.pageEntries=[];
  assert.equal(editor.canDragSource(row),false);
});

for(const product of ['Flagship','Note']){
  test(product+' appends the exact reviewed frame, name and private saver together through inline Schedule',async()=>{
    const {editor,owner,workspace,requests,board,item,binding,row,button}=fixture(product);
    binding.item=null;owner.thumbnailPayloads.clear();
    editor.syncSourceActions();assert.equal(button.disabled,true);
    assert.equal(editor.canDragSource(row),false);await editor.add(id);assert.equal(requests.length,0);
    binding.item=item;owner.thumbnailPayloads.set(id,item);
    editor.syncSourceActions();assert.equal(button.disabled,false);
    assert.equal(editor.canDragSource(row),true);
    await editor.add();await editor.add(id);
    assert.equal(requests.length,2);
    for(const [identity,command,,options] of requests){
      assert.equal(identity,id);assert.equal(command,'get');assert.equal(options.expectedRevision,board.revision);
    }
    assert.equal(editor.entries.length,2);
    const [first]=editor.entries;
    assert.deepEqual(first.message,item.message);assert.notEqual(first.message,item.message);assert.equal(first.name,item.name);
    assert.deepEqual(editor.occurrencePresentation.get(first.id),{id:first.id,board:id,private:true,synced:true,last_saver:item.last_saver});
    editor.scheduleMode=true;editor.layout.scheduleTiming={local:{value:'2027-01-01T12:00',reportValidity:()=>true},repeat:{value:'once'}};
    editor.activateTarget=async()=>editor.target.value;
    const target={entry_id:'native',shared_board:editor.target.value,product,publication_mode:'connected'};
    Object.assign(workspace,{entryId:target.entry_id,session:{entryId:target.entry_id,canSchedule:true},
      capabilities:{boards:[target]},notePlayground:{physicalTarget:target,scheduleReady:true}});
    editor.targetPreview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor});
    let scheduled;
    workspace.schedulePanel={createRotationInline(payload,check,_control,_target,_source,privacy){check();scheduled={payload,privacy};}};
    await editor.schedule();
    assert.equal(scheduled.privacy,true);
    assert.deepEqual(scheduled.payload.message.definition,editor.definition());
  });

  test(product+' refuses a replaced, deleted or retired source without mutating the draft',async()=>{
    for(const change of ['revision','delete','category','product','selection','page','role','generation','navigation','disconnect']){
      const {editor,owner,client,item,workspace}=fixture(product),read=Promise.withResolvers();
      client.get=()=>read.promise;
      const pending=editor.add(id),result=structuredClone(item);
      if(change==='revision')result.revision='8';
      if(change==='delete')result.trashed=true;
      if(change==='category')result.category_id='moved';
      if(change==='product')result.device_type=product==='Note'?'Flagship':'Note';
      if(change==='selection'){owner.selected=null;owner.boardPresentation.selected.clear();}
      if(change==='page'){owner.pageScope=null;owner.boardPresentation.reviewPage=null;}
      if(change==='role')workspace._hass.user.is_admin=false;
      if(change==='generation')client.generation++;
      if(change==='navigation')editor.sourceNavigationRevision=2;
      if(change==='disconnect')workspace._hass.connection.connected=false;
      read.resolve(result);
      await assert.rejects(pending,error=>['stale_revision','owned_cancelled'].includes(error.code),change);
      assert.deepEqual(editor.entries,[]);assert.equal(editor.selected,undefined);assert.equal(editor.occurrencePresentation,undefined);
    }
  });
}

test('Add Current uses selected physical Note B through a held read and never falls back to active A',async()=>{
  for(const change of ['none','quiet-reselect','hide','reselection','authority','offline','unavailable','stale','readback','stream']){
    const {editor,owner,workspace,button}=fixture('Note'),read=Promise.withResolvers(),painted=[];
    const target=entry_id=>({entry_id,name:entry_id,publication_mode:'direct',product:'Note',virtual:false,visible:true});
    const a=target('a'),b=target('b');
    workspace.capabilities={note_boards:[a,b]};
    workspace.notePlayground={physicalTarget:a,isDirectPhysical:true,available:true,scheduleReady:false,targetOriginal:()=>null,
      draft:{message:()=>frame('Note','A')},snapshot:{visible:true,bits:frame('Note','A').bits.flat()}};
    workspace._hass.callWS=()=>assert.fail('An alternate observation cannot poll Current');
    let observe;
    Object.assign(workspace._hass.connection,{addEventListener(){},removeEventListener(){},
      async subscribeMessage(update,request){
        assert.deepEqual(request,{type:'vestahome/subscribe',product:'Note',entry_id:'b'});
        observe=update;update({sequence:1,state:await read.promise});return ()=>{};
      }});
    owner.board=(_,message)=>painted.push(message);
    editor.target.value='b';editor.addCurrent={};
    editor.targetPreview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor,resetVisual(){},showCurrentStatus(){},status:{}});
    editor.sync=()=>{editor.targetPreview.update();editor.syncSourceActions();};
    const pending=editor.selectNativeTarget();
    assert.equal(editor.addCurrent.disabled,true);assert.equal(button.disabled,false);
    editor.addNativeBoard(true);assert.equal(editor.entries.length,0);
    editor.addNativeBoard(false);assert.deepEqual(editor.entries[0].message,frame('Note','A'));
    assert.equal(editor.canScheduleTarget,false);assert.equal(editor.canPublishNativeTarget,false);
    read.resolve({read_success:change!=='unavailable',stale:change==='stale',current:frame('Note','B'),
      publish_status:'idle',readback_status:change==='readback'?'pending':'idle'});await pending;
    if(change==='stream')workspace.notePlayground.generation=2;
    if(change==='hide')b.visible=false;
    if(change==='reselection')editor.targetSelectionRevision++;
    if(change==='authority')workspace._hass.user.id='bob';
    if(change==='offline')workspace._hass.connection.connected=false;
    editor.syncSourceActions();
    const accepted=change==='none'||change==='quiet-reselect';
    assert.equal(editor.canScheduleTarget,accepted,change);assert.equal(editor.canPublishNativeTarget,accepted,change);
    assert.equal(editor.addCurrent.disabled,!accepted,change);
    if(change==='readback'){
      const state={current:frame('Note','B'),read_success:true,stale:false,publish_status:'acknowledged'};
      observe({sequence:2,state:{...state,readback_status:'matched'}});
      assert.equal(editor.canScheduleTarget,true);assert.equal(editor.addCurrent.disabled,false);
      observe({sequence:3,state:{...state,readback_status:'pending'}});
      assert.equal(editor.canScheduleTarget,false);assert.equal(editor.addCurrent.disabled,true);
    }
    editor.addNativeBoard(true);assert.equal(editor.entries.length,accepted?2:1,change);
    if(accepted){
      assert.deepEqual(painted.at(-1),frame('Note','B'));
      assert.deepEqual(editor.entries[1].message,painted.at(-1));assert.equal(editor.entries[1].board,CAPTURED_BOARD_SOURCE_ID);
      const calls=[];
      workspace._hass.callWS=async wire=>{
        assert.equal(wire.type,'vestahome/schedules');
        const request=JSON.parse(wire.payload);calls.push(request);
        assert.equal(request.target_id,'b');assert.equal(request.op,'rotation_start');
        assert.deepEqual(request.definition.entries[1].message,frame('Note','B'));
        if(!request.confirmed)throw Object.assign(new Error('Quiet Hours'),{code:'quiet_hours'});
        return {payload:JSON.stringify({target_id:'b',original:{operation:request.operation,state:'active'}})};
      };
      editor.reviewPublication=async(prepared,entries)=>{
        assert.equal(prepared.quiet_blocked,true);assert.deepEqual(entries[1].message,frame('Note','B'));
        if(change==='quiet-reselect'){editor.target.value='a';editor.targetSelectionRevision++;}
        return true;
      };
      await editor.publish();
      assert.deepEqual(calls.map(row=>row.confirmed),change==='none'?[false,true]:[false]);
      assert.equal(new Set(calls.map(row=>row.operation)).size,1);
    }
  }
});
