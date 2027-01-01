import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';

function fixture({dirty=false,decision='overwrite',save=true}={}){
  const fields=new Map(['rotation-name','rotation-category','frequency','duration'].map(key=>['[data-'+key+']',{value:key==='rotation-name'?'My draft':key==='frequency'?'5':key==='duration'?'20':'folder'}]));
  const message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
  const first='11111111-1111-4111-8111-111111111111',second='22222222-2222-4222-8222-222222222222';
  const events=[],value={id:'destination',revision:'7',can_edit:true,trashed:false,name:'Destination',category_id:'folder',definition:{version:1,frequency_minutes:5,duration_minutes:20,entries:[first,second].map(id=>({id,board:first,message,transition:null}))}};
  const editor=Object.assign(Object.create(RotationEditor.prototype),{active:true,owner:{working:false,client:{unresolved:false},workspace:{values:new Set(['Blank'])},pageEntries:[]},host:{querySelector:selector=>fields.get(selector)},entries:[],savedSelect:{value:value.id},navigation:{items:[value]},boardsNav:{open:false},rotationsNav:{open:true},
    browser:{clear(){events.push('clear browser');}},sync(){},
    async run(action){events.push('run');await action(()=>{if(this.retired)throw Error('retired');});},
    async request(op,args){events.push({op,args});return value;},render(){events.push('render');},
    draftReview:{async draft(){events.push('decision');return decision;},async save(){events.push('save');if(save instanceof Error)throw save;return save;}}});
  editor.owner.clearSelection=()=>events.push('clear source selection');
  editor.markDraftClean();if(dirty)fields.get('[data-rotation-name]').value='Changed draft';
  return {editor,fields,events,value};
}

test('Browsing synchronizes selection controls without reading a definition or replacing a draft',()=>{
  const {editor,events}=fixture({dirty:true});editor.active=true;editor.browser={sync(){events.push('browse');}};editor.sync=()=>assert.fail('Browse must not resync the editor');
  const before=editor.draftSnapshot();editor.selectSaved();assert.deepEqual(events,['browse']);assert.equal(editor.draftSnapshot(),before);assert.equal(editor.saved,undefined);
});

test('Explicit Edit loads an unchanged draft and opens Boards with a clean baseline',async()=>{
  const {editor,events,value}=fixture();await editor.load();assert.deepEqual(editor.saved,{id:value.id,revision:value.revision,category_id:value.category_id,private:false});assert.equal(editor.entries.length,2);assert.equal(editor.boardsNav.open,true);assert.equal(editor.rotationsNav.open,false);assert.equal(editor.draftSnapshot(),editor.cleanDraft);assert.equal(events.includes('decision'),false);
  assert.deepEqual(events.slice(-3),['clear source selection','clear browser','render']);
});

test('Explicit Edit uses authorized source names even with a cold or stale Board gallery',async()=>{
  const {editor,value}=fixture();
  const [first,second]=value.definition.entries;
  value.occurrences=[
    {id:first.id,board:first.board,private:false,synced:true,source_name:'Reviewed source'},
    {id:second.id,board:second.board,private:false,synced:true},
  ];
  editor.owner.pageEntries=[{id:first.board,name:'Old gallery name'}];
  await editor.load();
  assert.deepEqual(editor.entries.map(entry=>entry.name),['Reviewed source','Board 2']);
});

test('Cancel, cancelled saving and failed or uncertain saving preserve the current draft',async()=>{
  for(const options of [{decision:'cancel'},{decision:'save',save:false},{decision:'save',save:Error('uncertain')}]){
    const {editor,events}=fixture({dirty:true,...options}),before=editor.draftSnapshot();
    if(options.save instanceof Error)await assert.rejects(editor.load(),/uncertain/);else await editor.load();
    assert.equal(editor.draftSnapshot(),before);assert.equal(editor.saved,undefined);assert.equal(events.some(event=>event.op==='rotation_get'),false);
  }
});

test('Save-before-Edit waits for a successful save and keeps the captured destination',async()=>{
  const {editor,events,value}=fixture({dirty:true,decision:'save'});let finish;editor.draftReview.save=()=>new Promise(resolve=>{finish=resolve;});
  const pending=editor.load();await Promise.resolve();assert.equal(events.some(event=>event.op==='rotation_get'),false);editor.savedSelect.value='another';finish(true);await pending;
  assert.deepEqual(editor.saved,{id:value.id,revision:value.revision,category_id:value.category_id,private:false});assert.deepEqual(events.find(event=>event.op==='rotation_get').args,{identity:'destination',presentation:true});
});

test('Stale, deleted, inaccessible and replaced destinations cannot replace the draft',async()=>{
  for(const change of [{revision:'8'},{trashed:true},{can_edit:false},{id:'another'}]){
    const {editor,value}=fixture({dirty:true}),before=editor.draftSnapshot();editor.request=async()=>({...value,...change});
    await assert.rejects(editor.load(),/changed/);assert.equal(editor.draftSnapshot(),before);assert.equal(editor.saved,undefined);
  }
});

test('Authority retirement during the draft decision prevents even the point read',async()=>{
  const {editor,events}=fixture({dirty:true});editor.draftReview.draft=async()=>{editor.retired=true;return 'overwrite';};await assert.rejects(editor.load(),/retired/);assert.equal(events.some(event=>event.op==='rotation_get'),false);
});

test('Busy, unresolved, deleted and noneditable selections cannot enter Edit',async()=>{
  for(const mode of ['busy','unresolved','deleted','denied']){
    const {editor,events,value}=fixture();if(mode==='busy')editor.owner.working=true;if(mode==='unresolved')editor.owner.client.unresolved=true;if(mode==='deleted')value.trashed=true;if(mode==='denied')value.can_edit=false;
    await editor.load();assert.deepEqual(events,[]);
  }
});
