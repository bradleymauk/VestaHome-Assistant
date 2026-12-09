import test from 'node:test';
import assert from 'node:assert/strict';
import {areaGroups,areaPicker,areaPickerStyles,selectionPicker} from '../../custom_components/vestahome/frontend/area-picker.js';

const areas=[{area_id:'office',name:'Office'},{area_id:'master',name:'Master'},{area_id:'gym',name:'Gym'},{area_id:'living',name:'Living room'}];
const hass={floors:{upper:{floor_id:'upper',name:'Upstairs',icon:'mdi:home-floor-2'},main:{floor_id:'main',name:'Main Floor',icon:'mdi:home-floor-1'}},areas:{living:{area_id:'living',floor_id:'main',icon:'mdi:sofa'},master:{area_id:'master',floor_id:'upper',icon:'mdi:bed'},office:{area_id:'office',floor_id:'main',icon:'mdi:laptop'},gym:{area_id:'gym',floor_id:null,icon:'mdi:dumbbell'},private:{area_id:'not-admitted',floor_id:'upper',name:'Excluded'}}};

test('HA configured registry order and icons survive grouping, independently of snapshot name order',()=>{
  const groups=areaGroups(hass,areas);
  assert.deepEqual(groups.map(row=>row.name),['Upstairs','Main Floor','Rooms without a floor']);
  assert.deepEqual(groups.map(row=>row.areas.map(area=>area.id)),[['master'],['living','office'],['gym']]);
  assert.equal(groups[0].icon,'mdi:home-floor-2');assert.equal(groups[1].areas[1].icon,'mdi:laptop');
  assert.equal(areaGroups({...hass,floors:{upper:{floor_id:'upper',name:'Upper',level:2}}},areas)[0].icon,'mdi:home-floor-2');
  assert.deepEqual(areaGroups(null,areas)[0].areas.map(row=>row.id),areas.map(row=>row.area_id));
  assert.match(areaPickerStyles,/padding:7px 12px 7px 32px/);
});

test('Missing room icons use the WPF marker fallback without replacing configured registry tokens',()=>{
  const rows=areaGroups(null,[{area_id:'missing',name:'Missing'},{area_id:'explicit',name:'Explicit'}]);
  assert.equal(rows[0].name,'Rooms without a floor');
  assert(rows[0].areas.every(row=>row.icon==='mdi:map-marker-outline'));
  const native={areas:{explicit:{area_id:'explicit',name:'Explicit',icon:'mdi:fan'}},floors:{}};
  assert.equal(areaGroups(native,[{area_id:'explicit',name:'Explicit'}])[0].areas[0].icon,'mdi:fan');
});

class Element extends EventTarget{
  constructor(tag){super();this.tagName=tag;this.children=[];this.dataset={};this.attributes={};this.style={};this.disabled=false;this.value='';}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=[...nodes];}
  setAttribute(key,value){this.attributes[key]=value;}
  getAttribute(key){return this.attributes[key]??null;}
  removeAttribute(key){delete this.attributes[key];}
  getBoundingClientRect(){return {left:40,top:50,bottom:94,width:400};}
  focus(){this.focused=true;}
  contains(node){return node===this||this.children.some(child=>child.contains?.(node));}
}
function fixture(run){const previous=globalThis.document;globalThis.document={createElement:tag=>new Element(tag),defaultView:new EventTarget()};try{return run();}finally{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;}}
const descendants=node=>node.children.flatMap(child=>[child,...descendants(child)]);

test('A retired picker cannot dispatch a stale choice or clear its replacement handlers',()=>fixture(()=>{
  const select=new Element('select');select.value='office';let changed=0;select.addEventListener('change',()=>changed++);
  const old=areaPicker(select,{hass,areas}),retire=select.disposeAreaPicker,oldChoice=descendants(old).find(node=>node.dataset.areaValue==='gym');
  const replacement=areaPicker(select,{hass,areas}),sync=select.syncSelectionPicker;
  retire();oldChoice.onclick();assert.equal(select.value,'office');assert.equal(changed,0);assert.equal(select.syncSelectionPicker,sync);
  descendants(replacement).find(node=>node.dataset.areaValue==='gym').onclick();assert.equal(select.value,'gym');assert.equal(changed,1);
}));

