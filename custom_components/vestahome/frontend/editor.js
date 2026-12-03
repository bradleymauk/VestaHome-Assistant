// Logical cells only. The authenticated backend supplies the character vocabulary.
import {UI_LABELS} from './board-labels.js';
import {flapIntervalMilliseconds} from './presentation-settings.js';
export const ROWS = 6;
export const COLUMNS = 22;
export const CELL_COUNT = ROWS * COLUMNS;
export const EDIT_HISTORY_CAPACITY = 25;
export const EDIT_TEXT = Object.freeze({
  invalidClipboard:UI_LABELS.InvalidClipboardBitValue,
  pasteOverflow:UI_LABELS.SelectionPasteOverflow,
  clipboardUnavailable:'The clipboard is currently unavailable.',
  undo:'Undid the last board edit.', redo:'Restored the last undone board edit.',
  copied:value=>`Copied ${value} from the selected bit.`,
  copiedRange:count=>`Copied ${count} selected bits.`,
  cut:value=>`Cut ${value} from the selected bit.`, cutRange:count=>`Cut ${count} selected bits.`,
  pasted:value=>`Pasted ${value} into the selected bit.`, pastedRange:count=>`Pasted ${count} bits at the selected position.`,
  textPasted:'Text pasted into the Playground.',
  cleared:'Draft and preview cleared.',
});

// Parse the bounded selection vocabulary, preserving duplicate-member rejection
// while allowing JSON whitespace, member ordering and Web-style property casing.
function selectionDocument(text) {
  const keys=new Set();
  const normalized=text.replace(/"(?:[^"\\]|\\.)*"\s*:/g, token=>{
    const name=JSON.parse(token.slice(0,token.lastIndexOf(':')).trim()).toLowerCase();
    if(keys.has(name))throw new Error(EDIT_TEXT.invalidClipboard);
    keys.add(name);return JSON.stringify(name)+':';
  });
  const document=JSON.parse(normalized);
  if(keys.size!==4||[...keys].sort().join(',')!=='bits,columns,rows,version')throw new Error(EDIT_TEXT.invalidClipboard);
  return document;
}
export const PREVIEW_FLAP_MS = 18;
export const PREVIEW_GROUP_MS = 75;
export const COLOR_VALUES = Object.freeze(['Red','Orange','Yellow','Green','Blue','Violet','White','Black','Blank']);
import {TRANSITIONS} from './transition-catalog.js';
export {TRANSITIONS};

// Match Windows' static 6x11 ordering illustrations, not motor timing or frames.
export function transitionIntensity(strategy,row,column) {
  const fade=(position,length)=>.16+.84*(1-position/Math.max(1,length-1));
  switch(strategy) {
    case '': return .9;
    case 'column': return fade(column,11);
    case 'reverse-column': return fade(10-column,11);
    case 'edges-to-center': return fade(Math.min(column,10-column),6);
    case 'row': return fade(row,6);
    case 'diagonal': return fade(row+column,16);
    case 'random': return .18+.82*(((row*7+column*11+row*column*3)%17)/16);
    default: throw new Error('Unknown transition.');
  }
}

// Plain-text export preserves geometry; non-text tiles cannot round-trip as colors.
export function boardText(cells, display) {
  if (!Array.isArray(cells) || cells.length !== CELL_COUNT || cells.some(value=>typeof value!=='string')) throw new Error('Invalid board to copy.');
  return Array.from({length:ROWS},(_,row)=>cells.slice(row*COLUMNS,(row+1)*COLUMNS).map(value=>Object.hasOwn(display,value)?display[value]:' ').join('')).join('\n');
}

export function boardClipboard(cells) {
  if(!Array.isArray(cells)||cells.length!==CELL_COUNT||cells.some(value=>typeof value!=='string'))throw new Error('Invalid board to copy.');
  return JSON.stringify({version:1,rows:ROWS,columns:COLUMNS,bits:Array.from({length:ROWS},(_,row)=>cells.slice(row*COLUMNS,(row+1)*COLUMNS))});
}

