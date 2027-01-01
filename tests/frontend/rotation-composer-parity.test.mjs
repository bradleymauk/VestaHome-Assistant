import test from 'node:test';
import assert from 'node:assert/strict';
import {withRecordDom,recordNode} from './record-test-dom.mjs';
import {RotationComposerLayout} from '../../custom_components/vestahome/frontend/rotation-composer-layout.js';
import {RotationTargetPreview} from '../../custom_components/vestahome/frontend/rotation-target-preview.js';
import {SelectedBoardSession} from '../../custom_components/vestahome/frontend/session.js';
import {VIRTUAL_NOTE_PLAYBACK_TARGET_ID,VIRTUAL_NOTE_WORKSPACE_TARGET_ID} from '../../custom_components/vestahome/frontend/note-board-settings.js';
import {ROTATION_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationCarousel} from '../../custom_components/vestahome/frontend/rotation-components.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {friendlyDateTime} from '../../custom_components/vestahome/frontend/date-display.js';

const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';

test('Rotation publication wires the rendered mode and submit controls',()=>withRecordDom(document=>{
  const {editor,layout}=composer(document),calls=[];
  editor.setPublicationMode=scheduled=>calls.push(scheduled);
  editor.publishFromFooter=()=>calls.push('submit');
  editor.bindPublicationActions();
  for(const selector of ['[data-mode-now]','[data-mode-schedule]','[data-submit-rotation]'])
    layout.footer.querySelector(selector).onclick();
  assert.deepEqual(calls,[false,true,'submit']);
}));

test('Opening Rotations from Saved hands the Board rail back before layout or reads',async()=>{
  const library=recordNode('dialog'),status=recordNode('p');status.setAttribute('data-status','');library.append(status);
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{library,view:'saved'});
  let railOwner='saved';
  panel.recordRotations={resetNavigation(){railOwner=panel.view;}};
  panel.libraryLayout={view(){assert.equal(railOwner,'boards');}};
  panel.navigateLibraryItems=async()=>assert.equal(railOwner,'boards');
  await panel.loadLibraryView('boards',()=>{},{retainCategory:true,keepRotation:true});
});

test('Rotation navigation always chooses one section and cancels inline category editing',()=>{
  const calls=[],editor=Object.assign(Object.create(RotationEditor.prototype),{active:true,owner:{working:false,client:{unresolved:false},clearSelection:()=>calls.push('unselect')},savedSelect:{value:'selected'},navigation:{items:[{}]},boardsNav:{open:true},rotationsNav:{open:false},categories:{cancel:()=>calls.push('cancel')},browser:{clear:()=>calls.push('clear'),browse:()=>calls.push('read')},run:action=>action(()=>{}),sync:()=>{}});
  editor.chooseNavigation('rotations');assert.equal(editor.boardsNav.open,false);assert.equal(editor.rotationsNav.open,true);
  assert.equal(editor.savedSelect.value,'');
  editor.chooseNavigation('boards');assert.equal(editor.boardsNav.open,true);assert.equal(editor.rotationsNav.open,false);assert.deepEqual(calls,['unselect','cancel','read','unselect','cancel','clear']);
  editor.owner.working=true;editor.chooseNavigation('rotations');assert.equal(editor.boardsNav.open,true);assert.equal(editor.rotationsNav.open,false);
});

