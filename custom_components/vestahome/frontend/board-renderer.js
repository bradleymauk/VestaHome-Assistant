// Logical board DOM painting only; workspace custom-element registration lives
// in index.js so isolated renderer tests/probes do not construct an application.
import {ROWS,COLUMNS,CELL_COUNT,COLOR_VALUES} from './editor.js';
import {specialBitValue} from './special-bit.js';
const COLORS=new Set(COLOR_VALUES.filter(value=>value!=='Blank'));

export function renderBoard(element, cells, display, caret = -1, selection=[], source='Last observed board',variant=element.getRootNode?.().host?.specialBit||'Heart') {
  element.setAttribute('data-flagship-preview','');
  display={...display,Degree:variant==='Heart'?'♥':'°',Heart:variant==='Heart'?'♥':'°'};
  const selected=new Set(selection);
  element.replaceChildren(...cells.map((value,index) => {
    const cell = document.createElement('span');
    cell.className = 'cell' + (index === Math.min(CELL_COUNT-1,caret) ? ' active' : '') + (selected.has(index)&&selection.length>1?' selected':'');
    cell.textContent = display[specialBitValue(value,variant)] || '';
    const resolved=specialBitValue(value,variant);
    if (COLORS.has(resolved)||resolved==='Heart') cell.dataset.color = resolved;
    return cell;
  }));
  if (caret < 0) element.setAttribute('aria-label', source + '. ' + Array.from({length:ROWS},(_,r) => cells.slice(r*COLUMNS,(r+1)*COLUMNS).map(v => display[v] || (COLORS.has(v)?` ${v} `:' ')).join('')).join('. '));
}
