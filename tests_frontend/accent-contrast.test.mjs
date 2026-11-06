import test from 'node:test';
import assert from 'node:assert/strict';
import {accentPalette,scheduleAccentRefresh,cancelAccentRefresh} from '../custom_components/vestahome/frontend/text-theme.js';
const channels=value=>value.startsWith('#')?[1,3,5].map(index=>parseInt(value.slice(index,index+2),16)):value.match(/\d+/g).map(Number);
const luminance=value=>channels(value).map(channel=>channel/255).map(channel=>channel<=.04045?channel/12.92:((channel+.055)/1.055)**2.4).reduce((sum,value,index)=>sum+value*[.2126,.7152,.0722][index],0);
const contrast=(a,b)=>(Math.max(luminance(a),luminance(b))+.05)/(Math.min(luminance(a),luminance(b))+.05);
test('Host accent fills retain legible foregrounds and text accents meet contrast on fixed product surfaces',()=>{
 for(const accent of ['#005ea8','#86c8ff','#0056a3','#a3e6bf','#ff8000','#000000','#ffffff','#808080'])for(const surface of ['#1b1e21','#ffffff']){
  const palette=accentPalette(accent,surface);assert.ok(contrast(palette.foreground,surface)>=4.5,accent+' text');assert.ok(contrast(palette.onAccent,accent)>=4.5,accent+' fill');
 }
 assert.equal(accentPalette('#ff8000').foreground,'rgb(255, 128, 0)');assert.equal(accentPalette('#ff8000').onAccent,'#171a1d');assert.equal(accentPalette('#005ea8').onAccent,'#ffffff');
});
test('Theme refresh coalesces in one frame, avoids unchanged writes and retires on detach',()=>{
 const frames=new Map(),writes=[];let next=0,accent='#005ea8';
 const host={isConnected:true,style:{setProperty:(key,value)=>writes.push([key,value])},ownerDocument:{defaultView:{requestAnimationFrame:callback=>{frames.set(++next,callback);return next;},cancelAnimationFrame:id=>frames.delete(id),getComputedStyle:()=>({getPropertyValue:key=>key==='--primary-color'?accent:'#1b1e21'})}}};
 const run=()=>{const callbacks=[...frames.values()];frames.clear();callbacks.forEach(callback=>callback());};
 scheduleAccentRefresh(host);scheduleAccentRefresh(host);assert.equal(frames.size,1);run();assert.equal(writes.length,3);
 scheduleAccentRefresh(host);run();assert.equal(writes.length,3);accent='#86c8ff';scheduleAccentRefresh(host);run();assert.equal(writes.length,6);
 scheduleAccentRefresh(host);cancelAccentRefresh(host);assert.equal(frames.size,0);host.isConnected=false;scheduleAccentRefresh(host);run();assert.equal(writes.length,6);
});

test('Accent text stays readable on every fixed dark tier while filled buttons keep their configured color contrast',()=>{
 const surfaces=['#1b1e21','#111315','#262a2e','#3a3f44'];
 for(const accent of ['#005ea8','#6750a4','#808080','#ff8000','#000000','#ffffff']){
  const palette=accentPalette(accent,surfaces[0],surfaces.slice(1));
  for(const surface of surfaces)assert.ok(contrast(palette.foreground,surface)>=4.5,accent+' on '+surface);
  assert.ok(contrast(palette.onAccent,accent)>=4.5,accent+' fill');
 }
});

test('A changed action tier refreshes accent text even when the primary color and card are unchanged',()=>{
 const frames=[],writes=[];let action='#1b1e21';
 const host={isConnected:true,style:{setProperty:(key,value)=>writes.push([key,value])},ownerDocument:{defaultView:{requestAnimationFrame:callback=>(frames.push(callback),frames.length),getComputedStyle:()=>({getPropertyValue:key=>key==='--primary-color'?'#005ea8':key==='--vh-surface-action'?action:'#1b1e21'})}}};
 scheduleAccentRefresh(host);frames.shift()();const before=writes[0][1];
 action='#3a3f44';scheduleAccentRefresh(host);frames.shift()();
 assert.equal(writes.length,6);assert.notEqual(writes[3][1],before);assert.ok(contrast(writes[3][1],action)>=4.5);
});