test('Rotation expander reads at the next Saved move receipt without waiting for the batch',async()=>{
  let checkpoint,reads=0;
  const header={};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{
    active:true,epoch:1,owner:{working:true,client:{unresolved:false},clearSelection(){},queueSavedMoveTab(button,open){
      assert.equal(button,header);checkpoint=open;return true;
    }},
    savedSelect:{value:'selected'},navigation:{loaded:true},boardsNav:{open:true},rotationsNav:{open:false,querySelector:()=>header},
    refreshRotationBrowse:()=>{reads++;},sync:()=>{},
  });
  await editor.chooseNavigation('rotations');
  assert.equal(editor.rotationsNav.open,false);
  await checkpoint(()=>{});
  assert.equal(editor.rotationsNav.open,true);
  assert.equal(editor.boardsNav.open,false);
  assert.equal(reads,1);
});
const event=(target,extra={})=>({target,clientX:2,clientY:2,preventDefault(){this.prevented=true;},stopPropagation(){this.stopped=true;},...extra});
function composer(document){
  // DOM-only support for the real shared calendar; no substitute calendar logic.
  if(!document.createTextNode){
    document.createTextNode=text=>({textContent:text});document.defaultView.navigator={language:'en-US'};
    document.documentElement={lang:'en-US'};
    document.createElement=tag=>{
      const node=recordNode(tag);node.ownerDocument=document;
      Object.defineProperty(node,'innerHTML',{set(html){
        if(html.includes('<input data-local')){const input=document.createElement('input');input.dataset.local='';node.append(input);}
        if(html.includes('<span></span>'))node.append(document.createElement('span'));
        if(html.includes('<select data-repeat')){const select=document.createElement('select');select.dataset.repeat='';select.value='once';node.append(select);}
      }});return node;
    };
  }
  const library=recordNode('dialog'),host=recordNode(),carouselHost=recordNode();library.open=true;carouselHost.dataset.rotationItems='';library.append(host);host.append(carouselHost);const actions=recordNode(),fields=recordNode(),publication=recordNode();publication.dataset.publication='';host.append(actions,fields,publication);
  actions.className='rotation-actions';
  for(const name of ['add-rotation-board','move-occurrence-left','move-occurrence-right','remove-rotation-occurrence']){const button=recordNode('button');button.setAttribute('data-'+name,'');actions.append(button);}
  for(const name of ['frequency','duration','rotation-name','rotation-category']){const label=recordNode('label'),input=recordNode(name==='rotation-category'?'select':'input');input.setAttribute('data-'+name,'');input.value=name==='frequency'?'5':name==='duration'?'20':'';label.append(input);fields.append(label);}
  for(const name of ['save','new','rotation-delete']){const button=recordNode('button');button.setAttribute('data-'+name,'');fields.append(button);}
  const modes=recordNode(),mode=recordNode(),publishActions=recordNode();mode.className='publish-mode';modes.append(mode);publication.append(modes,publishActions);
  for(const name of ['mode-now','mode-schedule','submit-rotation']){const button=recordNode('button');button.setAttribute('data-'+name,'');(name==='submit-rotation'?publishActions:mode).append(button);}const label=recordNode('label'),target=recordNode('select');label.append(target);publication.append(label);
  const transition=recordNode();transition.dataset.transition='';host.append(transition);
  library.append(recordNode('footer'));
  const source=recordNode('button');source.dataset.item=id(20);library.append(source);const workspace={isConnected:true,ownerDocument:document,shadowRoot:recordNode()},calls=[];
  const editor=Object.assign(Object.create(RotationEditor.prototype),{owner:{workspace,library,working:false,client:{unresolved:false},galleryReady:true,pageEntries:[{id:id(20),can_move:false}]},host,target,active:true,epoch:1,boardsNav:{open:true},entries:[{id:id(1),board:id(20),message:{same:true},transition:{strategy:'wave'}},{id:id(2),board:id(20),message:{same:true},transition:{strategy:'row'}}],selected:id(1)});
  const row=editor.owner.pageEntries[0],pageScope={generation:'1'};
  row.revision='2';
  workspace.values=new Set(['A']);
  editor.owner.run=(_,action)=>action(()=>{});
  editor.owner.selected=row;
  editor.owner.client.get=async identity=>{
    calls.push(identity);
    return {...row,device_type:editor.product,trashed:false,name:'Source',ownership:{private:true},
      message:{version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('A'))}};
  };
  Object.assign(editor.owner,{view:'boards',pageScope,thumbnailScope:pageScope,
    thumbnailPayloads:new Map([[row.id,{...row,device_type:'Flagship',trashed:false}]])});
  editor.carousel=new RotationCarousel(carouselHost,()=>{});let layout;editor.render=()=>{editor.carousel.render(editor.entries,editor.selected);layout?.sync();};layout=new RotationComposerLayout(editor);editor.layout=layout;editor.render();return {editor,layout,source,calls,fields};
}

