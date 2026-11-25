import {LibraryContextMenu} from './library-context-menu.js';
import {UI_LABELS} from './board-labels.js';

// A transient view over the existing row actions. It never grants admission or
// retains a callable target across a replacement projection/authority/session.
export class RotationBrowseMenu{
  constructor(browser){this.browser=browser;}
  valid(target){
    const browser=this.browser,editor=browser.editor,owner=editor.owner,nav=editor.navigation;
    return !!target&&owner.workspace.isConnected&&owner.library.open&&!editor.showDeleted&&!editor.pending
      &&browser.epoch===target.epoch&&editor.epoch===target.editorEpoch&&owner.librarySession===target.session
      &&nav.collection===target.collection&&nav.generation===target.generation&&nav.policyRevision===target.policyRevision
      &&target.record?.revision===target.revision&&target.record?.category_id===target.category
      &&browser.current(target.record)&&!owner.isCarouselMovePending?.(target.record.id);
  }
  ensure(){
    if(this.menu)return;
    const browser=this.browser,owner=browser.editor.owner,dialog=document.createElement('dialog'),choices=document.createElement('div');
    dialog.className='library-context';dialog.setAttribute('aria-label','Rotation actions');choices.setAttribute('role','menu');choices.setAttribute('aria-label','Rotation actions');dialog.append(choices);owner.workspace.shadowRoot.append(dialog);
    this.menu=new LibraryContextMenu({dialog,choices,surface:owner.library,
      viewport:()=>owner.workspace.ownerDocument.defaultView,active:()=>owner.workspace.shadowRoot.activeElement,
      canRestore:()=>this.valid(this.origin),choose:action=>this.choose(action)});
    owner.library.addEventListener('scroll',event=>this.menu.scroll(event),true);
    owner.library.addEventListener('close',()=>this.close(false));
  }
  open(event){
    const browser=this.browser,editor=browser.editor,owner=editor.owner,row=event.target.closest('[data-record]');
    if(!row||!browser.host.contains(row)||event.target.closest('[data-record-action]'))return false;
    const record=browser.records.get(row.dataset.record),nav=editor.navigation;
    const target={row:row.querySelector('.record-row-select'),record,revision:record?.revision,category:record?.category_id,epoch:browser.epoch,editorEpoch:editor.epoch,session:owner.librarySession,collection:nav.collection,generation:nav.generation,policyRevision:nav.policyRevision};
    if(!target.row||!this.valid(target))return false;
    event.preventDefault();event.stopPropagation();browser.select(record);this.ensure();this.origin=target;
    const actions=[...(record.can_edit?[{action:'edit',label:UI_LABELS.LibraryCategoryEdit}]:[]),
      {action:'copy',label:'copy to editor'},
      {action:'delete',label:UI_LABELS.DeleteTitleCase,disabled:!browser.canQueue(record,'delete')}];
    this.menu.show(target,actions,event)?.focus();return true;
  }
  choose(action){
    const target=this.origin,valid=this.menu?.target===target&&this.valid(target);this.close(false);if(!valid)return;
    const browser=this.browser,record=target.record;
    if(action==='edit'&&record.can_edit)return browser.edit(record);
    if(action==='copy')return browser.copy(record);
    if(action==='delete'&&browser.canQueue(record,'delete'))return browser.remove(record);
  }
  sync(){if(this.menu?.target&&!this.valid(this.origin))this.close(false);}
  close(restore=true){this.menu?.close(restore);this.origin=null;}
}
