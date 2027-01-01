// Logical cells only. The authenticated backend supplies the character vocabulary.
import {UI_LABELS} from './board-labels.js';
import {flapIntervalMilliseconds} from './presentation-settings.js';
export const ROWS = 6;
export const COLUMNS = 22;
export const NOTE_ROWS = 3;
export const NOTE_COLUMNS = 15;
export const CELL_COUNT = ROWS * COLUMNS;
export const EDIT_HISTORY_CAPACITY = 25;

export function moveBoardCell(index, rows, columns, rowStep, columnStep) {
  const row=Math.max(0,Math.min(rows-1,Math.floor(index/columns)+rowStep));
  const column=Math.max(0,Math.min(columns-1,index%columns+columnStep));
  return row*columns+column;
}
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

export function boardTransitionChoices(product='Flagship') {
  return product==='Note' ? TRANSITIONS.filter(({value})=>['','column','reverse-column'].includes(value)) : TRANSITIONS;
}

export function validNoteTransitionOptions(options) {
  if(!options||typeof options!=='object'||Array.isArray(options)
    ||Object.keys(options).some(key=>!['strategy','step_size','step_interval_ms'].includes(key)))return false;
  const {strategy,step_size:size,step_interval_ms:interval}=options;
  if(strategy==null)return size==null&&interval==null;
  return Boolean(strategy)&&boardTransitionChoices('Note').some(choice=>choice.value===strategy)
    &&(size==null||Number.isInteger(size)&&size>=1&&size<=transitionLimit(strategy,'Note'))
    &&(interval==null||Number.isInteger(interval)&&interval>=0&&interval<=2147483647);
}

export function boardTransitionOptions(strategy,size,delay,product) {
  if(!boardTransitionChoices(product).some(choice=>choice.value===strategy))throw new Error('Transition unavailable for this board.');
  return transitionOptions(strategy,size,delay,product);
}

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

export async function writeCopy(text, clipboard, secure) {
  if (!secure || typeof clipboard?.writeText !== 'function') return false;
  try { await clipboard.writeText(text); return true; } catch { return false; }
}

function transitionGeometry(product) {
  if(product==='Note')return [NOTE_ROWS,NOTE_COLUMNS];
  if(product==='Flagship')return [ROWS,COLUMNS];
  throw new Error('Unknown transition board.');
}

export function transitionLimit(strategy,product='Flagship') {
  if(!TRANSITIONS.some(choice=>choice.value===strategy)) throw new Error('Unknown transition.');
  const [rows,columns]=transitionGeometry(product);
  return strategy==='row'?rows:strategy==='diagonal'?rows+columns-1:strategy==='random'?rows*columns:columns;
}

export function transitionOptions(strategy,size=1,delay=0,product='Flagship') {
  const limit=transitionLimit(strategy,product);
  if(!strategy) return {};
  if(!Number.isInteger(size)||size<1||size>limit||!Number.isInteger(delay)||delay<0||delay>10000) throw new Error('Enter a valid whole-number transition setting.');
  return {strategy,step_size:size,...(delay?{step_interval_ms:delay}:{})};
}

