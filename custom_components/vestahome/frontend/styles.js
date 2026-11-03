import {boardDetailsStyles} from './board-details-editor.js';
import {fieldValidationStyles} from './field-validation.js';
import {textThemeStyles} from './text-theme.js';
import {buttonFamilyStyles} from './button-families.js';
import {tabThemeStyles} from './tab-theme.js';

export const styles = `
  .rotation-categories{display:grid;gap:4px}.rotation-categories>button{text-align:left;min-width:0;overflow-wrap:anywhere}.rotation-categories>button[aria-pressed="true"]{border-color:var(--vh-text-accent)}.category-sidebar select[aria-label="Saved rotations"]{width:100%;min-width:0;margin-block:8px}.category-sidebar details>input{box-sizing:border-box;width:100%;min-width:0}.category-sidebar details>button{max-width:100%;margin-top:8px}
  .rotation-publication{display:flex;justify-content:flex-end;align-items:end;gap:16px;margin-top:12px}.rotation-publication .publish-mode{display:flex;gap:8px}.rotation-publication small{display:block;margin-top:4px}
  .rotation-carousel{display:flex;gap:8px;overflow-x:scroll;min-height:156px;padding:8px;background:var(--secondary-background-color);border-radius:8px}
  .rotation-carousel>button{flex:0 0 218px;min-width:0;background:var(--card-background-color);padding:8px;display:grid;gap:8px;align-content:start}
  .rotation-carousel>button>.board{width:200px;min-width:200px;box-sizing:border-box;aspect-ratio:22/6;gap:1px;padding:3px;pointer-events:none}.rotation-carousel .cell{font-size:6px}
  .rotation-actions{display:flex;align-items:end;justify-content:flex-end;gap:8px;flex-wrap:wrap;margin-top:12px}.rotation-actions label{flex:1;min-width:100px}
  .rotation-actions input,.rotation-actions select{width:100%}
  .durable-library.desktop-library [data-library-content]:has(>[data-rotation-editor]:not([hidden])){display:grid;grid-template-rows:156px auto auto auto;align-content:start;overflow-y:auto;min-height:0;gap:8px;padding-right:8px}
  .durable-library [data-rotation-editor]{grid-row:4;grid-column:1;min-width:0}
  .durable-library [data-rotation-editor]>[data-transition]{display:grid;grid-template-columns:2fr 1fr 1fr;gap:8px;margin-top:12px}
  .durable-library [data-rotation-editor]>[data-transition] label{display:grid;gap:4px;margin:0;min-width:0}
  .connected-computers{display:grid;gap:16px;min-width:0;}
  .connected-computers :is(h3,h4,p){margin:0;overflow-wrap:anywhere;}
  .connected-computers :is(h3,h4){color:var(--vh-text-primary);}
  .connected-computers .connected-section-heading{background:transparent;padding:0;}
  .connected-computers :is(.connected-section-heading,.connected-group-heading){display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;}
  .connected-section-heading>span,.connected-computers small{color:var(--vh-text-secondary);font-size:12px;}
  .connected-section-heading>span{margin-inline-end:16px;}
  .settings-panel .settings-page-header>.connected-section-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:0 25px 16px;padding:0;background:transparent;}
  .settings-page-header>.connected-section-heading h3{margin:0;}
  .connected-group{border:1px solid var(--divider-color);border-radius:8px;overflow:hidden;}
  .connected-group-heading{padding:12px 16px;background:var(--vh-surface-card);}
  .connected-role{display:inline-block;border:1px solid var(--divider-color);border-radius:12px;padding:3px 10px;font-size:12px;white-space:nowrap;}
  .connected-computer-summary{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:12px 16px;border-top:1px solid var(--divider-color);}
  .connected-computer-summary>div{display:grid;gap:4px;min-width:0;overflow-wrap:anywhere;}
  .connected-computer-summary>button{flex:none;}
  .connected-computer-detail{display:grid;gap:16px;min-width:0;}
  .connected-detail-block{display:flex;align-items:center;flex-wrap:wrap;gap:12px;border:1px solid var(--divider-color);border-radius:8px;padding:16px;min-width:0;}
  .connected-detail-block>:is(h4,p,ul){flex-basis:100%;}
  .connected-detail-block .validated-field{margin:0;min-width:0;flex:1 1 220px;}
  .connected-detail-block select{box-sizing:border-box;width:100%;}
  .connected-computers details{overflow-wrap:anywhere;}.connected-computers details>p{margin-top:12px;}
  .connected-back{justify-self:start;}.connected-access-hold{display:grid;gap:12px;border:1px solid var(--vh-text-warning);border-radius:8px;padding:16px;}
  @media(max-width:520px){.connected-computer-summary{gap:8px;padding:12px;}.connected-detail-block{padding:12px;}.connected-detail-block>button{flex:1 1 auto;}}
  .settings-panel :is(.connected-group,.connected-detail-block,.connected-access-hold){background:var(--vh-surface-inset);}
  .settings-panel .connected-group{margin-inline:48px;}
  .settings-panel .connected-computer-detail{margin-inline:48px;}
  .settings-panel .connected-computer-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;background:transparent;padding:0;margin:0 25px 16px;}
  .settings-panel .connected-computer-heading h3{margin:0;color:var(--vestahome-accent);}
  .settings-panel .connected-version{color:var(--vh-text-secondary);}
  .settings-panel .connected-group-heading{background:transparent;}
  .settings-panel .connected-computer-summary{padding-inline-start:48px;}
  .connected-user-identity{display:flex;align-items:center;gap:12px;min-width:0;color:var(--vh-text-primary);font-weight:600;overflow-wrap:anywhere;}
  .connected-user-identity>.author-badge{flex:none;}
  .connected-user-identity>h4{margin:0;font-size:inherit;color:var(--vh-text-primary);}
  .connected-profile-header{display:grid;grid-template-columns:36px minmax(0,1fr) 36px;align-items:center;gap:12px;margin:0 25px 16px;}
  .connected-profile-header>.connected-user-identity{justify-self:center;text-align:center;}
  .connected-profile-header>.connected-back{box-sizing:border-box;width:36px;min-width:36px;height:36px;min-height:36px;padding:6px;display:grid;place-items:center;}
  .connected-back>svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;}
  .settings-panel .connected-computers details>p{margin:12px 24px 0;color:var(--vh-text-secondary);}
  .settings-panel .connected-role-guide>p+p{margin-top:24px;}
  .settings-panel .connected-role-guide strong{color:var(--vh-text-primary);}
  .connected-role-review{margin-inline:24px;}
  .connected-access-review{--connected-review-inset:48px;}
  .connected-review-identities{display:grid;grid-template-columns:auto minmax(0,1fr);gap:12px 24px;margin:16px var(--connected-review-inset);}
  .connected-access-review>.connected-primary-user{margin-inline:var(--connected-review-inset);}
  .connected-primary-user>select{width:100%;box-sizing:border-box;}
  .connected-review-identities>:is(dt,dd){margin:0;overflow-wrap:anywhere;}
  .connected-role-review>ul{margin-inline-start:24px;padding-inline-start:20px;}
  .connected-new-role{color:var(--vh-text-accent);font-size:20px;font-weight:700;}
  .settings-panel .connected-computers summary{cursor:pointer;}
  .settings-panel .connected-computers summary::marker{color:var(--vh-text-accent);}
  select:not([multiple]){appearance:none;background-image:linear-gradient(45deg,transparent 40%,var(--vh-text-accent) 40% 60%,transparent 60%),linear-gradient(135deg,transparent 40%,var(--vh-text-accent) 40% 60%,transparent 60%);background-repeat:no-repeat;background-position:right 18px center,right 12px center;background-size:6px 6px;padding-inline-end:36px;}
  .settings-panel .connected-detail-block>:is(p,ul){box-sizing:border-box;padding-inline-start:24px;color:var(--vh-text-secondary);}
  .settings-panel .connected-detail-block>ul{padding-inline-start:48px;color:var(--vh-text-primary);}
  .settings-panel .connected-detail-block>:is(.connected-role-controls,.connected-link-controls){margin-inline-start:24px;width:calc(100% - 24px);}
  .connected-role-controls,.connected-link-controls{display:grid;align-items:end;gap:12px;width:100%;min-width:0;}
  .connected-role-controls{grid-template-columns:minmax(0,1fr) auto;}
  .connected-role-controls>.validated-field{max-width:320px;}
  .connected-link-controls{grid-template-columns:minmax(140px,1fr) auto auto;}
  .connected-link-controls>button:last-child{grid-column:-2/-1;}
  .settings-panel :is(.connected-role-controls,.connected-link-controls)>.validated-field{margin:0;min-width:0;}
  .settings-panel :is(.connected-role-controls,.connected-link-controls) select{width:100%;max-width:none;height:44px;}
  .connected-role-controls>button,.connected-link-controls>button{height:44px;white-space:nowrap;}
  .connected-access-actions{display:flex;justify-content:flex-end;width:100%;}
  @media(max-width:640px){.connected-link-controls{grid-template-columns:repeat(2,minmax(0,1fr));}.connected-link-controls>.validated-field{grid-column:1/-1;}.connected-link-controls>button{white-space:normal;}.connected-role-controls{grid-template-columns:minmax(0,1fr) auto;}.connected-profile-header{margin-inline:12px;}.settings-panel .connected-computer-summary{padding-inline-start:36px;}}
  .board-identity-columns{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;align-items:start;}
  .board-identity-columns>label{min-width:0;position:relative;}.board-monitoring-row{display:flex;gap:24px;flex-wrap:wrap;}
  .inline-check,.board-monitoring-row>label{display:flex!important;align-items:center;gap:8px;}.inline-check input[type=checkbox],.board-monitoring-row input[type=checkbox]{width:16px!important;min-height:16px;margin:0!important;}
  .board-identity-columns [data-setup-discover]{position:absolute;right:0;top:0;padding:4px;min-width:28px;min-height:28px;}.board-identity-columns [data-setup-discover] svg{width:20px;height:20px;fill:none;stroke:var(--vh-text-accent);stroke-width:1.7;}
  .sharing-tabs{display:flex;gap:16px;border-bottom:1px solid var(--divider-color);margin:16px 0;}.computer-row{border-top:1px solid var(--divider-color);padding:16px 0;}.computer-row h4{margin:0;}.computer-row>label{display:inline-flex;gap:8px;align-items:center;margin:8px 24px 12px 0;}.computer-row>button{margin-right:8px;}.main-author-badge{margin-left:auto;}.configuration-import-error{width:min(520px,calc(100vw - 48px));}.configuration-import-error>p{white-space:normal;}
  .author-badge{display:inline-flex;align-items:center;justify-content:center;flex:none;width:28px;height:28px;border-radius:50%;background:var(--vh-text-accent);color:var(--vh-text-on-accent);font-weight:600;font-size:14px;line-height:1;box-sizing:border-box;vertical-align:middle;}
  .author-badge.author-unknown{background:color-mix(in srgb,var(--vh-text-accent) 18%,var(--card-background-color));color:var(--vh-text-primary);border:1px solid color-mix(in srgb,var(--vh-text-accent) 55%,transparent);}
  .author-preview{position:absolute;right:-38px;bottom:0;}.library-inline-board-preview,.schedule-inline-preview,.history-panel [data-preview]{position:relative;}.profile-fixed{display:flex;justify-content:center;align-items:center;gap:12px;padding:22px 0;margin:0 0 16px;border-block:1px solid var(--divider-color);font-size:30px;}.profile-fixed .author-badge{width:36px;height:36px;font-size:20px;}
  .saved-author-metadata{display:grid!important;grid-template-columns:28px minmax(0,1fr);column-gap:15px;align-items:center;}.saved-author-metadata>.author-badge{grid-column:1;grid-row:1 / span 2;margin:3px 0;}.saved-author-metadata>.saved-board-name,.saved-author-metadata>time{grid-column:2;}.saved-author-metadata>time{margin-left:10px;}.history-label>time{margin-left:10px;}.history-select>.author-badge{margin:3px 15px 3px 0;}.schedule-select>.author-badge{grid-column:1;grid-row:1 / span 2;margin:3px 15px 3px 0;}.schedule-repeat{margin-left:20px;}
  .profile-setting>[data-profile-display],.profile-setting>[data-profile-editor]{display:flex;align-items:center;gap:8px;margin-top:8px;}.profile-setting [hidden]{display:none;}.profile-setting input{max-width:300px;min-width:0;}.profile-dialog{width:min(440px,calc(100vw - 48px));}.profile-dialog>input{box-sizing:border-box;width:100%;}.profile-dialog>p{white-space:normal;}
  :host{--vh-action-height:44px;--vh-action-gap:8px;--vh-action-feedback-gap:16px;--vh-action-section-gap:16px;}
  dialog footer{box-sizing:border-box;display:flex;align-items:center;justify-content:flex-end;gap:var(--vh-action-gap);height:var(--vh-action-height);min-height:var(--vh-action-height);max-height:var(--vh-action-height);flex:none;flex-wrap:nowrap;overflow:auto;margin:var(--vh-action-section-gap) 0 0;}
  dialog footer button{box-sizing:border-box;height:var(--vh-action-height);min-height:var(--vh-action-height);max-height:var(--vh-action-height);flex-shrink:0;}
  :host { --inline-board-preview-width:640px;display:block; color:var(--vh-text-primary); font:14px/1.5 var(--paper-font-body1_-_font-family,Roboto,system-ui,sans-serif); }
  /* WPF neutral palette, scoped to this product; HA blue owns accent states. */
  :host{--divider-color:#30353a;--primary-background-color:#111315;--secondary-background-color:#171a1d;--card-background-color:#1b1e21;--app-header-background-color:#111315;--vh-surface-window:#111315;--vh-surface-card:#1b1e21;--vh-surface-inset:#262a2e;--vh-surface-action:#3a3f44;--vh-surface-selected:var(--vh-surface-action);background:var(--vh-surface-window);color-scheme:dark;}
  :host{--vh-bit-red:#d8292f;--vh-bit-orange:#ee7722;--vh-bit-yellow:#f9cb24;--vh-bit-green:#258c4b;--vh-bit-blue:#2267b2;--vh-bit-violet:#794098;--vh-bit-white:#f5f3ec;--vh-bit-black:#151617;}
  :host([hidden]) { display:none; }
  :host([workspace]) { height:100%; overflow:auto; }
  * { box-sizing:border-box; }
  header { display:flex; align-items:center; gap:12px; padding:16px 20px; background:var(--app-header-background-color,var(--card-background-color)); color:var(--vh-text-primary); }
  h1 { font-size:20px; font-weight:500; margin:0; } h2 { font-size:16px; font-weight:500; margin:0; }
  main { padding:20px; max-width:1100px; margin:auto; }
  .target,.heading,.foot,.actions { display:flex; flex-wrap:wrap; align-items:center; gap:12px; justify-content:space-between; }
  .target { margin-bottom:18px; } label { display:grid; gap:5px; color:var(--vh-text-secondary); font-size:13px; }
  .target label { max-width:100%; min-width:0; } [data-name],.notice { overflow-wrap:anywhere; min-width:0; max-width:100%; }
  select,button,a,input { font:inherit; min-height:44px; border-radius:8px; padding:8px 12px; }
  select,input { color:var(--vh-text-primary); background:var(--card-background-color); border:1px solid var(--divider-color); max-width:100%; }
  button,a { border:0; background:transparent; color:var(--vh-text-accent); display:inline-flex; align-items:center; justify-content:center; gap:8px; cursor:pointer; }
  button:disabled { opacity:.45; cursor:not-allowed; }
  :is(button,select,a,input):focus-visible { outline:2px solid var(--vh-text-accent); outline-offset:3px; }
  .primary { background:var(--vh-text-accent); color:var(--vh-text-on-accent); }
  dialog footer button:not(.primary):not(.delete-button),.history-actions button:not(.primary):not(.delete-button),.saved-board-actions button:not(.primary):not(.delete-button),.schedule-panel [data-schedule-mutation]:not(.delete-button) { border:1px solid var(--divider-color);background:var(--secondary-background-color,var(--card-background-color)); }
  button.delete-button,.durable-library button.delete-button,.library-context button.delete-button { min-width:36px;min-height:36px;padding:8px;border:1px solid var(--vh-text-error);background:var(--vh-text-error);color:var(--vh-text-on-accent); }
  button.delete-button svg { width:20px;height:20px;flex:none;fill:none;stroke:currentColor;stroke-width:1.7; }
  button.delete-button{height:var(--vh-action-height);}
  dialog footer button.delete-button[data-icon-only="true"]{width:46px;min-width:46px;max-width:46px;padding:4px;flex:0 0 46px;}
  dialog footer button.delete-button[data-icon-only="false"]{width:auto;max-width:none;flex:0 0 auto;white-space:nowrap;padding:8px 20px;}
  dialog button:hover:not(:disabled) { box-shadow:inset 0 0 0 1px currentColor; }
  .panel { padding:18px; border:1px solid var(--divider-color); border-radius:12px; background:var(--card-background-color); margin-bottom:18px; }
  .heading { margin-bottom:14px; } .muted { color:var(--vh-text-secondary); font-size:12px; } .accent { color:var(--vh-text-accent); font-size:12px; }
  .workspace-board { display:grid;grid-template-columns:54px minmax(0,1fr) 54px;gap:16px;align-items:center;container-type:inline-size; }
  /* Retain the old row footprint while centering a smaller board. The old
     board width is container minus its 54px rail/16px gap; its 6x22 cells have
     aspect 1.03, 9px housing padding and 2px gaps (60px across, 28px down). */
  .workspace-board::before { content:'';grid-column:1/3;grid-row:1;height:calc((100cqw - 70px - 60px) * 0.264783760 + 28px);pointer-events:none; }
  .workspace-board>.board,.workspace-board>.edit { min-width:0;grid-column:2;grid-row:1; }
  .workspace-board>.board-action-rail { grid-column:3;grid-row:1; }
  .live-heading select { max-width:320px; }
  .board-action-rail { display:flex;flex-direction:column;gap:8px;border-left:1px solid var(--divider-color);padding-left:8px;align-self:end; }
  .board-action-rail button { width:44px;height:44px;padding:10px;border:1px solid var(--divider-color);background:var(--secondary-background-color,var(--card-background-color)); }
  .board-action-rail svg { width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round; }
  .board { display:grid; grid-template-columns:repeat(22,minmax(0,1fr)); grid-template-rows:repeat(6,minmax(0,1fr)); gap:2px; padding:9px; border-radius:6px; background:#131516; container-type:inline-size; }
  .cell { aspect-ratio:1.03; min-width:0; display:grid; place-items:center; color:#f3f1e9; background:linear-gradient(#303233 49%,#252728 49%); font:500 clamp(10px,2.2cqw,20px)/1 ui-monospace,monospace; border-radius:1px; }
  :host([finish="White"]) .board { background:#d4d3cb; } :host([finish="White"]) .cell { color:#222526; background:linear-gradient(#f7f6f0 49%,#ecebe5 49%); }
  .cell[data-color="Red"] { background:var(--vh-bit-red)!important; } .cell[data-color="Orange"] { background:var(--vh-bit-orange)!important; } .cell[data-color="Yellow"] { background:var(--vh-bit-yellow)!important; } .cell[data-color="Green"] { background:var(--vh-bit-green)!important; } .cell[data-color="Blue"] { background:var(--vh-bit-blue)!important; } .cell[data-color="Violet"] { background:var(--vh-bit-violet)!important; } .cell[data-color="White"] { background:var(--vh-bit-white)!important; } .cell[data-color="Black"] { background:var(--vh-bit-black)!important; }
  [data-graphic-color="Red"]{--graphic-color:var(--vh-bit-red);}[data-graphic-color="Orange"]{--graphic-color:var(--vh-bit-orange);}[data-graphic-color="Yellow"]{--graphic-color:var(--vh-bit-yellow);}[data-graphic-color="Green"]{--graphic-color:var(--vh-bit-green);}[data-graphic-color="Blue"]{--graphic-color:var(--vh-bit-blue);}[data-graphic-color="Violet"]{--graphic-color:var(--vh-bit-violet);}[data-graphic-color="White"]{--graphic-color:var(--vh-bit-white);}[data-graphic-color="Black"]{--graphic-color:var(--vh-bit-black);}
  :host .graphic-color-options button:is(:hover,:focus-visible,[aria-pressed="true"]){border-color:var(--graphic-color);outline:2px solid var(--graphic-color);outline-offset:1px;}
  .cell[data-color="Heart"],:host([finish="White"]) .cell[data-color="Heart"] { color:#c83034; }
  .board[data-finish] .cell[data-color="Heart"] { color:#c83034; }
  .color-choices button[hidden]{display:none;}
  .active { box-shadow:inset 0 0 0 2px var(--vh-text-accent); }
  .selected { outline:2px solid var(--vh-text-accent);outline-offset:-2px; }
  .edit { position:relative; } .capture { position:absolute; inset:0; opacity:.01; width:100%; height:100%; resize:none; font-size:16px; cursor:text; }
  .edit:focus-within { outline:2px solid var(--vh-text-accent); outline-offset:3px; border-radius:6px; }
  .foot { margin-top:8px; } .actions { border-top:1px solid var(--divider-color); margin-top:16px; padding-top:16px; align-items:end; }
  .error { color:var(--vh-text-error); } .notice { min-height:24px; } ha-icon { width:20px; height:20px; }
  .sr-only { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; border:0; }
  [hidden] { display:none!important; } .card-shell { padding:18px; } a { text-decoration:none; }
  dialog { max-width:560px; width:calc(100% - 48px); border:1px solid var(--divider-color); border-radius:12px; padding:20px; color:var(--vh-text-primary); background:var(--card-background-color); }
  dialog::backdrop { background:rgb(0 0 0 / .6); }
  .dialog-titlebar{display:flex;align-items:center;justify-content:space-between;gap:16px;margin:0 0 12px;flex:none}.dialog-titlebar h2{margin:0;min-width:0}
  .dialog-titlebar [data-dialog-dismiss]{flex:none;width:36px;min-width:36px;height:36px;min-height:36px;padding:8px;border:1px solid var(--divider-color);background:var(--secondary-background-color,var(--card-background-color));color:var(--vh-text-primary)}
  .dialog-titlebar svg{width:20px;height:20px;stroke:currentColor;stroke-width:1.7;fill:none}
  dialog textarea { width:100%; min-height:140px; margin:8px 0; font:16px/1.4 ui-monospace,monospace; color:var(--vh-text-primary); background:var(--card-background-color); border:1px solid var(--divider-color); white-space:pre; }
  .color-picker { position:fixed; margin:0; width:300px; } .color-picker h2 { margin-bottom:10px; }
  .color-choices { display:grid; grid-template-columns:repeat(3,1fr);gap:4px; } .color-choices button { display:grid; gap:5px; padding:8px; color:var(--vh-text-primary); }
  .color-swatch { width:30px; height:30px; border:1px solid var(--divider-color); justify-self:center; }
  .command-bar { display:grid;grid-template-columns:104px 160px minmax(0,1fr) minmax(160px,.65fr) 54px;grid-template-rows:auto auto 52px 44px;gap:8px 16px;align-items:stretch; }
  .command-group { display:grid;grid-row:1/span 4;grid-template-rows:subgrid;min-width:0;gap:8px 0;border-left:1px solid var(--divider-color);padding-left:16px; }
  [data-alignment-group] { grid-column:2; } .transition-group { grid-column:3; } .publish-group { grid-column:4; }
  .command-group h3 { grid-row:1;margin:0;color:var(--vh-text-secondary);font-size:12px;font-weight:400; }
  .library-actions,.action-rail { grid-row:1/span 4;display:flex;flex-direction:column;justify-content:center;gap:8px;min-width:0; }
  .library-actions { grid-column:1; } .library-actions button { width:100%;background:var(--secondary-background-color,var(--card-background-color));border:1px solid var(--divider-color); }
  .action-rail { grid-column:5;border-left:1px solid var(--divider-color);padding-left:8px; }
  .action-rail :is(button,a) { width:44px;height:44px;min-height:44px;padding:10px;background:var(--secondary-background-color,var(--card-background-color));border:1px solid var(--divider-color);flex:none; }
  .action-rail svg { width:20px;height:20px;flex:none;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round; }
  .action-rail [aria-disabled="true"] { opacity:.45;cursor:not-allowed; }
  .transition-body { grid-row:2/span 3;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);grid-template-rows:subgrid;column-gap:12px;min-width:0; }
  .transition-type,.transition-controls { display:grid;grid-row:span 3;grid-template-rows:subgrid;min-width:0; }
  .transition-tuning,.transition-field { display:grid;grid-row:span 2;grid-template-rows:subgrid;min-width:0; }
  .transition-tuning { grid-template-columns:repeat(2,minmax(0,1fr));column-gap:12px; }
  [data-play]{width:100%;height:44px;min-width:0;}[data-play] svg{width:18px;height:18px;flex:none;fill:currentColor;}[data-play][data-preview-active="true"]{background:var(--vh-text-error);color:var(--vh-text-on-accent);}
  .field-label,.transition-tuning label { color:var(--vh-text-secondary);font-size:12px; }
  .field-label { align-self:end; } .transition-field>label { grid-row:1;align-self:end;margin:0; }
  .transition-tuning input { align-self:start;min-height:52px;width:100%;min-width:0; }
  .integer-stepper { display:grid;grid-template-columns:minmax(0,1fr) 32px;height:52px;min-width:0;align-self:start; }
  .integer-stepper input { appearance:textfield;text-align:right;padding-left:8px;padding-right:8px;border-radius:6px 0 0 6px; }
  .integer-stepper input::-webkit-inner-spin-button,.integer-stepper input::-webkit-outer-spin-button { -webkit-appearance:none;margin:0; }
  .integer-stepper-buttons { display:grid;grid-template-rows:repeat(2,26px);min-width:0; }
  .integer-stepper-buttons button { min-width:32px;min-height:26px;height:26px;padding:0;font-size:10px;border:1px solid var(--divider-color);border-radius:0;background:var(--secondary-background-color,var(--card-background-color)); }
  .integer-stepper-buttons button:first-child { border-radius:0 6px 0 0; } .integer-stepper-buttons button:last-child { border-radius:0 0 6px 0; }
  .transition-controls [data-play] { grid-row:3;width:100%;min-height:44px;border:1px solid var(--divider-color);background:var(--secondary-background-color,var(--card-background-color)); }
  .publish-group>div:not(.publish-actions) { grid-row:3;position:relative; }
  .publish-mode { display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--divider-color);border-radius:8px; }
  .publish-mode button[aria-pressed="true"] { box-shadow:inset 0 0 0 1px var(--vh-text-accent);background:var(--secondary-background-color,transparent); }
  [data-schedule-help] { display:none; }
  .publish-actions { grid-row:4;display:grid; } .publish-actions [data-send] { min-height:44px;height:100%; }
  .transition-picker { position:relative;min-width:0;grid-row:2/span 2; }
  .transition-picker summary { display:flex; align-items:center; gap:8px; cursor:pointer; padding:8px; min-height:92px;height:100%; border:1px solid var(--divider-color); border-radius:8px; background:var(--card-background-color); list-style:none; }
  .transition-picker summary::after { content:'▾';margin-left:auto;color:var(--vh-text-accent); } .transition-picker summary:focus-visible { outline:2px solid var(--vh-text-accent);outline-offset:3px; }
  .transition-picker summary .transition-text small { display:none; }
  .transition-options { position:absolute; bottom:100%; left:0; z-index:3; width:max(100%,min(360px,calc(100vw - 48px))); max-height:360px; overflow:auto; padding:6px; border:1px solid var(--divider-color);border-radius:8px;background:var(--card-background-color);box-shadow:0 6px 24px rgb(0 0 0 / .35); }
  .transition-options button { display:flex;width:100%;gap:12px;text-align:left;justify-content:start;color:var(--vh-text-primary); }
  .transition-options button{border:2px solid transparent;min-height:76px;}
  .transition-options button[aria-pressed="true"] {border-color:var(--vh-text-accent);outline:none;background:var(--vh-surface-selected);}
  .transition-selection-dot{width:10px;height:10px;flex:0 0 10px;border-radius:50%;background:var(--vh-text-accent);visibility:hidden;}
  .transition-options [aria-pressed="true"] .transition-selection-dot{visibility:visible;}
  .transition-picker summary .transition-selection-dot{display:none;}
  .transition-text { display:grid;gap:2px;min-width:0;overflow-wrap:anywhere; } .transition-text small { color:var(--vh-text-secondary);font-size:12px; }
  .transition-detail { display:flex;flex-wrap:wrap;gap:6px 20px;line-height:1.7;margin:12px 0; }
  .durable-library .library-browser { display:grid;grid-template-columns:190px minmax(0,1fr);gap:16px;margin-top:12px; }
  .durable-library .category-sidebar,.durable-library .library-content { min-width:0; }
  .durable-library .category-sidebar { border-right:1px solid var(--divider-color);padding-right:12px;max-height:calc(90vh - 180px);overflow-y:auto;scrollbar-gutter:stable; }
  .durable-library .category-sidebar select { width:100%; }
  .durable-library [data-purge-selected] { color:var(--vh-text-error); }
  .durable-library [data-purge-selected] svg { width:18px;height:18px;vertical-align:middle;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round; }
  .durable-library .category-rail { display:grid;gap:4px;max-height:360px;overflow:auto; }
  .durable-library .category-rail button { display:flex;justify-content:space-between;gap:10px;width:100%;text-align:left;border:1px solid var(--divider-color); }
  .durable-library .category-rail button>span:first-child { min-width:0;overflow-wrap:anywhere; }
  .durable-library .category-count { color:var(--vh-text-secondary);font-variant-numeric:tabular-nums;flex:none; }
  .durable-library [draggable="true"] { cursor:grab; }
  .durable-library [data-drop-position="before"] { box-shadow:inset 0 3px var(--vh-text-accent); }
  .durable-library [data-drop-position="after"] { box-shadow:inset 0 -3px var(--vh-text-accent); }
  .durable-library .thumbnail-list [data-drop-position="before"] { box-shadow:inset 3px 0 var(--vh-text-accent); }
  .durable-library .thumbnail-list [data-drop-position="after"] { box-shadow:inset -3px 0 var(--vh-text-accent); }
  .durable-library [data-drop-position="move"] { outline:2px dashed var(--vh-text-accent);outline-offset:-2px; }
  .library-review [draggable="true"] { cursor:grab; }
  .library-review [data-drop-position="before"] { box-shadow:inset 0 3px var(--vh-text-accent); }
  .library-review [data-drop-position="after"] { box-shadow:inset 0 -3px var(--vh-text-accent); }
  .library-review .library-cards [data-drop-position="before"] { box-shadow:inset 3px 0 var(--vh-text-accent); }
  .library-review .library-cards [data-drop-position="after"] { box-shadow:inset -3px 0 var(--vh-text-accent); }
  .library-review [data-drop-position="move"] { outline:2px dashed var(--vh-text-accent);outline-offset:-2px; }
  dialog[data-compact-save] { width:min(420px,calc(100% - 40px));max-width:420px; }
  dialog[data-compact-save] :is(input,select) { width:100%;min-width:0; }
  dialog[data-compact-save] .save-category-row { display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:end;gap:8px;margin:12px 0; }
  dialog[data-compact-save] .save-category-row>label { margin:0;min-width:0; }
  dialog[data-compact-save] [data-save-add-category] { height:44px;border:1px solid var(--divider-color);background:var(--secondary-background-color,var(--card-background-color)); }
  dialog[data-compact-save] .save-category-row{margin-top:14px;margin-bottom:0;}
  dialog[data-compact-save]>[data-error]{min-height:42px;margin:14px 0 6px;overflow-wrap:anywhere;}
  dialog[data-compact-save]>footer{margin-top:20px;}
  .durable-library>[data-error]{font-weight:700;color:var(--vh-text-error);}
  dialog[data-confirmation],dialog[data-overwrite-review]{width:min(420px,calc(100% - 40px));max-width:420px;}
  dialog[data-confirmation]{border-color:var(--vh-text-error);}
  dialog[data-overwrite-review],dialog[data-compact-save]{border-color:var(--vh-text-accent);}
  dialog:is([data-confirmation],[data-overwrite-review],[data-compact-save]) .dialog-titlebar [data-dialog-dismiss]{display:none;}
  dialog:is([data-confirmation],[data-overwrite-review],[data-compact-save]) footer button{min-width:72px;}
  dialog:is([data-confirmation],[data-overwrite-review],[data-compact-save]){padding:24px;border-radius:16px;font-size:12px;}
  dialog:is([data-confirmation],[data-overwrite-review],[data-compact-save]) .dialog-titlebar h2{font-size:14px;font-weight:400;}
  dialog:is([data-confirmation],[data-overwrite-review],[data-compact-save]) footer button{padding:8px 20px;}
  dialog[data-confirmation]{width:min(430px,calc(100% - 40px));max-width:430px;}
  dialog[data-compact-save] [data-save-add-category]{width:58px;min-width:58px;}
  dialog[data-compact-save]:has(~dialog[data-overwrite-review][open]){visibility:hidden;}
  dialog[data-compact-save]:has(~dialog[data-overwrite-review][open])::backdrop{background:transparent;}
  dialog[data-overwrite-review] [data-existing-name]{margin:0 0 14px;color:var(--vh-text-secondary);font-size:13px;font-weight:400;}
  dialog[data-overwrite-review]>p:not([data-error]):not([data-status]){color:var(--vh-text-secondary);font-size:12px;margin:14px 0 6px;}
  dialog[data-confirmation] [data-recovery-items]{max-height:180px;overflow:auto;}
  .durable-library>.outcome:not(:has(button:not([hidden]))),.durable-library>[data-status]:empty{display:none;}
  .schedule-review .schedule-fields { grid-template-columns:minmax(0,2fr) minmax(0,1fr);align-items:end; }
  .schedule-review .schedule-fields>label { min-width:0; }
  .schedule-review .schedule-fields>label:first-child { grid-column:1/-1; }
  .schedule-review .schedule-fields :is(input,select) { width:100%;min-width:0; }
  .transition-graphic { display:grid;grid-template-columns:repeat(11,3px);gap:2px;padding:6px;border:1px solid var(--vh-text-primary);border-radius:1px; flex:none;background:var(--vh-surface-inset); }
  .transition-graphic span { width:3px;height:3px;background:var(--vh-text-primary); }
  .transition-graphic{width:68px;height:42px;place-content:center;}
  .alignment-controls { grid-row:3/span 2;border:0;padding:0;margin:0;min-width:0;flex:none;align-self:center; }
  .alignment-controls>div { display:grid;grid-template-columns:repeat(3,44px);gap:4px; }
  .alignment-controls button { padding:8px;border:1px solid var(--divider-color);color:var(--vh-text-primary);background:var(--card-background-color); }
  .alignment-controls svg { width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.4;stroke-linecap:round;overflow:visible; }
  .alignment-controls path { vector-effect:non-scaling-stroke; }
  .saved-board-actions{gap:var(--vh-action-gap)!important;}
  .saved-board-actions button,.history-actions button,.settings-category-actions button{box-sizing:border-box;height:36px;min-height:36px;max-height:36px;flex-shrink:0;padding-block:6px;}
  .saved-inline-editor button{height:44px;min-height:44px;max-height:44px;}
  input:disabled { opacity:.45; }
  @media(max-width:1100px) { .command-bar { grid-template-columns:104px 160px minmax(0,1fr) 54px; } .publish-group { grid-column:2/4;grid-row:5;grid-template-rows:auto auto 44px;border-top:1px solid var(--divider-color);padding-top:12px; } .publish-group>div:not(.publish-actions) { grid-row:2; } .publish-actions { grid-row:3; } .action-rail { grid-column:4; } }
  @media(max-width:700px) { .command-bar { grid-template-columns:minmax(0,1fr) 54px;grid-template-rows:auto; } .library-actions { grid-column:1;grid-row:1;flex-direction:row; } .command-group { grid-column:1;grid-row:auto;grid-template-rows:auto auto 52px 44px;border-left:0;padding:0; } .publish-group { grid-template-rows:auto auto 44px;padding-top:12px; } .action-rail { grid-column:2;grid-row:1/span 4;justify-content:start; } }
  .history-panel { width:min(980px,calc(100% - 40px));max-width:980px;height:min(660px,calc(100dvh - 48px));max-height:calc(100dvh - 48px);overflow:hidden; }
  .history-panel[open]{display:flex;flex-direction:column;gap:8px}
  .history-panel [data-entries] { display:grid;gap:6px;flex:1;min-height:0;align-content:start;overflow:auto; }
  .history-panel .board.rotation-history-preview {display:block;aspect-ratio:auto;grid-template-columns:none;max-width:none;width:100%;box-sizing:border-box;}
  .history-panel [data-entries] button { text-align:left;overflow-wrap:anywhere; }
  .history-row { display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px;align-items:center;border:1px solid var(--divider-color);border-radius:6px; }
  .history-row:has(.history-select[aria-selected="true"]){background:var(--vh-surface-selected);border-color:var(--vh-text-accent)}
  .history-row:focus-within,.schedule-row:focus-within,.settings-board-card:focus-within{outline:2px solid var(--vh-text-accent);outline-offset:-2px}
  .history-panel .history-select:is(:focus,:focus-visible,[aria-selected="true"]){outline:none;box-shadow:none;border-color:transparent}
  .history-panel .history-select{color:var(--vh-text-primary)}
  .durable-library input[aria-invalid="true"],.settings-panel input[aria-invalid="true"]{border:2px solid var(--vh-text-error);outline-color:var(--vh-text-error)}
  .durable-library input[aria-invalid="true"]:focus,.settings-panel input[aria-invalid="true"]:focus{outline:2px solid var(--vh-text-error);outline-offset:2px;border-color:var(--vh-text-error)}
  .durable-library [data-items],.history-panel [data-entries],.schedule-panel [data-rows],.settings-board-list{scrollbar-gutter:stable both-edges;box-sizing:border-box;padding-inline:8px}
  .history-select { display:grid;grid-template-columns:46px 28px minmax(0,1fr);gap:15px;align-items:center;min-width:0;width:100%;background:transparent;padding:8px; }
  .history-actions { display:flex;gap:6px;padding-right:8px; }
  @media(max-width:700px){
    .history-panel .history-row{grid-template-columns:minmax(0,1fr);}
    .history-panel .history-actions{justify-content:flex-end;padding:0 8px 8px;}
  }
  .history-initial { display:grid;place-items:center;width:38px;height:38px;border:1px solid var(--divider-color);border-radius:4px;background:linear-gradient(to bottom,#242729 49%,#111 49%,#111 52%,#242729 52%);color:#fff;font-size:22px; }
  .history-label { display:grid;gap:4px;min-width:0;overflow-wrap:anywhere; }
  .history-label>time { color:var(--vh-text-secondary);font-size:.85em;margin-inline-start:10px; }
  .history-panel [data-row-action] { padding:8px;min-height:36px; }
  .history-panel [data-row-action][hidden] { display:none; }
  .history-panel [data-count] { margin-right:auto;align-self:center; }
  .history-panel .history-row:has(.history-select[aria-selected="true"]) { outline:2px solid var(--vh-text-accent);outline-offset:-2px; }
  .history-panel [data-detail] { grid-column:1/-1;margin:0;padding:0 12px 12px; }.history-panel [data-detail] p{margin:6px 0 0;font-size:12px;color:var(--vh-text-secondary)}
  .history-panel [data-detail]>.board,.schedule-editor .board{width:min(100%,var(--inline-board-preview-width));margin:8px auto;box-sizing:border-box;}
  .history-initial>.cell {width:100%;height:100%;display:grid;place-items:center;font-size:22px;box-sizing:border-box;}
  .library-hover {position:fixed;z-index:20;pointer-events:none;width:330px;max-width:calc(100vw - 32px);padding:8px;background:var(--card-background-color);border:1px solid var(--vh-text-accent);border-radius:6px;box-shadow:0 4px 12px #0006;}
  .library-hover[hidden] {display:none;}.library-hover .board{width:100%;margin-top:6px;}.library-hover .cell{font-size:8px;}
  select[data-category-picker] option[data-category-add]{text-align:center;font-weight:600;background:var(--vh-surface-action);color:var(--vh-text-primary);}
  [data-save-board]>label>:is(input,select){box-sizing:border-box;width:calc(100% - 60px);margin-inline:30px;}[data-category-create]>footer{margin-top:42px;}
  select[data-category-picker] hr[data-category-add-separator]{border:0;border-top:1px solid var(--divider-color);margin:8px 0;}
  @supports(appearance:base-select){
    select[data-category-picker]{background-image:none;}
    select[data-category-picker]::picker-icon{color:var(--vh-text-accent);}
    select[data-category-picker],select[data-category-picker]::picker(select){appearance:base-select;}
    select[data-category-picker]::picker(select){background:var(--vh-surface-window);color:var(--vh-text-primary);border:1px solid var(--divider-color);border-radius:8px;padding:6px;}
    select[data-category-picker] option[data-category-add]{display:block;text-align:center;min-height:36px;margin:8px auto 2px;padding:6px 24px;border:1px solid var(--vh-surface-action);border-radius:6px;}
    select[data-category-picker] option[data-category-add]::checkmark{display:none;}
  }
  .durable-library [data-deleted-templates]:not([hidden]),.durable-library [data-template-deleted-list]{display:contents;}
  .durable-library [data-template-deleted-list]>.template-deleted-row {display:grid;grid-template-columns:minmax(0,1fr) auto;}
  .durable-library .template-deleted-row>[data-deleted-template]{display:block;min-width:0;width:100%;text-align:left;border-color:transparent;background:transparent;}
  .playground-guide {box-sizing:border-box;width:min(1360px,calc(100vw - 32px));max-width:1360px;height:min(720px,calc(100vh - 48px));overflow:hidden;}.playground-guide[open]{display:grid;grid-template-columns:190px minmax(0,1fr);grid-template-rows:auto minmax(0,1fr);gap:18px}.playground-guide>.dialog-titlebar{grid-column:1/-1;margin:0}.playground-guide p{line-height:1.6;}.guide-body{grid-column:2;grid-row:2;overflow:auto;min-height:0;min-width:0;padding:18px;border:1px solid var(--divider-color);border-radius:12px;background:var(--secondary-background-color,var(--card-background-color));}
  .guide-tabs {grid-column:1;grid-row:2;display:flex;flex-direction:column;align-items:stretch;gap:4px;padding:10px;border:1px solid var(--divider-color);border-radius:12px;background:var(--secondary-background-color,var(--card-background-color));}.guide-body h3{margin:0;color:var(--vh-text-accent);font-size:16px;font-weight:500;text-align:left}.guide-body section>p{margin:8px 0 16px 20px}.guide-keymap{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px}.guide-keymap .cell{font-size:14px}
  .guide-bits { vertical-align:middle; }.guide-bit-values{display:flex;gap:4px;min-height:28px;align-items:center;justify-content:center;}.guide-keymap tr{height:40px;}
  .playground-guide table{align-self:start;border-collapse:collapse;width:100%;}.playground-guide td,.playground-guide th{text-align:left;padding:6px;border-bottom:1px solid var(--divider-color);}.playground-guide .cell{display:grid;place-items:center;width:24px;height:32px;}
  .guide-keymap td,.guide-keymap th{padding:4px 6px;}.guide-keymap th:first-child{text-align:center;}.playground-guide .guide-keymap .cell{width:20px;height:28px;font-size:13px;}
  .schedule-panel {box-sizing:border-box;width:min(920px,calc(100vw - 32px));max-width:920px;height:min(720px,85vh);overflow:auto;}.schedule-editor,.schedule-confirm{width:min(580px,90vw);max-width:580px;}
  .schedule-editor{width:min(720px,calc(100vw - 40px));max-width:720px;}
  .manage-panel{width:min(980px,calc(100vw - 40px));max-width:980px;height:min(660px,calc(100dvh - 48px));max-height:calc(100dvh - 48px);overflow:hidden}.manage-panel[open]{display:flex;flex-direction:column;gap:8px}
  .manage-tabs{display:flex;gap:8px;flex:none;border-bottom:1px solid var(--divider-color)}
  .manage-panel .manage-tabs{justify-content:start;align-items:center;min-height:44px;background:var(--vh-surface-card);border:1px solid var(--divider-color);border-radius:24px;gap:0;padding:0 12px;}
  [data-manage-body]{min-height:0;flex:1;display:flex;flex-direction:column}.manage-panel [data-managed-panel]{position:static;box-sizing:border-box;width:100%;max-width:none;height:auto;max-height:none;margin:0;padding:0;border:0;background:transparent;flex:1;min-height:0}
  .manage-panel [data-managed-panel]:not([open]){display:none}.manage-panel [data-managed-panel]>.dialog-titlebar{display:none}.manage-panel .schedule-panel[open]{display:flex;flex-direction:column;gap:8px}.manage-panel .schedule-panel [data-rows]{overflow:auto;min-height:0;flex:1}
  .manage-panel .manage-collection{display:flex;flex-direction:column;gap:8px;flex:1;min-height:0;border:1px solid var(--divider-color);border-radius:12px;padding:20px;background:var(--vh-surface-card);overflow:hidden;}
  .manage-panel :is([data-rows],[data-entries]){border:1px solid var(--divider-color);border-radius:8px;background:var(--secondary-background-color,var(--card-background-color));padding:12px;}
  .manage-panel [data-list-state="empty"],.manage-panel [data-list-state="not-enabled"]{display:flex;align-items:center;justify-content:center;text-align:center;color:var(--vh-text-secondary);padding:20px;}
  .manage-panel [data-managed-panel]>footer{margin:0;}
  .manage-panel footer :is([data-status],[data-notice]){flex:1 1 180px;min-width:0;max-height:44px;overflow:auto;margin:0;overflow-wrap:anywhere;}
  .manage-panel footer :is([data-status],[data-notice]):empty{display:none;}
  .manage-panel [data-managed-panel]>footer button{flex-shrink:0;}
  .schedule-fields{display:grid;grid-template-columns:minmax(0,2fr) minmax(120px,1fr);gap:16px;}.schedule-fields input,.schedule-fields select{width:100%;box-sizing:border-box;}
  .schedule-editor .board .cell{font-size:10px;}
  .schedule-editor [data-quiet-approval-label]:not([hidden]){display:flex;align-items:center;gap:8px;}
  .schedule-editor [data-quiet-approval]{width:18px;height:18px;min-height:18px;flex:0 0 18px;margin:0;}
  .schedule-row{display:grid;grid-template-columns:minmax(0,1fr) auto auto auto;gap:8px;align-items:center;padding:8px;border-bottom:1px solid var(--divider-color);}.schedule-row span{overflow-wrap:anywhere;}
  .schedule-row .schedule-select{display:grid;grid-template-columns:46px 28px minmax(0,1fr) auto auto;gap:4px 15px;text-align:left;align-items:center;min-width:0;background:transparent;border-color:transparent}
  .schedule-select>.schedule-device-bit{grid-row:1 / span 2;grid-column:1}.schedule-select>.author-badge{grid-row:1 / span 2;grid-column:2;margin:3px 0}.history-select>.author-badge{margin:3px 0}
  .schedule-board-name{grid-row:1;grid-column:3}.schedule-time{grid-row:2;grid-column:3;margin-inline-start:10px;font-size:.85em;color:var(--vh-text-secondary)}
  .schedule-repeat{grid-row:1;grid-column:4}.schedule-state{grid-row:1;grid-column:5}.schedule-zone{grid-row:3;grid-column:3/-1;font-size:.85em;color:var(--vh-text-secondary)}.schedule-reason{grid-row:4;grid-column:1/-1;color:var(--vh-text-error)}
  .schedule-ownership{grid-row:4;grid-column:3/-1;color:var(--vh-text-secondary);font-size:.85em}.schedule-select:has(.schedule-ownership)>.schedule-reason{grid-row:5}
  .schedule-row .schedule-inline-preview{grid-column:1/-1;box-sizing:border-box;justify-self:center;width:min(calc(100% - 38px),var(--inline-board-preview-width,640px));margin:8px 38px 8px 0}
  .schedule-select[aria-expanded="true"]{outline:1px solid var(--vh-text-accent)}
  @media(max-width:700px){
    .schedule-panel .schedule-row{grid-template-columns:repeat(3,minmax(0,1fr));align-items:start;}
    .schedule-panel .schedule-row .schedule-select{grid-column:1/-1;grid-template-columns:38px 28px minmax(0,1fr);column-gap:8px;}
    .schedule-panel .schedule-select>.schedule-device-bit{max-width:38px;}
    .schedule-panel .schedule-select>.schedule-time{margin-inline-start:0;}
    .schedule-panel .schedule-select>.schedule-zone{grid-column:3;grid-row:3;}
    .schedule-panel .schedule-select>.schedule-repeat{grid-column:3;grid-row:4;margin-inline-start:0;}
    .schedule-panel .schedule-select>.schedule-state{grid-column:3;grid-row:5;}
    .schedule-panel .schedule-select>.schedule-ownership{grid-column:3;grid-row:6;}
    .schedule-panel .schedule-select>.schedule-reason{grid-row:7;}
    .schedule-panel .schedule-row>button:not(.schedule-select){min-width:0;padding-inline:8px;}
  }
  [data-periods] label{display:grid;grid-template-columns:100px 24px minmax(0,1fr) minmax(0,1fr);gap:8px;align-items:center;}[data-periods] input[type=checkbox],[data-quiet-enabled],[data-override]{width:18px;min-height:18px;}
  @media(max-width:500px) { main { padding:12px; } .panel,.card-shell { padding:12px; } .board { gap:1px; padding:6px; } header { padding:14px; } }
  @media(max-width:480px) { .schedule-review .schedule-fields { grid-template-columns:minmax(0,1fr); } }
  @media(max-width:700px) { .durable-library .library-browser { grid-template-columns:minmax(0,1fr); } .durable-library .category-sidebar { border-right:0;padding-right:0;max-height:none;overflow-y:visible; } }
  .settings-panel{--settings-diagnostics-inset:50px;--settings-about-inset:24px;--settings-footer-height:44px;width:min(900px,calc(100vw - 48px));max-width:900px;height:min(760px,calc(100dvh - 48px));max-height:calc(100dvh - 48px);overflow:hidden}
  .settings-panel[open]{display:grid;grid-template-rows:auto minmax(0,1fr) var(--settings-footer-height);gap:12px}
  .settings-panel>.dialog-titlebar,.settings-panel>p{margin:0}.settings-panel>p{color:var(--vh-text-secondary)}
  .settings-body .settings-animation{display:flex;align-items:center;gap:8px}.settings-body .settings-animation input{width:18px;min-height:18px;height:18px}.settings-speed{width:140px;max-width:100%}
  .settings-body [data-board-rows]{max-height:320px;overflow-y:auto;scrollbar-gutter:stable;padding-right:12px}.settings-body [data-board-rows] label{display:grid;grid-template-columns:minmax(0,1fr) minmax(100px,180px);align-items:center;gap:12px}.settings-body [data-board-rows] span{overflow-wrap:anywhere}
  .settings-body #settings-boards:not([hidden]){height:100%;min-height:0;display:flex;flex-direction:column;}
  [data-board-settings],[data-board-settings]>form{display:flex;flex-direction:column;flex:1;min-height:0;}
  .settings-body .settings-board-list{flex:1;min-height:0;max-height:none;}
  .settings-board-card{display:grid;grid-template-columns:minmax(0,2.5fr) minmax(120px,1fr);gap:12px;align-items:start;padding:16px 12px;border-bottom:1px solid var(--divider-color);border-radius:6px;}
  .settings-board-card[data-editing="true"]{outline:1px solid var(--vh-text-accent);outline-offset:-1px;border-radius:8px;}
  .settings-board-identity{grid-column:1/-1;display:flex;gap:12px;align-items:center;justify-content:space-between;overflow-wrap:anywhere;}
  .settings-board-identity>strong{color:var(--vh-text-accent);font-size:16px;font-weight:500;}
  .settings-board-location{display:flex;align-items:center;gap:8px;text-align:right;max-width:45%;}
  .settings-board-location svg{width:19px;height:19px;flex:none;fill:none;stroke:var(--vh-text-accent);stroke-width:1.4;stroke-linecap:round;stroke-linejoin:round;}
  .settings-board-thumbnail{width:min(100%,480px);justify-self:end;pointer-events:none;container-type:inline-size;}.settings-board-thumbnail .cell{font-size:2.6cqi;}
  .settings-board-card>.settings-board-thumbnail{margin-inline-start:25px;width:min(calc(100% - 25px),480px);}
  .settings-board-actions{display:grid;grid-template-columns:repeat(3,36px);gap:8px;align-items:center;justify-content:start;align-self:center;}
  .settings-board-read-status{grid-column:1/-1;grid-row:1;font-size:12px;}
  .settings-board-actions .settings-board-test{grid-column:1/-1;width:100%;min-width:0;padding:6px;}
  @media(max-width:520px){.settings-board-card{grid-template-columns:minmax(0,1fr);}.settings-board-actions{justify-content:flex-start;}.settings-board-read-status{flex-basis:auto;}}
  .settings-board-actions button{width:36px;height:36px;min-width:36px;min-height:36px;padding:7px;border:1px solid var(--divider-color);background:var(--vh-surface-action);color:var(--vh-text-primary);}
  .settings-board-actions svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;}
  .settings-board-default[aria-pressed="true"] svg{fill:var(--vh-text-accent);stroke:var(--vh-text-accent);}
  .settings-body .settings-board-editor label{min-width:0;margin:0;grid-template-columns:minmax(0,1fr);}.settings-board-editor button:not(.primary){border:1px solid var(--divider-color);background:var(--vh-surface-action);color:var(--vh-text-primary);}
  .settings-board-editor input[type="checkbox"]{width:auto;height:auto;justify-self:start;}.settings-board-actions .delete-button{background:var(--vh-text-error);color:var(--vh-text-primary);}.board-connection-dialog{width:min(560px,calc(100vw - 48px));}.board-connection-dialog label{display:grid;gap:8px;margin:12px 0;}.board-connection-dialog input{box-sizing:border-box;width:100%;} [data-board-recovery] ul{overflow-wrap:anywhere;} [data-board-recovery] button{margin:0 8px 12px 0;}
  dialog.board-connection-dialog{width:min(900px,calc(100vw - 24px));max-width:min(900px,calc(100vw - 24px));max-height:calc(100dvh - 24px);overflow:auto;}
  /* SettingName: field captions use primary text; explanatory copy stays muted. */
  .setting-name,.settings-body label,.board-connection-dialog label{color:var(--vh-text-primary);}
  .board-connection-dialog[data-setup-form] label>:is(input:not([type="checkbox"]),select){box-sizing:border-box;width:calc(100% - 30px);margin-inline:30px 0;}
  .board-connection-dialog[data-setup-form] [data-setup-stage="details"]{padding-top:12px;}
  .board-identity-columns>label{grid-template-rows:36px auto;align-items:center;}
  .board-connection-dialog[data-setup-form] label>[data-setup-discover],.settings-board-editor label>[data-setup-discover]{display:flex;align-items:center;justify-content:center;box-sizing:border-box;right:0;top:0;transform:none;width:36px;height:36px;min-width:36px;min-height:36px;max-height:none;padding:6px;overflow:visible;}
  .board-connection-dialog[data-setup-form] [data-setup-discover] svg,.settings-board-editor [data-setup-discover] svg{display:block;flex:none;width:20px;height:20px;}
  .board-connection-dialog[data-setup-form]>div:not(.dialog-titlebar){scrollbar-gutter:auto;}
  .board-connection-dialog>div:not(.dialog-titlebar),.board-connection-dialog>.error{margin-inline:25px;}
  .board-connection-dialog label>input{width:calc(100% - 60px);margin-inline:30px;}
  .board-setup-options{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;width:100%;}
  .board-setup-options button{display:grid;grid-template-rows:24px 20px;gap:12px;align-items:center;justify-items:center;align-content:center;min-height:140px;font-size:18px;border:1px solid var(--vh-text-secondary);background:var(--vh-surface-card);}
  .board-setup-options small{font-size:13px;line-height:20px;}
  .board-connection-dialog [data-setup-stage="api"]{display:flex;align-items:safe center;justify-content:center;}
  .board-setup-options .board{width:min(100%,160px);}
  .board-import-configuration{display:flex;gap:8px;align-items:center;}.board-import-configuration svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.8;}footer>.board-import-configuration{margin-inline-end:auto;}
  dialog.board-connection-dialog[data-setup-types="true"]{width:min(1120px,calc(100vw - 48px));max-width:min(1120px,calc(100vw - 48px));}.board-type-cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;margin-block:20px;}.board-type-cards>button{display:flex;flex-direction:column;justify-content:center;align-items:center;gap:24px;min-height:270px;padding:20px;border:1px solid var(--divider-color);background:var(--vh-surface-window);color:var(--vh-text-primary);}.board-type-cards>button[data-setup-type="board"]{border-color:var(--vh-text-accent);}.board-type-cards small{font-style:italic;color:var(--vh-text-secondary);min-height:16px;}.board-type-cards .board{width:100%;box-sizing:border-box;}.board-type-cards .board[data-setup-note]{grid-template-columns:repeat(15,minmax(0,1fr));grid-template-rows:repeat(3,minmax(0,1fr));}.board[data-setup-note]>.cell:nth-child(n+46){display:none;}.board-type-array{display:grid;grid-template-columns:1fr 1fr;gap:3px;width:100%;}.board-type-array .board{gap:1px;padding:3px;}.board-setup-types>.board-type-playground{display:block;margin:40px auto 12px;}.settings-board-colors .board[data-appearance-sample],.settings-about-board{grid-template-rows:repeat(3,minmax(0,1fr));}
  .board-connection-dialog [hidden]{display:none!important;}
  .board-connection-dialog[open]{display:flex;flex-direction:column;overflow:hidden;box-sizing:border-box;}.board-connection-dialog>div:not(.dialog-titlebar){min-height:0;overflow:auto;scrollbar-gutter:stable;padding:4px;}.board-connection-dialog>footer{flex:none;}.board-connection-dialog label{position:relative;}.board-connection-dialog [data-setup-discover]{position:absolute;right:30px;top:-6px;width:30px;height:30px;min-width:30px;min-height:30px;padding:5px;border:1px solid var(--divider-color);background:var(--vh-surface-action);}.board-connection-dialog [data-setup-discover] svg,.board-setup-area-icon svg{width:20px;height:20px;fill:none;stroke:var(--vh-text-accent);stroke-width:1.7;}.board-connection-dialog label.board-setup-check{display:flex;align-items:center;gap:8px;margin:12px 30px;}.board-connection-dialog label.board-setup-check>input{width:16px;height:16px;min-height:16px;margin:0;accent-color:var(--vh-text-accent);}.board-setup-area-icon{position:absolute;left:40px;bottom:11px;pointer-events:none;}.board-setup-area-icon:has(svg)+select{padding-left:38px;}.board-connection-dialog label:has(.board-setup-area-icon)>select{padding-left:38px;}.board-setup-identity>.board{width:min(100%,480px);margin-inline:auto;}.board-setup-identity+p{text-align:center;}
  .board-connection-dialog form{padding:5px;}.board-connection-dialog label>select,.board-connection-dialog label>.settings-board-colors{box-sizing:border-box;width:calc(100% - 60px);margin-inline:30px;}.board-connection-dialog input[type="checkbox"]{width:auto;justify-self:start;}.board-connection-dialog .settings-board-colors{display:grid;grid-template-columns:1fr 1fr;gap:24px;}.board-connection-dialog .settings-board-colors button{display:flex;justify-content:center;padding:5px;}.board-connection-dialog .settings-board-colors .board{width:126px;}.board-connection-dialog .board-setup-key-actions{display:flex;gap:8px;margin-inline:30px;}
  dialog.settings-board-editor{width:min(760px,calc(100vw - 48px));max-width:min(760px,calc(100vw - 48px));max-height:calc(100dvh - 48px);box-sizing:border-box;}
  dialog.settings-board-editor[open]{display:flex;flex-direction:column;align-items:stretch;gap:16px;overflow:hidden;}
  .settings-board-editor>.dialog-titlebar{margin-block-end:0;}
  .settings-board-editor>p,.settings-board-editor>footer{margin:0;}
  .settings-board-editor>:is(p,.settings-board-editor-fields){margin-inline:25px;}
  .settings-board-editor-fields{display:grid;grid-template-columns:minmax(0,1fr);gap:24px;min-height:0;overflow:auto;padding:5px;}
  .settings-body .settings-board-editor-fields label{display:grid;gap:8px;color:var(--vh-text-primary);}
  .settings-body .settings-board-editor-fields :is(input:not([type="checkbox"]),select){box-sizing:border-box;width:100%;max-width:none;}
  .settings-body .settings-board-editor-fields label>:is(input:not([type="checkbox"]),select,.settings-board-colors){width:calc(100% - 30px);margin-inline:30px 0;}
  .settings-board-colors{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;}
  .settings-board-colors button{display:grid;place-items:center;height:auto;padding:12px;border:1px solid var(--vh-surface-action);}
  .settings-board-colors button[aria-pressed="true"]{outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  .settings-board-colors .settings-board-thumbnail[data-appearance-sample]{width:126px;max-width:100%;grid-template-columns:repeat(7,minmax(0,1fr));justify-self:center;}
  .settings-board-colors [data-appearance-sample]>.cell:nth-child(n+22){display:none;}
  .settings-board-colors [data-appearance-sample]>.cell{font-size:8.5cqi;}
  dialog footer>:is([data-refresh],[data-refresh-library],[data-board-refresh],[data-category-refresh]){order:-100;margin-inline-end:auto;}
  @media(max-width:700px){.saved-row-selection{grid-template-columns:minmax(0,1fr)}}
  .board[data-finish="White"]{background:#d4d3cb;}.board[data-finish="White"] .cell{color:#222526;background:linear-gradient(#f7f6f0 49%,#ecebe5 49%);}
  .board[data-finish="Black"]{background:#131516;}.board[data-finish="Black"] .cell{color:#f3f1e9;background:linear-gradient(#303233 49%,#252728 49%);}
  .settings-layout{display:grid;grid-template-columns:170px minmax(0,1fr);gap:20px;min-height:0;overflow:hidden}
  .settings-layout nav,.settings-body{border:1px solid var(--divider-color);border-radius:12px;padding:12px;min-width:0}
  .settings-layout nav{display:flex;flex-direction:column;gap:4px;align-items:stretch;overflow:auto;scrollbar-gutter:stable}
  .settings-body{overflow:auto;scrollbar-gutter:stable;min-height:0}.settings-body>section{min-width:0}
  #settings-home-assistant label{display:grid;gap:8px;margin:12px 0;}
  #settings-home-assistant select,#settings-home-assistant input{width:100%;max-width:none;min-width:0;}
  #settings-home-assistant select[size]{background-image:none;}
  #settings-home-assistant h3{color:var(--vh-accent-color);}
  .settings-navigation-divider{border:0;border-top:1px solid var(--divider-color);width:100%;margin:8px 0 14px;flex:none;}
  .settings-panel{--vestahome-accent:var(--vh-text-accent);--vestahome-accent-text:#000;}
  .settings-vestahome-placeholder{margin-inline:10px;color:var(--vh-text-secondary);}
  .settings-panel{--vestahome-accent:#f59e0b;}
  #settings-vestahome>.settings-page-header h3{color:var(--vestahome-accent);}
  .settings-body{overflow:hidden;scrollbar-gutter:auto;}
  .settings-body>section:not([hidden]){display:flex;flex-direction:column;height:100%;min-height:0;}
  .settings-page-header{flex:none;min-width:0;}
  .settings-page-content{flex:1;min-height:0;overflow:auto;scrollbar-gutter:stable;}
  .settings-page-header>.settings-subtitle{margin:0 25px 12px;}
  [data-gateway-actions] [data-computer-save]{margin-left:auto;}
  .settings-body h3{margin-top:0}.settings-body p{line-height:1.5}.settings-body label{display:grid;gap:8px;margin:16px 0}
  .settings-body input,.settings-body select{width:100%;max-width:320px;box-sizing:border-box}.settings-body footer{display:flex;gap:8px;justify-content:flex-end}
  .settings-body #settings-categories:not([hidden]){height:100%;min-height:0;display:flex;flex-direction:column}
  [data-category-settings]{display:flex;flex-direction:column;flex:1;min-height:0}[data-category-settings]>header:empty{display:none}
  .settings-section-heading{display:flex;justify-content:space-between;align-items:center;gap:12px;min-height:44px;flex:none;margin:0 0 12px}.settings-section-heading h3{margin:0}
  .settings-diagnostics-content{margin-inline:var(--settings-diagnostics-inset);min-width:0}.settings-about-content{margin-inline:var(--settings-about-inset);min-width:0}
  .settings-about-header{max-width:680px;margin:12px auto 0;text-align:center}.settings-about-header .settings-about-board{width:min(320px,100%);margin:auto;grid-template-columns:repeat(15,minmax(0,1fr));gap:2px;padding:4px;}
  .settings-about-board .cell{font-size:clamp(8px,3cqw,14px);}.settings-about-header p{color:var(--vh-text-secondary);margin:7px 0 9px;}.settings-about-divider{border:0;border-top:1px solid var(--divider-color);margin:0 0 16px;}
  .settings-section-heading button,.settings-category-actions button:not(.delete-button),.settings-footer-actions button:not(.primary):not(.delete-button){background:var(--secondary-background-color,var(--card-background-color));border:1px solid var(--divider-color)}
  .settings-category-list{flex:1;min-height:0;overflow:auto;scrollbar-gutter:stable;padding-right:8px}
  /* Reserve one action track for both icon and edit buttons so counts never shift. */
  .settings-category-row{display:grid;grid-template-columns:24px minmax(80px,1fr) 48px 168px;gap:8px;align-items:center;box-sizing:border-box;min-height:70px;padding:12px;border-bottom:1px solid var(--divider-color);border-radius:6px;}
  .settings-category-row>input{height:44px;min-height:44px;max-width:100%;}
  .settings-category-name{min-width:0;overflow-wrap:anywhere}.settings-category-grip{color:var(--vh-text-secondary);cursor:grab;font-size:24px}
  .settings-category-row.category-dragging{opacity:1;background:var(--vh-surface-action)}
  .library-drag-preview{position:fixed!important;z-index:10000;box-sizing:border-box;max-width:calc(100vw - 32px);pointer-events:none;opacity:1!important;background:var(--vh-surface-action)!important;color:var(--vh-text-primary);border:1px solid var(--vh-text-accent)!important;border-radius:8px;padding:12px;}
  .library-drag-preview.settings-category-row{grid-template-columns:24px minmax(0,1fr) auto;}
  .settings-category-row[data-category-drop=before]{box-shadow:inset 0 2px var(--vh-text-accent)}.settings-category-row[data-category-drop=after]{box-shadow:inset 0 -2px var(--vh-text-accent)}
  .settings-category-row>.muted{font-size:12px;text-align:right;font-variant-numeric:tabular-nums}.settings-category-actions{display:flex;gap:8px;justify-content:flex-end;min-width:0}.settings-category-row button{min-height:36px;flex-shrink:0}
  .settings-category-actions{min-height:44px;}.settings-category-actions :is(.edit-button,.delete-button){width:46px;height:36px;min-width:46px;min-height:36px;padding:7px;flex:none;}
  .settings-category-row[data-editing="true"] .settings-category-actions>button{min-width:80px;}
  .settings-category-actions .edit-button{color:var(--vh-text-primary);}
  .settings-category-actions .edit-button svg{width:20px;height:20px;flex:none;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;}
  .category-removal{grid-column:1/-1;border:1px solid var(--divider-color);border-radius:8px;padding:12px}.category-removal button{margin-right:8px}
  .settings-details{display:grid;grid-template-columns:minmax(100px,1fr) minmax(0,2fr);gap:12px 20px}.settings-details dt,.settings-details dd{margin:0;padding-bottom:10px;border-bottom:1px solid var(--divider-color);overflow-wrap:anywhere}
  .settings-links{display:flex;gap:16px;flex-wrap:wrap}.settings-body header{display:flex;justify-content:space-between;gap:12px}
  .settings-body .shared-quiet-hours label{display:flex;align-items:center;gap:8px;margin:0;min-width:0;}
  .shared-quiet-hours p{color:var(--vh-text-secondary);}
  .quiet-hours-badge{display:inline-flex;width:fit-content;max-width:100%;padding:2px 8px;border:1px solid var(--vh-text-warning);border-radius:4px;color:var(--vh-text-warning);overflow-wrap:anywhere;}
  .schedule-select>.quiet-hours-badge{grid-column:3/-1;grid-row:4;min-width:0;box-sizing:border-box;}
  .schedule-select:has(>.quiet-hours-badge)>.schedule-reason{grid-row:5;}
  @media(max-width:700px){.schedule-panel .schedule-select>.quiet-hours-badge{grid-column:3;grid-row:6;}.schedule-panel .schedule-select:has(>.quiet-hours-badge)>.schedule-reason{grid-row:7;}}
  .settings-body .shared-quiet-hours input[type="checkbox"]{width:18px;height:18px;min-height:18px;min-width:18px;padding:0;margin:0;accent-color:var(--vh-text-accent);flex:none;}
  .shared-quiet-row{display:grid;grid-template-columns:minmax(100px,1fr) minmax(0,3fr);gap:16px;align-items:center;margin:12px 0;}
  .shared-quiet-times{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;min-width:0;}
  .settings-body .shared-quiet-times>label{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;}
  .shared-quiet-times input{box-sizing:border-box;width:100%;min-width:0;}
  .quiet-hours-review .settings-details{display:grid;grid-template-columns:minmax(90px,1fr) minmax(0,2fr);gap:8px 16px;}
  .quiet-hours-review .settings-details dd{margin:0;overflow-wrap:anywhere;}
  @media(max-width:480px){.shared-quiet-row{grid-template-columns:minmax(0,1fr);gap:8px;}.shared-quiet-times{margin-inline-start:26px;}}
  .settings-application-controls{padding:0 10px}.settings-nested-controls{margin:4px 0 0 30px}.settings-body .settings-nested-controls>label{margin:0 0 6px}.settings-body .settings-animation{margin:8px 0}
  .settings-accessible-help{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
  .settings-footer{height:var(--settings-footer-height);min-height:0;overflow:hidden}.settings-footer-page{height:100%;display:flex;flex-wrap:nowrap;gap:var(--vh-action-gap);align-items:center}.settings-footer-page[hidden]{display:none}
  .settings-footer-feedback{order:1;flex:1;min-width:0;max-height:100%;overflow:auto;overflow-wrap:anywhere}.settings-footer-feedback p{margin:0 0 4px}.settings-footer-actions{display:contents}.settings-footer-actions button{order:2}
  .settings-footer-actions :is([data-refresh],[data-board-refresh],[data-category-refresh],[data-diagnostics-refresh]){order:0;margin-inline-end:0;}
  button[data-saved-feedback]{position:relative;background:var(--vh-success-fill)!important;border-color:var(--vh-success-fill)!important;color:transparent!important;opacity:1!important;}button[data-saved-feedback]::after{content:'✓';position:absolute;inset:0;display:grid;place-items:center;color:var(--vh-text-primary);font-size:22px;font-weight:600;pointer-events:none;}
  .settings-footer-actions>footer,.settings-footer-actions>.paging{display:contents}.settings-footer-actions button{flex:none;height:var(--vh-action-height);min-height:var(--vh-action-height);max-height:var(--vh-action-height);}
  dialog.settings-category-create{height:min(270px,calc(100dvh - 48px));max-height:calc(100dvh - 48px);overflow:hidden}dialog.settings-category-create[open]{display:grid;grid-template-rows:auto minmax(0,1fr);gap:12px}
  .settings-category-create>form{min-height:0;display:grid;grid-template-rows:44px minmax(0,1fr) auto;gap:8px}.settings-category-create [data-create-error]{min-height:0;overflow:auto;margin:0}.settings-category-create footer{margin:0}
  /* Shared neutral hierarchy excludes physical board finishes and bit colors. */
  dialog{background:var(--vh-surface-window);}
  .panel,.card-shell,.settings-layout nav,.settings-body,.manage-panel .manage-collection{background:var(--vh-surface-card);}
  .guide-body,.guide-tabs,.durable-library .category-sidebar,.durable-library .category-rail,.durable-library [data-items],.durable-library [data-carousel],.manage-panel :is([data-rows],[data-entries]),.settings-category-list{background:var(--vh-surface-inset);}
  .settings-category-list{border:1px solid var(--divider-color);border-radius:8px;}
  .transition-picker summary,.transition-options,select,input{background:var(--vh-surface-inset);}
  .library-actions button,.alignment-controls button,.action-rail :is(button,a),.board-action-rail button,.integer-stepper-buttons button,.transition-controls [data-play],dialog footer button:not(.primary):not(.delete-button),.history-actions button:not(.primary):not(.delete-button),.saved-board-actions button:not(.primary):not(.delete-button),.settings-section-heading button:not(.primary),.settings-category-actions button:not(.delete-button),.settings-footer-actions button:not(.primary):not(.delete-button){background:var(--vh-surface-action);color:var(--vh-text-primary);}
  /* Filled action edges belong to the same surface, including unfocused states.
     Keep focus outside the button rather than shrinking its apparent fill. */
  dialog footer button:not(.primary):not(.delete-button),.saved-board-actions button:not(.primary):not(.delete-button),.history-actions button:not(.primary):not(.delete-button),.settings-category-actions button:not(.delete-button),.settings-footer-actions button:not(.primary):not(.delete-button),.settings-board-actions button:not(.delete-button),.settings-board-editor button:not(.primary):not(.delete-button),.settings-section-heading button:not(.primary),.board-action-rail button,.action-rail :is(button,a),.library-actions button,.alignment-controls button,.transition-controls [data-play]:not([data-preview-active="true"]){border:1px solid var(--vh-surface-action);background:var(--vh-surface-action);}
  button.primary{border:1px solid var(--vh-text-accent);}
  .schedule-panel [data-schedule-mutation]:not(.delete-button),.card-shell .foot [data-refresh]{border:1px solid var(--vh-surface-action);background:var(--vh-surface-action);}
  .saved-inline-editor [data-inline-cancel]{border-color:var(--vh-surface-action);}
  .transition-controls [data-play][data-preview-active="true"]{background:var(--vh-text-error);color:var(--vh-text-on-accent);}
  .settings-gateway-consent:not([hidden]){display:flex;align-items:center;gap:8px;margin:18px 0;}.settings-gateway-consent input{width:16px;height:16px;min-height:16px;flex:none;}.settings-gateway-consent[hidden]{display:none;}
  @media(max-width:600px){.settings-layout{grid-template-columns:minmax(0,1fr)}.settings-layout nav{flex-direction:row;flex-wrap:wrap}}
  /* Selection and keyboard focus enclose the complete row, including actions. */
  .durable-library .saved-board-row:is(:focus-within,:has([data-item][aria-pressed="true"])),.history-panel .history-row:is(:focus-within,:has(.history-select[aria-selected="true"])),.schedule-panel .schedule-row:is(:focus-within,:has(.schedule-select[aria-expanded="true"])){outline:2px solid var(--vh-text-accent);outline-offset:-2px}
  .durable-library .saved-board-row .library-row-selection>[data-item]:is(:focus,:focus-visible,[aria-pressed="true"]),.history-panel .history-row .history-select:is(:focus,:focus-visible,[aria-selected="true"]),.schedule-panel .schedule-row .schedule-select:is(:focus,:focus-visible,[aria-expanded="true"]){outline:none;box-shadow:none;border-color:transparent}
  .durable-library[data-compact-category] label{margin-bottom:0}
  .durable-library[data-compact-category]>[data-error]{box-sizing:border-box;height:44px;min-height:44px;overflow:auto;margin:8px 0 0}
  :host{--vh-collection-divider:color-mix(in srgb,var(--vh-text-primary) 18%,transparent);}
  :is(dialog.durable-library,dialog.history-panel,dialog.schedule-panel) :is(.saved-board-row,.history-row,.schedule-row){padding:8px;border:1px solid transparent;border-bottom-color:var(--vh-collection-divider);border-radius:6px;}
  :is(dialog.durable-library,dialog.history-panel,dialog.schedule-panel) :is(.saved-board-row,.history-row,.schedule-row):focus-within{outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  .schedule-panel [data-schedule-mutation]{box-sizing:border-box;height:36px;min-height:36px;max-height:36px;flex-shrink:0;padding-block:6px;}
  .history-panel .history-row:has(.history-select:hover){outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  .history-panel .history-row .history-select:is(:hover,:focus,:focus-visible,[aria-selected="true"]){outline:none;border-color:transparent;box-shadow:none;}
  :is(.durable-library,.settings-panel,.manage-panel,.settings-board-editor) p{white-space:pre-line;}
  .settings-layout .settings-board-card:is(:focus-within,[data-selected="true"],[data-editing="true"]),.settings-layout .settings-category-row:is(:focus-within,[data-editing="true"]){outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  .settings-layout .settings-board-card[data-selected="true"],.settings-layout .settings-category-row[data-editing="true"]{background:var(--vh-surface-selected);}
  .settings-layout .settings-category-row{border-bottom:1px solid var(--vh-collection-divider);}
  .settings-category-row :is(button,input)[data-category-busy]{opacity:1;}
  .board-connection-dialog [data-setup-token-request]{position:absolute;right:30px;top:-6px;width:30px;height:30px;min-width:30px;min-height:30px;padding:5px;border:1px solid var(--vh-text-accent);background:var(--vh-text-accent);color:var(--vh-text-on-accent);}
  .board-connection-dialog [data-setup-token-request] svg,.board-setup-key-actions button svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.7;}
  .board-connection-dialog label.board-setup-key-field>input{width:calc(100% - 148px);margin-inline:30px 118px;}
  .board-connection-dialog .board-setup-key-field>.board-setup-key-actions{position:absolute;right:30px;bottom:4px;margin:0;gap:8px;}
  .board-setup-key-field>.board-setup-key-actions button{box-sizing:border-box;width:36px;height:36px;min-width:36px;min-height:36px;padding:6px;border:1px solid var(--vh-text-accent);border-radius:6px;background:var(--vh-surface-window);}
  .board-connection-dialog .board-setup-backup-warning{margin:8px 30px 0;}
  .board-connection-dialog p:empty{display:none;}
  dialog.board-connection-dialog[data-setup-form]{height:min(720px,calc(100dvh - 24px));}
  .board-connection-dialog[data-setup-form]>div:not(.dialog-titlebar){flex:1;}
  .guide-bit-tooltip{position:fixed;z-index:1000;display:flex;align-items:center;gap:18px;max-width:calc(100vw - 16px);padding:12px;background:var(--vh-surface-window);border:1px solid var(--vh-text-accent);border-radius:8px;pointer-events:none;font-size:18px;}
  .guide-bit-tooltip[hidden]{display:none;}
  .guide-bit-tooltip .guide-bit-values{display:flex;align-items:center;gap:8px;}
  .playground-guide .guide-bit-tooltip .cell{width:60px;height:66px;aspect-ratio:auto;font-size:36px;flex:none;}
  .settings-panel .computer-management .computer-row>label{display:inline-flex;align-items:center;gap:8px;margin:8px 24px 12px 0;}
  .settings-panel .computer-management input[type="checkbox"]{width:18px;height:18px;min-height:18px;min-width:18px;padding:0;margin:0;accent-color:var(--vh-text-accent);flex:none;}
  .author-badge{position:relative;}.author-badge.author-preview{position:absolute;}
  .author-tooltip{display:none;position:absolute;bottom:calc(100% + 6px);right:0;z-index:100;align-items:center;gap:10px;white-space:nowrap;padding:8px 12px;border:1px solid var(--divider-color);border-radius:6px;background:var(--vh-surface-window);color:var(--vh-text-primary);font-size:13px;font-weight:400;pointer-events:none;}
  .author-badge:is(:hover,:focus-visible)>.author-tooltip{display:flex;}
  .board-color-bit{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,1fr);gap:16px;align-items:start;}
  .board-color-bit>label{min-width:0;}.special-bit-choices{display:grid;grid-template-columns:1fr 1fr;gap:8px;}
  .board-color-bit>.board-choice-field{display:grid;gap:8px;min-width:0;color:var(--vh-text-primary);font-size:13px;}
  .settings-board-editor .board-choice-field>.settings-board-colors,.board-connection-dialog .board-choice-field>.settings-board-colors{width:calc(100% - 60px);margin-inline:30px;}
  .board-connection-dialog .board-choice-field{margin:12px 0;}
  .settings-board-editor .special-bit-choices button,.board-connection-dialog .special-bit-choices button{padding:6px;min-width:0;border:1px solid var(--divider-color);background:transparent;}
  .special-bit-choices button[aria-pressed="true"]{border-color:var(--vh-text-accent);outline:1px solid var(--vh-text-accent);}
  .board-color-bit{--special-bit-height:62px;}
  .board-color-bit .settings-board-colors .board{height:var(--special-bit-height);}
  .settings-board-editor .special-bit-choices button{padding:12px 8px;}
  .board-connection-dialog .special-bit-choices button{padding:5px;}
  .special-bit-choices .cell{display:flex;align-items:center;justify-content:center;width:56px;max-width:100%;height:var(--special-bit-height);font-size:28px;flex:0 1 56px;}
  :host .board[data-finish="Black"]{background:#131516;}:host .board[data-finish="Black"] .cell,.special-bit-choices[data-finish="Black"] .cell{color:#f3f1e9;background:linear-gradient(#303233 49%,#252728 49%);}
  :host .board[data-finish="White"]{background:#d4d3cb;}:host .board[data-finish="White"] .cell,.special-bit-choices[data-finish="White"] .cell{color:#222526;background:linear-gradient(#f7f6f0 49%,#ecebe5 49%);}
  :host .board[data-finish] .cell[data-color="Heart"],.special-bit-choices .cell[data-color="Heart"]{color:#c83034;}
  ${buttonFamilyStyles}
  ${boardDetailsStyles}
  ${textThemeStyles}
  ${fieldValidationStyles}
  ${tabThemeStyles}
  :host .integer-stepper-buttons button{color:var(--vh-text-accent);font-size:16px;font-weight:600;}
`;
