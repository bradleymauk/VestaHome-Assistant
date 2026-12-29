import test from 'node:test';
import assert from 'node:assert/strict';
import {validatedField,setFieldError,fieldValidationStyles} from '../../custom_components/vestahome/frontend/field-validation.js';
import {boardDetailsEditor,validateBoardDetails,applyBoardDetailsErrors} from '../../custom_components/vestahome/frontend/board-details-editor.js';
import {textThemeStyles} from '../../custom_components/vestahome/frontend/text-theme.js';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';
import {BUTTON_FAMILIES,buttonFamily,buttonFamilyStyles} from '../../custom_components/vestahome/frontend/button-families.js';
import {recordListStyles} from '../../custom_components/vestahome/frontend/record-row.js';
import {boardFeedback} from '../../custom_components/vestahome/frontend/board-feedback.js';
import {BOARD_TEXT as T} from '../../custom_components/vestahome/frontend/board-management-text.js';
import {readFileSync,readdirSync} from 'node:fs';

test('Selected record contrast applies only to row actions, leaving the row summary transparent',()=>{
  const contrast=recordListStyles.split('\n').find(rule=>rule.includes('background:var(--vh-surface-window)'));
  assert.match(contrast,/>\[data-record-list-actions\]>button:is\(\[data-button-family="Icon"\],\[data-button-family="Secondary"\]\)/);
  assert.match(contrast,/\[data-selected="true"\]/);
  assert.match(recordListStyles,/button\[data-record-list-choice\]\{[^}]*background:transparent/);
});

class Element{
  constructor(tag='div'){this.tagName=tag;this.dataset={};this.children=[];this.attributes={};this.handlers={};this.value='';this.textContent='';}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=[...children];}
  setAttribute(name,value){this.attributes[name]=value;}
  getAttribute(name){return this.attributes[name]??null;}
  addEventListener(event,handler){(this.handlers[event]??=[]).push(handler);}
  emit(event){for(const handler of this.handlers[event]||[])handler({target:this});}
}
function dom(run){const saved=globalThis.document;globalThis.document={createElement:tag=>new Element(tag)};try{return run();}finally{if(saved===undefined)delete globalThis.document;else globalThis.document=saved;}}
function fields(){const result=Object.fromEntries(['name','boardId','origin','area','polling','subscribe','appearance','bit'].map(key=>[key,new Element(key==='area'?'select':'input')]));result.name.value='Studio';result.boardId.value='bd6-135-feb';result.origin.value='http://synthetic.invalid';result.appearance.value='Black';result.bit.value='Heart';result.polling.type=result.subscribe.type='checkbox';return result;}

test('A field error is announced, styles its caption, clears only itself and survives a redraw',()=>dom(()=>{
  const input=new Element('input'),other=new Element('select');input.setAttribute('aria-describedby','existing-help');
  let label=validatedField('Name',input);validatedField('Location',other);
  setFieldError(input,'Choose another name.');setFieldError(other,'Choose a location.');
  assert.equal(input.getAttribute('aria-invalid'),'true');assert.equal(label.dataset.invalid,'true');assert.match(input.getAttribute('aria-describedby'),/^existing-help field-error-/);
  label=validatedField('Name',input);assert.equal(label.children.at(-1).textContent,'Choose another name.');assert.equal(input.handlers.input.length,1);
  input.emit('input');assert.equal(label.dataset.invalid,'false');assert.equal(label.children.at(-1).hidden,true);assert.equal(other.getAttribute('aria-invalid'),'true');
  assert.match(fieldValidationStyles,/data-invalid="true"[^}]*font-weight:700/);assert.match(fieldValidationStyles,/:is\(input,select,textarea\)\[aria-invalid="true"\]/);
}));

test('The same board form adapts Add, physical Edit and Playground without submitting data',()=>dom(()=>{
  for(const [adding,physical]of [[true,true],[false,true],[false,false]]){
    const state=fields();let checks=0;const form=boardDetailsEditor({fields:state,adding,physical,thumbnail:()=>new Element(),checkAddress:()=>checks++});
    const columns=form.children.find(node=>node.className==='board-identity-columns');assert.equal(Boolean(columns),physical);
    if(physical){const first=columns.children[0];assert.equal(first.textContent,adding?'Board ID':T.origin);const action=columns.children[adding?1:0].children.at(-1);assert.equal(action.dataset.buttonFamily,'Icon');action.onclick();assert.equal(checks,1);}
    assert.equal(Boolean(form.children.find(node=>node.className==='board-monitoring-row')),physical);
    assert.equal(state.bit.value,'Heart');
  }
}));

test('Shared detail validation and native field errors target the right controls',()=>dom(()=>{
  const state=fields();boardDetailsEditor({fields:state,adding:true,thumbnail:()=>new Element(),checkAddress(){}});
  assert.equal(validateBoardDetails(state,{adding:true}),true);assert.equal(state.boardId.value,'BD6-135-FEB');
  state.name.value=' ';state.origin.value='';assert.equal(validateBoardDetails(state,{adding:true}),false);
  assert.equal(state.name.getAttribute('aria-invalid'),'true');assert.equal(state.origin.getAttribute('aria-invalid'),'true');assert.equal(state.boardId.getAttribute('aria-invalid'),'false');
  applyBoardDetailsErrors(state,{board_id:'duplicate_configuration_board_id'});assert.equal(state.boardId.getAttribute('aria-invalid'),'true');
}));

