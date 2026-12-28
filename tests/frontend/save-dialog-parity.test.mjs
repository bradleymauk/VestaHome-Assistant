import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {submitLibraryBoard} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryPolicyWatch} from '../../custom_components/vestahome/frontend/library-policy-watch.js';

for(const product of ['Note','Flagship']){
  test(product+' Board review binds source revision, authority and destination through held consent',async()=>{
    for(const change of ['actor','connection','closed','original','approved']){
      const page={connection:1,collection:'collection',revision:'5',generation:'9'};
      const existing={id:'board',revision:'3',name:'Existing',message:{bits:['prior']},category_id:'kept'};
      const entered=Promise.withResolvers(),allow=Promise.withResolvers(),sent=[];
      let open=true;
      const client={product,generation:1,hass:{user:{id:'controller',is_admin:true},connection:{connected:true}},
        find:async(_,check,generation)=>{check();assert.equal(generation,page.generation);return existing;}};
      const action=submitLibraryBoard({client,page,name:existing.name,message:{bits:['new']},category:'different',
        check(){if(!open)throw Error('Closed');},
        confirm:()=>{entered.resolve();return allow.promise;},
        write:async(command,args,options)=>{
          assert.equal(command,'overwrite');
          assert.deepEqual([options.expectedGeneration,options.expectedCollection,options.expectedPolicyRevision],['9','collection','5']);
          assert.equal(await options.review({arguments:{...args,revision:'4'}}),false);
          if(await options.review({arguments:args}))sent.push(args);
        }});
      await entered.promise;
      if(change==='actor')client.hass.user.id='replacement';
      if(change==='connection')client.generation++;
      if(change==='closed')open=false;
      if(change==='original')client.unresolved=true;
      allow.resolve(true);
      if(change==='approved'){
        await action;
        assert.deepEqual(sent,[{identity:'board',revision:'3',message:{bits:['new']}}]);
      }else{
        await assert.rejects(action);
        assert.deepEqual(sent,[]);
      }
    }
  });

  test(product+' policy reads cannot adopt a replaced window or authority',async()=>{
    const held=Promise.withResolvers(),events=[];
    const authority={collection:'a',policy_revision:'1'};
    const window=()=>product==='Note'?{collection:'a',revision:'1',generation:'7'}:{authority,generation:'7'};
    let scope=window(),hooks;
    const watcher=new LibraryPolicyWatch({
      subscribe:options=>{hooks=options;return {stop(){}};},blocked:()=>false,current:()=>true,
      read:()=>held.promise,changed:()=>events.push('changed'),revoked:event=>events.push(event.reason)
    });
    const start=()=>watcher.start(product==='Note'?{window:()=>scope}:{scope});
    start();
    const reading=hooks.read();
    scope=window();
    if(product==='Flagship')start();
    held.resolve({collection:'b',policy_revision:'2',generation:'8'});
    await reading;
    assert.deepEqual(events,[]);
    await hooks.read();
    assert.deepEqual(events,['authority_changed']);
    watcher.cancel();
  });
}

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
