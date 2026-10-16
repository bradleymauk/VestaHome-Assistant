// Logical cells only. The authenticated backend supplies the character vocabulary.
export const ROWS = 6;
export const COLUMNS = 22;
export const CELL_COUNT = ROWS * COLUMNS;
export const COLOR_VALUES = Object.freeze(['Red','Orange','Yellow','Green','Blue','Violet','White','Black','Blank']);
export const TRANSITIONS = Object.freeze([
  {value:'column',name:'Wave',description:'Smooth left-to-right, one step at a time.'},
  {value:'reverse-column',name:'Drift',description:'Smooth right-to-left, one step at a time.'},
  {value:'edges-to-center',name:'Curtain',description:'Smooth outside-in as columns meet at the center.'},
  {value:'row',name:'Row',description:'Reveal the message one row step at a time.'},
  {value:'diagonal',name:'Diagonal',description:'Reveal the message diagonally.'},
  {value:'random',name:'Random',description:'Reveal bits in a randomized order.'},
].map(item=>Object.freeze(item)));

// Match Windows' static 6x11 ordering illustrations, not motor timing or frames.
export function transitionIntensity(strategy,row,column) {
  const fade=(position,length)=>.16+.84*(1-position/Math.max(1,length-1));
  switch(strategy) {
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

export async function writeCopy(text, clipboard, secure) {
  if (!secure || typeof clipboard?.writeText !== 'function') return false;
  try { await clipboard.writeText(text); return true; } catch { return false; }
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
    this.revision = 0;
    this.undoStack = [];
    this.redoStack = [];
  }
  snapshot() { return { cells: [...this.cells], caret: this.caret }; }
  remember() {
    this.undoStack.push(this.snapshot());
    if (this.undoStack.length > 50) this.undoStack.shift();
    this.redoStack.length = 0;
  }
  select(index) {
    if (!Number.isInteger(index) || index < 0 || index >= CELL_COUNT) throw new Error('Invalid cell.');
    this.caret = index;
  }
  move(delta) { this.caret = Math.max(0, Math.min(CELL_COUNT - 1, this.caret + delta)); }
  nextRow() {
    const next = (Math.floor(this.caret / COLUMNS) + 1) * COLUMNS;
    if (next >= CELL_COUNT) throw new Error('No more rows.');
    this.caret = next;
  }
  write(text) {
    if (typeof text !== 'string' || text.length > 4096) throw new Error('Input is too large.');
    if (!text) return;
    const next = [...this.cells];
    let position = this.caret;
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
    this.remember();
    this.cells = next;
    this.caret = position;
    this.revision++;
  }
  erase(backward = false) {
    this.remember();
    if (backward) this.caret = Math.max(0, this.caret - 1);
    if (this.caret < CELL_COUNT) this.cells[this.caret] = 'Blank';
    this.revision++;
  }
  paint(value) {
    if(!COLOR_VALUES.includes(value) || this.caret>=CELL_COUNT) throw new Error('Select a valid bit and color.');
    if(this.cells[this.caret]===value) return;
    this.remember(); this.cells[this.caret]=value; this.revision++;
  }
  align(axis,alignment) {
    if(!['horizontal','vertical'].includes(axis) || !['start','center','end'].includes(alignment)) throw new Error('Invalid alignment.');
    const occupied=this.cells.flatMap((value,index)=>value==='Blank'?[]:[{value,row:Math.floor(index/COLUMNS),column:index%COLUMNS}]);
    if(!occupied.length) { this.caret=0; return; }
    const minRow=Math.min(...occupied.map(bit=>bit.row)),maxRow=Math.max(...occupied.map(bit=>bit.row));
    const minColumn=Math.min(...occupied.map(bit=>bit.column)),maxColumn=Math.max(...occupied.map(bit=>bit.column));
    const offset=(size,extent)=>alignment==='start'?0:alignment==='center'?Math.floor((size-extent)/2):size-extent;
    const targetRow=axis==='vertical'?offset(ROWS,maxRow-minRow+1):minRow;
    const targetColumn=axis==='horizontal'?offset(COLUMNS,maxColumn-minColumn+1):minColumn;
    const next=Array(CELL_COUNT).fill('Blank');
    for(const bit of occupied) next[(bit.row-minRow+targetRow)*COLUMNS+bit.column-minColumn+targetColumn]=bit.value;
    if(next.some((value,index)=>value!==this.cells[index])) {this.remember();this.cells=next;this.revision++;}
    this.caret=0;
  }
  history(redo = false) {
    const from = redo ? this.redoStack : this.undoStack;
    const to = redo ? this.undoStack : this.redoStack;
    if (!from.length) return;
    to.push(this.snapshot());
    const state = from.pop();
    this.cells = state.cells;
    this.caret = state.caret;
    this.revision++;
  }
  message() {
    return { version: 1, rows: ROWS, columns: COLUMNS,
      bits: Array.from({ length: ROWS }, (_, row) => this.cells.slice(row * COLUMNS, (row + 1) * COLUMNS)) };
  }
}