export async function writeCopy(text, clipboard, secure) {
  if (!secure || typeof clipboard?.writeText !== 'function') return false;
  try { await clipboard.writeText(text); return true; } catch { return false; }
}

export function transitionLimit(strategy) {
  if(!TRANSITIONS.some(choice=>choice.value===strategy)) throw new Error('Unknown transition.');
  return strategy==='row'?ROWS:strategy==='diagonal'?ROWS+COLUMNS-1:strategy==='random'?CELL_COUNT:COLUMNS;
}

export function transitionOptions(strategy,size=1,delay=0) {
  const limit=transitionLimit(strategy);
  if(!strategy) return {};
  if(!Number.isInteger(size)||size<1||size>limit||!Number.isInteger(delay)||delay<0||delay>10000) throw new Error('Enter a valid whole-number transition setting.');
  return {strategy,step_size:size,...(delay?{step_interval_ms:delay}:{})};
}

// Logical activation groups, independent of native API codes or visual timing.
export function transitionGroups(strategy,size=1,random=Math.random) {
  transitionOptions(strategy,size);
  const columns=Array.from({length:COLUMNS},(_,column)=>Array.from({length:ROWS},(_,row)=>row*COLUMNS+column));
  let groups;
  switch(strategy) {
    case '': return [Array.from({length:CELL_COUNT},(_,index)=>index)];
    case 'column': groups=columns;break;
    case 'reverse-column': groups=[...columns].reverse();break;
    case 'edges-to-center': groups=Array.from({length:COLUMNS/2},(_,index)=>[...columns[index],...columns[COLUMNS-1-index]]);break;
    case 'row': groups=Array.from({length:ROWS},(_,row)=>Array.from({length:COLUMNS},(_,column)=>row*COLUMNS+column));break;
    case 'diagonal': groups=Array.from({length:ROWS+COLUMNS-1},(_,diagonal)=>Array.from({length:ROWS},(_,row)=>[row,diagonal-row]).filter(([,column])=>column>=0&&column<COLUMNS).map(([row,column])=>row*COLUMNS+column));break;
    case 'random': {
      const indices=Array.from({length:CELL_COUNT},(_,index)=>index);
      for(let index=indices.length-1;index>0;index--) {const swap=Math.floor(random()*(index+1));[indices[index],indices[swap]]=[indices[swap],indices[index]];}
      groups=indices.map(index=>[index]);break;
    }
  }
  return Array.from({length:Math.ceil(groups.length/size)},(_,index)=>groups.slice(index*size,(index+1)*size).flat());
}

// Preview-only forward flap simulation. The order comes from the canonical
// Python planner metadata; 18 ms is visual simulation, never motor measurement.
export function previewTimeline(source,target,order,finish,strategy,size,delay,random=Math.random,{useFlaps=true,flapInterval=PREVIEW_FLAP_MS,groupScale=1}={}) {
  transitionOptions(strategy,size,delay);
  if(!Array.isArray(source)||!Array.isArray(target)||!Array.isArray(order)||source.length!==CELL_COUNT||target.length!==CELL_COUNT||order.length!==64||new Set(order).size!==64||!['Black','White'].includes(finish)) throw new Error('Invalid preview metadata.');
  const aliases={Blank:finish,Filled:finish==='Black'?'White':'Black',Heart:'Degree'};
  const position=value=>order.indexOf(aliases[value]||value);
  if([...source,...target].some(value=>position(value)<0)) throw new Error('Invalid preview bit.');
  const events=new Map();
  transitionGroups(strategy,size,random).forEach((group,groupIndex)=>{
    for(const index of group) {
      if(source[index]===target[index]) continue;
      if(!useFlaps){const at=groupIndex*delay*groupScale;if(!events.has(at))events.set(at,[]);events.get(at).push([index,target[index]]);continue;}
      const start=position(source[index]),end=position(target[index]);
      const count=(end-start+order.length)%order.length||1;
      for(let step=1;step<=count;step++) {
        const at=groupIndex*delay*groupScale+step*flapInterval;
        if(!events.has(at)) events.set(at,[]);
        events.get(at).push([index,step===count?target[index]:order[(start+step)%order.length]]);
      }
    }
  });
  return [...events].sort((a,b)=>a[0]-b[0]).map(([at,changes])=>({at,changes}));
}

