import {libraryError} from './library-client.js';
const q=(root,selector)=>root.querySelector(selector);

export function libraryDeletedSelection(entries,current,identity,{toggle=false,range=false,anchor=null}={}) {
  const ids=entries.map(entry=>entry.id),index=ids.indexOf(identity);if(index<0)throw libraryError('stale_revision');
  const available=new Set(ids),selected=new Set([...current].filter(id=>available.has(id)));
  if(range&&ids.includes(anchor)){if(!toggle)selected.clear();const start=ids.indexOf(anchor);for(const id of ids.slice(Math.min(start,index),Math.max(start,index)+1))selected.add(id);}
  else if(toggle){if(selected.has(identity))selected.delete(identity);else selected.add(identity);anchor=identity;}
  else{selected.clear();selected.add(identity);anchor=identity;}
  return {identities:ids.filter(id=>selected.has(id)),anchor};
}
export function libraryKeyboardTarget(entries,identity,key,step=1) {
  if(!entries.length)return null;
  if(identity===null)return ['Home','ArrowDown','PageDown'].includes(key)?entries[0].id:['End','ArrowUp','PageUp'].includes(key)?entries.at(-1).id:null;
  const index=entries.findIndex(entry=>entry.id===identity);if(index<0)return null;
  const distance=Number.isInteger(step)&&step>0?Math.min(step,64):1;
  const target=key==='Home'?0:key==='End'?entries.length-1:['ArrowUp','PageUp'].includes(key)?Math.max(0,index-(key==='PageUp'?distance:1)):['ArrowDown','PageDown'].includes(key)?Math.min(entries.length-1,index+(key==='PageDown'?distance:1)):[' ','Spacebar'].includes(key)?index:-1;
  return target<0?null:entries[target].id;
}
export function libraryViewportStep(height,rowHeight) {return Number.isFinite(height)&&Number.isFinite(rowHeight)&&height>0&&rowHeight>0?Math.max(1,Math.min(64,Math.floor(height/rowHeight))):1;}
export function libraryTypeAhead(entries,current,key,previous,now,fold) {
  if([...key].length!==1||key===' '||key.codePointAt(0)<0x21||key.codePointAt(0)>=0x7f&&key.codePointAt(0)<=0x9f||key.codePointAt(0)>=0xd800&&key.codePointAt(0)<=0xdfff||!Number.isFinite(now))return null;
  let foldedKey;try{foldedKey=fold(key);}catch{return null;}
  const fresh=!previous||now<previous.time||now-previous.time>1000,repeated=!fresh&&fold(previous.prefix)===foldedKey;
  let prefix=fresh||repeated?key:previous.prefix+key;if(prefix.length>80)prefix=key;
  const index=entries.findIndex(entry=>entry.id===current),find=(text,advance)=>{const start=index<0?0:index+(advance?1:0);for(let offset=0;offset<entries.length;offset++){const entry=entries[(start+offset)%entries.length];if(fold(entry.name).startsWith(fold(text)))return entry.id;}return null;};
  let identity=find(prefix,fresh||repeated);if(!identity&&prefix!==key){prefix=key;identity=find(prefix,true);}
  return identity?{identity,state:{prefix,time:now}}:null;
}
// Owns list key interpretation only. Fresh view state is borrowed through getters;
// selection, verified loading, writes and recovery remain with their current owners.
export class LibraryListKeyboard {
  constructor(api){this.api=api;}
  handle(event) {
    if(event.defaultPrevented||event.isComposing||event.keyCode===229||this.api.inlineSaved||this.api.inlineCategory||event.altKey||(event.ctrlKey&&event.metaKey))return;
    if(event.target.matches?.('input,textarea,select')||event.target.closest('[contenteditable]:not([contenteditable="false"])'))return;
    const frame=event.target.closest('[data-saved-row],[data-deleted-row]');
    const source=event.target.closest('[data-item]')||frame?.querySelector('[data-item]'),list=q(this.api.library,'[data-items]');
    if(source?(source.disabled||source.hidden||!source.isConnected||!list.contains(source)):event.target!==list)return;
    if(event.key==='Delete'){
      if(event.repeat||event.ctrlKey||event.metaKey||event.shiftKey||!source)return;
      const saved=this.api.view==='saved',selection=saved?this.api.savedSelection:this.api.deletedSelection;
      const row=frame||source.closest('[data-saved-row],[data-deleted-row]');
      const action=selection?.size>1&&selection.has(source.dataset.item)?q(this.api.library,saved?'[data-delete-selected]':'[data-purge-selected]'):row?.querySelector(saved?'[data-saved-action="delete"]':'[data-deleted-action="purge"]');
      if(action&&!action.disabled&&!action.hidden&&!action.closest('[hidden]')){event.preventDefault();event.stopPropagation?.();action.click();}return;
    }
    if((event.ctrlKey||event.metaKey)&&!event.shiftKey&&event.key.toLowerCase()==='a'&&this.api.client.owned){event.preventDefault();event.stopPropagation?.();return this.api.selectAllRecordBoards();}
    const current=source?.dataset.item??null,container=source?.closest('[data-saved-row],[data-deleted-row]')||source,step=libraryViewportStep(list.clientHeight,container?.getBoundingClientRect?.().height);
    if(!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&['Home','End'].includes(event.key)){
      if(source&&!this.api.pageEntries.some(entry=>entry.id===current))return;
      event.preventDefault();event.stopPropagation?.();this.api.listTypeAhead=null;return this.api.jumpLibraryList(event.key);
    }
    if(source&&!event.ctrlKey&&!event.metaKey){
      const index=this.api.pageEntries.findIndex(entry=>entry.id===current),direction=['ArrowUp','PageUp'].includes(event.key)?-1:['ArrowDown','PageDown'].includes(event.key)?1:0,distance=event.key.startsWith('Page')?step:1,target=index+direction*distance;
      if(index>=0&&direction&&(target<0||target>=this.api.pageEntries.length)&&(direction<0?this.api.itemPrevious:this.api.itemNext)){
        event.preventDefault();event.stopPropagation?.();this.api.listTypeAhead=null;
        return this.api.navigateLibraryPage(direction,{selectionOffset:direction<0?target:target-this.api.pageEntries.length,modifiers:{shiftKey:event.shiftKey,selectionAnchor:(this.api.view==='saved'?this.api.savedAnchor:this.api.deletedAnchor)||current}});
      }
    }
    let identity=libraryKeyboardTarget(this.api.pageEntries,current,event.key,step),typed=false;
    if(!identity&&!event.ctrlKey&&!event.metaKey&&[...event.key].length===1&&event.key!==' '){const match=libraryTypeAhead(this.api.pageEntries,current,event.key,this.api.listTypeAhead,event.timeStamp??performance.now(),text=>this.api.names.key(text));if(match){identity=match.identity;this.api.listTypeAhead=match.state;typed=true;}else this.api.listTypeAhead=null;}
    if(!identity)return;if(!typed)this.api.listTypeAhead=null;
    const row=[...this.api.library.querySelectorAll('[data-item]')].find(value=>value.dataset.item===identity);if(!row||row.disabled||row.hidden||!row.isConnected)return;
    event.preventDefault();event.stopPropagation?.();
    const control=event.ctrlKey||event.metaKey,space=[' ','Spacebar'].includes(event.key);
    // Control+navigation moves the keyboard caret only; it neither selects nor
    // requests a board. Space explicitly toggles that caret's item instead.
    if(control&&!event.shiftKey&&!space){row.focus();row.scrollIntoView?.({block:'nearest'});return;}
    const anchor=this.api.view==='saved'?this.api.savedAnchor:this.api.deletedAnchor,modifiers={ctrlKey:control,shiftKey:typed?false:event.shiftKey,selectionAnchor:anchor||source?.dataset.item||identity};
    const entry=this.api.pageEntries.find(value=>value.id===identity);
    return this.api.view==='saved'?this.api.selectLibraryItem(entry,row,modifiers):this.api.selectDeletedItem(entry,modifiers);
  }
}