test('Composer rehosts timing/publication/save controls, hides inline names and provides the shared empty/minimum hint',()=>withRecordDom(document=>{
  const {editor,layout,fields}=composer(document),footer=layout.footer;assert.equal(footer.parentElement.tag,'footer');assert.equal(editor.host.contains(footer),false);assert.equal(footer.children[0],editor.target.parentElement);assert.equal(footer.querySelector('[data-frequency]').closest('label').parentElement.className,'rotation-timing-group');assert.equal(fields.hidden,true);assert.equal(editor.host.querySelector('[data-move-occurrence-left]').hidden,true);assert.equal(footer.querySelector('[data-save]').dataset.buttonFamily,'Icon');
  const preview=editor.host.querySelector('.rotation-draft-preview'),caption=preview.querySelector('.rotation-preview-caption');
  assert.equal(layout.clear.parentElement,caption.parentElement);assert.equal(caption.parentElement.parentElement,preview);assert.equal(layout.clear.textContent,'clear');
  assert.equal(layout.clear.hidden,false);assert.equal(layout.clear.disabled,false);
  editor.entries=[];editor.markDraftClean();editor.render();
  assert.equal(layout.clear.hidden,true);assert.equal(layout.clear.disabled,true);assert.equal(caption.parentElement.parentElement,preview);
  fields.querySelector('[data-rotation-category]').value='loaded-category';editor.cleanDraft=null;editor.render();
  assert.equal(layout.clear.hidden,true);
  assert.equal(layout.empty.hidden,false);assert.match(layout.minimum.textContent,/at least two/);assert.match(footer.querySelector('[data-submit-rotation]').title,/at least two/);
  const frequency=footer.querySelector('[data-frequency]'),defaultFrequency=frequency.value;
  frequency.value='10';frequency.listeners.get('change')();assert.equal(layout.clear.hidden,false);
  frequency.value=defaultFrequency;frequency.listeners.get('input')();assert.equal(layout.clear.hidden,true);
  editor.entries=[{id:id(1),message:{}}];editor.render();
  assert.equal(layout.clear.hidden,false);assert.equal(layout.empty.hidden,true);assert.match(layout.minimum.textContent,/at least two/);
  editor.owner.working=true;layout.sync();assert.equal(layout.clear.hidden,false);assert.equal(layout.clear.disabled,true);
}));

test('A full editor sync keeps Clear hidden for an empty draft on either product',()=>withRecordDom(document=>{
  for(const product of ['Flagship','Note']){
    const {editor,layout,fields}=composer(document);
    Object.assign(editor,{addCurrent:recordNode('button'),tab:recordNode('button'),savedSelect:recordNode('select'),rotationsNav:recordNode('details')});
    editor.owner.client.owned=true;
    editor.owner.client.product=product;
    const detail=recordNode();detail.className='library-detail';editor.owner.library.append(detail);
    for(const name of ['check-original-publication','acknowledge','rotation-status']){
      const button=recordNode('button');button.setAttribute('data-'+name,'');editor.host.append(button);
    }
    editor.sync();
    assert.equal(layout.clear.hidden,false);
    editor.resetDraft();editor.sync();
    assert.equal(layout.clear.hidden,true,product);
    const timing=layout.footer.querySelector('[data-frequency]');
    timing.value='10';editor.sync();assert.equal(layout.clear.hidden,false);
    editor.owner.working=true;editor.sync();assert.equal(layout.clear.disabled,true);
    editor.owner.working=false;timing.value='5';editor.sync();assert.equal(layout.clear.hidden,true);
    fields.querySelector('[data-rotation-name]').value='Draft';editor.sync();
    assert.equal(layout.clear.hidden,false);
    editor.resetDraft();editor.sync();assert.equal(layout.clear.hidden,true);
    const workspace=editor.owner.workspace;
    workspace.entryId='physical';workspace.capabilities={boards:[{entry_id:'physical',product,publication_mode:'direct'}]};
    timing.value='10';editor.sync();
    assert.equal(layout.clear.hidden,true,'Direct mode has no Library reset');
  }
}));

test('Add board uses its own centered action row and a downward vector chevron',()=>withRecordDom(document=>{
  const {editor,layout}=composer(document);
  const add=editor.host.querySelector('[data-add-rotation-board]');
  layout.setAddSourceMode('add board draft');
  assert.equal(add.textContent,'add board draft');
  assert.equal(add.dataset.textAction,'true');
  layout.setAddSourceMode(null);
  assert.equal(add.dataset.textAction,'false');
  assert.equal(add.parentElement.className,'rotation-add-action');
  assert.match(add.innerHTML,/<path d="M6 9l6 6 6-6"/);
  assert.ok(add.getAttribute('aria-label'));
}));

test('Board carousel copies a read-only source into the empty rotation draft',()=>withRecordDom(async document=>{
  const {editor,layout,source,calls}=composer(document),data=new Map();
  editor.entries=[];editor.render();
  const transfer={clearData:()=>data.clear(),setData:(key,value)=>data.set(key,value),getData:key=>data.get(key)};
  assert.equal(editor.startSourceDrag(event(source,{dataTransfer:transfer})),true);
  const drop=event(layout.emptyCarousel,{dataTransfer:transfer});
  editor.host.ondragover(drop);
  assert.equal(drop.prevented,true);assert.equal(transfer.dropEffect,'copy');
  await editor.host.ondrop(drop);
  assert.deepEqual(calls,[source.dataset.item]);assert.equal(editor.dragSource,null);
  assert.equal(editor.entries[0].board,source.dataset.item);
  assert.equal(editor.occurrencePresentation.get(editor.entries[0].id).private,true);
  await layout.addSource.click();
  assert.equal(editor.entries.length,2);
  assert.deepEqual(editor.entries[0].message,editor.entries[1].message);
}));

