import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {LibraryClient,libraryError} from '../../custom_components/vestahome/frontend/library-client.js';
import {RotationEditor} from '../../custom_components/vestahome/frontend/rotation-editor.js';
import {RotationDraftRefresh} from '../../custom_components/vestahome/frontend/rotation-draft-refresh.js';
import {RotationCarousel} from '../../custom_components/vestahome/frontend/rotation-components.js';
import {RotationNavigation} from '../../custom_components/vestahome/frontend/rotation-navigation.js';
import {RotationBrowser} from '../../custom_components/vestahome/frontend/rotation-browser.js';
import {RotationTargetPreview} from '../../custom_components/vestahome/frontend/rotation-target-preview.js';
import {recordNode} from './record-test-dom.mjs';

export const refreshId=n=>n.toString(16).padStart(8,'0')+'-1111-4111-8111-111111111111';
const tagged=(tag,key,value='')=>{const node=recordNode(tag);node.dataset[key]='';node.value=value;return node;};

export function observationConnection(){
  let receive,sequence=0,subscription=0;
  return {connected:true,
    async subscribeMessage(callback){receive=callback;sequence=0;subscription++;return ()=>{if(receive===callback)receive=null;};},
    async sendMessagePromise(){},
    async signal(scope){
      for(let turn=0;!receive&&turn<20;turn++)await Promise.resolve();
      if(!receive)throw Error('Observation subscription did not start');
      receive({version:1,subscription,sequence:String(++sequence),scopes:[scope]});
    }
  };
}

export async function observe(panel){
  const watch=panel.policyWatch.subscription;
  await panel.workspace._hass.connection.signal('library');
  await watch.drain();
}

