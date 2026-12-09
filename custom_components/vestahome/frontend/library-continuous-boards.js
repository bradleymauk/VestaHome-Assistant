import {admitLibraryBoardPage,libraryError,openLibraryPresentation,readLibraryBoardPage,verifyLibraryPresentation} from './library-client.js';
import {libraryReadFailure} from './record-read-scope.js';

const sameRows=(left,right)=>left===right||Boolean(right&&left.length===right.length
  &&left.every((row,index)=>row===right[index]));
const sameQuery=(before,after)=>after?.authority&&before.authority.collection===after.authority.collection
  &&before.authority.policy_revision===after.authority.policy_revision&&before.category_id===after.category_id
  &&before.trashed===after.trashed&&(before.recent??true)===(after.recent??true)
  &&Boolean(before.users_only)===Boolean(after.users_only);

// One continuous metadata projection, fed by bounded, generation-bound reads.
// It owns neither authority nor mutation/receipt state.
export class ContinuousBoardList {
  constructor(api){this.api=api;}
  get readingCurrentWindow(){
    const read=this.read;
    return Boolean(read?.pending&&read.scope===this.api.scope&&read.client===this.api.client);
  }
  async end(){
    const api=this.api,scope=api.scope;
    while(api.enabled&&!api.blocked&&api.scope===scope&&api.next){const before=api.next;await this.load();if(api.next===before)return;}
    if(api.enabled&&!api.blocked&&api.scope===scope&&api.entries.length)return api.select(api.entries.at(-1),{});
  }
  observe(){
    const api=this.api,host=api.host;
    if(!api.enabled||!api.scope||!api.next||!this.nearEnd(host)){
      this.pendingEdge=null;
      return;
    }
    if(api.blocked||this.readingCurrentWindow){
      this.pendingEdge={host,scope:api.scope,cursor:api.next,view:api.view,session:api.session,epoch:api.epoch,client:api.client};
      return;
    }
    this.pendingEdge=null;
    return this.load();
  }
  nearEnd(host){
    return host?.clientHeight>0&&host.scrollHeight-host.clientHeight-host.scrollTop<160;
  }
  async resume(){
    const edge=this.pendingEdge,api=this.api;
    if(!edge||api.blocked||this.readingCurrentWindow||this.resumeQueued)return;
    this.resumeQueued=true;
    // Let the owner settle its controls and focus before an append starts.
    await Promise.resolve();
    this.resumeQueued=false;
    if(this.pendingEdge!==edge||api.blocked||this.readingCurrentWindow)return;
    this.pendingEdge=null;
    if(api.enabled&&edge.host===api.host&&edge.scope===api.scope&&edge.cursor===api.next
      &&edge.view===api.view&&edge.session===api.session&&edge.epoch===api.epoch
      &&edge.client===api.client&&this.nearEnd(edge.host))return this.load();
  }
  load({selectionOffset=null,modifiers={}}={},resumeSelection=true){
    const api=this.api;
    if(!api.enabled||api.blocked||!api.scope)return;
    if(this.readingCurrentWindow)return selectionOffset===null?undefined:this.read.continueSelection(selectionOffset,modifiers);
    if(!api.next)return;
    const scope=api.scope,entries=api.entries,cursor=api.next,view=api.view,session=api.session,epoch=api.epoch,client=api.client;
    const read=this.read={scope,client,pending:true};
    const focused=api.focused;let appended=null,next=cursor;
    const attached=()=>this.read===read&&api.enabled&&!api.blocked&&api.client===client
      &&api.view===view&&api.session===session&&api.epoch===epoch;
    const current=()=>attached()&&api.scope===scope&&(sameRows(api.entries,entries)||sameRows(api.entries,appended))&&api.next===next;
    let loaded=false,recovered=null,retainFocus=false;
    const task=(async()=>{
      const valid=()=>{if(!attached())throw libraryError('owned_cancelled');};
      const check=()=>{valid();if(!current())throw libraryError('owned_cancelled');};
      try{
        if(!scope.authority)throw libraryError('connected_unauthorized');
        const before=await openLibraryPresentation(client,check,scope.authority);
        if(before.generation!==scope.generation)throw libraryError('stale_page');
        const page=await readLibraryBoardPage(client,{limit:32,cursor,trashed:scope.trashed,category_id:scope.category_id,...(scope.users_only?{users_only:true}:{}),recent:scope.recent??true,include_details:true},check);
        await verifyLibraryPresentation(client,before,[page],check,{requireClosing:true});
        const ids=new Set(entries.map(row=>row.id));
        admitLibraryBoardPage(page,ids,cursor,32);
        retainFocus=api.focused===focused;
        appended=[...entries,...page.entries];next=page.next_cursor;api.commit(appended,next);
        await api.draw(valid);valid();loaded=true;
        if(retainFocus&&api.focused===focused)api.restoreFocus(focused);
      }catch(error){
        if(!current()||libraryReadFailure(error.code)==='retired')return;
        if(error.code==='invalid_page_cursor'||libraryReadFailure(error.code)==='retry'){
          try{
            await api.restoreWindow(scope,check,valid);
            if(resumeSelection&&api.scope!==scope&&sameQuery(scope,api.scope))
              recovered={scope:api.scope,epoch:api.epoch};
            return;
          }catch(failure){
            if(current()&&libraryReadFailure(failure.code)!=='retired')api.reportFailure(failure);
            return;
          }
        }
        api.reportFailure(error);
      }
    })().finally(()=>{
      read.pending=false;
      if(attached())api.settled?.();
    });
    read.continueSelection=(offset,modifiers)=>{
      const intent=read.selectionIntent={},origin=api.entries,selectionFocus=api.focused;
      const selection=api.selection?[...api.selection]:null;
      return task.then(()=>{
      if(read.selectionIntent!==intent||api.focused!==selectionFocus
        ||selection!==null&&(selection.length!==api.selection?.size||selection.some(id=>!api.selection.has(id))))return;
      if(recovered){
        if(!api.enabled||api.blocked||api.scope!==recovered.scope||api.epoch!==recovered.epoch
          ||api.client!==client||api.session!==session||api.view!==view)return;
        const edge=api.entries.findIndex(entry=>entry.id===origin.at(-1)?.id);
        const anchor=modifiers.selectionAnchor;
        if(edge<0||anchor&&!api.entries.some(entry=>entry.id===anchor))return;
        const target=edge+1+Math.max(0,offset);
        // Keep the original boundary after the scoped rebuild. One retry can
        // append the missing row, while losing focus or authority retires it.
        if(target>=api.entries.length)return this.load({selectionOffset:target-api.entries.length,modifiers},false);
        return api.select(api.entries[target],modifiers);
      }
      if(!loaded||api.blocked||!current())return;
      const entry=api.entries[origin.length+Math.max(0,offset)];
      if(entry) return api.select(entry,modifiers);
      if(api.next)return this.load({selectionOffset:Math.max(0,origin.length+offset-api.entries.length),modifiers},false);
      if(api.entries.length>origin.length)return api.select(api.entries.at(-1),modifiers);
      });
    };
    return selectionOffset===null?task:read.continueSelection(selectionOffset,modifiers);
  }
}
