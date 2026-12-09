// Retains only the exact row selection that may receive a deferred double-click.
// It never owns point data, durable intent, mutation or publication.
export class LibrarySelectionContinuation {
  constructor(api) {this.api=api;this.itemRevision=0;}
  begin(kind,row,extra={}) {
    const state=this.api.state();
    const owner={...extra,row,epoch:state.epoch,session:state.session,view:state.view,generation:state.generation,pendingEdit:false};
    if(kind==='item')this.itemRevision++;
    return this[kind]=owner;
  }
  complete(kind,owner,ready) {
    if(this[kind]!==owner)return false;
    this[kind]=null;this.api.changed();if(this[kind]!==null)return false;const state=this.api.state();
    return Boolean(ready&&state.connected&&state.open&&owner.row.isConnected&&owner.epoch===state.epoch&&owner.session===state.session&&owner.view===state.view&&owner.generation===state.generation);
  }
}