test('Browse keeps the same footer and target while saved timing cannot dirty the draft',()=>withRecordDom(document=>{
  const {editor,layout}=composer(document),footer=layout.footer,home=editor.target.parentElement;
  const frequency=footer.querySelector('[data-frequency]'),duration=footer.querySelector('[data-duration]');frequency.value='5';duration.value='20';
  const before=editor.draftSnapshot(),entry={id:id(88),available:true,definition:{frequency_minutes:10,duration_minutes:40,entries:[{},{}]}};
  editor.rotationsNav={open:true};editor.savedSelect={value:entry.id};editor.browser={records:new Map([[entry.id,entry]]),authorized:()=>true};editor.target.value='board';editor.host.hidden=true;layout.sync();
  assert.equal(footer.hidden,false);assert.equal(editor.target.parentElement,home);assert.equal(footer.children[0],home);
  assert.equal(frequency.value,'10');assert.equal(duration.value,'40');assert.equal(frequency.disabled,true);assert.equal(duration.disabled,true);assert.equal(footer.querySelector('[data-submit-rotation]').disabled,false);assert.equal(editor.draftSnapshot(),before);
  editor.rotationsNav.open=false;editor.host.hidden=false;layout.sync();assert.equal(frequency.value,'5');assert.equal(duration.value,'20');assert.equal(editor.draftSnapshot(),before);assert.equal(footer.children[0],home);
}));

test('The shared footer publishes and schedules the verified selected rotation, never the hidden draft',()=>{
  const row={id:'saved',available:true},calls=[],editor=Object.assign(Object.create(RotationEditor.prototype),{rotationsNav:{open:true},savedSelect:{value:'saved'},browser:{records:new Map([['saved',row]]),current:value=>value===row},publish:value=>calls.push(['publish',value]),schedule:value=>calls.push(['schedule',value])});
  editor.publishFromFooter();editor.scheduleMode=true;editor.publishFromFooter();assert.deepEqual(calls,[['publish',row],['schedule',row]]);editor.savedSelect.value='missing';editor.publishFromFooter();assert.equal(calls.length,2);
});

test('Empty Rotation keeps a visible carousel drop surface that disappears when an occurrence is added',()=>withRecordDom(document=>{
  const {editor,layout}=composer(document),entry=editor.entries[0];editor.entries=[];editor.render();assert.equal(editor.carousel.host.querySelector('.rotation-empty-carousel'),layout.emptyCarousel);assert.match(layout.emptyCarousel.getAttribute('aria-label'),/Drag boards here/);editor.entries=[entry];editor.render();assert.equal(editor.carousel.host.querySelector('.rotation-empty-carousel'),null);
}));

test('Browse inline scheduling captures the saved definition and rejects changed selection or definition before commit',()=>withRecordDom(async()=>{
  for(const mode of ['valid','selection','definition']){
    const host=recordNode(),send=recordNode('button');send.dataset.submitRotation='';host.append(send);
    const row={id:'saved',available:true,definition:{version:1,frequency_minutes:10,duration_minutes:40,entries:[{id:'first'},{id:'second'}]}},sent=[],panel={async createRotationInline(payload,valid){valid();sent.push(payload);}};
    const editor=Object.assign(Object.create(RotationEditor.prototype),{host,active:true,entries:[],rotationsNav:{open:true},savedSelect:{value:row.id},target:{value:'board'},scheduleMode:true,
      owner:{workspace:{schedulePanel:panel}},layout:{scheduleTiming:{local:{value:'2026-11-21T12:00',reportValidity:()=>true},repeat:{value:'once'}}},browser:{records:new Map([[row.id,row]]),current:value=>value===row,authorized:()=>true},
      run:action=>action(()=>{}),async activateTarget(){if(mode==='selection')this.savedSelect.value='other';if(mode==='definition')row.definition.frequency_minutes=20;return 'board';},definition(){assert.fail('Browse cannot schedule the hidden draft.');}});
    Object.assign(editor.owner.workspace,{entryId:'native',session:{entryId:'native'},selectedBoard:{readiness:{ready:true}},
      capabilities:{boards:[{entry_id:'native',shared_board:'board'}]}});
    editor.targetPreview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor});
    if(mode==='valid'){await editor.schedule(row);assert.equal(sent.length,1);assert.deepEqual(sent[0].message.definition,row.definition);assert.notEqual(sent[0].message.definition,row.definition);}
    else{await assert.rejects(editor.schedule(row),{code:'library_session_changed'});assert.equal(sent.length,0);}
  }
}));