// Synthetic HA carrier and DOM only; the refresh coordinator, projection client,
// source validation, editor retirement and real carousel/browser remain product code.
export async function refreshFixture({browsing=false,active=true}={}){
  const collection=refreshId(100),source=refreshId(1),root=refreshId(2),savedId=refreshId(3),message={version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))};
  const ownership={owner_group:null,creator_computer:null,private:false,lineage:source};
  const definition={version:1,frequency_minutes:5,duration_minutes:20,entries:[1,2].map(n=>({id:refreshId(n+10),board:source,message:structuredClone(message),transition:null}))};
  const saved={id:savedId,name:'Stored rotation',revision:'1',category_id:root,private:false,ownership:{...ownership,lineage:savedId},trashed:false,can_edit:true,available:true,created_utc:'2026-11-03T12:00:00Z',definition,tags:[]};
  const state={generation:'2',revision:'7',collection,requests:[],savedRevision:'1',savedPrivate:false,sourceMode:'public',sourceGate:null,hook:null,boards:[{entry_id:'native-playground',name:'Playground',shared_board:refreshId(200)}]};
  const client=new LibraryClient(new Set(['Blank','White']));
  client.connect({connection:observationConnection(),async callWS(command){
    if(command.type==='vestahome/capabilities')return {boards:structuredClone(state.boards)};
    if(command.action!=='request')return {state:'ready',error:null,catalog:true,connected:true};
    const request=JSON.parse(command.payload);state.requests.push(request);await state.hook?.(request);
    let result;
    switch(request.op){
      case 'targets_activate':result={format:1,collection:state.collection,targets:[{id:refreshId(200),name:'Playground',special_bit:'Heart'}]};break;
      case 'policy':result={collection:state.collection,generation:state.generation,policy_revision:state.revision,group:null,role:null,aliases:{},move_floors:state.moveFloors};break;
      case 'library_peer_delta':{
        const changes=state.rotationPeerChanges??(state.savedCategory?[{...saved,category_id:state.savedCategory,revision:state.savedRevision}]:[]);
        const boardChanges=state.boardPeerChanges??[];
        const delta=!state.declinePeerDelta&&(changes.length||boardChanges.length)
          &&changes.length+boardChanges.length<=(request.compact_moves?128:32)&&request.generation===state.generation
          ?{format:1,collection:state.collection,base_generation:request.base_generation,generation:state.generation,
            policy_revision:state.revision,entries:request.compact_moves?[]:boardChanges,category_order:null,
            ...(request.compact_moves&&boardChanges.length?{
              moves:{kind:'boards',rows:boardChanges.map(({id,category_id,revision})=>({id,category_id,revision}))},
              active_counts:state.boardPeerCounts,
            }:{}),
            ...(changes.length?(request.compact_moves
              ?{moves:{kind:'rotations',rows:changes.map(({id,category_id,revision})=>({id,category_id,revision}))}}
              :{rotations:changes.map(({definition,...row})=>row)}):{})}:null;
        result={delta};break;
      }
      case 'board_category_counts':{
        const rows=state.boardMoveRows??[],entries=Object.fromEntries([root,refreshId(4)].map(id=>[
          id,String(rows.filter(row=>row.category_id===id).length)]));
        result={collection:state.collection,generation:state.generation,policy_revision:state.revision,
          active:String(rows.length),saved_active:entries[root],entries};break;
      }
      case 'deleted_originals':result={generation:state.generation,entries:[]};break;
      case 'items':{
        await state.metadataGate;
        const entries=state.includeBoard?[{id:source,name:'Source board',revision:'2',category_id:root,is_original:false,ownership}]:[];
        const count=String(entries.length);
        result={generation:state.generation,entries,next_cursor:null,...(request.include_categories?{category_page:{generation:state.generation,entries:[{id:root,name:'Saved',revision:'1',category_id:null,active_count:count,deleted_count:'0'}],counts:{active:count,deleted:'0',saved_active:count,saved_deleted:'0'},next_cursor:null}}:{})};
        if(request.observation)result.observation={collection:state.collection,policy_revision:state.revision};
        if(request.preview_count)result.previews=entries.map(entry=>({...entry,device_type:'Flagship',message,trashed:false,captured_utc:'2026-11-03T12:00:00Z',deleted_utc:null}));
        if(request.rotation_sources)result.rotation_blank={id:'0fd4e1d3-afa4-5788-9408-0e1ca5c24eb2',name:'blank',immutable:true,message,generation:state.generation,excluded_source:null};
        break;
      }
      case 'rotation_blank_source':result={id:'0fd4e1d3-afa4-5788-9408-0e1ca5c24eb2',name:'blank',immutable:true,message:{version:1,rows:6,columns:22,bits:Array.from({length:6},()=>Array(22).fill('Blank'))},generation:state.generation,excluded_source:null};break;
      case 'categories':result={generation:state.generation,entries:[{id:root,name:'Saved',revision:'1',category_id:null,active_count:'0',deleted_count:'0'}],counts:{active:'0',deleted:'0',saved_active:'0',saved_deleted:'0'},next_cursor:null};break;
      case 'get_category':if(state.filterMissing)throw libraryError('category_missing');result={id:request.identity,name:'Saved',revision:'1'};break;
      case 'get_boards':case 'get':{
        const batch=request.op==='get_boards';
        if(batch?request.identities.some(id=>id!==source):request.identity!==source)throw libraryError('invalid_identity');
        await state.sourceGate;
        if(state.sourceMode==='denied')throw libraryError('connected_unauthorized');
        if(state.sourceMode==='missing')throw libraryError('item_missing');
        const common={id:source,name:'Source board',revision:'2',category_id:root,device_type:'Flagship',
          ...(request.metadata_only?{can_move:true}:{message})};
        result=state.sourceMode==='original'?{...common,is_original:true,hidden:false,purged:false,replacement_id:null}:{...common,is_original:false,ownership:{...ownership,private:state.sourceMode==='private-response'},trashed:state.sourceMode==='deleted',captured_utc:'2026-11-03T12:00:00Z',deleted_utc:state.sourceMode==='deleted'?'2026-11-03T13:00:00Z':null};
        if(batch)result={generation:state.generation,entries:request.identities.map(()=>result),remaining_ids:[]};
        break;
      }
      case 'rotation_metadata':if(state.savedPrivate)throw libraryError('connected_unauthorized');result={...saved,revision:state.savedRevision,trashed:!!state.savedDeleted};delete result.definition;break;
      case 'rotation_categories':result={format:1,generation:state.generation,entries:[{id:root,name:'Rotations',parent:null,revision:'1'},...(state.extraCategory?[{id:refreshId(4),name:'Another',parent:root,revision:'1'}]:[])],next:null};break;
      case 'rotation_items':{
        const entries=state.savedPrivate?[]:[saved,...(state.moreRotations??[])].map(({definition,...row})=>row.id===savedId
          ?{...row,revision:state.savedRevision,category_id:state.savedCategory??row.category_id}:row);
        result={format:1,generation:state.generation,entries,next:null};
        if(request.observation_policy_revision!==undefined){
          if(request.observation_policy_revision!==state.revision)throw libraryError('connected_unauthorized');
          result.observation_policy_revision=state.revision;
          if(state.moveFloors)result.move_floors=state.moveFloors;
          result.categories={format:1,generation:state.generation,entries:[{id:root,name:'Rotations',parent:null,revision:'1'},...(state.extraCategory?[{id:refreshId(4),name:'Another',parent:root,revision:'1'}]:[])],next:null};
        }
        break;
      }
      case 'rotation_get':{
        const row=[{...saved,revision:state.savedRevision,category_id:state.savedCategory??saved.category_id},...(state.moreRotations??[])].find(row=>row.id===request.identity);
        result=row;
        if(request.preview_revision!==undefined){
          if(request.policy_revision!==state.revision)throw libraryError('connected_unauthorized');
          result={policy_revision:state.revision,entry:row?.revision===request.preview_revision?row:null};
        }
        break;
      }
      default:throw Error('Unexpected synthetic operation '+request.op);
    }
    return {payload:JSON.stringify({version:2,result})};
  }});
  await client.status();
  // The fixture starts with a verified Library page. Learn its collection
  // before a test stages an original belonging to that page.
  await client.ownedPolicy();
  state.requests.length=0;
  const library=recordNode('dialog');library.open=true;
  for(const [tag,key,value] of [['select','category',''],['div','items',''],['nav','categoryRail',''],['p','error',''],['p','empty',''],['p','status',''],['button','restoreBundled',''],['button','view','boards']])library.append(tagged(tag,key,value));
  library.querySelector('[data-view]').dataset.view='boards';
  const detail=recordNode();detail.className='library-detail';detail.append(tagged('div','detail'));library.append(detail);
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{library,client,workspace:{isConnected:true,shadowRoot:recordNode(),values:client.values},epoch:1,librarySession:1,view:'boards',working:false,savedId:root,undo:[],pageEntries:[],pageScope:{generation:'1',category_id:null,trashed:false,authority:{collection,policy_revision:'7'}},categoryPage:null,galleryOffset:0,
    save:{open:false},edit:{},purge:{},categoryEdit:{},categoryDelete:{},categoryCreate:{},overwrite:{},
    cancelLibraryHover(){},closeLibraryContext(){},clearDrag(){},clearInlineLibraryPreview(){},drawGraphicColors(){},syncLibraryPaging(){},syncBundledRecoveryAction(){},drawCategoryRail(ready){this.railReady=ready;},async drawItems(check){check();this.galleryReady=true;},markNameError(){},board(host,value){host.dataset.rendered='';host.logical=value;},
    buttons(){this.rotation?.sync();this.watchOwnedLibrary();}});
  const host=recordNode('section');
  for(const [tag,key,value] of [['input','rotationName','Unsaved draft'],['input','frequency','10'],['input','duration','25'],['select','rotationCategory',root],['p','rotationStatus','']])host.append(tagged(tag,key,value));
  for(const key of ['submitRotation','modeSchedule','checkOriginalPublication','acknowledge','save','rotationDelete','moveOccurrenceLeft','moveOccurrenceRight','removeRotationOccurrence'])host.append(tagged('button',key));
  const target=recordNode('select'),label=recordNode('label'),publication=recordNode();target.value='board';label.append(target);publication.append(label);host.append(publication);library.append(host);
  const savedSelect=recordNode('select'),nav=recordNode('nav'),browserHost=recordNode('section'),carouselHost=recordNode();host.append(carouselHost);library.append(nav,browserHost,savedSelect);
  const editor=Object.assign(Object.create(RotationEditor.prototype),{owner:panel,host,target,savedSelect,tab:recordNode('button'),active,epoch:1,scope:'refresh-scope',entries:structuredClone(definition.entries).reverse(),selected:definition.entries[1].id,saved:structuredClone(saved),pending:null,cleanDraft:'original clean baseline',boardsNav:{open:!browsing},rotationsNav:{open:browsing},transition:{show(){},setDisabled(){}},management:{update(){},sync(){},clear(){}},categories:{cancel(){},sync(){}}});
  editor.entries[0].message.bits[0][0]='White';editor.entries[1].transition={strategy:'column',step_size:2,step_interval_ms:75};
  editor.cleanDraft=JSON.stringify({name:saved.name,category:root,frequency:'5',duration:'20',entries:definition.entries});
  editor.navigation=new RotationNavigation(nav,savedSelect,()=>{});editor.navigation.update([{id:root,name:'Rotations',parent:null,revision:'1'}],[saved]);editor.savedSelect.value=savedId;
  editor.browser=new RotationBrowser(editor,browserHost);editor.carousel=new RotationCarousel(carouselHost,(node,value)=>panel.board(node,value));editor.draftRefresh=new RotationDraftRefresh(editor);panel.rotation=editor;panel.workspace.shadowRoot.activeElement=host.querySelector('[data-rotation-name]');panel.workspace._hass=client.hass;panel.workspace.capabilities={boards:[],observation_version:1};editor.targetPreview=new RotationTargetPreview(editor);editor.render();
  return {panel,editor,state,client,source,root,collection,savedId};
}

export async function withRefreshClock(action){
  const set=globalThis.setTimeout,clear=globalThis.clearTimeout,queue=new Map();let next=0;
  globalThis.setTimeout=callback=>{queue.set(++next,callback);return next;};globalThis.clearTimeout=id=>queue.delete(id);
  try{return await action({queue,tick(){const [id,callback]=queue.entries().next().value;queue.delete(id);return callback();}});}finally{globalThis.setTimeout=set;globalThis.clearTimeout=clear;}
}
