import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';

for(const product of ['Note','Flagship'])test(product+' verifies the same Save admission before and after draft or connection changes',()=>{
  const draft={revision:3},capture={draft,revision:3,load:4},hass={connection:{connected:true}};
  const submit={},controls={'[data-library-name]':{value:'Welcome'},'[data-submit]':submit};
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{
    workspace:{draft,loadGeneration:4,notePlayground:{active:product==='Note',canBrowse:true}},
    client:{hass},capture,openButton:{},saveButton:{},save:{querySelector:key=>controls[key]},
    overwrite:{querySelector:()=>({})},names:{normalize:value=>value},
  });
  if(product==='Note'){
    panel.noteLibraryOpener={};
    capture.records=panel.boardPresentation={epoch:5,client:{hass}};
    capture.epoch=5;
  }
  panel.syncSaveAvailability();assert.equal(submit.disabled,false);
  hass.connection.connected=false;
  panel.syncSaveAvailability();
  assert.ok(submit.disabled&&panel.openButton.disabled&&panel.saveButton.disabled);
  hass.connection.connected=true;
  (capture.records??panel).client.unresolved=true;
  panel.syncSaveAvailability();assert.equal(submit.disabled,true);
  (capture.records??panel).client.unresolved=false;
  panel.workspace.draft={revision:3};
  panel.syncSaveAvailability();assert.equal(submit.disabled,true);
  panel.workspace.draft=draft;draft.revision++;
  panel.syncSaveAvailability();assert.equal(submit.disabled,true);
});

test('Save retains its submitted name and category and rejects a replaced draft after a held lookup',async()=>{
  for(const replace of [false,true]){
    const held=Promise.withResolvers(),entered=Promise.withResolvers(),writes=[];
    const controls={'[data-library-name]':{value:'Original'},'[data-category]':{value:'source-category'}};
    const frame={bits:[]},capture={revision:1,load:1,message:frame,draft:{revision:1}};
    const panel=Object.assign(Object.create(LibraryPanel.prototype),{
      save:{querySelector:key=>controls[key]},capture,names:{normalize:value=>value},
      workspace:{draft:capture.draft,loadGeneration:1},
      client:{owned:true,find:()=>{entered.resolve();return held.promise;}},
      run:(_dialog,action)=>action(()=>{}),
      mutation:async(command,args)=>{writes.push({command,args});},saved(){},
    });
    const saving=panel.saveDraft();
    await entered.promise;
    controls['[data-library-name]'].value='Edited';
    controls['[data-category]'].value='other-category';
    if(replace)panel.capture={...capture};
    held.resolve(null);
    if(replace){
      await assert.rejects(saving,{code:'library_session_changed'});
      assert.deepEqual(writes,[]);
    }else{
      await saving;
      assert.deepEqual(writes,[{command:'create',args:{name:'Original',category_id:'source-category',message:frame}}]);
    }
  }
});

test('Owned board overwrite uses one writer review and preserves the captured revision',async()=>{
  const calls=[],existing={id:'reviewed',revision:'7',name:'Saved title',category_id:'category',message:{bits:['old']}},message={bits:[]};
  const controls={'[data-library-name]':{value:'Saved title'},'[data-category]':{value:'other-category'}};
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{
    save:{querySelector:key=>controls[key]},capture:{message},names:{normalize:value=>value},
    client:{owned:true,find:async()=>existing,get:async()=>assert.fail('Connected overwrite needs no category read.')},
    checkCapture(){calls.push('check');},run:(_dialog,action)=>action(()=>{}),
    ownedUi:{confirmOverwrite:(...values)=>{calls.push(values);return true;}},
    mutation:async(command,args,_valid,options)=>{calls.push({command,args});assert.equal(await options.review({arguments:args}),true);},saved(){calls.push('saved');},
    show(){assert.fail('The owned writer must not open a redundant overwrite dialog.');}
  });
  await panel.saveDraft();
  assert.deepEqual(calls.find(value=>typeof value==='object'),{command:'overwrite',args:{identity:'reviewed',revision:'7',message}});
  assert.deepEqual(calls.find(Array.isArray),['Saved title',existing.message,message]);
  assert.equal(panel.target.id,existing.id);assert.equal(panel.target.revision,existing.revision);
  assert.equal(calls.at(-1),'saved');
});

test('Save review keeps labeled before/after previews, primary confirmation and bounded scrolling',()=>{
  const root='../../custom_components/vestahome/frontend/',ui=readFileSync(new URL(root+'owned-library-ui.js',import.meta.url),'utf8'),styles=readFileSync(new URL(root+'styles.js',import.meta.url),'utf8');
  assert.match(ui,/data-before-label hidden>Current saved board/);assert.match(ui,/data-after-label hidden>New board content/);
  assert.match(ui,/data-save-confirm class="primary"/);assert.match(ui,/saveFields\.category/);
  assert.match(styles,/dialog\.owned-library-review\[data-save-review\][^{]*\{[^}]*max-height:90vh;overflow-y:auto/);
});