test('Refreshing an unchanged picker retains its trigger content and open list',()=>fixture(()=>{
  const select=new Element('select');select.value='office';
  const [trigger,popup]=areaPicker(select,{hass,areas}).children;
  trigger.onclick();
  const original=trigger.children;
  for(let index=0;index<73;index++)select.syncSelectionPicker();
  assert.equal(trigger.children,original);
  assert.equal(popup.hidden,false);
  select.value='gym';select.syncSelectionPicker();
  assert.notEqual(trigger.children,original);
  assert.equal(trigger.children[0].getAttribute('icon'),'mdi:dumbbell');
}));

test('Only rooms and No Area are selectable; keyboard navigation skips headings and choice updates the original field',()=>fixture(()=>{
  const select=new Element('select');select.value='office';const host=areaPicker(select,{hass,areas}),[trigger,popup]=host.children;
  const choices=descendants(popup).filter(node=>node.getAttribute('role')==='option'),headings=descendants(popup).filter(node=>node.dataset.floorHeading!==undefined);
  assert.equal(headings.length,3);assert.ok(headings.every(node=>!node.onclick&&!node.tabIndex));assert.equal(choices.length,5);
  assert.equal(trigger.children[0].getAttribute('icon'),'mdi:laptop');
  trigger.onclick();assert.equal(popup.hidden,false);assert.equal(choices[3].focused,true);
  popup.onkeydown({key:'Home',target:choices[3],preventDefault(){}});assert.equal(choices[0].focused,true);
  let changes=0;select.addEventListener('change',()=>changes++);choices[1].onclick();assert.equal(select.value,'master');assert.equal(changes,1);assert.equal(popup.hidden,true);assert.equal(trigger.children[0].getAttribute('icon'),'mdi:bed');
  trigger.onclick();let stopped=false;popup.onkeydown({key:'Escape',preventDefault(){},stopPropagation(){stopped=true;}});assert.equal(stopped,true);assert.equal(popup.hidden,true);
  select.disposeAreaPicker();assert.equal(select.syncAreaPicker,undefined);
}));

test('Disabled fields and uncertain owner locks cannot be bypassed by the custom picker',()=>fixture(()=>{
  const select=new Element('select');select.value='office';const host=areaPicker(select,{hass,areas}),[trigger,popup]=host.children;
  trigger.disabled=true;select.syncAreaPicker();assert.equal(trigger.disabled,true);trigger.onclick();assert.equal(popup.hidden,true);
  trigger.disabled=false;select.disabled=true;select.syncAreaPicker();assert.equal(trigger.disabled,true);descendants(popup).find(row=>row.dataset.areaValue==='master').onclick();assert.equal(select.value,'office');
  select.disabled=false;select.syncSelectionPicker();assert.equal(trigger.disabled,false);
  select.disposeAreaPicker();
}));

test('Closing the owning dialog hides an open picker and disposal removes the close listener',()=>fixture(()=>{
  const dialog=new EventTarget(),select=new Element('select');select.closest=()=>dialog;select.value='office';
  const [trigger,popup]=areaPicker(select,{hass,areas}).children;trigger.onclick();assert.equal(popup.hidden,false);
  dialog.dispatchEvent(new Event('close'));assert.equal(popup.hidden,true);assert.equal(trigger.getAttribute('aria-expanded'),'false');
  select.disposeAreaPicker();popup.hidden=false;dialog.dispatchEvent(new Event('close'));assert.equal(popup.hidden,false);
}));

test('A bounded category list scrolls separately from Add and leaves the draft category unchanged when Add opens',()=>fixture(()=>{
  const select=new Element('select');select.value='saved';
  let added=0;
  const [trigger,popup]=selectionPicker(select,{groups:[{areas:[{id:'saved',name:'Saved'},{id:'music',name:'Music'}]}],
    label:'Category name',scrollOptionsHeight:260,action:{label:'add',accessibleLabel:'Add category',run:()=>added++}}).children;
  trigger.onclick();
  const [options,divider,footer]=popup.children;
  assert.equal(options.style.maxHeight,'260px');
  assert.equal(divider.className,'area-action-divider');
  assert.equal(select.selectionPickerTrigger,trigger);
  footer.children[0].onclick();assert.equal(added,1);assert.equal(select.value,'saved');assert.equal(popup.hidden,true);
  trigger.onclick();descendants(options).find(row=>row.dataset.areaValue==='music').onclick();
  assert.equal(select.value,'music');
  select.disabled=true;select.syncSelectionPicker();trigger.onclick();assert.equal(popup.hidden,true);
  select.disposeAreaPicker();assert.equal(select.selectionPickerTrigger,undefined);
}));