test('Lower double-click and context Remove act on the clicked occurrence, preserving other repeated-source transitions',()=>withRecordDom(document=>{
  const {editor,layout}=composer(document),second=editor.carousel.host.querySelectorAll('[data-occurrence]')[1],first=editor.entries[0];editor.owner.library.listeners.get('dblclick')(event(second));assert.equal(editor.entries.length,1);assert.equal(editor.entries[0],first);assert.equal(editor.selected,id(1));
  const row=editor.carousel.host.querySelector('[data-occurrence]');editor.owner.library.listeners.get('contextmenu')(event(row));assert.equal(layout.menu.target.id,id(1));layout.menu.api.choices.querySelector('button').click();assert.equal(editor.entries.length,0);
}));

test('Upper activation/context Add captures the clicked source and lower Alt+arrows/Delete retain occurrence identities',()=>withRecordDom(async document=>{
  const {editor,layout,source,calls}=composer(document);
  editor.entries=[];editor.render();
  await editor.owner.library.listeners.get('dblclick')(event(source));
  editor.owner.library.listeners.get('contextmenu')(event(source));
  await layout.menu.api.choices.querySelector('button').click();
  assert.deepEqual(calls,[id(20),id(20)]);
  assert.deepEqual(editor.entries.map(row=>row.board),calls);
  const initial=editor.entries[0];
  editor.selected=initial.id;
  editor.render();
  const key=editor.carousel.host.listeners.get('keydown');
  key(event(editor.carousel.host.querySelector('[data-occurrence]'),{key:'ArrowRight',altKey:true}));
  assert.equal(editor.entries[1],initial);assert.equal(editor.selected,initial.id);
  key(event(editor.carousel.host.querySelector('[data-occurrence]'),{key:'Delete'}));
  assert.deepEqual(editor.entries,[initial]);
}));

test('Busy, unresolved, retired menu callbacks and IME/repeated shortcuts cannot alter occurrences',()=>withRecordDom(document=>{
  const {editor,layout}=composer(document),row=editor.carousel.host.querySelector('[data-occurrence]'),before=[...editor.entries];editor.owner.library.listeners.get('contextmenu')(event(row));const stale=layout.menu.api.choices.querySelector('button');editor.epoch++;stale.click();assert.deepEqual(editor.entries,before);
  for(const flags of [{isComposing:true},{repeat:true}])editor.carousel.host.listeners.get('keydown')(event(row,{key:'Delete',...flags}));assert.deepEqual(editor.entries,before);editor.owner.working=true;editor.owner.library.listeners.get('dblclick')(event(row));editor.owner.working=false;editor.owner.client.unresolved=true;editor.owner.library.listeners.get('dblclick')(event(row));assert.deepEqual(editor.entries,before);
}));

test('Zero/one-occurrence actions and the Color Field source are refused before any operation/read',async()=>{
  for(const count of [0,1]){const editor=Object.assign(Object.create(RotationEditor.prototype),{entries:Array.from({length:count},()=>({})),owner:{working:false,client:{unresolved:false},workspace:{}},run(){assert.fail('Minimum must be checked before admission');}});await editor.save();await editor.publish();await editor.schedule();}
  const editor=Object.assign(Object.create(RotationEditor.prototype),{owner:{client:{}},active:true,entries:[],run(){assert.fail('Color Field must not be read');}});
  await editor.add('b34fa6e0-4d76-4fcb-9f82-51dad74b0001');
});

function targetFixture(document){
  const library=recordNode('dialog');library.open=true;const label=recordNode('label'),target=recordNode('select');target.append(new Option('Alpha',id(1)),new Option('Beta',id(2)));target.value=id(1);label.append(target);library.append(label);const painted=[],calls=[],workspace={entryId:'native-a',capabilities:{boards:[{entry_id:'native-a',product:'Flagship',shared_board:id(1),name:'Alpha'},{entry_id:'native-b',product:'Flagship',shared_board:id(2),name:'Beta'}]},session:{entryId:'native-a',ready:true,state:{current:{board:'A'},stale:false}},picker:{value:'native-a'}};
  workspace.update=()=>{};
  workspace.session.state.read_success=true;
  workspace.selectedBoard=new SelectedBoardSession(workspace);
  workspace.selectedBoard.bound=workspace.capabilities.boards[0];
  const editor={active:true,target,owner:{workspace,library,board:(_host,message)=>painted.push(message)}};const preview=new RotationTargetPreview(editor);return {editor,preview,workspace,painted,calls};
}

