// Logical board DOM painting only; workspace custom-element registration lives
// in index.js so isolated renderer tests/probes do not construct an application.
import {ROWS,COLUMNS,NOTE_ROWS,NOTE_COLUMNS,COLOR_VALUES} from './editor.js';
import {specialBitValue} from './special-bit.js';
const COLORS=new Set(COLOR_VALUES.filter(value=>value!=='Blank'));

export function renderBoard(element, cells, display, caret = -1, selection=[], source='Last observed board',variant=element.getRootNode?.().host?.specialBit||'Heart') {
  if(element.hasAttribute?.('data-note-preview-frame'))element.removeAttribute('data-note-preview-frame');
  if(element.getAttribute('data-flagship-preview')!=='')element.setAttribute('data-flagship-preview','');
  return paintFrame(element,cells,display,caret,selection,source,variant,ROWS,COLUMNS);
}

export function renderNotePreview(element,cells,display,source='Note preview',caret=-1,selection=[]) {
  element.removeAttribute('data-flagship-preview');
  element.setAttribute('data-note-preview-frame','');
  return paintFrame(element,cells,display,caret,selection,source,'Heart',NOTE_ROWS,NOTE_COLUMNS);
}

export const isNoteFrame=frame=>frame?.rows===NOTE_ROWS&&frame.columns===NOTE_COLUMNS;

export function renderStoredBoardPreview(element,frame,display,label,flagshipRenderer=renderBoard) {
  const cells=frame.bits.flat();
  return isNoteFrame(frame)
    ? renderNotePreview(element,cells,display,label)
    : flagshipRenderer(element,cells,display,-1,[],label);
}

function paintFrame(element,cells,display,caret,selection,source,variant,rows,columns) {
  display={...display,Degree:variant==='Heart'?'♥':'°',Heart:variant==='Heart'?'♥':'°'};
  const selected=new Set(selection);
  // Only explicit visual owners retain cells; other editors keep replacement ownership.
  const children=element.dataset?.retainBoardCells==='true'?Array.from(element.children):[];
  const reuse=children.length>=cells.length&&children.slice(0,cells.length).every(cell=>cell.className==='cell'||cell.className.startsWith('cell '));
  if(reuse)for(const decoration of children.slice(cells.length))decoration.remove();
  const painted=cells.map((value,index) => {
    const cell = reuse?children[index]:document.createElement('span');
    const className = 'cell' + (index === Math.min(rows*columns-1,caret) ? ' active' : '') + (selected.has(index)&&selection.length>1?' selected':'');
    if(cell.className!==className)cell.className=className;
    const resolved=specialBitValue(value,variant);
    const text=display[resolved]||'';
    if(cell.textContent!==text)cell.textContent=text;
    if (COLORS.has(resolved)||resolved==='Heart') {if(cell.dataset.color!==resolved)cell.dataset.color=resolved;}
    else if(cell.dataset.color!==undefined)delete cell.dataset.color;
    return cell;
  });
  if(!reuse)element.replaceChildren(...painted);
  if (caret < 0) {
    const label=source + '. ' + Array.from({length:rows},(_,r) => cells.slice(r*columns,(r+1)*columns).map(v => display[v] || (COLORS.has(v)?` ${v} `:' ')).join('')).join('. ');
    if(element.getAttribute('aria-label')!==label)element.setAttribute('aria-label',label);
  }
}
