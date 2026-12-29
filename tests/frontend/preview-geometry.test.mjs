import test from 'node:test';
import assert from 'node:assert/strict';
import {FLAGSHIP_PREVIEW_PROFILE as profile} from '../../custom_components/vestahome/frontend/preview-geometry-profile.js';
import {flagshipPreviewGeometry as geometry,previewBitAt,flagshipPreviewStyles} from '../../custom_components/vestahome/frontend/preview-geometry.js';
import {previewBitFace} from './preview-face.mjs';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';

test('HA derives the exact WPF fitted geometry from the authenticated measured profile',()=>{
  assert.equal(profile.version,1);assert.equal(profile.width,888);assert.equal(profile.height,329);
  for(const scale of [1,1.25,1.5,2]){
    const width=geometry.width*scale,height=geometry.height*scale;
    for(let row=0;row<6;row++)for(let column=0;column<22;column++){
      const face=previewBitFace(width,height,row,column);
      assert.ok(Math.abs(face.width-31.96666666666667*17.5/24.5*scale)<1e-9);
      assert.ok(Math.abs(face.height-31.96666666666667*scale)<1e-9);
      assert.ok(face.x>0&&face.y>0&&face.x+face.width<width&&face.y+face.height<height);
    }
    const first=previewBitFace(width,height,0,0),last=previewBitFace(width,height,5,21);
    assert.ok(Math.abs(first.x-(width-last.x-last.width))<1e-9);
    assert.ok(Math.abs(first.y-(height-last.y-last.height))<1e-9);
  }
  assert.match(flagshipPreviewStyles,/aspect-ratio:888\/329/);
  assert.match(flagshipPreviewStyles,/\[data-thumbnail\]\{height:auto;/);
  assert.ok(styles.includes(flagshipPreviewStyles));
  const ruleCount=(attribute,axis)=>flagshipPreviewStyles.split('\n').filter(line=>
    line.includes(`[${attribute}]>.cell:nth-child`)&&line.includes(`{${axis}:`)).length;
  assert.equal(ruleCount('data-flagship-preview','left'),22);
  assert.equal(ruleCount('data-flagship-preview','top'),6);
  assert.equal(ruleCount('data-note-preview-frame','left'),15);
  assert.equal(ruleCount('data-note-preview-frame','top'),3);
});

test('Every fitted bit face maps to its own index across desktop sizes and fractional scaling',()=>{
  for(const width of [400,717.953125,888,1066.4])for(const zoom of [.8,1,1.25,1.5,2]){
    const rect={left:23.375*zoom,top:117.125*zoom,width:width*zoom,height:width*geometry.height/geometry.width*zoom};
    for(let row=0;row<6;row++)for(let column=0;column<22;column++){
      const face=previewBitFace(rect.width,rect.height,row,column);
      for(const [x,y] of [[.001,.001],[.5,.5],[.999,.999],[.001,.999],[.999,.001]]){
        assert.equal(previewBitAt(rect,rect.left+face.x+face.width*x,rect.top+face.y+face.height*y),row*22+column);
      }
    }
  }
});

test('Housing margins and captured drags choose the nearest fitted bit and clamp at board edges',()=>{
  const rect={left:50,top:80,width:888,height:329};
  assert.equal(previewBitAt(rect,-100,-100),0);
  assert.equal(previewBitAt(rect,2000,2000),131);
  assert.equal(previewBitAt(rect,rect.left,rect.top+rect.height),110);
  assert.equal(previewBitAt(rect,rect.left+rect.width,rect.top),21);
  const face=previewBitFace(rect.width,rect.height,2,8),middle=face.x+face.width/2;
  assert.equal(previewBitAt(rect,rect.left+middle+geometry.columnPitch/2-.001,rect.top+face.y+face.height/2),52);
  assert.equal(previewBitAt(rect,rect.left+middle+geometry.columnPitch/2+.001,rect.top+face.y+face.height/2),53);
  assert.equal(previewBitAt({...rect,width:0},0,0),0);
  assert.equal(previewBitAt({...rect,height:0},0,0),0);
});

test('Native fractional desktop housing maps the measured final face center despite pixel rounding',()=>{
  // Read-only DOM geometry from the installed 925x1003 desktop acceptance view.
  const rect={left:373.71875,top:430.0625,width:418.546875,height:155.0625};
  const face={left:759.90625,top:562.21875,width:10.75,height:15.0625};
  for(const dx of [-.5,0,.5])for(const dy of [-.5,0,.5]){
    assert.equal(previewBitAt(rect,face.left+face.width/2+dx,face.top+face.height/2+dy),131);
  }
});