for(const product of ['Note','Flagship'])test(product+' alternate Rotation stream leaves editor selection alone and discards retired reads',async()=>{
  const note=product==='Note',rows=note?3:6,columns=note?15:22;
  for(const retire of ['none','selection','visibility','authority','binding']){
    const read=Promise.withResolvers(),bits=Array(rows*columns).fill('A');
    let disposed=0;
    const connection={addEventListener(){},removeEventListener(){},async subscribeMessage(update){
      await read.promise;
      update({sequence:1,state:{current:{version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill('A'))},
        read_success:true,stale:false,publish_status:'idle',readback_status:'idle'}});
      return ()=>disposed++;
    }};
    const workspace={_hass:{connection,user:{id:'alice',is_admin:true}},values:new Set(bits),entryId:'active',session:{entryId:'active'}};
    let selected={entry_id:'alternate',product};
    const editor={note,product,active:true,epoch:1,targetSelectionRevision:1,target:{value:'alternate'},
      owner:{workspace,library:{open:true}},syncObservation(){}};
    const preview=Object.assign(Object.create(RotationTargetPreview.prototype),{editor,update(){},native:()=>selected});
    const pending=preview.select(()=>{});
    if(retire==='selection')editor.targetSelectionRevision++;
    if(retire==='visibility')selected=null;
    if(retire==='binding')selected.shared_board='rebound';
    if(retire==='authority')workspace._hass={...workspace._hass,user:{id:'bob'}};
    read.resolve();await pending;
    assert.deepEqual(preview.observation?.currentFrame.bits.flat(),retire==='none'?bits:undefined);
    assert.equal(workspace.entryId,'active');assert.equal(workspace.session.entryId,'active');
    assert.equal(disposed,retire==='none'?0:1);
    preview.retireObservation();assert.equal(disposed,1);
  }
});

test('One hundred editor retire/reopen cycles clear drag state and reject late drops without losing the retained draft',()=>withRecordDom(document=>{
  const {editor,layout,calls}=composer(document);editor.savedSelect=recordNode('select');editor.browser={clear(){}};editor.sync=()=>layout.sync();const entries=editor.entries;let disposed=0;
  for(let index=0;index<100;index++){
    editor.active=true;editor.dragSource=id(20);editor.dragOccurrence=id(1);editor.dragPreview=()=>disposed++;editor.host.dataset.rotationDraftDrop='true';editor.close();assert.equal(editor.dragSource,null);assert.equal(editor.dragOccurrence,null);assert.equal(editor.host.dataset.rotationDraftDrop,undefined);
    editor.active=true;editor.host.ondrop(event(editor.host,{dataTransfer:{getData:()=>id(20)}}));assert.equal(editor.entries,entries);assert.equal(calls.length,0);
  }
  assert.equal(disposed,100);
}));

for(const product of ['Flagship','Note'])test(product+' Rotation borrows only the selected stream, independently of a retained renderer',()=>withRecordDom(async document=>{
  const {editor,preview,workspace,painted}=targetFixture(document);
  editor.product=product;editor.note=product==='Note';
  const [a,b]=workspace.capabilities.boards;
  a.product=b.product=product;
  workspace.selectedBoard.bound=a;
  workspace.notePlayground={snapshot:{visible:true,bits:Array(45).fill('B')}};
  workspace._hass={connection:{connected:true,subscribeMessage(){assert.fail('unexpected subscription');}}};
  const [rows,columns]=editor.note?[3,15]:[6,22];
  workspace.session.state={read_success:true,current:{version:1,rows,columns,bits:Array.from({length:rows},()=>Array(columns).fill('A'))}};
  preview.populate();preview.update();
  assert.equal(editor.target.value,id(1));assert.equal(preview.usesEditorPreview(a),true);
  assert.equal(preview.usesEditorPreview(b),false);
  assert.equal(painted.at(-1),workspace.session.state.current);assert.equal(preview.dot.dataset.state,'connected');
  await preview.select(()=>{});assert.equal(preview.observation,null);assert.equal(preview.name.textContent,'Alpha');
  editor.target.value=id(2);preview.update();
  assert.equal(editor.target.value,id(2));assert.equal(preview.dot.dataset.state,'unavailable');
  assert.equal(workspace.entryId,'native-a');
}));

