import {UI_LABELS} from './shared-labels.js';
import {dialogChrome} from './dialog-chrome.js';

export function help(control,text) {
  control.title=text;control.setAttribute('aria-description',text);
}

export function guideKeyColumns(glyphs,values,{supportsHeart=false}={}) {
  const summary=[{key:'A – Z',values:[glyphs.A,glyphs.Z]},{key:'0 – 9',values:[glyphs['0'],glyphs['9']]}];
  for(const [key,value]of Object.entries({R:'Red',O:'Orange',Y:'Yellow',G:'Green',B:'Blue',V:'Violet',W:'White',K:'Black',...(supportsHeart?{H:'Heart'}:{})}))if(values.has(value))summary.push({key:'Shift + '+key,values:[value]});
  const column=keys=>keys.filter(key=>glyphs[key]).map(key=>({key:key===' '?'Space':key,values:[glyphs[key]]}));
  return [summary,column(['!','@','#','$','(',')','-','+','&','=',';']),column([':',"'",'"','%',',','.','/','?','*',' '])];
}

export class PlaygroundGuide {
  constructor(workspace) {
    const button=document.createElement('button');button.dataset.guide='';button.textContent=UI_LABELS.PlaygroundGuideTitle;help(button,UI_LABELS.PlaygroundGuideTitle);
    button.setAttribute('aria-label',UI_LABELS.PlaygroundGuideTitle);button.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 0 1 6 0c0 2-3 2-3 4M12 16v1"/></svg>';
    workspace.shadowRoot.querySelector('[data-guide-host]').append(button);
    this.dialog=document.createElement('dialog');this.dialog.className='playground-guide';this.dialog.setAttribute('aria-label',UI_LABELS.PlaygroundGuideTitle);
    const title=document.createElement('h2');title.textContent=UI_LABELS.PlaygroundGuideTitle;this.dialog.append(title);
    const tabs=document.createElement('div');tabs.className='guide-tabs';tabs.setAttribute('role','tablist');tabs.setAttribute('aria-orientation','vertical');tabs.setAttribute('aria-label',UI_LABELS.PlaygroundGuideTitle);this.dialog.append(tabs);
    const body=document.createElement('div');body.className='guide-body';this.dialog.append(body);const pages=[];
    const definitions=[
      [UI_LABELS.PlaygroundGuideKeyboardHeading,UI_LABELS.PlaygroundGuideKeyboardHeading,UI_LABELS.PlaygroundGuideKeyboardBody],
      ['Selection',UI_LABELS.PlaygroundGuideSelectionHeading,UI_LABELS.PlaygroundGuideSelectionBody],
      ['Copy/Paste',UI_LABELS.PlaygroundGuideClipboardHeading,UI_LABELS.PlaygroundGuideClipboardBody+'\n\nOn an HTTP connection, automatic clipboard access may be unavailable. Use the manual Copy dialog or the browser’s Ctrl+C/Ctrl+V.'],
      [UI_LABELS.History,UI_LABELS.PlaygroundGuideHistoryHeading,'Ctrl+Z undoes. Ctrl+Y or Ctrl+Shift+Z redoes. Up to 25 undo and 25 redo states are retained. Enter moves to the first bit of the next row; Enter on the last row stays put.']
    ];
    const select=index=>{for(const [i,page]of pages.entries())page.hidden=i!==index;for(const [i,tab]of [...tabs.children].entries()){tab.setAttribute('aria-selected',String(i===index));tab.tabIndex=i===index?0:-1;if(i===index)tab.focus();}};
    for(const [index,[label,heading,text]]of definitions.entries()){
      const section=document.createElement('section'),h=document.createElement('h3'),p=document.createElement('p'),tab=document.createElement('button');
      h.textContent=heading;p.textContent=text;p.style.whiteSpace='pre-line';section.append(h,p);section.setAttribute('role','tabpanel');section.id=`guide-page-${index}`;section.setAttribute('aria-labelledby',`guide-tab-${index}`);section.hidden=index!==0;body.append(section);pages.push(section);
      tab.type='button';tab.id=`guide-tab-${index}`;tab.textContent=label;tab.setAttribute('role','tab');tab.setAttribute('aria-controls',section.id);tab.setAttribute('aria-selected',String(index===0));tab.tabIndex=index===0?0:-1;tabs.append(tab);tab.onclick=()=>select(index);
      tab.onkeydown=event=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(event.key))return;event.preventDefault();select(event.key==='Home'?0:event.key==='End'?3:(index+(['ArrowRight','ArrowDown'].includes(event.key)?1:3))%4);};
    }
    const map=document.createElement('div');map.className='guide-keymap';pages[0].append(map);
    for(const entries of guideKeyColumns(workspace.capabilities.glyphs,workspace.values)){
      const table=document.createElement('table'),head=document.createElement('tr');for(const text of [UI_LABELS.PlaygroundGuideBitColumn,UI_LABELS.PlaygroundGuideKeyColumn]){const cell=document.createElement('th');cell.textContent=text;head.append(cell);}table.append(head);
      for(const entry of entries){const row=document.createElement('tr'),bit=document.createElement('td'),values=document.createElement('span'),shortcut=document.createElement('td');bit.className='guide-bits';values.className='guide-bit-values';for(const value of entry.values){const visual=document.createElement('span');visual.className='cell';visual.textContent=workspace.capabilities.display[value]||'';visual.dataset.color=value;visual.setAttribute('aria-label',value);visual.title=value;values.append(visual);}bit.append(values);shortcut.textContent=entry.key;row.append(bit,shortcut);table.append(row);}map.append(table);
    }
    const close=document.createElement('button');close.dataset.guideClose='';close.textContent='Close';close.onclick=()=>this.dialog.close();this.dialog.append(close);workspace.shadowRoot.append(this.dialog);
    const unavailable=document.createElement('section'),heading=document.createElement('h3'),list=document.createElement('ul');heading.textContent='Currently unavailable controls';unavailable.append(heading,list);pages[3].append(unavailable);
    button.onclick=()=>{list.replaceChildren(...[...workspace.shadowRoot.querySelectorAll('button:disabled,input:disabled,select:disabled')].filter(node=>node.getClientRects().length).map(node=>{const item=document.createElement('li');item.textContent=node.getAttribute('aria-description')||node.title||node.getAttribute('aria-label')||node.textContent;return item;}));this.dialog.showModal();close.focus();};this.dialog.onclose=()=>{if(workspace.isConnected)button.focus();};
    this.root=workspace.shadowRoot;
    dialogChrome(this.dialog,'[data-guide-close]');
    this.describe=node=>{if(!node?.matches?.('button,input,select,a'))return;let text=node.title;if(!text)return;if(node.disabled){const reason=node.matches('[data-step-size],[data-step-delay]')?'Choose a non-Classic transition to set its timing.':node.matches('[data-load]')?'Select an available graphic first.':node.matches('[data-send]')?'Wait for an available target and any current publication to finish.':node.matches('[data-delete],[data-restore],[data-purge]')?'Select an applicable item and resolve any pending operation first.':'';if(reason)text+=' '+reason;}if(node.getAttribute('aria-description')!==text)node.setAttribute('aria-description',text);};
    this.observer=new MutationObserver(records=>{for(const record of records){this.describe(record.target);for(const node of record.addedNodes||[]){this.describe(node);for(const child of node.querySelectorAll?.('[title]')||[])this.describe(child);}}});this.connect();
  }
  connect(){this.observer.observe(this.root,{subtree:true,childList:true,attributes:true,attributeFilter:['title','disabled']});for(const node of this.root.querySelectorAll('[title]'))this.describe(node);}
  close(){this.observer.disconnect();this.dialog.close();}
}
