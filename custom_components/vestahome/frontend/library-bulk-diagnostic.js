// Explicit page-local fault injection for reviewed Codex performance records.
// It never sends a command or changes authorization, receipts or recovery.
export function bulkDiagnosticEnabled(panel){
  const query=new URLSearchParams(globalThis.location?.search||'');
  return query.get('vestahome_timing')==='1'&&query.get('vestahome_bulk_diagnostic')==='1'&&panel.client.hass?.user?.is_admin===true;
}
const reloadReasons=new Set(['page','initial','navigation','manual','background','mutation-fallback','receipt-recovery','unspecified']);
export class LibraryBulkDiagnostic{
  constructor(panel){
    this.panel=panel;this.root=document.createElement('section');this.root.setAttribute('aria-label','Codex bulk receipt diagnostic');
    this.root.style.cssText='border:1px solid var(--divider-color);padding:8px;margin:8px 0';
    this.arm=document.createElement('button');this.arm.textContent='Discard second Codex batch reply once';this.arm.onclick=()=>{this.armed=true;this.sequence=null;this.seen=0;this.status.textContent='Armed for one reviewed Codex test selection. Use the normal bulk action.';};
    this.status=document.createElement('p');this.status.setAttribute('role','status');this.root.append(this.arm,this.status);panel.library.append(this.root);
    this.receiver=descriptor=>this.discard(descriptor);panel.client.discardBulkReply=this.receiver;
  }
  discard(descriptor){
    const sequence=this.panel.bulkSequence;
    if(!bulkDiagnosticEnabled(this.panel)||!this.armed||!sequence||!sequence.matchesBatch(descriptor)||!['delete_selected','restore_selected','rotation_delete_selected','rotation_restore_selected'].includes(descriptor.command))return false;
    if(!sequence.entries.every(row=>typeof row.name==='string'&&row.name.startsWith('Perf Codex '))||this.sequence&&this.sequence!==sequence){this.armed=false;this.status.textContent='Diagnostic cancelled: only one reviewed Codex test selection is eligible.';return false;}
    this.sequence=sequence;const discard=++this.seen===2;
    try{console.debug('VestaHome Library bulk diagnostic','reply',this.seen,'records',sequence.inFlight.batch.length,'discarded',discard);}catch{/* Diagnostics cannot fail a write. */}
    if(discard){this.armed=false;this.status.textContent='Second batch reply discarded. Use check original; later batches must remain stopped.';}
    return discard;
  }
  refresh(reason='page'){if(bulkDiagnosticEnabled(this.panel)){try{console.debug('VestaHome Library bulk diagnostic','reload',reloadReasons.has(reason)?reason:'unspecified');}catch{/* Read diagnostics only. */}}}
  sync(){
    this.root.hidden=!bulkDiagnosticEnabled(this.panel)||!this.panel.library.open;
    this.arm.disabled=Boolean(this.panel.working||this.panel.client.unresolved||this.panel.bulkSequence&&!this.panel.bulkSequence.finished&&!this.panel.bulkSequence.stopped);
    if(this.sequence?.finished&&this.armed){this.armed=false;this.status.textContent='Selection completed before a second batch; diagnostic disarmed.';}
  }
}
