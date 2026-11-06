import {recordNode} from './record-test-dom.mjs';
import {LibraryPanel} from '../custom_components/vestahome/frontend/library-panel.js';
import {LibraryClient,libraryError} from '../custom_components/vestahome/frontend/library-client.js';
import {DeletedRotations} from '../custom_components/vestahome/frontend/deleted-rotations.js';
import {deletedRotationPolicy,rotationDeletedScope} from '../custom_components/vestahome/frontend/deleted-rotation-reader.js';

export const deletedId=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
export const deletedFlush=async()=>{for(let i=0;i<160;i++)await Promise.resolve();};
const node=(tag,key)=>{const value=recordNode(tag);if(key)value.dataset[key]='';return value;};

// Synthetic carrier/DOM only. The actual Library run/cleanup, client, guarded
// writer, Deleted view, metadata reader, row and carousel components run below.
export async function deletedFixture(document,count=40){
  const collection=deletedId(1000),root=deletedId(1),folder=deletedId(2),empty=deletedId(3),message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
  const definition={version:1,frequency_minutes:5,duration_minutes:20,entries:[1,2].map(n=>({id:deletedId(n+100),board:deletedId(900),message,transition:null}))};
  const state={collection,generation:100,revision:'4',requests:[],executions:0,mode:null,failAt:0,hook:null,categories:[{id:root,name:'Rotations',parent:null,revision:'1'},{id:folder,name:'Family',parent:root,revision:'2'},{id:empty,name:'Empty',parent:root,revision:'1'}],entries:Array.from({length:count},(_,index)=>({id:deletedId(index+10),revision:'2',name:'Rotation '+index,category_id:index%2?folder:root,created_utc:'2026-11-03T10:00:00Z',deleted_utc:'2026-11-04T12:00:00Z',trashed:true,can_edit:true,private:false,author:'Creator is not deleter',last_saver:{name:'Saver is not deleter'},definition}))};
  const metadata=row=>{if(!row)return null;const {definition,...value}=row;return value;};let sequence=0;
  const client=new LibraryClient(new Set(['Blank']));client.connect({connection:{connected:true},async callWS(frame){
    if(frame.action!=='request')return {state:'ready',error:null,catalog:true,connected:true};const request=JSON.parse(frame.payload);state.requests.push(request);await state.hook?.(request);let result;
    switch(request.op){
      case 'policy':result={collection:state.collection,generation:String(state.generation),policy_revision:state.revision,group:null,role:null,aliases:{}};break;
      case 'rotation_categories':case 'rotation_items':{
        const all=(request.op==='rotation_categories'?state.categories:state.entries.filter(row=>row.trashed===request.trashed).map(metadata)).filter(row=>row.id>(request.cursor?.last||'')).sort((a,b)=>a.id.localeCompare(b.id)),entries=all.slice(0,request.limit);
        result={format:1,generation:String(state.generation),entries,next:all.length>entries.length?{collection:state.collection,generation:String(state.generation),scope:request.op,last:entries.at(-1).id}:null};break;
      }
      case 'rotation_get':result=state.entries.find(row=>row.id===request.identity);if(!result)throw libraryError('unknown_rotation');break;
      case 'rotation_metadata':result=metadata(state.entries.find(row=>row.id===request.identity));break;
      case 'prepare':result={token:{collection_id:state.collection,sequence:String(++sequence),nonce:deletedId(2000+sequence)},confirmation_required:state.mode==='role-cancel'};break;
      case 'execute':{
        state.executions++;const entry=state.entries.find(row=>row.id===request.arguments.identity);
        if(state.mode==='deny'&&state.executions===state.failAt)throw libraryError('connected_unauthorized');
        entry.revision=String(Number(entry.revision)+1);if(request.command==='rotation_restore'){entry.trashed=false;entry.deleted_utc=null;}else if(request.command==='rotation_purge')state.entries=state.entries.filter(row=>row!==entry);else throw Error('Unexpected mutation');state.generation++;
        if(state.mode==='unknown'&&state.executions===state.failAt)throw libraryError('library_unavailable');
        result={generation:String(state.generation),references:request.command==='rotation_purge'?[]:[[entry.id,entry.revision]],affected:null};break;
      }
      default:throw Error('Unexpected operation '+request.op);
    }
    return {payload:JSON.stringify({version:2,result})};
  }});await client.status();client.confirmOwnedChange=async()=>false;
  const library=recordNode('dialog');library.open=true;const sidebar=node('aside','librarySidebar'),home=recordNode(),boardRail=node('nav','categoryRail'),anchor=recordNode('button'),content=node('section','libraryContent'),footer=node('footer','libraryFooterActions');home.append(boardRail,anchor);sidebar.append(home);library.append(sidebar,content,footer,node('p','error'),node('p','status'),node('div','items'));
  const owner=Object.assign(Object.create(LibraryPanel.prototype),{library,client,view:'deleted',epoch:1,librarySession:1,working:false,workspace:{isConnected:true,ownerDocument:document,shadowRoot:recordNode(),values:new Set(['Blank'])},rotation:{boardsNav:home},refreshes:0,invalidations:0,editorDraft:{name:'Keep me',pixels:['White']},
    cancelLibraryHover(){},closeLibraryContext(){},clearDrag(){},markNameError(){},board(host,value){host.dataset.rendered='';host.logical=value;},clearSelection(){this.boardSelectionCleared=true;},
    buttons(){this.deletedRotations?.sync();},async items(){this.refreshes++;},invalidateOwnedLibrary(){this.invalidations++;this.deletedRotations.clear();},libraryLayout:{view(){}},
  });
  const view=owner.deletedRotations=new DeletedRotations(owner),q=selector=>library.querySelector(selector);
  const initialize=async()=>{await owner.run(library,async check=>{view.begin();const policy=await client.ownedPolicy();check();const stage=await view.prepare(policy,check);await deletedRotationPolicy(client,rotationDeletedScope(policy),check);view.commit(stage,check);});};
  return {owner,view,state,client,root,folder,empty,collection,initialize,q,boardRail,home,anchor};
}