// Logical activation groups, independent of native API codes or visual timing.
export function transitionGroups(strategy,size=1,random=Math.random,product='Flagship') {
  transitionOptions(strategy,size,0,product);
  const [ROWS,COLUMNS]=transitionGeometry(product),CELL_COUNT=ROWS*COLUMNS;
  const columns=Array.from({length:COLUMNS},(_,column)=>Array.from({length:ROWS},(_,row)=>row*COLUMNS+column));
  let groups;
  switch(strategy) {
    case '': return [Array.from({length:CELL_COUNT},(_,index)=>index)];
    case 'column': groups=columns;break;
    case 'reverse-column': groups=[...columns].reverse();break;
    case 'edges-to-center': groups=Array.from({length:Math.ceil(COLUMNS/2)},(_,index)=>{
      const right=COLUMNS-1-index;
      return right===index?columns[index]:[...columns[index],...columns[right]];
    });break;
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
export function previewTimeline(source,target,order,finish,strategy,size,delay,random=Math.random,{useFlaps=true,flapInterval=PREVIEW_FLAP_MS,groupScale=1,product='Flagship'}={}) {
  transitionOptions(strategy,size,delay,product);
  const [rows,columns]=transitionGeometry(product),CELL_COUNT=rows*columns;
  if(!Array.isArray(source)||!Array.isArray(target)||!Array.isArray(order)||source.length!==CELL_COUNT||target.length!==CELL_COUNT||order.length!==64||new Set(order).size!==64||!['Black','White'].includes(finish)) throw new Error('Invalid preview metadata.');
  const aliases={Blank:finish,Filled:finish==='Black'?'White':'Black',Heart:'Degree'};
  const position=value=>order.indexOf(aliases[value]||value);
  if([...source,...target].some(value=>position(value)<0)) throw new Error('Invalid preview bit.');
  const events=new Map();
  transitionGroups(strategy,size,random,product).forEach((group,groupIndex)=>{
    for(const index of group) {
      if(source[index]===target[index]) continue;
      if(!useFlaps){const at=groupIndex*delay*groupScale;if(!events.has(at))events.set(at,[]);events.get(at).push([index,target[index]]);continue;}
      const start=position(source[index]),end=position(target[index]);
      const count=(end-start+order.length)%order.length||1;
      for(let step=1;step<=count;step++) {
        const at=groupIndex*delay*groupScale+step*flapInterval;
        if(!events.has(at)) events.set(at,[]);
        const bit=order[(start+step)%order.length];
        events.get(at).push([index,step===count?target[index]:product==='Note'&&bit==='Degree'?'Heart':bit]);
      }
    }
  });
  return [...events].sort((a,b)=>a[0]-b[0]).map(([at,changes])=>({at,changes}));
}

// Application preferences affect visual flap cadence only. Group ordering and
// authored transition parameters remain independent from physical publication.
export function applicationPreviewTimeline(source,target,order,finish,options={},speed=4,useFlaps=true,product='Flagship'){
  if(typeof useFlaps!=='boolean')throw new Error('Invalid animation setting.');
  const strategy=options.strategy||'';
  return previewTimeline(source,target,order,finish,strategy,options.step_size??1,options.step_interval_ms||(strategy?PREVIEW_GROUP_MS:0),Math.random,{useFlaps,flapInterval:flapIntervalMilliseconds(speed),groupScale:1.25,product});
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
  accept(target,{context,animate,order,finish,options=null,speed=4,useFlaps=true,product='Flagship'}) {
    const [rows,columns]=transitionGeometry(product);
    if(!Array.isArray(target)||target.length!==rows*columns||target.some(value=>typeof value!=='string'))throw new Error('Invalid current board.');
    const replacement=!this.target||this.context!==context;
    const same=!replacement&&target.every((value,index)=>value===this.target[index]);
    if(same&&!this.player.active)return;
    if(!animate||replacement){this.player.stop();this.context=context;this.target=[...target];this.cells=[...target];this.render([...target],false);return;}
    if(same)return;
    // Validate the complete replacement before superseding the old plan. A valid
    // published board outside the UI's simulation budget still displays in full.
    let events;
    try {events=applicationPreviewTimeline(this.cells,target,order,finish,options||{},speed,useFlaps,product);}
    catch {this.player.stop();this.target=[...target];this.cells=[...target];this.render([...target],false);return;}
    const source=[...this.cells];this.target=[...target];this.player.play(source,events);
  }
}

const allowedBit=(value,values,product)=>typeof value==='string'&&values.has(value)&&!(product==='Note'&&value==='Degree');

export function validateMessage(message, values, product = 'Flagship') {
  const note = product === 'Note';
  const rows = note ? NOTE_ROWS : ROWS;
  const columns = note ? NOTE_COLUMNS : COLUMNS;
  if ((product !== 'Flagship' && !note) || !message ||
      note && Object.keys(message).length !== 4 ||
      message.version !== 1 || message.rows !== rows || message.columns !== columns ||
      !Array.isArray(message.bits) || message.bits.length !== rows ||
      message.bits.some(row => !Array.isArray(row) || row.length !== columns ||
        row.some(value => !allowedBit(value,values,product)))) {
    throw new Error('Invalid logical board.');
  }
  return message.bits.flat();
}

export function unpackBoardDetailFrame(message, product) {
  if (!message || !Object.hasOwn(message, 'format')) return message;
  const rows = product === 'Note' ? NOTE_ROWS : ROWS;
  const columns = product === 'Note' ? NOTE_COLUMNS : COLUMNS;
  const count = rows * columns;
  const {format, palette} = message;
  const runEncoded = format === 'palette-runs-v1';
  const encoded = runEncoded ? message.runs : message.cells;
  const invalid = () => new Error('Invalid logical board palette.');
  if ((product !== 'Flagship' && product !== 'Note') ||
      Object.keys(message).length !== 3 || !Object.hasOwn(message, runEncoded ? 'runs' : 'cells') ||
      (!runEncoded && format !== 'palette-v1') ||
      !Array.isArray(palette) || palette.length < 1 || palette.length > count ||
      new Set(palette).size !== palette.length ||
      typeof encoded !== 'string' || encoded.length > Math.ceil(count / 3) * 4) throw invalid();
  const packed = atob(encoded);
  if (btoa(packed) !== encoded) throw invalid();
  const indices = runEncoded ? expandBoardPaletteRuns(packed, count, invalid) : packed;
  if (indices.length !== count) throw invalid();
  let used = 0;
  const bits = Array.from({length: rows}, (_, row) =>
    Array.from({length: columns}, (_, column) => {
      const index = indices.charCodeAt(row * columns + column);
      if (index > used || index >= palette.length) throw invalid();
      if (index === used) used++;
      return palette[index];
    }));
  if (used !== palette.length) throw invalid();
  return {version: 1, rows, columns, bits};
}

function expandBoardPaletteRuns(packed, count, invalid) {
  if (!packed.length || packed.length >= count || packed.length % 2) throw invalid();
  let indices = '';
  for (let pair = 0; pair < packed.length; pair += 2) {
    const length = packed.charCodeAt(pair);
    const index = packed[pair + 1];
    if (!length || length > count - indices.length || index === packed[pair - 1]) throw invalid();
    indices += index.repeat(length);
  }
  return indices;
}

// Both native and revisioned boards build their draft from the same frame alphabet.
export function editorGlyphs({glyphs,logical_values},product){
  if(product!=='Note')return glyphs;
  const values=new Set(logical_values);
  const supported=Object.entries(glyphs).filter(([,value])=>allowedBit(value,values,product));
  return {...Object.fromEntries(supported),'♥':'Heart'};
}

export class Draft {
  constructor(glyphs, product='Flagship') {
    if(product!=='Note'&&product!=='Flagship')throw new Error('Invalid board product.');
    this.product=product;
    this.rows=product==='Note'?NOTE_ROWS:ROWS;
    this.columns=product==='Note'?NOTE_COLUMNS:COLUMNS;
    this.cellCount=this.rows*this.columns;
    this.glyphs = glyphs;
    this.cells = Array(this.cellCount).fill('Blank');
    this.caret = 0;
    this.anchor = 0;
    this.revision = 0;
    this.exhausted = false;
    this.undoStack = [];
    this.redoStack = [];
  }
  snapshot() { return { cells: [...this.cells], caret: this.caret, anchor:this.anchor, exhausted:this.exhausted }; }
  indices() {
    const end=Math.min(this.caret,this.cellCount-1),anchor=Math.min(this.anchor,this.cellCount-1);
    const rows=[Math.floor(anchor/this.columns),Math.floor(end/this.columns)].sort((a,b)=>a-b);
    const columns=[anchor%this.columns,end%this.columns].sort((a,b)=>a-b);
    return Array.from({length:rows[1]-rows[0]+1},(_,row)=>Array.from({length:columns[1]-columns[0]+1},(_,column)=>(rows[0]+row)*this.columns+columns[0]+column)).flat();
  }
  copy() {
    const indices=this.indices(),first=indices[0],last=indices.at(-1);
    if(indices.length===1)return this.cells[first];
    const rows=Math.floor(last/this.columns)-Math.floor(first/this.columns)+1,columns=last%this.columns-first%this.columns+1;
    return JSON.stringify({version:1,rows,columns,bits:Array.from({length:rows},(_,row)=>this.cells.slice(first+row*this.columns,first+row*this.columns+columns))});
  }
  paste(text,values) {
    if(typeof text!=='string'||text.length>8192) throw new Error(EDIT_TEXT.invalidClipboard);
    if(!text.trimStart().startsWith('{')) {
      const logical=[...values].find(value=>value.toLowerCase()===text.trim().toLowerCase());
      if(logical!==undefined&&!allowedBit(logical,values,this.product))throw new Error(EDIT_TEXT.invalidClipboard);
      if(logical!==undefined){const count=this.indices().length;this.fill(logical);return {count,value:logical};}
      if(this.product==='Note')this.pasteNoteText(text,values);
      else this.write(text);
      return {text:true};
    }
    let document;
    try {document=selectionDocument(text);} catch {throw new Error(EDIT_TEXT.invalidClipboard);}
    if(document.version!==1||!Number.isInteger(document.rows)||document.rows<1||document.rows>this.rows||!Number.isInteger(document.columns)||document.columns<1||document.columns>this.columns||!Array.isArray(document.bits)||document.bits.length!==document.rows||document.bits.some(row=>!Array.isArray(row)||row.length!==document.columns||row.some(value=>!allowedBit(value,values,this.product)))) throw new Error(EDIT_TEXT.invalidClipboard);
    // WPF pastes a block at the active corner, not the rectangle's minimum bounds.
    const first=Math.min(this.caret,this.cellCount-1),row=Math.floor(first/this.columns),column=first%this.columns;
    if(row+document.rows>this.rows||column+document.columns>this.columns) throw new Error(EDIT_TEXT.pasteOverflow);
    const changed=document.bits.some((bits,offset)=>bits.some((value,index)=>this.cells[first+offset*this.columns+index]!==value));
    if(changed){this.remember();document.bits.forEach((bits,offset)=>bits.forEach((value,index)=>{this.cells[first+offset*this.columns+index]=value;}));this.revision++;}
    this.anchor=first;this.caret=first+(document.rows-1)*this.columns+document.columns-1;this.exhausted=false;
    return {count:document.rows*document.columns,value:document.bits[0][0]};
  }
  pasteNoteText(text,values) {
    const invalid='The text does not fit or contains a character the Note cannot display.';
    if(text.length>this.rows*(this.columns+2))throw new Error(invalid);
    const lines=text.replace(/\r\n?/g,'\n').replace(/\n$/,'').split('\n').map(line=>Array.from(line));
    const row=Math.floor(this.caret/this.columns),column=this.caret%this.columns;
    if(row+lines.length>this.rows||lines.some(line=>column+line.length>this.columns))throw new Error(invalid);
    const updated=this.cells.slice();
    for(const [line,content] of lines.entries()){
      for(const [offset,glyph] of content.entries()){
        const bit=glyph==='♥'?'Heart':glyph===' '?'Blank':Object.hasOwn(this.glyphs,glyph)?this.glyphs[glyph]:null;
        if(!allowedBit(bit,values,this.product))throw new Error(invalid);
        updated[(row+line)*this.columns+column+offset]=bit;
      }
    }
    this.replaceCells(updated);
  }
  remember() {
    this.undoStack.push(this.snapshot());
    if (this.undoStack.length > EDIT_HISTORY_CAPACITY) this.undoStack.shift();
    this.redoStack.length = 0;
  }
  select(index,extend=false) {
    if (!Number.isInteger(index) || index < 0 || index >= this.cellCount) throw new Error('Invalid cell.');
    this.caret = index;
    this.exhausted=false;
    if(!extend) this.anchor=index;
  }
  move(delta,extend=false) {
    if(![-1,1,-this.columns,this.columns].includes(delta))throw new Error('Invalid navigation.');
    const base=Math.min(extend?this.caret:this.anchor,this.cellCount-1);
    const horizontal=Math.abs(delta)===1;
    this.anchor=Math.min(this.anchor,this.cellCount-1);
    this.select(moveBoardCell(base,this.rows,this.columns,horizontal?0:delta/this.columns,horizontal?delta:0),extend);
  }
  nextRow() {
    const next = (Math.floor(this.caret / this.columns) + 1) * this.columns;
    if (next >= this.cellCount) return;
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
    this.exhausted=!backward&&position>=this.cellCount;
    this.caret=Math.max(0,Math.min(this.cellCount-1,position));this.anchor=this.caret;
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
        if (!wrapped) position = (Math.floor(position / this.columns) + 1) * this.columns;
        if (position >= this.cellCount) throw new Error('Not enough rows. Nothing changed.');
        wrapped = false;
      } else {
        if (!Object.hasOwn(this.glyphs, char)) throw new Error('Unsupported character. Nothing changed.');
        if (position >= this.cellCount) throw new Error('Not enough cells. Nothing changed.');
        next[position++] = this.glyphs[char];
        wrapped = position % this.columns === 0;
      }
    }
    if(next.some((value,index)=>value!==this.cells[index])){this.remember();this.cells=next;this.revision++;}
    this.exhausted=position>=this.cellCount;
    this.caret = Math.min(position,this.cellCount-1);
    this.anchor=this.caret;
  }
  erase(backward = false) {
    // Past the end the logical caret is one beyond the last visible bit.
    // Capture that state for Undo before reopening the bit for replacement.
    if(this.exhausted&&!backward)return;
    this.fill('Blank');
    if(this.exhausted){this.select(this.caret);return;}
    if(this.indices().length===1)this.advance(backward);
  }
  clear() {
    if(this.cells.some(value=>value!=='Blank')){this.remember();this.cells.fill('Blank');this.revision++;}
  }
  paint(value) {
    if(!COLOR_VALUES.includes(value) || this.caret>=this.cellCount) throw new Error('Select a valid bit and color.');
    this.fill(value);
  }
  fill(value) {
    const indices=this.indices();if(indices.every(index=>this.cells[index]===value)) return;
    this.remember();for(const index of indices) this.cells[index]=value;this.revision++;
  }
  align(axis,alignment) {
    if(!['horizontal','vertical'].includes(axis) || !['start','center','end'].includes(alignment)) throw new Error('Invalid alignment.');
    const occupied=this.cells.flatMap((value,index)=>value==='Blank'?[]:[{value,row:Math.floor(index/this.columns),column:index%this.columns}]);
    if(!occupied.length) { this.caret=0;this.anchor=0; return; }
    const minRow=Math.min(...occupied.map(bit=>bit.row)),maxRow=Math.max(...occupied.map(bit=>bit.row));
    const minColumn=Math.min(...occupied.map(bit=>bit.column)),maxColumn=Math.max(...occupied.map(bit=>bit.column));
    const offset=(size,extent)=>alignment==='start'?0:alignment==='center'?Math.floor((size-extent)/2):size-extent;
    const targetRow=axis==='vertical'?offset(this.rows,maxRow-minRow+1):minRow;
    const targetColumn=axis==='horizontal'?offset(this.columns,maxColumn-minColumn+1):minColumn;
    const next=Array(this.cellCount).fill('Blank');
    for(const bit of occupied) next[(bit.row-minRow+targetRow)*this.columns+bit.column-minColumn+targetColumn]=bit.value;
    if(next.some((value,index)=>value!==this.cells[index])) {this.remember();this.cells=next;this.revision++;}
    this.caret=0;
    this.anchor=0;
  }
  alignRows(alignment) {
    if(!['start','center','end'].includes(alignment)) throw new Error('Invalid alignment.');
    const firstRow=Math.floor(Math.min(this.anchor,this.caret,this.cellCount-1)/this.columns);
    const lastRow=Math.floor(Math.min(Math.max(this.anchor,this.caret),this.cellCount-1)/this.columns);
    const next=[...this.cells];
    for(let row=firstRow;row<=lastRow;row++){
      const start=row*this.columns,source=this.cells.slice(start,start+this.columns);
      const first=source.findIndex(value=>value!=='Blank');
      if(first<0)continue;
      const last=source.findLastIndex(value=>value!=='Blank'),space=this.columns-(last-first+1);
      const target=alignment==='start'?0:alignment==='center'?Math.floor(space/2):space;
      if(first===target)continue;
      next.fill('Blank',start,start+this.columns);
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
  // Only this exact edit carries a Saved Board identity. Undo back to
  // identical pixels is a new revision and requires a fresh review.
  get savedBoardSource(){return this.saved?.revision===this.revision?this.saved.source:null;}
  load(message,values,source=null) {
    this.replaceCells(validateMessage(message,values,this.product));
    this.saved=source?{source,revision:this.revision}:null;
    this.caret=this.anchor=0;this.exhausted=false;
  }
  replaceCells(cells) {
    if(!Array.isArray(cells)||cells.length!==this.cellCount)throw new Error('Invalid draft size.');
    if(cells.some((value,index)=>value!==this.cells[index])) {this.remember();this.cells=[...cells];this.revision++;}
  }
  message() {
    return { version: 1, rows: this.rows, columns: this.columns,
      bits: Array.from({ length: this.rows }, (_, row) => this.cells.slice(row * this.columns, (row + 1) * this.columns)) };
  }
}
