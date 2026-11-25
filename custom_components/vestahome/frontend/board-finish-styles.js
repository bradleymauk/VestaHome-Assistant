// Blank and letter faces share the board finish. Only editing/teaching surfaces
// outline cells; rendered content must not invent a gray blank character.
export const boardFinishStyles=`
  :host([preview-style]),[data-preview-style]{--vh-bit-surface:#000;--vh-bit-white-surface:#fff;}
  :host .board,.board[data-finish="Black"],:host .board[data-finish="Black"]{background:#000;}
  :host .cell,:host .board[data-finish="Black"] .cell{background:#000;border:0;box-shadow:none;}
  :host([finish="White"]) .board:not([data-finish]),:host .board[data-finish="White"]{background:#fff;}
  :host([finish="White"]) .cell,:host .board[data-finish="White"] .cell{background:#fff;}
  :host .cell[data-finish="Black"]{background:#000;color:#f3f1e9;}
  :host .cell[data-finish="White"]{background:#fff;color:#222526;}
  :host .edit>.board .cell,:host .playground-guide .cell{box-shadow:inset 0 0 0 1px #303234;}
  :host([finish="White"]) .edit>.board .cell,:host .edit>.board[data-finish="White"] .cell,:host .playground-guide .cell[data-finish="White"]{box-shadow:inset 0 0 0 1px #d0d2d4;}
  :host .edit>.board .cell.active{box-shadow:inset 0 0 0 2px var(--vh-text-accent);}
`;