for(const note of [false,true])test(`${note?'Note':'Flagship'} virtual Rotation preview and accessible status agree across reconnect`,()=>withRecordDom(document=>{
  const {editor,preview,workspace,painted}=targetFixture(document);
  if(note){
    editor.note=true;editor.product='Note';
    workspace.entryId=VIRTUAL_NOTE_WORKSPACE_TARGET_ID;
    workspace.selectedBoard.bound={entry_id:workspace.entryId,product:'Note',virtual:true};
    workspace.notePlayground={canBrowse:true,get visibleSnapshot(){return this.snapshot;},snapshot:{visible:true,bits:Array(45).fill('A'),revision:1}};
    editor.target.value=VIRTUAL_NOTE_PLAYBACK_TARGET_ID;
  }else workspace.capabilities.boards[0].virtual=true;
  for(const connected of [true,false,true]){
    workspace._hass={connection:{connected}};preview.update();
    const label=connected?ROTATION_LABELS.LiveTargetConnected:ROTATION_LABELS.LiveTargetUnavailable;
    assert.equal(preview.dot.dataset.state,connected?'connected':'unavailable');
    assert.equal(preview.dot.title,label);assert.equal(preview.dot.getAttribute('aria-label'),label);
    assert.equal(preview.status.textContent,connected?'':label);
  }
  assert.equal(painted.length,2);
}));

test('Unchanged target control updates retain the live preview and still synchronize picker availability',()=>withRecordDom(document=>{
  const {editor,preview,workspace,painted}=targetFixture(document);let pickerSyncs=0;editor.target.syncSelectionPicker=()=>pickerSyncs++;
  preview.update();const count=painted.length;
  for(let index=0;index<30;index++)preview.update();assert.equal(painted.length,count);assert.equal(pickerSyncs,31);
  assert.match(preview.dot.title,/Last checked: not yet checked$/);
  const observed='2026-11-21T12:30:00Z';workspace.session.state.last_observed_at=observed;preview.update();
  assert.equal(preview.dot.title,`${preview.preview.title}\nLast checked: ${friendlyDateTime(observed)}`);
  assert.equal(preview.dot.getAttribute('aria-label'),preview.dot.title);assert.equal(painted.length,count);
  workspace.session.state.current.board='changed in place';preview.update();assert.equal(painted.length,count+1);
  workspace.session={...workspace.session};preview.update();assert.equal(painted.length,count+2);
  workspace._hass={connection:{connected:false}};preview.update();assert.equal(preview.dot.dataset.state,'unavailable');assert.doesNotMatch(preview.dot.title,/Last checked/);
  workspace._hass.connection.connected=true;preview.update();assert.equal(painted.length,count+3);
  workspace.session.ready=false;preview.update();assert.equal(preview.preview.children.length,0);assert.equal(preview.dot.dataset.state,'unavailable');
  workspace.session.ready=true;preview.update();assert.equal(painted.length,count+4);
  editor.active=false;preview.update();editor.active=true;preview.update();assert.equal(painted.length,count+5);
}));

test('Target presentation reuse observes stale state, display, special bit, rename and exact mapping changes',()=>withRecordDom(document=>{
  const {editor,preview,workspace,painted}=targetFixture(document);editor.owner.metadata={display:{A:'A'}};workspace.specialBit='Heart';preview.update();
  workspace.session.state.stale=true;preview.update();assert.equal(preview.dot.dataset.state,'stale');assert.match(preview.status.textContent,/stale/);
  const count=painted.length;editor.owner.metadata.display.A='new glyph';preview.update();assert.equal(painted.length,count+1);
  workspace.specialBit='Degree';preview.update();assert.equal(painted.length,count+2);
  workspace.capabilities.boards[0].name='Renamed';preview.update();assert.equal(preview.name.textContent,'Renamed');
  workspace.capabilities.boards.push({...workspace.capabilities.boards[0],entry_id:'ambiguous'});preview.update();assert.equal(preview.dot.dataset.state,'unavailable');assert.equal(preview.preview.children.length,0);
}));

test('Unmapped/ambiguous targets, stale sessions and closing clear live captures without name guesses',()=>withRecordDom(document=>{
  const {editor,preview,workspace,painted}=targetFixture(document);workspace.capabilities.boards.push({entry_id:'another',shared_board:id(1),name:'Alpha'});preview.update();assert.equal(painted.length,0);assert.match(preview.status.textContent,/unavailable/);workspace.capabilities.boards.pop();workspace.session.state.stale=true;preview.update();assert.equal(preview.dot.dataset.state,'stale');assert.match(preview.dot.title,/stale/);editor.active=false;preview.update();assert.equal(preview.preview.children.length,0);assert.equal(preview.name.textContent,'');
}));

test('Retiring the editor during main-target selection prevents a late preview paint',()=>withRecordDom(async document=>{
  const {editor,preview,workspace,painted}=targetFixture(document);
  let release;workspace._hass={user:{id:'actor',is_admin:true},connection:{addEventListener(){},removeEventListener(){},subscribeMessage:()=>new Promise(resolve=>release=resolve)}};editor.target.value=id(2);preview.selecting=true;const pending=preview.select(()=>{if(!editor.active)throw Error('retired');});editor.active=false;release();await assert.rejects(pending,/retired/);assert.equal(painted.length,0);
}));

