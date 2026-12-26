// One disposable tab per test, one actor per synthetic fixture. A second
// LibraryClient with the same hass object models a reload in that tab.
import {beforeEach} from 'node:test';

let nextActor=0;
export const browserUser=()=>({id:'synthetic-'+(++nextActor)});
beforeEach(t=>{
  const previous=Object.getOwnPropertyDescriptor(globalThis,'sessionStorage'),entries=new Map();
  Object.defineProperty(globalThis,'sessionStorage',{configurable:true,writable:true,value:{
    getItem:key=>entries.get(key)??null,
    setItem:(key,value)=>entries.set(key,value),
    removeItem:key=>entries.delete(key),
  }});
  t.after(()=>{
    if(previous)Object.defineProperty(globalThis,'sessionStorage',previous);
    else delete globalThis.sessionStorage;
  });
});
