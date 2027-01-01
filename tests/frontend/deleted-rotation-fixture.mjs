import {recordNode} from './record-test-dom.mjs';
import {browserUser} from './library-session.mjs';
import {rotationPage} from './rotation-page-fixture.mjs';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {LibraryClient,libraryError} from '../../custom_components/vestahome/frontend/library-client.js';
import {LibraryRecordRotations} from '../../custom_components/vestahome/frontend/library-record-rotations.js';
import {libraryRecordRotationPolicy,rotationRecordScope} from '../../custom_components/vestahome/frontend/library-record-rotation-reader.js';

export const deletedId=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
export async function holdRotationPreview(client,state){
  const entered=Promise.withResolvers(),held=Promise.withResolvers();
  state.hook=async request=>{if(request.op==='rotation_get_batch'){entered.resolve();await held.promise;}};
  const drained=client.readRequest({version:2,op:'rotation_get_batch',presentation:true,collection:state.collection,
    generation:String(state.generation),identities:state.entries.slice(0,2).map(row=>row.id)},()=>{});
  await entered.promise;
  return {drained,release:held.resolve};
}
export const deletedFlush=async()=>{for(let i=0;i<160;i++)await Promise.resolve();};
const node=(tag,key)=>{const value=recordNode(tag);if(key)value.dataset[key]='';return value;};

