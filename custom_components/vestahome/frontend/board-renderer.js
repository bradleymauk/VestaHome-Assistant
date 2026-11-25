// Logical board DOM painting only; workspace custom-element registration lives
// in index.js so isolated renderer tests/probes do not construct an application.
import {ROWS,COLUMNS,CELL_COUNT,COLOR_VALUES} from './editor.js';
import {specialBitValue} from './special-bit.js';
const COLORS=new Set(COLOR_VALUES.filter(value=>value!=='Blank'));

export function renderBoard(element, cells, display, caret = -1, selection=[], source='Last observed board',variant=element.getRootNode?.().host?.specialBit||'Heart') {
  if(element.getAttribute('data-flagship-preview')!=='')element.setAttribute('data-flagship-preview','');
  display={...display,Degree:variant==='Heart'?'♥':'°',Heart:variant==='Heart'?'♥':'°'};
  const selected=new Set(selection);
  // Only explicit visual owners retain cells; other editors keep replacement ownership.
  const children=element.dataset?.retainBoardCells==='true'?Array.from(element.children):[];
  const reuse=children.length>=cells.length&&children.slice(0,cells.length).every(cell=>cell.className==='cell'||cell.className.startsWith('cell '));
  if(reuse)for(const decoration of children.slice(cells.length))decoration.remove();
  const painted=cells.map((value,index) => {
    const cell = reuse?children[index]:document.createElement('span');
    const className = 'cell' + (index === Math.min(CELL_COUNT-1,caret) ? ' active' : '') + (selected.has(index)&&selection.length>1?' selected':'');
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
    const label=source + '. ' + Array.from({length:ROWS},(_,r) => cells.slice(r*COLUMNS,(r+1)*COLUMNS).map(v => display[v] || (COLORS.has(v)?` ${v} `:' ')).join('')).join('. ');
    if(element.getAttribute('aria-label')!==label)element.setAttribute('aria-label',label);
  }
}
