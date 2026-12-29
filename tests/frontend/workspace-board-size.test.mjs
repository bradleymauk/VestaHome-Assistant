import test from 'node:test';
import assert from 'node:assert/strict';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';
import {flagshipPreviewGeometry,flagshipPreviewStyles} from '../../custom_components/vestahome/frontend/preview-geometry.js';
import {previewBitFace} from './preview-face.mjs';

const scope=':host([workspace])>main>.panel>.workspace-board';
const rule=selector=>[...styles.replace(/\/\*[\s\S]*?\*\//g,'').matchAll(/([^{}]+)\{([^{}]*)\}/g)].find(([,selectors])=>selectors.trim()===selector)?.[2];
test('Standalone Live and Playground use a modest centered reduction with natural housing height',()=>{
  const fit=rule(scope+'>:is(.board,.edit)'),spacer=rule(scope+'::before');
  assert.ok(fit);assert.match(fit,/width:96%/);assert.match(fit,/justify-self:center/);assert.match(spacer,/content:none/);
  assert.doesNotMatch(fit+spacer,/overflow|clip|transform|max-height|height:|aspect-ratio|grid-template/);
  assert.match(styles,/:host\(\[workspace\]\)>main\{[^}]*overflow:auto/);
  assert.match(styles,/\.workspace-board\s*\{[^}]*grid-template-columns:54px minmax\(0,1fr\) 54px;gap:16px/);
  assert.match(styles,/\.workspace-board>\.board-action-rail\s*\{[^}]*grid-column:3;grid-row:1/);
  assert.match(styles,/\.capture\s*\{[^}]*inset:0;[^}]*width:100%; height:100%/);
  assert.ok(styles.includes(flagshipPreviewStyles));assert.equal(flagshipPreviewGeometry.width,888);assert.equal(flagshipPreviewGeometry.height,329);
});

test('Desktop width and zoom vectors keep every bit within its proportional housing and reclaim only modest height',()=>{
  const fit=rule(scope+'>:is(.board,.edit)'),fraction=Number(/width:(\d+)%/.exec(fit)[1])/100;
  const ratio=flagshipPreviewGeometry.height/flagshipPreviewGeometry.width;
  for(const physicalWidth of [900,1022,1200])for(const zoom of [1,1.25,1.5]){
    const gridWidth=physicalWidth/zoom,central=gridWidth-2*54-2*16,width=central*fraction,height=width*ratio;
    assert.ok(width>0&&width<central);assert.ok(height>80,'Both action buttons keep their full rail height');
    const inset=(central-width)/2;assert.ok(inset>0);assert.ok(Math.abs((central-inset)-(inset+width))<1e-9);
    for(let row=0;row<6;row++)for(let column=0;column<22;column++){
      const face=previewBitFace(width,height,row,column);assert.ok(face.x>0&&face.y>0);assert.ok(face.x+face.width<width&&face.y+face.height<height);
      assert.ok(Math.abs(face.width/face.height-17.5/24.5)<1e-9);
    }
    const beforeLive=(gridWidth-70)*ratio,beforePlayground=central*ratio,saved=beforeLive+beforePlayground-2*height;
    assert.ok(saved>25&&saved<70,'Small desktop height saving, not a wholesale rescale');
  }
  const central=1022-140,width=central*fraction,saving=(1022-70+central)*ratio-2*width*ratio;
  assert.ok(Math.abs(width-846.72)<1e-9);assert.ok(saving>52&&saving<53);
});

test('Measured wide-desktop viewport budgets fit both complete cards while short windows keep readable scrolling',()=>{
  const cap=[...styles.matchAll(/([^{}]+)\{([^{}]*)\}/g)].find(([,selectors,declarations])=>selectors.trim()===scope+'>:is(.board,.edit)'&&declarations.includes('100dvh'))?.[2];
  assert.ok(cap);assert.match(styles,/@media\(min-width:1100px\)\{:host\(\[workspace\]\)>main>\.panel>\.workspace-board>:is\(\.board,\.edit\)/);
  assert.match(cap,/width:min\(96%,max\(400px,calc\(\(100dvh - 528px\)/);
  const multiplier=Number(/\* ([0-9.]+)/.exec(cap)[1]);assert.equal(multiplier,flagshipPreviewGeometry.width/(2*flagshipPreviewGeometry.height));
  const ratio=flagshipPreviewGeometry.height/flagshipPreviewGeometry.width,gridWidth=1007,central=gridWidth-140;
  // Closed layout facts from the root's native 1394x1060 pre-change inspection:
  // 1000px main viewport and 456.64px of headers, controls, padding and spacing.
  for(const height of [900,1060,1120,1280]){
    const width=Math.min(central*.96,Math.max(400,(height-528)*multiplier)),housingHeight=width*ratio;
    assert.ok(456.64+2*housingHeight<=height-60,`Both complete cards fit at desktop height ${height}`);
    const face=previewBitFace(width,housingHeight,5,21),font=Math.max(10,Math.min(20,width*.022));assert.ok(face.width>=font&&face.height>=font);assert.ok(face.x+face.width<width&&face.y+face.height<housingHeight);
    if(height===1060){assert.ok(Math.abs(housingHeight-266)<1e-9);assert.ok(width>717&&width<719);}
  }
  const shortHeight=760,width=Math.min(central*.96,Math.max(400,(shortHeight-528)*multiplier));assert.equal(width,400);assert.ok(456.64+2*width*ratio>shortHeight-60);
  assert.match(styles,/:host\(\[workspace\]\)>main\{[^}]*overflow:auto/);assert.doesNotMatch(cap,/overflow|clip|transform/);
});
