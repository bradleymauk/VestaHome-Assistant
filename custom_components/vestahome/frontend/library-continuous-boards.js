import {libraryError} from './library-client.js';

// One continuous metadata projection, fed by bounded, generation-bound reads.
// It owns neither authority nor mutation/receipt state.
export class ContinuousBoardList {
  constructor(api){this.api=api;}
  async end(){
    const api=this.api,scope=api.scope;
    while(api.enabled&&!api.blocked&&api.scope===scope&&api.next){const before=api.next;await this.load();if(api.next===before)return;}
    if(api.enabled&&!api.blocked&&api.scope===scope&&api.entries.length)return api.select(api.entries.at(-1),{});
  }
  observe(){
    const host=this.api.host;
    if(host.clientHeight>0&&host.scrollHeight-host.clientHeight-host.scrollTop<160)return this.load();
  }
  load({selectionOffset=null,modifiers={}}={}){
    const api=this.api;
    if(!api.enabled||api.blocked||!api.scope||!api.next)return;
    const scope=api.scope,entries=api.entries,cursor=api.next,view=api.view,session=api.session,epoch=api.epoch;
    const focused=api.focused;let appended=null,next=cursor;
    const current=()=>api.enabled&&api.scope===scope&&(api.entries===entries||api.entries===appended)&&api.next===next&&api.view===view&&api.session===session&&api.epoch===epoch;
    let loaded=false;
    const task=api.run(async valid=>{
      const check=()=>{valid();if(!current())throw libraryError('owned_cancelled');};
      try{
        const before=await api.policy();check();
        if(before.generation!==scope.generation||before.collection!==scope.authority?.collection||before.policy_revision!==scope.authority?.policy_revision)throw libraryError('stale_page');
        const page=await api.page({limit:32,cursor,trashed:scope.trashed,category_id:scope.category_id,...(scope.users_only?{users_only:true}:{}),recent:true,include_details:true});check();
        const after=await api.policy();check();
        const ids=new Set(entries.map(row=>row.id));
        // Metadata pages can omit point-read lifecycle flags. The admitted
        // request and signed cursor own that filter; validate flags if supplied.
        const wrongLifecycle=row=>Object.hasOwn(row,'trashed')?row.trashed!==scope.trashed:Object.hasOwn(row,'hidden')?Boolean(row.hidden||row.purged)!==scope.trashed:false;
        if(page.generation!==scope.generation||after.generation!==before.generation||after.collection!==before.collection||after.policy_revision!==before.policy_revision||page.entries.length>32||!page.entries.length&&page.next_cursor||page.next_cursor&&JSON.stringify(page.next_cursor)===JSON.stringify(cursor)||page.entries.some(row=>wrongLifecycle(row)||scope.category_id&&row.category_id!==scope.category_id||ids.has(row.id)||!ids.add(row.id)))throw libraryError('stale_page');
        appended=[...entries,...page.entries];next=page.next_cursor;api.commit(appended,next);
        await api.draw(valid);valid();loaded=true;api.restoreFocus(focused);
      }catch(error){if(current()&&error.code!=='owned_cancelled')api.invalidate();throw error;}
    });
    if(selectionOffset===null)return task;
    return Promise.resolve(task).then(()=>{
      if(!loaded||api.blocked||api.view!==view||api.session!==session||api.epoch!==epoch||api.scope!==scope)return;
      const entry=api.entries[Math.min(api.entries.length-1,entries.length+Math.max(0,selectionOffset))];
      if(entry) return api.select(entry,modifiers);
    });
  }
}