test('Text roles share semantic names and retain the explicit orange VestaHome title exception',()=>{
  for(const role of ['title','accent','primary','secondary','error','success','warning','disabled','on-accent'])
    assert.ok(textThemeStyles.includes('--vh-text-'+role+':'),role);
  assert.match(textThemeStyles,/--vh-text-error:var\(--vh-error-color\)/);
  assert.match(textThemeStyles,/#settings-vestahome>\.settings-page-header h3\{color:var\(--vh-brand-orange\)/);
  assert.match(textThemeStyles,/\.error,\.text-error\{[^}]*font-weight:700/);
});

test('Address feedback changes semantic color and announcement role without reusing error state',()=>{
  const node=new Element('p');boardFeedback(node,'Responding','success');
  assert.match(node.className,/success/);assert.doesNotMatch(node.className,/error/);assert.equal(node.getAttribute('role'),'status');
  boardFeedback(node,'Unavailable','error');assert.match(node.className,/error/);assert.equal(node.getAttribute('role'),'alert');
  boardFeedback(node);assert.equal(node.textContent,'');assert.match(node.className,/muted/);assert.equal(node.getAttribute('aria-live'),'polite');
});

test('Button families mirror the approved cross-platform contract and preserve stable state geometry',()=>{
  assert.deepEqual(BUTTON_FAMILIES,['Primary','Secondary','Destructive','Link','Icon','SegmentedChoice','Tile']);
  const button=new Element('button');assert.equal(buttonFamily(button,'Primary'),button);assert.equal(button.dataset.buttonFamily,'Primary');
  assert.throws(()=>buttonFamily(button,'Cancel'),TypeError);
  assert.match(buttonFamilyStyles,/button\.primary[^}]*--vh-text-on-accent/);
  assert.match(buttonFamilyStyles,/\.board-action-feedback\{[^}]*flex:1 1 220px/);
  for(const rule of buttonFamilyStyles.matchAll(/[^{}]*(?::hover|:active|:focus-visible|:disabled)[^{}]*\{([^}]*)\}/g))assert.doesNotMatch(rule[1],/\b(?:padding|margin|height|width|border-width)\s*:/);
});

test('Existing implicit and external captions share field errors without adding wrapper controls',()=>{
  const first=new Element('input'),second=new Element('input'),label=new Element('label'),other=new Element('label');
  first.labels=[label];second.closest=selector=>selector==='label'?other:null;
  setFieldError(first,'Name is unavailable.');setFieldError(second,'Check this field.');
  assert.equal(label.dataset.invalid,'true');assert.equal(other.dataset.invalid,'true');
  setFieldError(first);assert.equal(label.dataset.invalid,'false');assert.equal(other.dataset.invalid,'true');
  assert.equal(first.children.length,0);assert.equal(label.children.length,0);
  assert.match(fieldValidationStyles,/:host label\[data-invalid="true"\][^}]*font-weight:700/);
});

test('Semantic colors have one owner and all filled action foregrounds meet normal-text contrast',()=>{
  const folder=new URL('../../custom_components/vestahome/frontend/',import.meta.url);
  for(const file of readdirSync(folder).filter(name=>name.endsWith('.js'))){
    const source=readFileSync(new URL(file,folder),'utf8');
    assert.doesNotMatch(source,/--(?:primary-text-color|secondary-text-color|error-color|text-primary-color)\b/,file);
    if(file!=='text-theme.js')assert.doesNotMatch(source,/--primary-color\b/,file);
    if(file!=='text-theme.js')assert.doesNotMatch(source,/--vh-text-[a-z-]+\s*:/,file);
  }
  const tokens=Object.fromEntries([...textThemeStyles.matchAll(/(--[a-z-]+):([^;}\n]+)/g)].map(([,name,value])=>[name,value]));
  const resolve=name=>{const value=tokens[name],variable=/^var\((--[a-z-]+)(?:,([^)]*))?\)$/.exec(value);return variable?(tokens[variable[1]]?resolve(variable[1]):variable[2]):value;};
  const luminance=hex=>hex.slice(1).match(/../g).map(value=>parseInt(value,16)/255).map(value=>value<=.04045?value/12.92:((value+.055)/1.055)**2.4).reduce((sum,value,index)=>sum+value*[.2126,.7152,.0722][index],0);
  const contrast=(a,b)=>{const values=[luminance(resolve(a)),luminance(resolve(b))].sort((x,y)=>y-x);return (values[0]+.05)/(values[1]+.05);};
  for(const [foreground,background]of [['--vh-text-on-accent','--vh-text-accent'],['--vh-text-on-accent','--vh-text-error'],['--vh-text-primary','--vh-success-fill']])assert.ok(contrast(foreground,background)>=4.5,foreground+' on '+background);
  // Error text appears on the product panel as well as filled delete actions.
  tokens['--panel-background']='#1b1e21';
  assert.ok(contrast('--vh-text-error','--panel-background')>=4.5);
  assert.match(styles,/button\.delete-button[^}]*color:var\(--vh-text-on-accent\)/);
  assert.match(styles,/button\[data-saved-feedback\]::after[^}]*color:var\(--vh-text-primary\)/);
});