// Synthetic carrier/DOM only. The actual Library run/cleanup, client, guarded
// writer, Deleted view, metadata reader, row and carousel components run below.
export async function deletedFixture(document,count=40,product=null,{admin}={}){
  const note=product==='Note',height=note?3:6,width=note?15:22;
  const collection=deletedId(1000),root=deletedId(1),folder=deletedId(2),empty=deletedId(3),message={version:1,rows:height,columns:width,bits:Array.from({length:height},()=>Array(width).fill('Blank'))};
  const definition={version:note?2:1,...(note?{product}:{}),frequency_minutes:5,duration_minutes:20,entries:[1,2].map(n=>({id:deletedId(n+100),board:deletedId(900),message,transition:null}))};
  const state={collection,generation:100,revision:'4',requests:[],executions:0,mode:null,failAt:0,hook:null,categories:[{id:root,name:'Rotations',parent:null,revision:'1'},{id:folder,name:'Family',parent:root,revision:'2'},{id:empty,name:'Empty',parent:root,revision:'1'}],entries:Array.from({length:count},(_,index)=>({id:deletedId(index+10),revision:'2',name:'Rotation '+index,category_id:index%2?folder:root,created_utc:'2026-11-03T10:00:00Z',deleted_utc:'2026-11-04T12:00:00Z',trashed:true,can_edit:true,private:false,author:'Creator is not deleter',last_saver:{name:'Saver is not deleter'},definition}))};
  const metadata=row=>{if(!row)return null;const {definition,...value}=row;return value;};let sequence=0;
  const client=new LibraryClient(new Set(['Blank']),product);client.connect({user:browserUser(admin),connection:{connected:true},async callWS(frame){
    if(frame.action!=='request')return {state:'ready',error:null,catalog:true,connected:true};const request=JSON.parse(frame.payload);state.requests.push(request);await state.hook?.(request);let result;
    switch(request.op){
      case 'policy':result={collection:state.collection,generation:String(state.generation),policy_revision:state.revision,group:null,role:null,aliases:{},move_floors:state.moveFloors,...(request.category_permissions?{manage_categories:true}:{})};break;
      case 'library_peer_delta':result={delta:state.peerMoves?{format:1,collection:state.collection,policy_revision:state.revision,
        base_generation:request.base_generation,generation:String(state.generation),entries:[],category_order:null,
        ...(note?{product}:{}),moves:{kind:'rotations',rows:state.peerMoves}}:null};break;
      case 'rotation_categories':result={format:1,generation:String(state.generation),entries:state.categories.slice().sort((a,b)=>a.id.localeCompare(b.id)),next:null};break;
      case 'rotation_items':result=rotationPage(request,state,state.entries,state.categories);break;
      case 'rotation_get_batch':{
        const entries=request.identities.slice(0,state.previewLimit).map(id=>state.entries.find(row=>row.id===id));
        if(state.reversePreviews)entries.reverse();
        result={generation:String(state.generation),entries};break;
      }
      case 'rotation_get':{
        const row=state.entries.find(row=>row.id===request.identity);
        if(request.preview_revision!==undefined){
          if(request.policy_revision!==state.revision)throw libraryError('connected_unauthorized');
          result={policy_revision:state.revision,entry:row?.revision===request.preview_revision?row:null};
        }else{
          if(!row)throw libraryError('unknown_rotation');
          result=row;
        }
        break;
      }
      case 'rotation_metadata':result=metadata(state.entries.find(row=>row.id===request.identity));break;
      case 'rotation_metadata_batch':result={generation:String(state.generation),entries:request.identities.map(id=>metadata(state.entries.find(row=>row.id===id)))};break;
      case 'get_boards':{
        const entries=request.identities.map(id=>{
          const row=metadata(state.entries.find(entry=>entry.id===id));
          return {...row,is_original:false,captured_utc:row.created_utc,device_type:request.product??'Flagship',
            ...(request.metadata_only?{can_move:true}:{message}),
            ownership:{owner_group:null,creator_computer:null,lineage:row.id,private:false}};
        });
        result={generation:String(state.generation),entries};break;
      }
      case 'items':{
        if(!request.observation||request.observation.collection!==state.collection||request.observation.policy_revision!==state.revision)throw libraryError('connected_unauthorized');
        const generation=String(state.generation),counts={active:'0',deleted:'0',saved_active:'0',saved_deleted:'0'};
        const details=state.observedBoards??[],entries=details.map(({message:_,device_type,captured_utc,trashed,deleted_utc,...row})=>
          request.include_details?{...row,captured_utc,category_name:'Family',...(deleted_utc?{deleted_utc}:{})}:row);
        const count=String(entries.length);
        counts[request.trashed?'deleted':'active']=count;
        const categories=entries.length?[{id:folder,name:'Family',revision:'1',category_id:null,
          active_count:counts.active,deleted_count:counts.deleted}]:[];
        result={generation,entries,next_cursor:null,observation:request.observation,
          category_page:{generation,entries:categories,next_cursor:null,counts},
          ...(request.preview_count?{previews:details}:{ }),...(request.trashed?{deleted_originals:{generation,entries:[]}}:{ })};break;
      }
      case 'prepare':{
        if(request.command==='rotation_restore_selected'&&request.arguments.targets.some(target=>!state.entries.some(row=>row.id===target.identity&&row.trashed&&row.revision===target.revision&&(row.can_restore??row.can_edit))))throw libraryError('stale_revision');
        result={token:{collection_id:state.collection,sequence:String(++sequence),nonce:deletedId(2000+sequence)},confirmation_required:state.mode==='role-cancel'};break;
      }
      case 'reconcile':result=state.original?.sequence===request.token.sequence?state.original.receipt:null;break;
      case 'reconcile_direct':{
        const original=state.original;
        result=original?.nonce===request.nonce&&request.collection===state.collection
          &&original.generation===request.generation?original.receipt:null;
        break;
      }
      case 'direct':{
        if(request.collection!==state.collection||request.policy_revision!==state.revision
          ||!request.nonce||request.token||request.rejections!==2)throw Error('Invalid direct edit');
        if(state.mode==='role-cancel'){
          result={nonce:request.nonce,rejection:'connected_confirmation_required'};
          break;
        }
        if(request.generation!==String(state.generation)){
          result={nonce:request.nonce,rejection:'stale_generation'};
          break;
        }
        const target=state.entries.find(row=>row.id===request.arguments.identity);
        if(!target||target.revision!==request.arguments.revision){
          result={nonce:request.nonce,rejection:'stale_revision'};
          break;
        }
        // Direct edits and resolved approvals settle the same mutation.
      }
      case 'execute':{
        state.executions++;const entry=state.entries.find(row=>row.id===request.arguments.identity);
        if(state.mode==='deny'&&state.executions===state.failAt)throw libraryError('connected_unauthorized');
        if(['rotation_add_category','add_category'].includes(request.command)){
          const rotation=request.command==='rotation_add_category',category={id:rotation?request.arguments.identity:deletedId(5000+state.executions),name:request.arguments.name,parent:rotation?request.arguments.parent:null,revision:'1'};
          state.categories.push(category);state.generation++;result={generation:String(state.generation),references:rotation?[]:[[category.id,'1']],affected:rotation?1:null};break;
        }
        if(['rotation_delete_selected','rotation_restore_selected'].includes(request.command)){
          const deleting=request.command==='rotation_delete_selected';
          const targets=request.arguments.targets;
          const rows=targets.map(target=>state.entries.find(row=>row.id===target.identity));
          if(rows.some((row,index)=>row.trashed===deleting||row.revision!==targets[index].revision))throw libraryError('stale_revision');
          for(const row of rows)Object.assign(row,{trashed:deleting,deleted_utc:deleting?'2026-11-05T12:00:00Z':null,revision:String(Number(row.revision)+1)});
          state.generation++;
          result={generation:String(state.generation),references:[],affected:rows.length};
          if(state.mode==='unknown'&&state.executions===state.failAt){
            state.original={sequence:request.token.sequence,receipt:result};
            throw libraryError('library_unavailable');
          }
          if(request.delta&&state.mode!=='omit-delta')result.delta={format:1,collection:state.collection,base_generation:request.generation,generation:result.generation,policy_revision:state.revision,entries:[],category_order:null,rotations:rows.map(metadata)};
          break;
        }
        if(request.command==='rotation_purge_selected'){
          const targets=request.arguments.targets,removed=targets.map(row=>[row.identity,row.revision]);
          state.entries=state.entries.filter(row=>!targets.some(target=>target.identity===row.id));
          state.generation++;
          result={generation:String(state.generation),references:[],affected:targets.length};
          if(state.mode==='bad-delta')removed[0][1]='1';
          if(request.delta&&state.mode!=='omit-delta')result.delta={format:1,collection:state.collection,base_generation:request.generation,generation:result.generation,policy_revision:state.revision,entries:[],category_order:null,removed};
          break;
        }
        entry.revision=String(Number(entry.revision)+1);
        if(request.command==='rotation_restore'){entry.trashed=false;entry.deleted_utc=null;}
        else if(request.command==='rotation_delete'){entry.trashed=true;entry.deleted_utc='2026-11-05T12:00:00Z';}
        else if(request.command==='rotation_purge')state.entries=state.entries.filter(row=>row!==entry);
        else if(['rotation_move','move'].includes(request.command))entry.category_id=request.arguments.category_id;
        else if(request.command==='rotation_rename'){
          entry.name=request.arguments.name;
          entry.category_id=request.arguments.category_id??entry.category_id;
        }else throw Error('Unexpected mutation');
        state.generation++;
        result={generation:String(state.generation),references:request.command==='rotation_purge'?[]:[[entry.id,entry.revision]],affected:null};
        if(state.mode==='unknown'&&state.executions===state.failAt){
          state.original=request.op==='direct'?{nonce:request.nonce,generation:request.generation,receipt:result}
            :{sequence:request.token.sequence,receipt:result};
          throw libraryError('library_unavailable');
        }
        if(request.delta&&state.moveDelta&&['move','rotation_move','rotation_rename'].includes(request.command)){
          const base={format:1,collection:state.collection,base_generation:request.generation,generation:result.generation,policy_revision:state.revision,category_order:null};
          result.delta=request.command==='move'?{...base,entries:[{...metadata(entry),is_original:false}]}
            :{...base,entries:[],rotations:[{...metadata(entry),kind:'rotation'}],definition_unchanged:true};
        }
        break;
      }
      default:throw Error('Unexpected operation '+request.op);
    }
    return {payload:JSON.stringify({version:2,result})};
  }});await client.status();client.confirmOwnedChange=async()=>false;
  return {...deletedPanel(document,client),state,root,folder,empty,collection};
}

