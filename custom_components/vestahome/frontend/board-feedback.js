// One semantic treatment for transient address checks and footer failures.
export function boardFeedback(node,text='',state='idle'){
  node.textContent=text;
  node.className=`board-action-feedback ${state==='error'?'error':state==='success'?'success':'muted'}`;
  node.setAttribute('role',state==='error'?'alert':'status');
  node.setAttribute('aria-live','polite');
}
export function historyCaptureWarning(status){
  return status==='failed'?' History save was not confirmed. Open History to review storage; do not republish solely to repair History.':'';
}