// Application preferences affect visual flap cadence only. Group ordering and
// authored transition parameters remain independent from physical publication.
export function applicationPreviewTimeline(source,target,order,finish,options={},speed=4,useFlaps=true){
  if(typeof useFlaps!=='boolean')throw new Error('Invalid animation setting.');
  const strategy=options.strategy||'';
  return previewTimeline(source,target,order,finish,strategy,options.step_size??1,options.step_interval_ms||(strategy?PREVIEW_GROUP_MS:0),Math.random,{useFlaps,flapInterval:flapIntervalMilliseconds(speed),groupScale:1.25});
}

export class PreviewPlayer {
  constructor(render,finished,clock={now:()=>performance.now(),set:(callback,delay)=>setTimeout(callback,delay),clear:timer=>clearTimeout(timer)}) {
    this.render=render;this.finished=finished;this.clock=clock;this.generation=0;
  }
  stop() {this.generation++;if(this.timer!==undefined)this.clock.clear(this.timer);this.timer=undefined;this.active=false;}
  play(source,events) {
    this.stop();const generation=this.generation,start=this.clock.now(),cells=[...source];let index=0;
    this.active=true;this.render([...cells]);
    const tick=()=>{
      if(generation!==this.generation) return;
      this.timer=undefined;
      while(index<events.length&&events[index].at<=this.clock.now()-start) {for(const [bit,value] of events[index++].changes) cells[bit]=value;}
      this.render([...cells]);
      if(index===events.length) {this.active=false;this.finished();return;}
      this.timer=this.clock.set(tick,Math.max(0,events[index].at-(this.clock.now()-start)));
    };
    tick();
  }
}

// Visual state only. Durable Current and copy/export always remain the accepted
// snapshot; status updates and editor changes cannot restart an existing plan.
export class CurrentVisual {
  constructor(render,clock) {
    this.render=render;
    this.player=new PreviewPlayer(cells=>{this.cells=[...cells];this.render([...cells],this.player.active);},()=>{this.cells=[...this.target];this.render([...this.cells],false);},clock);
  }
  reset() {this.player.stop();this.context=undefined;this.target=null;this.cells=null;}
  settle() {this.player.stop();if(this.target){this.cells=[...this.target];this.render([...this.cells],false);}}
  accept(target,{context,animate,order,finish,options=null,speed=4,useFlaps=true}) {
    if(!Array.isArray(target)||target.length!==CELL_COUNT||target.some(value=>typeof value!=='string'))throw new Error('Invalid current board.');
    const replacement=!this.target||this.context!==context;
    const same=!replacement&&target.every((value,index)=>value===this.target[index]);
    if(same&&!this.player.active)return;
    if(!animate||replacement){this.player.stop();this.context=context;this.target=[...target];this.cells=[...target];this.render([...target],false);return;}
    if(same)return;
    // Validate the complete replacement before superseding the old plan. A valid
    // published board outside the UI's simulation budget still displays in full.
    let events;
    try {events=applicationPreviewTimeline(this.cells,target,order,finish,options||{},speed,useFlaps);}
    catch {this.player.stop();this.target=[...target];this.cells=[...target];this.render([...target],false);return;}
    const source=[...this.cells];this.target=[...target];this.player.play(source,events);
  }
}

