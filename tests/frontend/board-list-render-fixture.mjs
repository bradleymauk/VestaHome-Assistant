// Actual product list/refresh/delta paths with synthetic DOM and transport data.
import assert from 'node:assert/strict';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {thumbnailFixture} from './thumbnail-render-fixture.mjs';

export async function boardListFixture(document,{size=32,view='saved'}={}){
  const f=thumbnailFixture(document,{size}),{value,rows}=f,deleted=view==='deleted';
  Object.assign(value,{view,pageScope:{...value.pageScope,recent:true,trashed:deleted,...(!deleted?{users_only:true}:{})},
    clearInlineLibraryPreview:LibraryPanel.prototype.clearInlineLibraryPreview,items:LibraryPanel.prototype.items,libraryLayout:{view(){},retire(){}}});
  for(const row of rows)Object.assign(row,{category_name:'Category '+row.category_id,deleted_utc:deleted?'2026-11-19T13:00:00Z':null,trashed:deleted});
  if(deleted){value.categoryPage.counts={active:'0',deleted:String(size),saved_active:'0',saved_deleted:'0'};for(const category of value.categoryPage.entries){category.deleted_count=category.active_count;category.active_count='0';}}
  let generation='1',serverRows=structuredClone(rows);const requests=[];
  const originals=()=>({generation,entries:[]});value.deletedOriginalSnapshot=originals();
  value.client.ownedPolicy=async()=>{requests.push('policy');return {collection:'collection',policy_revision:'3',generation};};
  value.client.deletedOriginals=async()=>originals();
  value.client.get=async id=>structuredClone(serverRows.find(row=>row.id===id));
  value.client.page=async op=>{requests.push(op);return op==='page_categories'
    ?{generation,entries:structuredClone(value.categoryPage.entries),counts:{...value.categoryPage.counts},next_cursor:null}
    :{generation,entries:structuredClone(serverRows),previous_cursor:null,next_cursor:null};};
  value.buttons=()=>{value.syncSavedRowActions();value.syncDeletedRowActions();};
  const draw=()=>value.drawItems(()=>{}, {scrollLeft:f.list.scrollLeft});
  await draw();
  f.list.scrollTop=23;f.list.scrollLeft=85;
  const select=(ids=[rows.at(-1).id])=>{
    value.savedSelection=new Set(view==='saved'?ids:[]);value.deletedSelection=new Set(deleted?ids:[]);
    value[view==='saved'?'savedAnchor':'deletedAnchor']=ids[0];value.selected=ids.length===1?value.pageEntries.find(row=>row.id===ids[0]):null;
    value.buttons();
  };
  const refresh=async(change=null)=>{
    if(change)change(serverRows);await value.refreshOwnedLibrary({epoch:value.epoch,session:value.librarySession,scope:value.pageScope});
  };
  const settle=async(count=4)=>{
    const selected=value.pageEntries.slice(0,count),base=value.pageScope.generation;generation=String(BigInt(base)+1n);serverRows=structuredClone(value.pageEntries.slice(count));
    if(deleted){
      assert.equal(await value.applyBoardLifecycleDelta(selected,'restore_selected',{status:'committed',generation,affected:String(count),references:[],delta:{
        format:1,...value.pageScope.authority,base_generation:base,generation,category_order:null,
        entries:selected.map((row,position)=>({id:row.id,revision:'2',category_id:row.category_id,name:row.name,
          device_type:'Flagship',is_original:false,trashed:false,position})),
      }},()=>{}),true);
    }else{
      value.itemNext={collection_id:'collection',generation:base,identity:rows.at(-1).id};
      assert.equal(await value.applySavedBoardDeleteDelta({generation:base,entries:selected},{status:'committed',generation,affected:String(count),references:[],delta:{
        format:1,...value.pageScope.authority,base_generation:base,generation,category_order:null,
        entries:selected.map((row,position)=>({id:row.id,revision:'2',position,deleted_utc:'2026-11-19T13:00:00Z'})),
      }},()=>{}),true);
    }
    value.buttons();
  };
  return {...f,requests,draw,select,refresh,settle,setServer:entries=>{serverRows=structuredClone(entries);},server:()=>serverRows};
}
