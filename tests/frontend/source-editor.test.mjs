import test from 'node:test';
import assert from 'node:assert/strict';
import {SourceEditor,sourcePosition,sourceTokens} from '../../custom_components/vestahome/frontend/source-editor.js';
import {recordNode,withRecordDom} from './record-test-dom.mjs';

test('source caret coordinates retain one-based logical lines and columns',()=>{
  assert.deepEqual(sourcePosition('',0),{line:1,column:1});
  assert.deepEqual(sourcePosition('HELLO\nHOME',10),{line:2,column:5});
  assert.deepEqual(sourcePosition('A\n',2),{line:2,column:1});
  assert.deepEqual(sourcePosition('A',100),{line:1,column:2});
  assert.deepEqual(sourcePosition('A',-1),{line:1,column:1});
});

test('source colors distinguish strings, numeric values, literals and comments without changing source',()=>{
  const source='{ "text": "<b>HELLO</b>", "n": -1.5e+2, "ok": true, "empty": null } // note\n/* second\nline */';
  const tokens=sourceTokens(source);
  assert.equal(tokens.map(token=>token.text).join(''),source);
  assert.ok(tokens.some(token=>token.kind==='string'&&token.text==='"<b>HELLO</b>"'));
  assert.ok(tokens.some(token=>token.kind==='number'&&token.text==='1.5e+2'));
  assert.ok(tokens.some(token=>token.kind==='keyword'&&token.text==='true'));
  assert.ok(tokens.some(token=>token.kind==='keyword'&&token.text==='null'));
  assert.ok(tokens.some(token=>token.kind==='comment'&&token.text==='/* second\nline */'));
});

test('escaped quotes, unfinished strings/comments and Unicode stay lossless during typing',()=>{
  for(const source of ['"a\\"b\\\\c" true','"unfinished\nnext','/* unfinished\nnext',"'quote\\'d' 0x2a",'🌈 α <img src=x onerror=alert(1)>','"trailing\\']){
    assert.equal(sourceTokens(source).map(token=>token.text).join(''),source);
  }
  assert.equal(sourceTokens('"true 123 // text"')[0].kind,'string');
  assert.equal(sourceTokens('/* true 123 "text" */')[0].kind,'comment');
});

test('highlight work is bounded independently of source validation',()=>{
  assert.equal(sourceTokens('x'.repeat(128*1024+1)),null);
  assert.equal(sourceTokens('\n'.repeat(4096)),null);
  assert.equal(sourceTokens('1,'.repeat(5000)),null);
  assert.ok(sourceTokens('x'.repeat(128*1024)));
  assert.ok(sourceTokens('\n'.repeat(4095)));
});

function editorFixture(){
  const root=recordNode(),parent=recordNode(),input=recordNode('textarea');parent.append(input);root.append(parent);
  input.getRootNode=()=>root;input.clientWidth=420;input.scrollTop=0;input.selectionStart=0;input.selectionEnd=0;
  input.setAttribute('aria-label','Source');
  const positions=[],editor=new SourceEditor(input,position=>positions.push(position));return {root,input,editor,positions};
}

test('mirror renders literal source and logical lines without taking input or accessibility ownership',()=>withRecordDom(()=>{
  const {input,editor}=editorFixture();
  const source='{"text":"<img src=x>"}\n\ntrue\n';input.value=source;input.selectionStart=3;input.selectionEnd=7;editor.update();
  assert.equal(input.value,source);assert.equal(input.selectionStart,3);assert.equal(input.selectionEnd,7);
  assert.equal(input.getAttribute('aria-label'),'Source');assert.equal(editor.lines.getAttribute('aria-hidden'),'true');
  assert.equal(editor.host.dataset.highlighted,'true');assert.equal(editor.lines.children.length,4);
  assert.equal(editor.lines.querySelector('img'),null);
  const text=node=>node.children.length?node.children.map(text).join(''):node.textContent;
  assert.equal(editor.lines.children.map(text).join('\n').replaceAll('\u200b',''),source);
  assert.deepEqual(editor.lines.children.map(line=>line.dataset.line),['1','2','3','4']);
}));

test('scroll and caret movement reuse highlighted nodes; edits repaint without rewriting the textarea',()=>withRecordDom(()=>{
  const {input,editor,positions}=editorFixture();input.value='"HOME"\ntrue';editor.update();const line=editor.lines.children[0];
  input.scrollTop=35;input.clientWidth=280;input.selectionStart=input.value.length;editor.update();
  assert.equal(editor.lines.children[0],line);assert.equal(editor.lines.style.transform,'translateY(-35px)');assert.equal(editor.lines.style.width,'280px');
  assert.deepEqual(positions.at(-1),{line:2,column:5});
  input.value='false';editor.update();assert.notEqual(editor.lines.children[0],line);assert.equal(input.value,'false');
}));

test('fallback restores native visible text, and a later bounded edit restores highlighting',()=>withRecordDom(()=>{
  const {input,editor}=editorFixture();input.value='true';editor.update();
  input.value='\n'.repeat(4096);editor.update();assert.equal(editor.host.dataset.highlighted,'false');assert.equal(editor.lines.children.length,0);assert.equal(input.value.length,4096);
  input.value='false';editor.update();assert.equal(editor.host.dataset.highlighted,'true');assert.equal(editor.lines.children.length,1);
}));

test('retirement disconnects resize observation and clears private mirror content',()=>withRecordDom(()=>{
  const previous=globalThis.ResizeObserver;let observed=0,disconnected=0;
  globalThis.ResizeObserver=class{observe(){observed++;}disconnect(){disconnected++;}};
  try{const {input,editor}=editorFixture();input.value='"PRIVATE"';editor.start();editor.clear();
    assert.equal(observed,1);assert.equal(disconnected,1);assert.equal(input.value,'');assert.equal(editor.value,null);assert.equal(editor.lines.children.length,0);assert.equal(editor.host.dataset.highlighted,'false');
  }finally{if(previous===undefined)delete globalThis.ResizeObserver;else globalThis.ResizeObserver=previous;}
}));

test('typography and high-contrast fallback share one mirror/input geometry',()=>withRecordDom(()=>{
  const {root}=editorFixture(),style=root.children.find(node=>node.tag==='style').textContent;
  assert.match(style,/font:13px\/normal Consolas,monospace/);assert.match(style,/textarea,\.source-editor-lines\{[^}]*font:inherit/);
  assert.match(style,/caret-color:var\(--vh-source-text/);assert.match(style,/@media\(forced-colors:active\)/);assert.match(style,/color:CanvasText;caret-color:CanvasText/);
}));