export function validateMessage(message, values) {
  if (!message || message.version !== 1 || message.rows !== ROWS || message.columns !== COLUMNS ||
      !Array.isArray(message.bits) || message.bits.length !== ROWS ||
      message.bits.some(row => !Array.isArray(row) || row.length !== COLUMNS ||
        row.some(value => typeof value !== 'string' || !values.has(value)))) {
    throw new Error('Invalid logical board.');
  }
  return message.bits.flat();
}

export class Draft {
  constructor(glyphs) {
    this.glyphs = glyphs;
    this.cells = Array(CELL_COUNT).fill('Blank');
    this.caret = 0;
    this.anchor = 0;
    this.revision = 0;
    this.exhausted = false;
    this.undoStack = [];
    this.redoStack = [];
  }
  snapshot() { return { cells: [...this.cells], caret: this.caret, anchor:this.anchor, exhausted:this.exhausted }; }
  indices() {
    const end=Math.min(this.caret,CELL_COUNT-1),anchor=Math.min(this.anchor,CELL_COUNT-1);
    const rows=[Math.floor(anchor/COLUMNS),Math.floor(end/COLUMNS)].sort((a,b)=>a-b);
    const columns=[anchor%COLUMNS,end%COLUMNS].sort((a,b)=>a-b);
    return Array.from({length:rows[1]-rows[0]+1},(_,row)=>Array.from({length:columns[1]-columns[0]+1},(_,column)=>(rows[0]+row)*COLUMNS+columns[0]+column)).flat();
  }
  copy(display) {
    const indices=this.indices(),first=indices[0],last=indices.at(-1);
    if(indices.length===1)return this.cells[first];
    const rows=Math.floor(last/COLUMNS)-Math.floor(first/COLUMNS)+1,columns=last%COLUMNS-first%COLUMNS+1;
    return JSON.stringify({version:1,rows,columns,bits:Array.from({length:rows},(_,row)=>this.cells.slice(first+row*COLUMNS,first+row*COLUMNS+columns))});
  }
  paste(text,values) {
    if(typeof text!=='string'||text.length>8192) throw new Error(EDIT_TEXT.invalidClipboard);
    if(!text.trimStart().startsWith('{')) {
      const logical=[...values].find(value=>value.toLowerCase()===text.trim().toLowerCase());
      if(logical!==undefined){const count=this.indices().length;this.fill(logical);return {count,value:logical};}
      this.write(text);return {text:true};
    }
    let document;
    try {document=selectionDocument(text);} catch {throw new Error(EDIT_TEXT.invalidClipboard);}
    if(document.version!==1||!Number.isInteger(document.rows)||document.rows<1||document.rows>ROWS||!Number.isInteger(document.columns)||document.columns<1||document.columns>COLUMNS||!Array.isArray(document.bits)||document.bits.length!==document.rows||document.bits.some(row=>!Array.isArray(row)||row.length!==document.columns||row.some(value=>typeof value!=='string'||!values.has(value)))) throw new Error(EDIT_TEXT.invalidClipboard);
    // WPF pastes a block at the active corner, not the rectangle's minimum bounds.
    const first=Math.min(this.caret,CELL_COUNT-1),row=Math.floor(first/COLUMNS),column=first%COLUMNS;
    if(row+document.rows>ROWS||column+document.columns>COLUMNS) throw new Error(EDIT_TEXT.pasteOverflow);
    const changed=document.bits.some((bits,offset)=>bits.some((value,index)=>this.cells[first+offset*COLUMNS+index]!==value));
    if(changed){this.remember();document.bits.forEach((bits,offset)=>bits.forEach((value,index)=>{this.cells[first+offset*COLUMNS+index]=value;}));this.revision++;}
    this.anchor=first;this.caret=first+(document.rows-1)*COLUMNS+document.columns-1;this.exhausted=false;
    return {count:document.rows*document.columns,value:document.bits[0][0]};
  }
  remember() {
    this.undoStack.push(this.snapshot());
    if (this.undoStack.length > EDIT_HISTORY_CAPACITY) this.undoStack.shift();
    this.redoStack.length = 0;
  }
  select(index,extend=false) {
    if (!Number.isInteger(index) || index < 0 || index >= CELL_COUNT) throw new Error('Invalid cell.');
    this.caret = index;
    this.exhausted=false;
    if(!extend) this.anchor=index;
  }
  move(delta,extend=false) {
    if(![-1,1,-COLUMNS,COLUMNS].includes(delta))throw new Error('Invalid navigation.');
    const base=Math.min(extend?this.caret:this.anchor,CELL_COUNT-1);
    let row=Math.floor(base/COLUMNS),column=base%COLUMNS;
    if(Math.abs(delta)===1)column=Math.max(0,Math.min(COLUMNS-1,column+delta));
    else row=Math.max(0,Math.min(ROWS-1,row+delta/COLUMNS));
    this.anchor=Math.min(this.anchor,CELL_COUNT-1);
    this.select(row*COLUMNS+column,extend);
  }
  nextRow() {
    const next = (Math.floor(this.caret / COLUMNS) + 1) * COLUMNS;
    if (next >= CELL_COUNT) return;
    this.select(next);
  }
  type(text,{shift=false,supportsHeart=false}={}) {
    if(this.exhausted)return;
    const shortcuts={R:'Red',O:'Orange',Y:'Yellow',G:'Green',B:'Blue',V:'Violet',W:'White',K:'Black',...(supportsHeart?{H:'Heart'}:{})};
    if(shift&&Object.hasOwn(shortcuts,text.toUpperCase())) {
      const single=this.indices().length===1;this.fill(shortcuts[text.toUpperCase()]);
      if(single)this.advance();return;
    }
    // Direct unsupported keystrokes are intentional quiet no-ops, unlike an
    // external paste, which validates the entire text before changing anything.
    if([...text].length===1&&!Object.hasOwn(this.glyphs,text))return;
    this.write(text);
  }
  advance(backward=false) {
    const position=this.caret+(backward?-1:1);
    this.exhausted=!backward&&position>=CELL_COUNT;
    this.caret=Math.max(0,Math.min(CELL_COUNT-1,position));this.anchor=this.caret;
  }
  write(text) {
    if (typeof text !== 'string' || text.length > 4096) throw new Error('Input is too large.');
    if (!text) return;
    if(this.indices().length>1 && [...text].length===1) {
      if(!Object.hasOwn(this.glyphs,text)) throw new Error('Unsupported character. Nothing changed.');
      this.fill(this.glyphs[text]);return;
    }
    const next = [...this.cells];
    let position = this.indices().length>1?this.indices()[0]:this.caret;
    let wrapped = false;
    for (const char of text.replaceAll('\r\n', '\n').replaceAll('\r', '\n').replaceAll('\t', ' ')) {
      if (char === '\n') {
        if (!wrapped) position = (Math.floor(position / COLUMNS) + 1) * COLUMNS;
        if (position >= CELL_COUNT) throw new Error('Not enough rows. Nothing changed.');
        wrapped = false;
      } else {
        if (!Object.hasOwn(this.glyphs, char)) throw new Error('Unsupported character. Nothing changed.');
        if (position >= CELL_COUNT) throw new Error('Not enough cells. Nothing changed.');
        next[position++] = this.glyphs[char];
        wrapped = position % COLUMNS === 0;
      }
    }
    if(next.some((value,index)=>value!==this.cells[index])){this.remember();this.cells=next;this.revision++;}
    this.exhausted=position>=CELL_COUNT;
    this.caret = Math.min(position,CELL_COUNT-1);
    this.anchor=this.caret;
  }
  erase(backward = false) {
    if(this.exhausted)return;
    if(this.indices().length>1) {this.fill('Blank');return;}
    this.fill('Blank');this.advance(backward);
  }
  clear() {
    if(this.cells.some(value=>value!=='Blank')){this.remember();this.cells.fill('Blank');this.revision++;}
  }
  paint(value) {
    if(!COLOR_VALUES.includes(value) || this.caret>=CELL_COUNT) throw new Error('Select a valid bit and color.');
    this.fill(value);
  }
  fill(value) {
    const indices=this.indices();if(indices.every(index=>this.cells[index]===value)) return;
    this.remember();for(const index of indices) this.cells[index]=value;this.revision++;
  }
  align(axis,alignment) {
    if(!['horizontal','vertical'].includes(axis) || !['start','center','end'].includes(alignment)) throw new Error('Invalid alignment.');
    const occupied=this.cells.flatMap((value,index)=>value==='Blank'?[]:[{value,row:Math.floor(index/COLUMNS),column:index%COLUMNS}]);
    if(!occupied.length) { this.caret=0;this.anchor=0; return; }
    const minRow=Math.min(...occupied.map(bit=>bit.row)),maxRow=Math.max(...occupied.map(bit=>bit.row));
    const minColumn=Math.min(...occupied.map(bit=>bit.column)),maxColumn=Math.max(...occupied.map(bit=>bit.column));
    const offset=(size,extent)=>alignment==='start'?0:alignment==='center'?Math.floor((size-extent)/2):size-extent;
    const targetRow=axis==='vertical'?offset(ROWS,maxRow-minRow+1):minRow;
    const targetColumn=axis==='horizontal'?offset(COLUMNS,maxColumn-minColumn+1):minColumn;
    const next=Array(CELL_COUNT).fill('Blank');
    for(const bit of occupied) next[(bit.row-minRow+targetRow)*COLUMNS+bit.column-minColumn+targetColumn]=bit.value;
    if(next.some((value,index)=>value!==this.cells[index])) {this.remember();this.cells=next;this.revision++;}
    this.caret=0;
    this.anchor=0;
  }
  alignRows(alignment) {
    if(!['start','center','end'].includes(alignment)) throw new Error('Invalid alignment.');
    const firstRow=Math.floor(Math.min(this.anchor,this.caret,CELL_COUNT-1)/COLUMNS);
    const lastRow=Math.floor(Math.min(Math.max(this.anchor,this.caret),CELL_COUNT-1)/COLUMNS);
    const next=[...this.cells];
    for(let row=firstRow;row<=lastRow;row++){
      const start=row*COLUMNS,source=this.cells.slice(start,start+COLUMNS);
      const first=source.findIndex(value=>value!=='Blank');
      if(first<0)continue;
      const last=source.findLastIndex(value=>value!=='Blank'),space=COLUMNS-(last-first+1);
      const target=alignment==='start'?0:alignment==='center'?Math.floor(space/2):space;
      if(first===target)continue;
      next.fill('Blank',start,start+COLUMNS);
      next.splice(start+target,last-first+1,...source.slice(first,last+1));
    }
    if(next.some((value,index)=>value!==this.cells[index])){this.remember();this.cells=next;this.revision++;}
  }
  history(redo = false) {
    const from = redo ? this.redoStack : this.undoStack;
    const to = redo ? this.undoStack : this.redoStack;
    if (!from.length) return;
    to.push(this.snapshot());
    if(to.length>EDIT_HISTORY_CAPACITY)to.shift();
    const state = from.pop();
    this.cells = state.cells;
    this.caret = state.caret;
    this.anchor = state.anchor;
    this.exhausted = state.exhausted;
    this.revision++;
  }
  load(message,values) {
    const cells=validateMessage(message,values);
    if(cells.some((value,index)=>value!==this.cells[index])) {this.remember();this.cells=[...cells];this.revision++;}
    this.caret=this.anchor=0;this.exhausted=false;
  }
  message() {
    return { version: 1, rows: ROWS, columns: COLUMNS,
      bits: Array.from({ length: ROWS }, (_, row) => this.cells.slice(row * COLUMNS, (row + 1) * COLUMNS)) };
  }
}
