// Explicit page-local fault injection for reviewed Codex performance records.
// It never sends a command or changes authorization, receipts or recovery.
export function bulkDiagnosticEnabled(panel){
  const query=new URLSearchParams(globalThis.location?.search||'');
  return query.get('vestahome_timing')==='1'&&query.get('vestahome_bulk_diagnostic')==='1'&&panel.client.hass?.user?.is_admin===true;
}
const reloadReasons=new Set(['page','initial','navigation','manual','background','mutation-fallback','receipt-recovery','unspecified']);
const disposableBoardName=/^Codex Note Move \d{8} \d{3}$/;
const disposableRotationName=/^Codex Note Rotation Move \d{8} \d{3}$/;
export class LibraryBulkDiagnostic{
  constructor(panel){
    this.panel=panel;this.root=document.createElement('section');this.root.setAttribute('aria-label','Codex bulk receipt diagnostic');
    this.root.style.cssText='border:1px solid var(--divider-color);padding:8px;margin:8px 0';
    this.arm=document.createElement('button');this.arm.textContent='Discard second Codex batch reply once';this.arm.onclick=()=>{
      this.armed=true;this.sequence=null;this.seen=0;
      this.armedClient=this.client();this.armedSession=this.panel.librarySession;
      this.status.textContent='Armed for one reviewed Codex test selection. Use the normal bulk action.';
    };
    this.status=document.createElement('p');this.status.setAttribute('role','status');this.root.append(this.arm,this.status);panel.library.append(this.root);
    this.receivers=new Map([panel.client,panel.boardPresentation?.client].filter(Boolean)
      .map(client=>[client,descriptor=>this.discard(client,descriptor)]));
    this.attach();
  }
  attach(){for(const [client,receive] of this.receivers)client.discardBulkReply=receive;}
  disable(){
    this.armed=false;this.root.hidden=true;
    for(const [client,receive] of this.receivers)
      if(client.discardBulkReply===receive)client.discardBulkReply=null;
  }
  client(){return this.panel.noteLibraryOpener?this.panel.boardPresentation.client:this.panel.client;}
  currentSequence(client){
    const note=this.panel.boardPresentation;
    if(client===note?.client&&note.bulkSequence)return note.bulkSequence;
    const sequence=this.panel.bulkSequence;
    return sequence&&(!sequence.client||sequence.client===client)?sequence:null;
  }
  discard(client,descriptor){
    const sequence=this.currentSequence(client);
    if(!bulkDiagnosticEnabled(this.panel)||!this.armed||client!==this.armedClient||client!==this.client()||
      this.armedSession!==this.panel.librarySession||!sequence||!sequence.matchesBatch(descriptor)||
      !['delete_selected','restore_selected','rotation_delete_selected','rotation_restore_selected'].includes(descriptor.command))return false;
    const disposableNoteName=descriptor.command.startsWith('rotation_')?disposableRotationName:disposableBoardName;
    if(!sequence.entries.every(row=>typeof row.name==='string'&&(row.name.startsWith('Perf Codex ')||
      client.product==='Note'&&disposableNoteName.test(row.name)))||this.sequence&&this.sequence!==sequence){
      this.armed=false;this.status.textContent='Diagnostic cancelled: only one reviewed Codex test selection is eligible.';return false;
    }
    this.sequence=sequence;const discard=++this.seen===2;
    try{console.debug('VestaHome Library bulk diagnostic','reply',this.seen,'records',sequence.inFlight.batch.length,'discarded',discard);}catch{/* Diagnostics cannot fail a write. */}
    if(discard){this.armed=false;this.status.textContent='Second batch reply discarded. Use check original; later batches must remain stopped.';}
    return discard;
  }
  refresh(reason='page'){if(bulkDiagnosticEnabled(this.panel)){try{console.debug('VestaHome Library bulk diagnostic','reload',reloadReasons.has(reason)?reason:'unspecified');}catch{/* Read diagnostics only. */}}}
  sync(){
    this.root.hidden=!bulkDiagnosticEnabled(this.panel)||!this.panel.library.open;
    this.attach();
    const client=this.client(),sequence=this.currentSequence(client);
    this.arm.disabled=Boolean(this.panel.working||this.panel.boardPresentation?.changing||client.unresolved||
      sequence&&!sequence.finished&&!sequence.stopped);
    if(this.sequence?.finished&&this.armed){this.armed=false;this.status.textContent='Selection completed before a second batch; diagnostic disarmed.';}
  }
}
