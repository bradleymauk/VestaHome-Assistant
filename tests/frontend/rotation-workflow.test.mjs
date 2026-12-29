import test from 'node:test';
import assert from 'node:assert/strict';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationNavigation} from '../../custom_components/vestahome/frontend/rotation-navigation.js';
import {boardTransitionChoices,boardTransitionOptions} from '../../custom_components/vestahome/frontend/editor.js';
import {wireTransitionTuning,syncTransitionTuning} from '../../custom_components/vestahome/frontend/transition-controls.js';
const id=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';

test('board transition choices and validation match the single Note capabilities',()=>{
  assert.deepEqual(boardTransitionChoices('Note').map(choice=>choice.value),['','column','reverse-column']);
  assert.equal(boardTransitionChoices('Flagship').length,7);
  assert.deepEqual(boardTransitionOptions('reverse-column',15,25,'Note'),{strategy:'reverse-column',step_size:15,step_interval_ms:25});
  assert.throws(()=>boardTransitionOptions('edges-to-center',1,0,'Note'));
  assert.throws(()=>boardTransitionOptions('column',16,0,'Note'));
});

test('A failed full refresh after a verified rotation save asks for a refresh without repeating the save',async()=>{
  const error={textContent:''};let writes=0,refreshes=0;
  const editor={entries:[{},{}],owner:{client:{unresolved:false},library:{querySelector:()=>error}},
    run:action=>action(()=>{}),draftReview:{async save(){writes++;return {projected:false};}},
    async refreshSources(){refreshes++;throw Error('synthetic refresh failure');}};
  await RotationEditor.prototype.save.call(editor);
  assert.equal(writes,1);assert.equal(refreshes,1);
  assert.match(error.textContent,/^Rotation saved, but the Library could not refresh/);
});

test('Inline rotation scheduling uses the explicitly selected target and reports writer errors',async()=>{
  const definition={version:1,entries:[{id:id(3)},{id:id(4)}]},failure=Error('synthetic writer failure');let captured,observed;
  const panel={async createRotationInline(value,valid){valid();captured=value;throw failure;}};
  const editor={owner:{workspace:{schedulePanel:panel}},entries:definition.entries,target:{value:id(2)},scheduleMode:true,get canScheduleTarget(){return !!this.target.value;},
    layout:{scheduleTiming:{local:{value:'2027-01-01T12:00',reportValidity:()=>true},repeat:{value:'daily'}}},
    host:{querySelector:()=>({})},activateTarget(){return this.target.value;},definition:()=>definition,
    async run(operation){try{await operation(()=>{});}catch(error){observed=error;}}};
  await RotationEditor.prototype.schedule.call(editor);
  assert.equal(captured.target_id,id(2));assert.equal(captured.message.kind,'rotation');assert.deepEqual(captured.message.definition,definition);
  assert.equal(captured.repeat,'daily');assert.equal(observed,failure);
  editor.target.value='';captured=null;await RotationEditor.prototype.schedule.call(editor);assert.equal(captured,null);
});

test('Category navigation filters saved metadata and never loads another draft on folder changes',()=>{
  const oldDocument=globalThis.document,oldOption=globalThis.Option;
  const node=()=>({children:[],style:{},attributes:{},classList:{add(){}},setAttribute(key,value){this.attributes[key]=value;},append(...values){this.children.push(...values);},replaceChildren(...values){this.children=values;},querySelectorAll(){return this.children;}});
  globalThis.document={createElement:node};globalThis.Option=class{constructor(text,value){this.text=text;this.value=value;}};
  try{
    const host=node(),selector={value:'',children:[],replaceChildren(...options){this.options=this.children=options;}},changes=[];
    const navigation=new RotationNavigation(host,selector,id=>changes.push(id));
    const categories=[{id:id(1),name:'Rotations',parent:null},{id:id(2),name:'Family',parent:id(1)},{id:id(3),name:'Birthdays',parent:id(2)}];
    navigation.update(categories,[{id:id(4),name:'Parent rotation',category_id:id(2)},{id:id(5),name:'Birthday',category_id:id(3)}]);
    navigation.select(id(3));assert.deepEqual(selector.options.map(option=>option.text),['Saved rotations','Birthday']);
    assert.deepEqual(changes,[id(3)]);assert.equal(host.children.find(button=>button.attributes['aria-label']==='Saved / Family / Birthdays (1)').attributes['aria-pressed'],'true');
    navigation.sync(true);assert.equal(selector.disabled,true);assert.ok(host.children.every(button=>button.disabled));
    navigation.update(categories.slice(0,2),[]);assert.equal(navigation.selected,'');assert.equal(host.children[0].children[0].textContent,'All Rotations');
  }finally{globalThis.document=oldDocument;globalThis.Option=oldOption;}
});

test('Shared transition tuning disables Classic and respects one-bit and 25ms steps',()=>{
  const previous=globalThis.document;
  const element=()=>({children:[],setAttribute(){},append(...children){this.children.push(...children);},querySelectorAll(){return this.children.filter(child=>child.type==='button');}});
  globalThis.document={createElement:element};
  try{
    let changes=0;
    const input=(step,value)=>({step,value:String(value),min:'0',getAttribute(){return 'Tuning';},before(wrapper){this.parentElement=wrapper;},stepUp(direction){this.value=String(Number(this.value)+direction*this.step);},dispatchEvent(){this.oninput();}});
    const size=input(1,1),delay=input(25,0);wireTransitionTuning([size,delay],()=>changes++);
    const sizeButtons=size.parentElement.children[1].children,delayButtons=delay.parentElement.children[1].children;
    syncTransitionTuning({value:''},size,delay);delayButtons[0].onclick();assert.equal(changes,0);
    syncTransitionTuning({value:'column'},size,delay);delayButtons[0].onclick();sizeButtons[0].onclick();assert.equal(delay.value,'25');assert.equal(size.value,'2');assert.equal(changes,2);
  }finally{globalThis.document=previous;}
});