export function deletedPanel(document,client){
  const library=recordNode('dialog');library.open=true;const sidebar=node('aside','librarySidebar'),home=recordNode(),boardRail=node('nav','categoryRail'),anchor=node('button','addCategory'),content=node('section','libraryContent'),footer=node('footer','libraryFooterActions');home.append(boardRail,anchor);sidebar.append(home);library.append(sidebar,content,footer,node('p','error'),node('p','status'),node('div','items'));
  const owner=Object.assign(Object.create(LibraryPanel.prototype),{library,client,view:'deleted',epoch:1,librarySession:1,working:false,workspace:{isConnected:true,ownerDocument:document,shadowRoot:recordNode(),values:new Set(['Blank'])},rotation:{boardsNav:home},refreshes:0,invalidations:0,editorDraft:{name:'Keep me',pixels:['White']},
    cancelLibraryHover(){},closeLibraryContext(){},clearDrag(){},markNameError(){},board(host,value){host.dataset.rendered='';host.logical=value;},clearSelection(){this.boardSelectionCleared=true;},
    buttons(){this.recordRotations?.sync();},async items(){this.refreshes++;},invalidateOwnedLibrary(){this.invalidations++;this.recordRotations.clear();},libraryLayout:{view(){}},
  });
  const view=owner.recordRotations=new LibraryRecordRotations(owner),q=selector=>library.querySelector(selector);
  const initialize=async()=>{await owner.run(library,async check=>{view.begin();const policy=await client.ownedPolicy();check();const stage=await view.prepare(policy,check);await libraryRecordRotationPolicy(client,rotationRecordScope(policy),check);view.commit(stage,check);});};
  return {owner,view,client,initialize,q,boardRail,home,anchor};
}
