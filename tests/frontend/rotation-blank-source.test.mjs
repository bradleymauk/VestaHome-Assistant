import test from 'node:test';
import assert from 'node:assert/strict';
import {ROTATION_BLANK_ID,ROTATION_COLOR_FIELD_ID,validateRotationBlank,rotationSourceEntries,rotationSourceCategories} from '../../custom_components/vestahome/frontend/rotation-blank-source.js';
import {blankLibraryMessage} from '../../custom_components/vestahome/frontend/library-layout.js';
import {LibraryClient} from '../../custom_components/vestahome/frontend/library-client.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {validateRotation} from '../../custom_components/vestahome/frontend/rotation-definition.js';
import {libraryItemCommand} from '../../custom_components/vestahome/frontend/library-panel.js';

const category='a0000000-0000-4000-8000-000000000001';
const source=()=>({id:ROTATION_BLANK_ID,name:'blank',message:blankLibraryMessage(),immutable:true,generation:'7',excluded_source:null});

test('Blank source rejects identity, pixel, mutability, generation and excluded-source forgeries',()=>{
  assert.equal(validateRotationBlank(source()).name,'blank');
  for(const change of [value=>value.id=ROTATION_COLOR_FIELD_ID,value=>value.name='Blank',value=>value.message.bits[0][0]='White',value=>value.immutable=false,
    value=>value.generation='9223372036854775808',value=>value.extra=true,value=>value.excluded_source={id:ROTATION_BLANK_ID,category_id:category}]){
    const value=source();change(value);assert.throws(()=>validateRotationBlank(value));
  }
});

test('Blank is pinned only in Rotation All first page while Color Field stays excluded from every source page',()=>{
  const field={id:ROTATION_COLOR_FIELD_ID,name:'Color field',category_id:category},ordinary={id:category,name:'User board',category_id:category};
  const page={entries:[field,ordinary],previous_cursor:null},before=structuredClone(page);
  assert.deepEqual(rotationSourceEntries(page).map(row=>row.id),[ROTATION_BLANK_ID,ordinary.id]);
  assert.deepEqual(rotationSourceEntries(page,{category}).map(row=>row.id),[ordinary.id]);
  assert.deepEqual(rotationSourceEntries({...page,previous_cursor:{position:'1'}}).map(row=>row.id),[ordinary.id]);
  assert.equal(rotationSourceEntries({entries:[],previous_cursor:null})[0].id,ROTATION_BLANK_ID);
  assert.throws(()=>rotationSourceEntries({entries:[{id:ROTATION_BLANK_ID}],previous_cursor:null}));
  assert.deepEqual(page,before);
});

test('Blank cannot route through any ordinary Library mutation even with a forged editable row',()=>{
  for(const is_original of [true,false])for(const command of ['delete','restore','purge','move','new-category','rename','overwrite'])
    assert.throws(()=>libraryItemCommand(command,{id:ROTATION_BLANK_ID,revision:'1',is_original},'7'),{code:'protected_name'});
});

test('Rotation category counts reflect blank and active excluded Color Field without changing ordinary snapshots',()=>{
  const page={generation:'7',counts:{active:'3',deleted:'0',saved_active:'2',saved_deleted:'0'},entries:[{id:category,active_count:'1',deleted_count:'0'}]};
  const blank=source(),before=structuredClone(page),added=rotationSourceCategories(page,blank);
  assert.equal(added.counts.active,'4');assert.equal(added.entries[0].active_count,'1');assert.equal(rotationSourceCategories(page,blank),added);
  const excluded=rotationSourceCategories(page,{...blank,excluded_source:{id:ROTATION_COLOR_FIELD_ID,category_id:category}});
  assert.equal(excluded.counts.active,'3');assert.equal(excluded.entries[0].active_count,'0');assert.equal(excluded.counts.saved_active,'2');
  assert.equal(rotationSourceCategories(page,{...blank,generation:'8'}),page);assert.deepEqual(page,before);
});

test('Blank client uses the scoped read and ordinary get remains an independent server-guarded operation',async()=>{
  const calls=[],client=new LibraryClient(new Set(['Blank']));client.connect({connection:{},async callWS(command){const request=JSON.parse(command.payload);calls.push(request);if(request.op==='get')throw {code:'item_missing'};return {payload:JSON.stringify({version:2,result:source()})};}});
  client.owned=true;client.catalog=true;client.ownedPolicy=async()=>({collection:category,generation:'7',policy_revision:'2'});
  assert.equal((await client.rotationBlankSource()).id,ROTATION_BLANK_ID);
  assert.deepEqual(calls,[{version:2,op:'rotation_blank_source',collection:category}]);
  await assert.rejects(client.get(ROTATION_BLANK_ID),error=>error.code==='item_missing');
  assert.equal(calls[1].op,'get');assert.equal(client.pending,null);
});

for(const product of ['Flagship','Note'])test(product+' repeated blank occurrences have independent identities and preserve the immutable blank payload',async()=>{
  const client=new LibraryClient(new Set(['Blank','White']),product);
  client.ownedPolicy=async()=>({collection:category,generation:'7',policy_revision:'2'});
  client.readRequest=async request=>{
    assert.equal(request.op,'rotation_blank_source');
    return {...source(),message:blankLibraryMessage(product)};
  };
  const editor=Object.assign(Object.create(RotationEditor.prototype),{active:true,entries:[],owner:{workspace:{values:client.values},client},
    run:action=>action(()=>{}),render(){},carousel:{host:{querySelectorAll:()=>[]}}});
  const scope={generation:'7'};
  Object.assign(editor,{boardsNav:{open:true},host:{hidden:false}});
  editor.owner.workspace.isConnected=true;
  Object.assign(editor.owner,{library:{open:true},view:'boards',galleryReady:true,pageScope:scope,
    thumbnailScope:scope,pageEntries:rotationSourceEntries({entries:[]})});
  editor.layout={draftTiming:{frequency:5,duration:20}};
  await editor.add(ROTATION_BLANK_ID);await editor.add(ROTATION_BLANK_ID);
  assert.equal(editor.entries.length,2);assert.notEqual(editor.entries[0].id,editor.entries[1].id);
  assert.ok(editor.entries.every(entry=>entry.name==='blank'&&entry.message.bits.flat().every(bit=>bit==='Blank')));
  const tampered=structuredClone(editor.definition());tampered.entries[0].message.bits[0][0]='White';
  assert.throws(()=>validateRotation(tampered,editor.owner.workspace.values,product));
});