test('Native target identity refresh updates stale selection keys without reconnecting or publishing',()=>withRecordDom(document=>{
  const {editor,preview,workspace,calls}=targetFixture(document);preview.populate(id(1));preview.update();
  workspace.capabilities.boards=workspace.capabilities.boards.map(row=>row.entry_id==='native-a'?{...row,shared_board:id(3),name:'New name'}:row);
  preview.update();assert.equal(editor.target.value,id(3));assert.equal(preview.dot.dataset.state,'connected');assert.equal(preview.name.textContent,'New name');assert.deepEqual(calls,[]);
}));

test('Missing current target metadata repairs once from a fresh read, with no send or repeated control-pass read',()=>withRecordDom(async document=>{
  const {editor,preview,workspace,calls}=targetFixture(document);preview.populate(id(1));preview.update();
  const boards=workspace.capabilities.boards;let reads=0;workspace._hass={connection:{connected:true},callWS:async command=>{assert.equal(command.type,'vestahome/capabilities');reads++;return {boards};}};
  workspace.capabilities.boards=[];for(let index=0;index<100;index++)preview.update();
  await preview.repairTask;assert.equal(reads,1);assert.equal(editor.target.value,id(1));assert.equal(preview.dot.dataset.state,'connected');assert.deepEqual(calls,[]);
}));

test('Target metadata repair is bounded and cannot adopt late results after close, selection or original recovery',()=>withRecordDom(async document=>{
  for(const retire of ['close','selection','original','working','queue','unavailable']){
    const {editor,preview,workspace}=targetFixture(document);preview.populate(id(1));preview.update();
    const boards=workspace.capabilities.boards;let release,reads=0;workspace._hass={connection:{connected:true},callWS:()=>{reads++;return new Promise(resolve=>release=resolve);}};workspace.capabilities.boards=[];
    preview.update();await Promise.resolve();
    if(retire==='close'){editor.active=false;preview.clear();}if(retire==='selection')editor.target.value=id(2);if(retire==='original')editor.pending={operation:'original'};if(retire==='working')editor.owner.working=true;if(retire==='queue')editor.owner.carouselMutations={active:true};
    release({boards:retire==='unavailable'?[]:boards});await preview.repairTask;
    if(retire!=='unavailable')assert.equal(workspace.capabilities.boards.length,0);
    else{
      for(let index=0;index<100;index++)preview.update();assert.equal(reads,1);
      for(let index=0;index<10;index++){workspace.session.state={...workspace.session.state};preview.update();await Promise.resolve();if(reads<4&&release)release({boards:[]});await preview.repairTask;}
      assert.equal(reads,3);
    }
  }
}));
test('Background Rotation refresh keeps footer timing stable when only metadata is available',()=>withRecordDom(document=>{
  const {editor,layout}=composer(document);
  const frequency=layout.footer.querySelector('[data-frequency]');
  const duration=layout.footer.querySelector('[data-duration]');
  frequency.value='5';duration.value='20';
  editor.refreshRetained=true;editor.refreshPending=true;
  layout.sync();
  assert.equal(frequency.disabled,false);
  assert.equal(duration.disabled,false);
  const row={id:id(88),available:true};
  editor.browser={records:new Map([[row.id,row]])};editor.savedSelect={value:row.id};editor.rotationsNav={open:true};
  layout.sync();
  assert.equal(frequency.disabled,true);
  assert.equal(duration.disabled,true);
  assert.equal(frequency.value,'5');
  assert.equal(duration.value,'20');
}));

test('An admitted Board move leaves both Rotation expanders immediately navigable',()=>{
  const moves={},opened=[];
  const editor=Object.assign(Object.create(RotationEditor.prototype),{
    active:true,owner:{working:true,canBrowseSavedMove:true,savedMoveBrowsing:moves,
      clearSelection(){},scheduleSavedMovePresentation(move){assert.equal(move,moves);opened.push('board refresh');},
      queueSavedMoveTab(){assert.fail('An already open Rotation tab must not wait for the next receipt');}},
    savedSelect:{value:''},navigation:{loaded:true},boardsNav:{open:true},rotationsNav:{open:false},
    browser:{browse(){opened.push('rotation read');},clear(){opened.push('rotation retired');}},sync(){},
  });
  editor.chooseNavigation('rotations');
  assert.equal(editor.rotationsNav.open,true);
  editor.chooseNavigation('boards');
  assert.equal(editor.boardsNav.open,true);
  assert.deepEqual(opened,['rotation read','rotation retired','board refresh']);
});
