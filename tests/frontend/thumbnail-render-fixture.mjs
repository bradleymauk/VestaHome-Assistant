// Synthetic data/DOM boundary; all rendering and delta settlement use LibraryPanel.
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {renderBoard} from '../../custom_components/vestahome/frontend/board-renderer.js';
import {recordNode} from './record-test-dom.mjs';

export const thumbnailMessage=(color='White')=>({bits:Array.from({length:6},()=>Array(22).fill(color))});
export function thumbnailFixture(document,{size=32,category=null}={}){
  let created=0,paints=0,detailPaints=0;
  const create=document.createElement;
  document.createElement=tag=>{
    created++;const node=create(tag);node.ownerDocument=document;let text='';
    // Model native textContent replacement, which must not silently retain cells.
    Object.defineProperty(node,'textContent',{get:()=>text,set:value=>{text=value;node.replaceChildren();}});
    node.focus=options=>{root.activeElement=node;if(!options?.preventScroll){list.scrollLeft=0;list.scrollTop=0;}};
    return node;
  };
  const library=recordNode('dialog'),list=recordNode(),detail=recordNode(),selector=recordNode('select'),nodes=new Map(),root={activeElement:null};
  library.open=true;selector.value=category??'';list.scrollLeft=85;list.scrollTop=23;
  list.focus=options=>{root.activeElement=list;if(!options?.preventScroll){list.scrollLeft=0;list.scrollTop=0;}};
  list.dataset.items='';detail.dataset.detail='';library.append(list,detail);
  list.getRootNode=()=>root;list.classList.contains=name=>list.className.split(' ').includes(name);
  list.classList.toggle=(name,on)=>on?list.classList.add(name):list.classList.remove(name);
  const query=library.querySelector.bind(library);
  library.querySelector=key=>key==='[data-items]'?list:key==='[data-detail]'?detail:key==='[data-category]'?selector:query(key)||(nodes.has(key)?nodes.get(key):(nodes.set(key,recordNode()),nodes.get(key)));
  const rows=Array.from({length:Math.min(size,32)},(_,i)=>({id:'synthetic-'+i,revision:'1',name:'Synthetic '+i,category_id:i%2?'to':'from',is_original:false,trashed:false,
    author:'Codex',author_accent:'#3B82F6',captured_utc:'2026-11-19T12:00:00Z',ownership:{private:i%2===0},message:thumbnailMessage(i%2?'Blue':'White')}));
  if(category)for(const row of rows)row.category_id=category;
  const value=Object.assign(Object.create(LibraryPanel.prototype),{library,workspace:{isConnected:true,shadowRoot:root,specialBit:'Heart'},epoch:1,librarySession:1,
    view:'boards',pageScope:{generation:'1',category_id:category,trashed:false,authority:{collection:'collection',policy_revision:'3'}},pageEntries:rows,
    categoryPage:{generation:'1',counts:{active:String(size),deleted:'0',saved_active:'0',saved_deleted:'0'},entries:['from','to'].map(id=>({id,active_count:String(category?(category===id?size:0):Math.floor(size/2)),deleted_count:'0'}))},
    galleryOffset:0,galleryReady:true,savedSelection:new Set(),deletedSelection:new Set(),savedId:'saved',metadata:{display:{White:'',Blue:'',Blank:''}},
    renderer:(element,bits,...rest)=>{if(element.dataset.thumbnail!==undefined)paints++;else detailPaints++;renderBoard(element,bits,...rest, value.workspace.specialBit);},
    closeInlineSaved(){},closeInlineCategory(){},drawGraphicColors(){},cancelLibraryHover(){},clearInlineLibraryPreview(){},syncBundledRecoveryAction(){},drawCategoryRail(){},buttons(){},
    client:{owned:true,catalog:true,unresolved:false}});
  let serverGeneration='1';const reads=[];
  value.client.ownedPolicy=async()=>{reads.push('policy');return {...value.pageScope.authority,generation:serverGeneration};};
  value.client.boardDetails=async entries=>{reads.push('thumbnails');return entries.map(entry=>structuredClone(entry));};
  value.client.page=async()=>assert.fail('Unexpected full/page refresh in complete synthetic projection');
  value.items=async()=>assert.fail('Unexpected full refresh');
  const stats=()=>({paints,detailPaints,created});
  const draw=()=>value.drawItems(()=>{},{scrollLeft:list.scrollLeft,preserveSelection:true},structuredClone(value.pageEntries.slice(value.galleryOffset,value.galleryOffset+4)));
  const remove=async(waiting=false)=>{
    const entry=value.pageEntries[0],generation=String(BigInt(value.pageScope.generation)+1n);serverGeneration=generation;
    value.carouselMutations={pending:waiting?[{type:'board',action:'delete',ordinary:true,current:()=>true}]:[]};
    const applied=await value.applyBoardLifecycleDelta([entry],'delete',{generation,references:[{id:entry.id,revision:'2'}],affected:null,delta:{
      format:1,...value.pageScope.authority,base_generation:value.pageScope.generation,generation,category_order:null,entries:[{...entry,revision:'2',trashed:true}],
    }},()=>{},true);assert.equal(applied,true);
  };
  const move=async()=>{
    const entry=value.pageEntries[0],target={id:entry.category_id==='from'?'to':'from'},generation=String(BigInt(value.pageScope.generation)+1n),revision=String(BigInt(entry.revision)+1n);
    serverGeneration=generation;
    assert.equal(await value.applyBoardMoveDelta({...entry,generation:value.pageScope.generation},target,{generation,references:[{id:entry.id,revision}],delta:{
      format:1,...value.pageScope.authority,base_generation:value.pageScope.generation,generation,category_order:null,
      entries:[{id:entry.id,revision,category_id:target.id,is_original:false,trashed:false,position:2}],
    }},()=>{}),true);
  };
  return {value,list,detail,selector,root,rows,reads,stats,draw,remove,move,cleanup:()=>{document.createElement=create;}};
}
