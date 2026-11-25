// Semantic action families mirror WPF; component geometry stays with its owner.
export const BUTTON_FAMILIES=Object.freeze(['Primary','Secondary','Destructive','Link','Icon','SegmentedChoice','Tile']);
export function buttonFamily(button,family){
  if(!BUTTON_FAMILIES.includes(family))throw new TypeError('Unknown button family.');
  button.dataset.buttonFamily=family;
  return button;
}
export const buttonFamilyStyles=`
  button{border:1px solid var(--divider-color);background:var(--vh-surface-action);color:var(--vh-text-primary);}
  :host button.primary,:host button[data-button-family="Primary"]{border-color:var(--vh-accent-color);background:var(--vh-accent-color);color:var(--vh-text-on-accent);}
  button[data-button-family="Secondary"]{background:var(--vh-surface-action);color:var(--vh-text-primary);}
  :host .settings-board-actions button[data-button-family="Secondary"]{background:var(--vh-surface-action);color:var(--vh-text-primary);}
  :host .settings-board-actions button[data-button-family="Secondary"]:not(:disabled):hover{border-color:var(--vh-text-accent);}
  button.danger,button.delete-button,button[data-button-family="Destructive"]{border-color:var(--vh-text-error);background:var(--vh-text-error);color:var(--vh-text-on-accent);}
  button.link,button.settings-footer-link,button[data-button-family="Link"]{background:transparent;border-color:transparent;color:var(--vh-text-accent);}
  :where(button:has(>svg),button[data-button-family="Icon"]){padding:6px;}
  .publish-mode>button,.sharing-tabs>button,.guide-tabs>button,.manage-tabs>button,button[data-button-family="SegmentedChoice"]{color:var(--vh-text-secondary);}
  .publish-mode>button[aria-pressed="true"],.sharing-tabs>button[aria-selected="true"],.guide-tabs>button[aria-selected="true"],.manage-tabs>button[aria-selected="true"],button[data-button-family="SegmentedChoice"][aria-pressed="true"]{border-color:var(--vh-text-accent);color:var(--vh-text-primary);}
  .board-setup-options>button,button[data-button-family="Tile"]{background:var(--vh-surface-card);border-color:var(--vh-text-accent);color:var(--vh-text-primary);}
  button:is(:focus,:focus-visible){outline:2px solid var(--vh-accent-color);outline-offset:-2px;border-color:var(--vh-accent-color);}
  button::-moz-focus-inner{border:0;}
  button:disabled{cursor:not-allowed;opacity:.45;}
  button:not(:disabled):hover{border-color:var(--vh-text-accent);}
  button:not(:disabled):active{outline-color:var(--vh-accent-color);}
  :host button.delete-button>svg{color:var(--vh-text-primary);}
  :host .settings-category-actions button[data-inline-cancel]{background:var(--vh-surface-window);border:1px solid var(--vh-surface-action);color:var(--vh-text-primary);}
  :host .settings-board-card[data-selected="true"] :is(.edit-button,.settings-board-default),:host .settings-category-row:focus-within .edit-button,:host .saved-board-row:has([data-item][aria-pressed="true"]) :is([data-saved-action="edit"],[data-deleted-action="restore"]){border-color:var(--vh-text-accent);background:var(--vh-surface-window);}
  :host .settings-board-actions button.settings-board-test[data-button-family="Secondary"]{border-color:var(--vh-text-secondary);background:var(--vh-surface-window);}
  :host .settings-board-actions button.settings-board-test:not(:disabled):hover{border-color:var(--vh-text-accent);}
  :host :is(.record-row,.saved-board-row,.settings-board-card,.schedule-select):is([data-selected="true"],[aria-selected="true"],:has(>[data-record-list-selection]>[data-record-list-choice]:is([aria-pressed="true"],[aria-selected="true"]))) :is(button[data-button-family="Secondary"],button[data-deleted-action="restore"],button[data-record-restore]){border-color:var(--vh-text-accent);background:var(--vh-surface-window);}
  :host .schedule-row:has(>.schedule-select[aria-selected="true"]) button[data-button-family="Secondary"]{border-color:var(--vh-text-accent);background:var(--vh-surface-window);}
  :host .settings-category-actions button[data-inline-cancel]{border-color:var(--vh-text-accent);}
  .board-details-fields .board-detail-field>button[data-setup-discover][data-button-family="Icon"]{background:var(--vh-accent-color);border-color:var(--vh-text-accent);color:var(--vh-text-on-accent);}
  .dialog-titlebar .board-hardware-id{margin-inline-start:auto;max-width:45%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--vh-text-secondary);font-size:12px;}
  .settings-board-editor>.board-editor-actions,.board-connection-dialog>footer{display:flex;flex-wrap:wrap;align-items:center;justify-content:flex-end;gap:var(--vh-action-gap);height:auto;max-height:none;overflow:visible;}
  .board-action-feedback{flex:1 1 220px;min-width:0;margin:0;overflow-wrap:anywhere;}
  .board-editor-actions>button:first-of-type{margin-inline-start:auto;}
  @media(max-width:520px){.dialog-titlebar .board-hardware-id{max-width:35%;}.board-action-feedback{flex-basis:100%;}}
`;
