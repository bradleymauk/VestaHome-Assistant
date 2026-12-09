import {boardDetailsStyles} from './board-details-editor.js';
import {boardFinishStyles} from './board-finish-styles.js';
import {quietTimeStyles} from './quiet-time-picker.js';
import {fieldValidationStyles} from './field-validation.js';
import {textThemeStyles} from './text-theme.js';
import {buttonFamilyStyles} from './button-families.js';
import {tabThemeStyles} from './tab-theme.js';
import {boardIdentityStyles} from './board-identity.js';
import {brandMarkStyles} from './brand-mark.js';
import {themedTooltipStyles} from './themed-tooltip.js';
import {recordListStyles,recordFrameStyles} from './record-row.js';
import {flagshipPreviewStyles,flagshipPreviewGeometry} from './preview-geometry.js';

export const styles = `
  ${boardIdentityStyles}
  ${brandMarkStyles}
  ${themedTooltipStyles}
  :host([workspace-error])>main{opacity:.12;filter:grayscale(1);pointer-events:none;user-select:none;}
  dialog.workspace-error{box-sizing:border-box;width:100%;height:100%;max-width:none;max-height:none;margin:0;border:0;border-radius:0;padding:32px;background:transparent;color:var(--vh-text-primary);}
  dialog.workspace-error[open]{display:grid;place-items:center;}
  :host([workspace-reconnecting]) :is(header,main){visibility:hidden;}
  :host([workspace-reconnecting]) dialog.workspace-error{background:var(--vh-surface-window);}
  .workspace-error-message nav:not(:has(>button:not([hidden]))){display:none;}
  .workspace-error-message button[hidden]{display:none;}
  dialog.workspace-error::backdrop{background:rgba(0,0,0,.78);}
  .workspace-error-message{box-sizing:border-box;max-width:720px;padding:32px;border:1px solid var(--vh-text-error);border-radius:12px;background:var(--vh-surface-window);text-align:center;}
  .workspace-error-message h2{margin:0 0 16px;color:var(--vh-text-error);font-size:28px;line-height:1.3;}
  .workspace-error-message p{font-size:16px;line-height:1.6;}
  .workspace-error-message [data-log-help]{color:var(--vh-text-secondary);font-size:14px;}
  .workspace-error-message nav{display:flex;align-items:center;justify-content:center;gap:16px;flex-wrap:wrap;margin-top:24px;}
  .screen-actions-menu{position:relative;flex:none;margin-inline-start:auto;}
  .screen-actions-menu>summary{list-style:none;cursor:pointer;display:grid;place-items:center;box-sizing:border-box;width:36px;height:36px;border:1px solid var(--divider-color);border-radius:6px;}
  .screen-actions-menu>summary::-webkit-details-marker{display:none;}
  .screen-actions-menu>summary>svg{width:20px;height:20px;fill:currentColor;}
  .screen-actions-choices{position:absolute;inset-inline-end:0;top:calc(100% + 6px);z-index:10;min-width:150px;padding:6px;border:1px solid var(--divider-color);border-radius:6px;background:var(--vh-surface-window);box-shadow:0 6px 16px #0008;}
  .screen-actions-choices>button{width:100%;white-space:nowrap;text-align:start;}
  .read-feedback{display:flex;align-items:center;gap:8px;min-width:0;}.read-feedback>p{margin:0;min-width:0;}.read-feedback>[data-read-retry]{flex:none;}
  .dialog-titlebar:has(>.screen-actions-menu){gap:8px;}.dialog-titlebar>.screen-actions-menu{order:1;}.dialog-titlebar:has(>.screen-actions-menu)>[data-dialog-dismiss]{order:2;margin-inline-start:0;}
  .rotation-refresh-notice{display:grid;flex:1;place-items:center;text-align:center;min-height:120px;}
  .rotation-refresh-notice[hidden]{display:none;}
  ${recordFrameStyles}
  [data-rotation-browser]{display:flex;flex:1;flex-direction:column;gap:8px;min-width:0;min-height:0;overflow:hidden;padding:8px;}
  .rotation-browser-rows{display:flex;flex-direction:column;gap:8px;flex:1;min-height:0;overflow:auto;}
  .rotation-browser-rows>.rotation-browse-row{flex:none;}
  [data-rotation-browser][hidden]{display:none;}
  :is(.schedule-panel,[data-rotation-browser]) button[data-retained-read-control]:disabled{opacity:1;}
  .rotation-browser-empty{display:grid;place-items:center;min-height:180px;text-align:center;}
  .category-sidebar>details[open]{display:flex;flex-direction:column;flex:1;min-height:0;overflow:auto;}
  .category-sidebar>details[hidden],.category-sidebar>details>summary[hidden]{display:none;}
  :is(.category-sidebar>details>summary,.library-recovery-details>summary,.settings-expander-summary){cursor:pointer;padding:5px 0;font-weight:700;display:flex;align-items:center;gap:8px;list-style:none;color:var(--vh-text-accent);}
  :is(.category-sidebar>details>summary,.library-recovery-details>summary,.settings-expander-summary)::-webkit-details-marker{display:none;}
  :is(.category-sidebar>details[open]>summary,.library-recovery-details[open]>summary,details[open]>.settings-expander-summary)>.settings-category-expander-icon>path{transform:rotate(90deg);}
  .settings-expander-summary{width:fit-content;max-width:100%;border-radius:6px;}
  .category-sidebar>details>summary{flex:none;color:var(--vh-text-accent);margin-block:5px;}
  .category-sidebar>.rotation-navigation-divider{flex:none;align-self:stretch;margin:5px 5px 5px 0;border:0;border-top:1px solid var(--divider-color);}
  .category-sidebar>.rotation-navigation-divider[hidden]{display:none;}
  .category-sidebar .rotation-categories{overflow:auto;min-height:0;flex:1;}
  .category-sidebar [data-rotation-add-category]{flex:none;align-self:center;margin-block:16px 10px;}
  .rotation-category-dragging .rotation-categories>button[data-rotation-drop]{outline:2px solid var(--vh-text-accent);outline-offset:-2px;border-radius:4px;}
  .rotation-category-dragging [data-rotation-add-category]{border:2px dotted var(--vh-text-accent);}
  .rotation-category-dragging [data-rotation-add-category][data-rotation-drop]{outline:2px solid var(--vh-text-accent);outline-offset:-2px;border-radius:4px;}
  .rotation-categories>button[data-category-drop="before"]{box-shadow:inset 0 2px var(--vh-text-accent);}
  .rotation-categories>button[data-category-drop="after"]{box-shadow:inset 0 -2px var(--vh-text-accent);}
  .rotation-categories>button.category-dragging{background:var(--vh-surface-action);}
  .durable-library.desktop-library [data-library-content]:has(>[data-rotation-browser]:not([hidden])){display:flex;flex-direction:column;overflow:hidden;}
  .durable-library [data-library-content]:has(>[data-rotation-browser]:not([hidden]))>:is([data-items],[data-carousel],[data-empty],.paging,.graphic-colors){display:none;}
  @media(max-width:600px){.record-row-header{gap:8px;}.record-row-header>.record-row-select{gap:8px;}.record-row-actions{gap:4px;}.rotation-browse-row>.rotation-carousel{margin-inline:8px;}}
  dialog[data-rotation-review] .rotation-review-help{margin:14px 0 0 25px;color:var(--vh-text-primary);white-space:pre-line;overflow-wrap:anywhere;}
  dialog[data-rotation-review]>label{display:grid;gap:6px;margin:14px 0 0 25px;min-width:0;}
  dialog[data-rotation-review]>footer{justify-content:flex-end;gap:var(--vh-action-gap);margin-top:24px;}
  dialog[data-rotation-review]:not([data-add-library-category])>[role="alert"]:empty{display:none;}
  dialog[data-rotation-review][data-rotation-collision]{width:min(720px,calc(100% - 40px));max-width:720px;}
  dialog[data-rotation-review]>.rotation-carousel{margin:14px 0 0 25px;min-width:0;}
  .category-sidebar [data-rotation-edit]{display:block;margin:8px 0 12px auto;width:44px;height:44px;padding:8px;}
  .category-sidebar [data-rotation-edit] svg{width:24px;height:24px;stroke:currentColor;fill:none;stroke-width:1.7;}
  .category-sidebar [data-rotation-edit][hidden]{display:none;}
  .rotation-categories>button{display:flex;align-items:center;gap:12px;background:transparent;border-color:transparent;}
  .rotation-categories>button[aria-pressed="true"]{background:var(--vh-surface-selected);border-color:var(--vh-text-accent);}
  .rotation-categories .rotation-category-name{min-width:0;overflow-wrap:anywhere;}
  .rotation-categories .category-count{flex:none;margin-inline-start:auto;text-align:right;font-variant-numeric:tabular-nums;color:var(--vh-text-secondary);}
  .rotation-categories,.library-record-rotation-categories{box-sizing:border-box;scrollbar-gutter:stable;padding-inline-end:8px;}
  :host :is(.rotation-categories,.library-record-rotation-categories)>button:focus-visible{outline-offset:-2px;}
  .rotation-categories{display:flex;flex-direction:column;gap:4px;min-height:0;overflow-y:auto;overflow-x:hidden;}.rotation-categories>button{box-sizing:border-box;display:flex;flex:none;align-items:center;gap:8px;width:100%;min-height:40px;text-align:left;min-width:0;background:transparent;border-color:transparent;}.rotation-categories>button>.rotation-category-name{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}.rotation-categories>button[aria-pressed="true"]{border-color:var(--vh-text-accent);background:var(--vh-surface-selected);}.category-sidebar select[aria-label="Saved rotations"]{width:100%;min-width:0;margin-block:8px}.category-sidebar details>input{box-sizing:border-box;width:100%;min-width:0}.category-sidebar details>button{max-width:100%;margin-top:8px}
  .rotation-publication{display:flex;justify-content:flex-end;align-items:end;gap:16px;margin-top:12px}.rotation-publication .publish-mode{display:flex;gap:8px}.rotation-publication small{display:block;margin-top:4px}
  .rotation-carousel{display:grid;grid-template-columns:32px minmax(0,1fr) 32px;gap:6px;min-width:0;align-items:center;}
  .desktop-library[data-library-view="boards"] [data-items],.rotation-carousel-items{color-scheme:dark;scrollbar-width:thin;scrollbar-color:var(--vh-surface-action) var(--vh-surface-inset);}
  :host,:host *{user-select:none;}
  .playground-room-setup{width:min(520px,calc(100vw - 40px));}
  .playground-room-setup .room-setup-error{height:64px;min-height:64px;overflow:auto;margin-block:16px;white-space:normal;}
  :host :is(input,textarea,[contenteditable]:not([contenteditable="false"])),:host [data-diagnostics-rows]>dd,:host [data-about-info]>dd{user-select:text;}
  .rotation-carousel-items{box-sizing:border-box;display:flex;gap:8px;overflow-x:auto;min-width:0;min-height:140px;padding:8px;background:var(--vh-surface-inset);border:1px solid var(--divider-color);border-radius:6px;scrollbar-width:thin;}
  [data-rotation-items]>.rotation-carousel-items{block-size:154px;overflow-y:hidden;}
  .rotation-carousel>[data-rotation-carousel-nav]{width:32px;min-width:32px;height:72px;padding:0;display:grid;place-items:center;background:var(--vh-surface-action);border:1px solid var(--divider-color);}
  .rotation-carousel>[data-rotation-carousel-nav]>svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;}
  .rotation-carousel-items>[data-occurrence]{position:relative;box-sizing:border-box;flex:0 0 230px;min-width:0;background:transparent;border-color:transparent;padding:8px;display:grid;gap:8px;align-content:center;font-weight:400;}
  .rotation-carousel-items>[data-occurrence][aria-selected="true"]{outline:2px solid var(--vh-text-accent);outline-offset:-2px;background:var(--vh-surface-selected);}
  .rotation-carousel-items>[data-occurrence]+[data-occurrence]::before{content:"";position:absolute;inset-block:8px;inset-inline-start:-5px;width:1px;background:var(--divider-color);pointer-events:none;}
  .rotation-carousel-items>[data-occurrence]>.board{position:relative;overflow:visible;width:210px;height:70px;min-width:210px;box-sizing:border-box;aspect-ratio:auto;gap:1px;padding:3px;pointer-events:none}.rotation-carousel .cell{font-size:6px}
  .rotation-carousel-items>[data-occurrence]:has(>.rotation-occurrence-status){grid-template-rows:auto auto 20px;gap:4px;padding-block:4px;}
  .rotation-occurrence-status{display:flex;gap:4px;align-items:center;justify-content:flex-end;min-height:20px;color:var(--vh-text-accent);}
  .rotation-occurrence-status svg{width:14px;height:14px;}
  .rotation-occurrence-status [data-board-status="synced"]{color:var(--vh-library-sync-color,#18bcf2);}
  .rotation-carousel-items>[data-occurrence]>.board>.author-preview{right:-10px;bottom:-5px;}
  .rotation-actions{display:flex;align-items:end;justify-content:flex-end;gap:8px;flex-wrap:wrap;margin-top:12px}.rotation-actions label{flex:1;min-width:100px}
  .rotation-actions input,.rotation-actions select{width:100%}
  .durable-library.desktop-library [data-library-content]:has(>[data-rotation-editor]:not([hidden])){display:grid;grid-template-rows:156px minmax(0,1fr);align-content:stretch;overflow:hidden;min-height:0;gap:8px;padding-right:0}
  .durable-library [data-rotation-editor]{grid-row:2;grid-column:1;display:flex;flex-direction:column;min-height:0;min-width:0;container-type:inline-size;}
  .rotation-draft-body{flex:1;min-height:0;overflow-y:auto;overflow-x:hidden;scrollbar-gutter:stable;padding:0 8px;}
  .rotation-draft-preview{border:1px solid var(--vh-text-accent);border-radius:6px;padding:12px;min-width:0;}
  .record-review-list{max-block-size:16rem;overflow:auto;padding-inline-start:2rem;}
  [data-mutation-pending="true"]{opacity:.55;}
  [data-move-pending="true"]{display:none!important;}
  [data-rotation-draft-drop="true"] .rotation-draft-preview{outline:2px solid var(--vh-text-accent);outline-offset:-2px;background:var(--vh-surface-selected);}
  .rotation-carousel [data-occurrence][data-drop-position="before"]::after,.rotation-carousel [data-occurrence][data-drop-position="after"]::after{content:"";position:absolute;inset-block:0;width:2px;background:var(--vh-accent-color);pointer-events:none;}
  .rotation-carousel [data-occurrence][data-drop-position="before"]::after{left:-4px;}.rotation-carousel [data-occurrence][data-drop-position="after"]::after{right:-4px;}
  .durable-library [data-rotation-editor] [data-transition]{display:grid;grid-template-columns:2fr 1fr 1fr;gap:8px;margin-top:12px}
  .durable-library [data-rotation-editor] [data-transition] label{display:grid;gap:4px;margin:0;min-width:0}
  .connected-computers{display:grid;gap:16px;min-width:0;}
  .settings-panel [data-gateway-enrollment]{height:auto;min-height:0;flex:none;margin:16px 25px;}
  .settings-panel [data-gateway-enrollment]>p{margin:12px 25px 16px;color:var(--vh-text-secondary);}
  .settings-panel [data-gateway-enrollment-requests]{list-style:none;display:grid;gap:12px;padding:0;margin:0 48px;}
  .connected-pairing-card{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px 24px;padding:16px 20px;border:1px solid var(--divider-color);border-radius:8px;background:var(--vh-surface-inset);min-width:0;}
  .connected-pairing-user{display:flex;align-items:center;gap:12px;min-width:0;overflow-wrap:anywhere;}
  .connected-pairing-user>.author-badge{flex:none;width:36px;height:36px;background:var(--vh-author-accent,var(--vh-accent-color));color:var(--vh-text-on-accent);}
  .connected-pairing-computer{grid-column:1;margin-inline-start:48px;color:var(--vh-text-secondary);overflow-wrap:anywhere;min-width:0;}
  .connected-pairing-actions{display:flex;gap:8px;grid-column:2;grid-row:1/3;align-self:center;justify-self:end;}
  .connected-pairing-actions button{min-height:44px;white-space:nowrap;}
  @media(max-width:600px){.settings-panel [data-gateway-enrollment-requests]{margin-inline:0;}.connected-pairing-card{gap:12px;padding:16px;}.connected-pairing-card>button{grid-row:3;grid-column:1;}}
  .settings-panel .connected-computers{margin-inline:25px;}
  .connected-computers .connected-empty{text-align:center;color:var(--vh-text-secondary);}
  .connected-computers :is(h3,h4,p){margin:0;overflow-wrap:anywhere;}
  .connected-computers :is(h3,h4){color:var(--vh-text-primary);}
  .connected-computers .connected-section-heading{background:transparent;padding:0;}
  .connected-computers :is(.connected-section-heading,.connected-group-heading){display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;}
  .connected-section-heading>span,.connected-computers small{color:var(--vh-text-secondary);font-size:12px;}
  .connected-section-heading>span{margin-inline-end:16px;}
  .connected-overview-divider{width:100%;margin:0;border:0;border-top:1px solid var(--divider-color);}
  .settings-gateway-consent.connected-overview-consent:not([hidden]){margin:0;}
  .connected-group{border:1px solid var(--divider-color);border-radius:8px;overflow:hidden;}
  .connected-group-heading{padding:12px 16px;background:var(--vh-surface-card);}
  .connected-role{display:inline-block;border:1px solid var(--divider-color);border-radius:12px;padding:3px 10px;font-size:12px;white-space:nowrap;}
  .connected-role.text-success{border-color:var(--vh-text-success);}
  .connected-role.error{border-color:var(--vh-text-error);}
  .connected-role.text-warning{border-color:var(--vh-text-warning);}
  .connected-computer-summary{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,36%) minmax(0,30%);align-items:center;gap:16px;padding:12px 16px;border-top:1px solid var(--divider-color);}
  .connected-computer-summary>strong{min-width:0;overflow-wrap:anywhere;}
  .connected-computer-summary>.connected-role{justify-self:center;max-width:100%;box-sizing:border-box;white-space:normal;text-align:center;}
  .connected-computer-summary>button{justify-self:end;max-width:100%;}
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
  .settings-panel .connected-group-heading{background:transparent;}
  .settings-panel .connected-computer-summary{padding-inline-start:48px;}
  .connected-user-identity{display:flex;align-items:center;gap:12px;min-width:0;color:var(--vh-text-primary);font-weight:600;overflow-wrap:anywhere;}
  .connected-user-identity>.author-badge{flex:none;}
  .connected-linked-computers .connected-role{margin-inline-start:12px;vertical-align:middle;}
  .connected-user-identity>h4{margin:0;font-size:inherit;color:var(--vh-text-primary);}
  .connected-profile-header{display:grid;grid-template-columns:36px minmax(0,1fr) 36px;align-items:center;gap:12px;margin:0 25px 16px;}
  .connected-profile-header>.connected-user-identity{justify-self:center;text-align:center;}
  .connected-profile-header>.connected-back{box-sizing:border-box;width:36px;min-width:36px;height:36px;min-height:36px;padding:6px;display:grid;place-items:center;}
  .connected-back>svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;}
  .settings-panel .connected-computers details>p{margin:12px 24px 0;color:var(--vh-text-secondary);}
  .connected-role-guide>select{display:block;margin:12px auto;}
  .connected-role-matrix{width:fit-content;max-width:100%;margin:12px auto;}
  .connected-role-matrix>section+section{border-top:1px solid var(--divider-color);margin-top:12px;padding-top:12px;}
  .connected-role-matrix h4{margin:0 0 4px;}
  .connected-role-matrix ul{list-style:none;margin:0;padding-inline-start:16px;}
  .connected-role-matrix li{display:grid;grid-template-columns:22px minmax(0,1fr);align-items:start;padding-block:2px;}
  .connected-role-matrix .text-success{color:var(--vh-text-success);}
  .connected-role-matrix .text-error{color:var(--vh-text-error);}
  .connected-role-review{margin-inline:24px;}
  .computer-removal-confirmation>h2,.computer-removal-confirmation .dialog-titlebar h2{color:var(--vh-text-error);}
  .computer-removal-confirmation>:is(p,.connected-access-review){margin-inline-start:24px;}
  :host .computer-removal-confirmation>footer>button[data-button-family="Destructive"]{background:var(--vh-text-error);border-color:var(--vh-text-error);color:var(--vh-text-on-accent);}
  .connected-access-review{--connected-review-inset:48px;}
  .connected-review-identities{display:grid;grid-template-columns:auto minmax(0,1fr);gap:12px 24px;margin:16px var(--connected-review-inset);}
  .connected-access-review>.connected-primary-user{margin-inline:var(--connected-review-inset);}
  .connected-primary-user>select{width:100%;box-sizing:border-box;}
  .connected-review-identities>:is(dt,dd){margin:0;overflow-wrap:anywhere;}
  .connected-role-review>ul{list-style:none;margin-inline-start:24px;padding-inline-start:20px;}
  .connected-role-review>ul>li{display:flex;align-items:center;gap:8px;margin-block:6px;overflow-wrap:anywhere;}
  .connected-new-role{color:var(--vh-text-accent);font-size:20px;font-weight:700;}
  select:not([multiple]){appearance:none;background-image:linear-gradient(45deg,transparent 40%,var(--vh-text-accent) 40% 60%,transparent 60%),linear-gradient(135deg,transparent 40%,var(--vh-text-accent) 40% 60%,transparent 60%);background-repeat:no-repeat;background-position:right 18px center,right 12px center;background-size:6px 6px;padding-inline-end:36px;}
  .settings-panel .connected-detail-block>:is(p,ul){box-sizing:border-box;padding-inline-start:24px;color:var(--vh-text-secondary);}
  .settings-panel .connected-detail-block>ul{padding-inline-start:48px;color:var(--vh-text-primary);}
  .settings-panel .connected-detail-block>:is(.connected-role-controls,.connected-link-controls){margin-inline-start:24px;width:calc(100% - 24px);}
  .connected-role-controls,.connected-link-controls{display:grid;align-items:end;gap:12px;width:100%;min-width:0;}
  .connected-role-controls{grid-template-columns:minmax(0,1fr) auto;}
  .connected-role-controls:has(>button:nth-child(3)){grid-template-columns:minmax(0,1fr) auto auto;}
  .connected-role-controls>select{width:100%;min-width:0;}
  .connected-role-controls>.connected-role-info{width:44px;min-width:44px;padding:0;display:grid;place-items:center;}
  .connected-role-info svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;}
  dialog.connected-role-permissions{box-sizing:border-box;width:min(680px,calc(100vw - 40px));max-width:none;max-height:calc(100dvh - 40px);overflow:auto;}
  .connected-permission-table{width:100%;border-collapse:collapse;}
  .connected-permission-table :is(th,td){padding:6px 8px;}
  .connected-permission-table :is(thead th,td){text-align:center;}
  .connected-permission-table :is(th:first-child,th[scope="row"]){text-align:start;}
  .connected-permission-table th[scope="row"]{font-weight:400;padding-inline-start:24px;color:var(--vh-text-secondary);}
  .connected-permission-table th[scope="rowgroup"]{border-top:1px solid var(--divider-color);padding-top:12px;}
  .connected-technical-table{width:100%;border-collapse:collapse;margin-top:12px;color:var(--vh-text-secondary);}
  .connected-technical-table th{text-align:start;vertical-align:top;font-weight:400;white-space:nowrap;padding:6px 20px 6px 0;}
  .connected-technical-table td{vertical-align:top;padding:6px 0;overflow-wrap:anywhere;}
  .connected-link-controls{grid-template-columns:minmax(140px,1fr) auto auto;}
  .connected-computer-picker{margin:0;width:100%;}
  .connected-computer-picker .computer-picker-identity{display:flex;align-items:center;gap:12px;min-width:0;white-space:normal;}
  .computer-picker-identity>.author-badge{flex:none;}
  .computer-picker-lines{display:grid;gap:2px;min-width:0;}
  .computer-picker-lines>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
  .computer-picker-lines>span:last-child{font-size:var(--vh-font-caption,12px);color:var(--vh-text-secondary);}
  :host .connected-computer-picker .area-options button.area-option{padding-inline-start:12px;}
  .connected-link-controls>button:last-child{grid-column:-2/-1;}
  .settings-panel :is(.connected-role-controls,.connected-link-controls)>.validated-field{margin:0;min-width:0;}
  .settings-panel :is(.connected-role-controls,.connected-link-controls) select{width:100%;max-width:none;height:44px;}
  .connected-role-controls>button,.connected-link-controls>button{height:44px;white-space:nowrap;}
  .connected-access-actions{display:flex;justify-content:flex-end;gap:var(--vh-action-gap);width:100%;}
  @media(max-width:640px){.connected-link-controls{grid-template-columns:repeat(2,minmax(0,1fr));}.connected-link-controls>.validated-field{grid-column:1/-1;}.connected-link-controls>button{white-space:normal;}.connected-role-controls{grid-template-columns:minmax(0,1fr) auto;}.connected-profile-header{margin-inline:12px;}.settings-panel .connected-computer-summary{padding-inline-start:36px;}}
  .board-identity-columns{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;align-items:start;}
  .board-identity-columns>label{min-width:0;position:relative;}.board-monitoring-row{display:flex;gap:24px;flex-wrap:wrap;}
  .inline-check,.board-monitoring-row>label{display:flex!important;align-items:center;gap:8px;}.inline-check input[type=checkbox],.board-monitoring-row input[type=checkbox]{width:16px!important;min-height:16px;margin:0!important;}
  .board-identity-columns [data-setup-discover]{position:absolute;right:0;top:0;padding:4px;min-width:28px;min-height:28px;}.board-identity-columns [data-setup-discover] svg{width:24px;height:24px;fill:none;stroke:var(--vh-text-accent);stroke-width:1.7;}
  .sharing-tabs{display:flex;gap:16px;border-bottom:1px solid var(--divider-color);margin:16px 0;}.computer-row{border-top:1px solid var(--divider-color);padding:16px 0;}.computer-row h4{margin:0;}.computer-row>label{display:inline-flex;gap:8px;align-items:center;margin:8px 24px 12px 0;}.computer-row>button{margin-right:8px;}.main-author-badge{margin-left:auto;}.configuration-import-error{width:min(520px,calc(100vw - 48px));}.configuration-import-error>p{white-space:normal;}
  .author-badge{display:inline-flex;align-items:center;justify-content:center;flex:none;width:28px;height:28px;border-radius:50%;background:var(--vh-author-accent,var(--vh-accent-color));color:var(--vh-text-on-accent);font-weight:600;font-size:14px;line-height:1;box-sizing:border-box;vertical-align:middle;}
  .author-badge.author-unknown{background:color-mix(in srgb,var(--vh-text-accent) 18%,var(--card-background-color));color:var(--vh-text-primary);border:1px solid color-mix(in srgb,var(--vh-text-accent) 55%,transparent);}
  .author-preview{position:absolute;right:-38px;bottom:0;}.library-inline-board-preview,.schedule-inline-preview,.history-panel [data-preview]{position:relative;}.profile-fixed{display:flex;justify-content:center;align-items:center;gap:12px;padding:22px 0;margin:0 0 16px;border-block:1px solid var(--divider-color);font-size:30px;}.profile-fixed .author-badge{width:36px;height:36px;font-size:20px;}
  .saved-author-metadata{display:grid!important;grid-template-columns:28px minmax(0,1fr);column-gap:15px;align-items:center;}.saved-author-metadata>.author-badge{grid-column:1;grid-row:1 / span 2;margin:3px 0;}.saved-author-metadata>.saved-board-name,.saved-author-metadata>time{grid-column:2;}.saved-author-metadata>time{margin-left:10px;}.history-label>time{margin-left:10px;}.history-select>.author-badge{margin:3px 15px 3px 0;}.schedule-select>.author-badge{grid-column:1;grid-row:1 / span 2;margin:3px 15px 3px 0;}.schedule-repeat{margin-left:20px;}
  .profile-setting>[data-profile-display],.profile-setting>[data-profile-editor]{display:flex;align-items:center;gap:8px;margin-top:8px;}.profile-setting [hidden]{display:none;}.profile-setting input{max-width:300px;min-width:0;}.profile-dialog{width:min(440px,calc(100vw - 48px));}.profile-dialog>input{box-sizing:border-box;width:100%;}.profile-dialog>p{white-space:normal;}
  :host{--vh-action-height:44px;--vh-action-gap:8px;--vh-action-feedback-gap:16px;--vh-action-section-gap:16px;}
  dialog footer{box-sizing:border-box;display:flex;align-items:center;justify-content:flex-end;gap:var(--vh-action-gap);height:var(--vh-action-height);min-height:var(--vh-action-height);max-height:var(--vh-action-height);flex:none;flex-wrap:nowrap;overflow:auto;margin:var(--vh-action-section-gap) 0 0;}
  dialog footer button{box-sizing:border-box;height:var(--vh-action-height);min-height:var(--vh-action-height);max-height:var(--vh-action-height);flex-shrink:0;}
  :host { --inline-board-preview-width:640px;display:block; color:var(--vh-text-primary); font:14px/1.5 var(--paper-font-body1_-_font-family,Roboto,system-ui,sans-serif); }
  /* WPF neutral tiers; HA's configured primary color owns accent states. */
  :host{--divider-color:#30353a;--primary-background-color:#111315;--secondary-background-color:#171a1d;--card-background-color:#1b1e21;--app-header-background-color:#111315;--vh-surface-window:#111315;--vh-surface-card:#1b1e21;--vh-surface-inset:#262a2e;--vh-surface-action:#3a3f44;--vh-surface-selected:var(--vh-surface-action);background:var(--vh-surface-window);color-scheme:dark;}
  :host{--vh-bit-red:#d8292f;--vh-bit-orange:#ee7722;--vh-bit-yellow:#f9cb24;--vh-bit-green:#258c4b;--vh-bit-blue:#2267b2;--vh-bit-violet:#794098;--vh-bit-white:#f5f3ec;--vh-bit-black:#151617;}
  :host([hidden]) { display:none; }
  :host([workspace]) { height:100vh;height:100dvh;overflow:hidden;display:flex;flex-direction:column;min-height:0; }
  :host([workspace])>header{flex:none;padding-block:8px;}
  :host([workspace])>main{flex:1;min-height:0;width:100%;overflow:auto;padding-block:8px;overscroll-behavior:contain;}
  :host([workspace])>main>.panel{padding-block:16px;margin-bottom:14px;}
  :host([workspace])>main>.panel:last-of-type{margin-bottom:0;}
  :host([workspace])>main>[data-notice]:empty{display:none;min-height:0;}
  * { box-sizing:border-box; }
  header { display:flex; align-items:center; gap:12px; padding:16px 20px; background:var(--app-header-background-color,var(--card-background-color)); color:var(--vh-text-primary); }
  header>.workspace-brand{display:block;flex:none;width:44px;height:44px;}
  .settings-section-divider{width:100%;border:0;border-top:1px solid var(--divider-color);margin:0 0 16px;}
  [data-publish-actions] form>div>label{margin:12px 25px;}
  [data-publish-actions] form>div>p{margin-inline:25px;}
  .publish-action-cards{display:grid;gap:16px;margin-inline:25px;}
  .publish-action-card{min-width:0;background:var(--vh-surface-inset);border:1px solid var(--divider-color);border-radius:12px;}
  .publish-action-board-title{display:flex;align-items:center;gap:12px;margin:0;padding:16px 20px;font-size:16px;font-weight:600;overflow-wrap:anywhere;}
  .publish-action-board-title>ha-icon{width:26px;height:26px;flex:none;color:var(--vh-text-secondary);}
  .publish-action-card-content{display:flex;align-items:center;gap:12px;border-top:1px solid var(--divider-color);padding:16px 20px 16px 83px;min-width:0;}
  .publish-action-card-content>ha-icon{flex:none;width:24px;height:24px;color:var(--vh-text-secondary);}
  .publish-action-identity{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:4px 12px;flex:1;min-width:0;}
  .publish-action-outcome{grid-column:1/-1;}
  .publish-action-card-actions{display:flex;gap:8px;align-items:center;margin-inline-start:auto;flex:none;}
  .script-state-badge{position:relative;display:inline-flex;align-items:center;justify-content:center;flex:none;width:24px;height:24px;margin-inline-start:auto;color:var(--vh-accent-color);}
  .script-state-badge>ha-icon{width:20px;height:20px;}
  .script-state-badge[data-action-state="unavailable"]{color:var(--vh-text-error);}
  .script-state-badge[data-action-state="unknown"]{color:var(--vh-text-secondary);}
  .publish-action-name{color:var(--vh-text-primary);overflow-wrap:anywhere;}
  a.publish-action-name{display:block;min-height:0;padding:0;border-radius:0;text-align:start;text-decoration:none;}a.publish-action-name:hover{text-decoration:underline;color:var(--vh-text-accent);}
  .publish-action-state,.publish-action-outcome,.publish-action-empty{color:var(--vh-text-secondary);}
  .publish-action-state,.publish-action-outcome{font-size:12px;overflow-wrap:anywhere;}
  .script-state-badge[data-action-state="ready"]{color:var(--vh-text-success);}.publish-action-state[data-action-state="unavailable"]{color:var(--vh-text-warning);}
  .publish-action-empty{flex:1;}.publish-action-card-content>button{margin-inline-start:auto;flex:none;max-width:100%;}
  .publish-action-picker{width:min(680px,calc(100vw - 32px));}
  .publish-action-picker-subtitle,.publish-action-picker-fields,.publish-action-picker>p{margin-inline:25px;}
  .publish-action-picker-fields{display:grid;gap:12px;}.publish-action-picker-fields label{display:grid;gap:8px;margin:0;}
  .publish-action-picker-fields input,.publish-action-picker-fields select{width:100%;min-width:0;max-width:none;}
  .publish-action-picker select[size]{background-image:none;}
  .publish-action-picker footer{display:flex;flex-wrap:wrap;gap:8px;justify-content:flex-end;}
  .publish-action-picker-subtitle .board-identity{padding:10px;border:1px solid var(--vh-accent-color);border-radius:6px;margin-block:10px;}
  .publish-action-picker .script-picker-list{border:1px solid var(--divider-color);border-radius:8px;min-height:200px;max-height:min(360px,42dvh);overflow:auto;background:var(--vh-surface-inset);}
  .script-picker-head{display:grid;grid-template-columns:minmax(0,1fr) 130px;gap:12px;padding:12px 44px 12px 44px;color:var(--vh-text-secondary);font-size:12px;border-bottom:1px solid var(--divider-color);}
  .script-picker-category{margin:0;padding:10px 12px;font-size:13px;border-bottom:1px solid var(--divider-color);color:var(--vh-text-primary);}
  :host .publish-action-picker button.script-picker-row{display:grid;grid-template-columns:24px minmax(0,1fr) 130px 24px;gap:10px;align-items:center;width:100%;min-height:48px;padding:10px 12px;border:1px solid transparent;border-bottom-color:var(--divider-color);border-radius:0;background:transparent;color:var(--vh-text-primary);text-align:start;}
  .script-picker-row>ha-icon{width:20px;height:20px;color:var(--vh-text-secondary);}
  .script-picker-row>span:not(.script-state-badge){min-width:0;overflow-wrap:anywhere;}
  .script-picker-area{color:var(--vh-text-secondary);font-size:12px;}
  :host .publish-action-picker button.script-picker-row[aria-selected="true"]{border-color:var(--vh-accent-color);background:color-mix(in srgb,var(--vh-accent-color) 18%,var(--vh-surface-inset));}
  :host .publish-action-picker button.script-picker-row:is(:hover,:focus){border-color:var(--vh-accent-color);}
  .publish-action-picker>.error:not(:empty){margin-top:10px;}
  @media(max-width:520px){.script-picker-head{grid-template-columns:minmax(0,1fr) 80px;padding-inline:44px;}:host .publish-action-picker button.script-picker-row{grid-template-columns:24px minmax(0,1fr) 80px 24px;gap:8px;}}
  @media(max-width:520px){.publish-action-cards{margin-inline:12px;}.publish-action-card-content{flex-wrap:wrap;padding-inline:70px 16px;}.publish-action-identity{flex-basis:calc(100% - 48px);}.publish-action-empty{flex-basis:100%;}.publish-action-picker-subtitle,.publish-action-picker-fields,.publish-action-picker>p{margin-inline:12px;}}
  h1 { font-size:20px; font-weight:500; margin:0; } h2 { font-size:16px; font-weight:500; margin:0; }
  main { padding:20px; max-width:1100px; margin:auto; }
  .target,.heading,.foot,.actions { display:flex; flex-wrap:wrap; align-items:center; gap:12px; justify-content:space-between; }
  .target { margin-bottom:18px; } label { display:grid; gap:5px; color:var(--vh-text-secondary); font-size:13px; }
  .target label { max-width:100%; min-width:0; } [data-name],.notice { overflow-wrap:anywhere; min-width:0; max-width:100%; }
  select,button,a,input { font:inherit; min-height:44px; border-radius:8px; padding:8px 12px; }
  select,input { color:var(--vh-text-primary); background:var(--card-background-color); border:1px solid var(--divider-color); max-width:100%; }
  button,a { border:0; background:transparent; color:var(--vh-text-accent); display:inline-flex; align-items:center; justify-content:center; gap:8px; cursor:pointer; }
  button:disabled { opacity:.45; cursor:not-allowed; }
  :is(button,select,a,input,summary):is(:focus,:focus-visible) { outline:2px solid var(--vh-accent-color); outline-offset:-2px; }
  :host .settings-layout nav>button:is(:focus,:focus-visible){outline:none;border-color:var(--vh-accent-color);box-shadow:0 0 0 1px var(--vh-accent-color);}
  .primary { background:var(--vh-accent-color); color:var(--vh-text-on-accent); }
  dialog footer button:not(.primary):not(.delete-button),.history-actions button:not(.primary):not(.delete-button),.saved-board-actions button:not(.primary):not(.delete-button),.schedule-panel [data-schedule-mutation]:not(.delete-button) { border:1px solid var(--divider-color);background:var(--secondary-background-color,var(--card-background-color)); }
  button.delete-button,.durable-library button.delete-button,.library-context button.delete-button { min-width:36px;min-height:36px;padding:8px;border:1px solid var(--vh-text-error);background:var(--vh-text-error);color:var(--vh-text-on-accent); }
  button.delete-button svg { width:20px;height:20px;flex:none;fill:none;stroke:currentColor;stroke-width:1.7; }
  button.delete-button{height:var(--vh-action-height);}
  button.delete-button[data-icon-only="true"]{width:46px;min-width:46px;max-width:46px;flex:0 0 46px;}
  .publish-action-state{margin-inline-end:15px;}
  dialog footer button.delete-button[data-icon-only="true"]{width:46px;min-width:46px;max-width:46px;padding:4px;flex:0 0 46px;}
  dialog footer button.delete-button[data-icon-only="false"]{width:auto;max-width:none;flex:0 0 auto;white-space:nowrap;padding:8px 20px;}
  dialog button:hover:not(:disabled) { box-shadow:inset 0 0 0 1px var(--vh-accent-color); }
  .panel { padding:18px; border:1px solid var(--divider-color); border-radius:12px; background:var(--card-background-color); margin-bottom:18px; }
  .heading { margin-bottom:14px; } .muted { color:var(--vh-text-secondary); font-size:12px; } .accent { color:var(--vh-text-accent); font-size:12px; }
  [data-playground-heading]{color:var(--vh-text-accent);font-weight:700;}
  .workspace-board>[data-current][data-connection-state]{position:relative;}
  .workspace-board>[data-current][data-connection-state]::after{content:'';position:absolute;right:8px;bottom:8px;width:9px;height:9px;border-radius:50%;background:#888;pointer-events:none;}
  .workspace-board>[data-current][data-connection-state="connected"]::after{background:var(--vh-text-success);}
  .workspace-board>[data-current][data-connection-state="virtual"]::after{background:#60a5fa;}
  .workspace-board>[data-current][data-connection-state="stale"]::after{background:var(--vh-accent-color);}
  .workspace-board { display:grid;grid-template-columns:54px minmax(0,1fr) 54px;gap:16px;align-items:center;container-type:inline-size; }
  /* Retain the old row footprint while centering a smaller board. The old
     board width is container minus its 54px rail/16px gap; its 6x22 cells have
     aspect 1.03, 9px housing padding and 2px gaps (60px across, 28px down). */
  .workspace-board::before { content:'';grid-column:1/3;grid-row:1;height:calc((100cqw - 70px - 60px) * 0.264783760 + 28px);pointer-events:none; }
  .workspace-board>.board,.workspace-board>.edit { min-width:0;grid-column:2;grid-row:1; }
  .workspace-board>.board-action-rail { grid-column:3;grid-row:1; }
  /* The standalone desktop page needs only its actual measured board height,
     not the legacy asymmetric spacer. Trim each housing modestly while keeping
     its bit geometry, centered editor capture and full action rail unchanged. */
  :host([workspace])>main>.panel>.workspace-board::before{content:none;}
  :host([workspace])>main>.panel>.workspace-board>:is(.board,.edit){width:96%;justify-self:center;}
  /* Wide desktop command chrome has a stable two-card budget. Cap both boards
     equally by available height; preserve readable bits and ordinary scrolling
     when a short viewport cannot fit that minimum or narrower controls wrap. */
  @media(min-width:1100px){:host([workspace])>main>.panel>.workspace-board>:is(.board,.edit){width:min(96%,max(400px,calc((100dvh - 528px) * ${flagshipPreviewGeometry.width/(2*flagshipPreviewGeometry.height)})));}}
  :host([workspace][note-playground])>main>.panel>.workspace-board::before{
    content:'';grid-column:2;justify-self:center;width:96%;height:auto;
    aspect-ratio:${flagshipPreviewGeometry.width}/${flagshipPreviewGeometry.height};
  }
  @media(min-width:1100px){:host([workspace][note-playground])>main>.panel>.workspace-board::before{
    width:min(96%,max(400px,calc((100dvh - 528px) * ${flagshipPreviewGeometry.width/(2*flagshipPreviewGeometry.height)})));
  }}
  .live-heading select { max-width:320px; }
  dialog.dashboard-handoff { width:min(640px,calc(100vw - 48px));max-height:calc(100vh - 48px);overflow:auto; }
  .dashboard-handoff li { margin-bottom:12px;line-height:1.45; }
  .dashboard-handoff input { width:100%;box-sizing:border-box; }
  .board-action-rail { display:flex;flex-direction:column;gap:8px;border-left:1px solid var(--divider-color);padding-left:8px;align-self:end; }
  .card-board-actions{display:flex;align-items:center;gap:8px;margin-inline-start:auto;}
  /* Redistribute the existing 8 + 24 + 18 px footer spacing evenly, without
     changing the card's natural size, dashboard grid or text scale. */
  ha-card>.card-shell{padding-block-end:0;}
  .card-shell>.heading{flex-wrap:nowrap;align-items:center;gap:12px;}
  .card-shell>.heading>h2{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
  .card-room{margin-inline-start:auto;min-width:0;max-width:50%;}
  .card-room .board-identity-room>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
  .card-shell>.foot{align-items:center;min-block-size:36px;margin-top:0;padding-block:25px;}
  .card-shell>.foot>[data-health],.card-shell>.foot>.read-feedback{align-self:center;}
  .card-shell>.foot [data-health]{font-size:12.6px;}
  .card-shell>.foot [data-compose]{font-size:14.7px;}
  .card-shell>[data-notice]:empty{display:none;}
  .card-shell>[data-notice]:not(:empty){padding-block-end:18px;}
  .card-shell:has(>[data-notice]:not(:empty))>.foot{padding-block:0;margin-top:8px;}
  .settings-board-location ha-icon{--mdc-icon-size:20px;color:var(--vh-text-accent);width:20px;height:20px;flex:none;}
  :host .card-board-actions [data-compose]{display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;height:36px;min-height:36px;padding:0 14px;}
  .dashboard-handoff [data-board]{display:flex;justify-content:center;margin-block:20px;}
  .dashboard-handoff [data-board]>.board-identity{flex:0 1 auto;width:auto;max-width:100%;}
  .board-action-rail button,.action-rail :is(button,a) { box-sizing:border-box;display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;min-width:36px;min-height:36px;padding:7px;border:1px solid var(--divider-color);background:var(--secondary-background-color,var(--card-background-color));flex:none; }
  .board-action-rail svg,.action-rail svg { width:18px;height:18px;flex:none;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round; }
  .board { display:grid; grid-template-columns:repeat(22,minmax(0,1fr)); grid-template-rows:repeat(6,minmax(0,1fr)); gap:2px; padding:9px; border-radius:6px; background:#131516; container-type:inline-size; }
  .cell { aspect-ratio:1.03; min-width:0; display:grid; place-items:center; color:#f3f1e9; background:var(--vh-bit-surface,linear-gradient(#303233 49%,#252728 49%)); font:500 clamp(10px,2.2cqw,20px)/1 ui-monospace,monospace; border-radius:1px; }
  :host([preview-style="simple"]),[data-preview-style="simple"]{--vh-bit-surface:#2b2e30;--vh-bit-white-surface:#f1f0e9;}
  [data-preview-style="realistic"]{--vh-bit-surface:linear-gradient(#303233 49%,#252728 49%);--vh-bit-white-surface:linear-gradient(#f7f6f0 49%,#ecebe5 49%);}
  :host([finish="White"]) .board { background:#d4d3cb; } :host([finish="White"]) .cell { color:#222526; background:var(--vh-bit-white-surface,linear-gradient(#f7f6f0 49%,#ecebe5 49%)); }
  .cell[data-color="Red"] { background:var(--vh-bit-red)!important; } .cell[data-color="Orange"] { background:var(--vh-bit-orange)!important; } .cell[data-color="Yellow"] { background:var(--vh-bit-yellow)!important; } .cell[data-color="Green"] { background:var(--vh-bit-green)!important; } .cell[data-color="Blue"] { background:var(--vh-bit-blue)!important; } .cell[data-color="Violet"] { background:var(--vh-bit-violet)!important; } .cell[data-color="White"] { background:var(--vh-bit-white)!important; } .cell[data-color="Black"] { background:var(--vh-bit-black)!important; }
  [data-graphic-color="Red"]{--graphic-color:var(--vh-bit-red);}[data-graphic-color="Orange"]{--graphic-color:var(--vh-bit-orange);}[data-graphic-color="Yellow"]{--graphic-color:var(--vh-bit-yellow);}[data-graphic-color="Green"]{--graphic-color:var(--vh-bit-green);}[data-graphic-color="Blue"]{--graphic-color:var(--vh-bit-blue);}[data-graphic-color="Violet"]{--graphic-color:var(--vh-bit-violet);}[data-graphic-color="White"]{--graphic-color:var(--vh-bit-white);}[data-graphic-color="Black"]{--graphic-color:var(--vh-bit-black);}
  :host .graphic-color-options button:is(:hover,:focus-visible,[aria-pressed="true"]){border-color:var(--vh-accent-color);outline:2px solid var(--vh-accent-color);outline-offset:-2px;}
  .cell[data-color="Heart"],:host([finish="White"]) .cell[data-color="Heart"] { color:#c83034; }
  .board[data-finish] .cell[data-color="Heart"] { color:#c83034; }
  .color-choices button[hidden]{display:none;}
  .active { box-shadow:inset 0 0 0 2px var(--vh-text-accent); }
  .selected { outline:2px solid var(--vh-text-accent);outline-offset:-2px; }
  .edit { position:relative; } .capture { position:absolute; inset:0; opacity:.01; width:100%; height:100%; resize:none; font-size:16px; cursor:text; }
  .edit:focus-within { outline:2px solid var(--vh-text-accent); outline-offset:-2px; border-radius:6px; }
  .foot { margin-top:8px; } .foot:has(>[data-health]){min-block-size:18px;} .foot>[data-health]{line-height:1.5;} .actions { border-top:1px solid var(--divider-color); margin-top:16px; padding-top:16px; align-items:end; }
  .panel>.foot>.read-feedback{inline-size:100%;min-block-size:var(--vh-action-height);}
  .panel>.foot>.read-feedback>[data-health]{flex:1;min-inline-size:0;overflow-wrap:anywhere;}
  .panel>.foot>.read-feedback>[data-read-retry]{box-sizing:border-box;block-size:var(--vh-action-height);}
  .panel>.foot>.read-feedback>[data-read-retry][hidden]{display:inline-flex!important;visibility:hidden;}
  .error { color:var(--vh-text-error); } .notice { min-height:24px; } ha-icon { width:20px; height:20px; }
  input[type="checkbox"],input[type="radio"]{accent-color:var(--vh-accent-color);}
  :host([workspace])>main>[data-notice],:host([workspace])>main>[data-copy-notice],:host([workspace])>main>[data-error]{text-align:center;}
  :host([workspace])>main>[data-notice].error:not(:empty){margin-top:10px;}
  :host([workspace])>main>[data-notice]:not(.error){display:none;}
  :host([workspace])>main>[data-error]:not(:empty){margin-top:10px;}
  :host([workspace])>main>[data-error]:not(:empty){margin-top:10px;}
  :host([workspace])>main>[data-copy-notice]{display:none;}
  [data-copy-notice]:empty,:host([workspace])>main>[data-error]:empty{display:none;}
  button[data-saved-feedback] svg{visibility:hidden;}
  .sr-only { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; border:0; }
  [hidden] { display:none!important; } .card-shell { padding:18px; } a { text-decoration:none; }
  .board-card-editor{display:grid;gap:12px;padding:12px;}
  .board-card-editor label{display:grid;gap:6px;}
  .board-card-editor .board-target-picker{--board-field-inset:0px;}
  .board-card-editor [role="status"]{margin:0;}
  .board-card-editor [role="status"]:empty{display:none;}
  dialog { max-width:560px; width:calc(100% - 48px); border:1px solid var(--divider-color); border-radius:12px; padding:20px; color:var(--vh-text-primary); background:var(--card-background-color); }
  dialog::backdrop { background:rgb(0 0 0 / .6); }
  .dialog-titlebar{display:flex;align-items:center;justify-content:space-between;gap:16px;margin:0 0 12px;flex:none}.dialog-titlebar h2{margin:0;min-width:0}
  .dialog-titlebar [data-dialog-dismiss]{flex:none;width:36px;min-width:36px;height:36px;min-height:36px;padding:8px;border:1px solid var(--divider-color);background:var(--secondary-background-color,var(--card-background-color));color:var(--vh-text-primary)}
  .dialog-titlebar svg{width:20px;height:20px;stroke:currentColor;stroke-width:1.7;fill:none}
  dialog textarea { width:100%; min-height:140px; margin:8px 0; font:16px/1.4 ui-monospace,monospace; color:var(--vh-text-primary); background:var(--card-background-color); border:1px solid var(--divider-color); white-space:pre; }
  .color-picker { position:fixed; margin:0; width:300px; } .color-picker h2 { margin-bottom:10px; }
  .color-choices { display:grid; grid-template-columns:repeat(3,1fr);gap:4px; } .color-choices button { display:grid; gap:5px; padding:8px; color:var(--vh-text-primary); }
  .color-swatch { width:30px; height:30px; border:1px solid var(--divider-color); justify-self:center; }
  .command-bar { display:grid;grid-template-columns:104px 160px minmax(0,1fr) minmax(160px,.65fr) 54px;grid-template-rows:auto minmax(34px,auto) 44px 44px;gap:8px 16px;align-items:stretch; }
  .command-group { display:grid;grid-row:1/span 4;grid-template-rows:subgrid;min-width:0;gap:8px 0;border-left:1px solid var(--divider-color);padding-left:16px; }
  [data-alignment-group] { grid-column:2; } .transition-group { grid-column:3; } .publish-group { grid-column:4; }
  .command-group h3 { grid-row:1;margin:0;color:var(--vh-text-secondary);font-size:12px;font-weight:400; }
  .library-actions,.action-rail { grid-row:1/span 4;display:flex;flex-direction:column;justify-content:center;gap:8px;min-width:0; }
  .library-actions { grid-column:1; } .library-actions button { width:100%;background:var(--secondary-background-color,var(--card-background-color));border:1px solid var(--divider-color); }
  /* Compact these five secondary workspace controls only. The mode housing
     includes its two border pixels; input/publication tracks keep 44px. */
  :host([workspace])>main .command-bar>.library-actions>button,:host([workspace])>main .command-bar>.publish-group .publish-mode>button{box-sizing:border-box;height:32px;min-height:32px;max-height:32px;padding:4px 12px;flex-shrink:0;}
  :host([workspace])>main .command-bar>.publish-group .publish-mode{box-sizing:border-box;height:34px;min-height:34px;max-height:34px;}
  .action-rail { grid-column:5;border-left:1px solid var(--divider-color);padding-left:8px; }
  .action-rail [aria-disabled="true"] { opacity:.45;cursor:not-allowed; }
  .transition-body { grid-row:2/span 3;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);grid-template-rows:subgrid;column-gap:12px;min-width:0; }
  .transition-type,.transition-controls { display:grid;grid-row:span 3;grid-template-rows:subgrid;min-width:0; }
  .transition-tuning,.transition-field { display:grid;grid-row:span 2;grid-template-rows:subgrid;min-width:0; }
  .transition-tuning { grid-template-columns:repeat(2,minmax(0,1fr));column-gap:12px; }
  [data-play]{width:100%;height:44px;min-width:0;}[data-play] svg{width:18px;height:18px;flex:none;fill:currentColor;}[data-play][data-preview-active="true"]{background:var(--vh-text-error);color:var(--vh-text-on-accent);}
  .field-label,.transition-tuning label { color:var(--vh-text-secondary);font-size:12px; }
  .field-label { align-self:end; } .transition-field>label { grid-row:1;align-self:end;margin:0; }
  .transition-tuning input { align-self:start;min-height:44px;width:100%;min-width:0; }
  .integer-stepper { display:grid;grid-template-columns:minmax(0,1fr) 32px;height:44px;min-height:44px;max-height:44px;min-width:0;align-self:start; }
  .integer-stepper input { box-sizing:border-box;width:100%;height:44px;min-height:44px;max-height:44px;min-width:0;margin:0;appearance:textfield;text-align:right;padding-left:8px;padding-right:8px;border-radius:6px 0 0 6px; }
  .integer-stepper input::-webkit-inner-spin-button,.integer-stepper input::-webkit-outer-spin-button { -webkit-appearance:none;margin:0; }
  .integer-stepper-buttons { display:grid;grid-template-rows:20px 4px 20px;height:44px;min-width:0; }
  .integer-stepper-buttons button { box-sizing:border-box;width:100%;min-width:32px;min-height:20px;height:20px;max-height:20px;margin:0;padding:0;line-height:1;font-size:10px;border:1px solid var(--divider-color);border-radius:0;background:var(--secondary-background-color,var(--card-background-color)); }
  .integer-stepper-buttons button:first-child { grid-row:1;border-radius:0 6px 0 0; } .integer-stepper-buttons button:last-child { grid-row:3;border-radius:0 0 6px 0; }
  .transition-controls [data-play] { grid-row:3;width:100%;min-height:44px;border:1px solid var(--divider-color);background:var(--secondary-background-color,var(--card-background-color)); }
  .publish-group>div:not(.publish-actions) { grid-row:3;position:relative; }
  .publish-mode { display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--divider-color);border-radius:8px; }
  .publish-mode button[aria-pressed="true"] { box-shadow:inset 0 0 0 1px var(--vh-text-accent);background:var(--secondary-background-color,transparent); }
  [data-schedule-help] { display:none; }
  .publish-actions { grid-row:4;display:grid; } .publish-actions [data-send] { min-height:44px;height:100%; }
  .transition-picker { position:relative;min-width:0;grid-row:2/span 2; }
  .transition-picker summary { display:flex; align-items:center; gap:8px; cursor:pointer; padding:8px; min-height:92px;height:100%; border:1px solid var(--divider-color); border-radius:8px; background:var(--card-background-color); list-style:none; }
  .transition-picker summary::after { content:'▾';margin-left:auto;color:var(--vh-text-accent); } .transition-picker summary:focus-visible { outline:2px solid var(--vh-text-accent);outline-offset:-2px; }
  .transition-picker summary .transition-text small { display:none; }
  .transition-options { position:fixed;inset:auto;margin:0;box-sizing:border-box;z-index:3;width:360px;max-height:360px;overflow:auto;padding:5px;border:1px solid var(--divider-color);border-radius:8px;background:var(--card-background-color);box-shadow:0 6px 24px rgb(0 0 0 / .35); }
  .transition-options button { box-sizing:border-box;display:grid;grid-template-columns:18px 76px minmax(0,1fr);align-items:center;width:100%;gap:0;text-align:left;justify-content:start;color:var(--vh-text-primary);border:1px solid var(--divider-color);border-radius:5px;height:78px;min-height:78px;padding:10px 12px;margin:3px 0;background:var(--vh-surface-card); }
  :host .transition-options button:is(:hover,:focus){background:var(--vh-surface-inset);box-shadow:none;outline:none;}
  :host .transition-options button:not([aria-pressed="true"]):hover{border-color:var(--divider-color);}
  :host .transition-options button:focus-visible{outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  .transition-options button[aria-pressed="true"] {border-color:var(--vh-text-accent);outline:none;background:var(--vh-surface-selected);}
  .transition-options button[aria-pressed="true"]{border-width:2px;padding:9px 11px;}
  .transition-options .transition-text{margin-inline-start:12px;font-size:12px;gap:5px;}
  .transition-options .transition-text strong{font-weight:600;font-size:12px;}
  .transition-options .transition-graphic{box-sizing:border-box;width:68px;height:42px;padding:4px;border-color:var(--divider-color);}
  .transition-selection-dot{width:10px;height:10px;flex:0 0 10px;border-radius:50%;background:var(--vh-accent-color);visibility:hidden;}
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
  .durable-library [data-drop-position="move"] { outline:2px solid var(--vh-text-accent);outline-offset:-2px;border-radius:4px; }
  .library-review [draggable="true"] { cursor:grab; }
  .library-review [data-drop-position="before"] { box-shadow:inset 0 3px var(--vh-text-accent); }
  .library-review [data-drop-position="after"] { box-shadow:inset 0 -3px var(--vh-text-accent); }
  .library-review .library-cards [data-drop-position="before"] { box-shadow:inset 3px 0 var(--vh-text-accent); }
  .library-review .library-cards [data-drop-position="after"] { box-shadow:inset -3px 0 var(--vh-text-accent); }
  .library-review [data-drop-position="move"] { outline:2px solid var(--vh-text-accent);outline-offset:-2px;border-radius:4px; }
  [data-move-filtered]{display:none!important;}
  [data-stale-page-recovery] [data-items]{visibility:hidden;}
  dialog[data-compact-save] { width:min(420px,calc(100% - 40px));max-width:420px; }
  dialog.owned-library-review[data-save-review]{box-sizing:border-box;width:min(420px,calc(100% - 40px));max-width:420px;max-height:90vh;overflow-y:auto;border-color:var(--vh-text-accent);padding:24px;font-size:12px;}
  dialog[data-save-review] h2{font-size:14px;font-weight:400;}
  dialog[data-save-review] [data-save-fields] p{color:var(--vh-text-secondary);}
  dialog[data-save-review] [data-save-fields] label{display:block;margin:20px 0;}
  dialog[data-save-review] [data-save-fields] input{box-sizing:border-box;width:calc(100% - 60px);margin-inline:30px;}
  dialog[data-save-review] [data-save-fields] .save-review-private{display:flex;align-items:center;gap:8px;}
  dialog[data-save-review] [data-save-fields] input[type="checkbox"]{width:auto;margin:0;}
  dialog[data-save-review] .save-review-category-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:16px;align-items:end;margin-inline:30px;}
  dialog[data-save-review] [data-save-fields] .save-review-category-row input:not([type="checkbox"]){width:100%;margin:0;}
  dialog[data-save-review] .save-review-action{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;color:var(--vh-text-accent);}
  dialog[data-save-review]>.board{margin:20px 24px;}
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
  :host dialog.durable-library[data-permanent-delete]{width:min(430px,calc(100% - 40px));max-width:430px;padding:24px;}
  :host dialog.durable-library[data-permanent-delete] .dialog-titlebar h2{color:var(--vh-text-error);font-size:14px;font-weight:400;}
  :host dialog.durable-library[data-permanent-delete] [data-dialog-dismiss]{display:none;}
  dialog[data-permanent-delete] :is([data-purge-names],[data-recovery-items]){list-style:disc;padding-inline-start:28px;max-height:min(180px,40dvh);overflow-y:auto;overflow-wrap:anywhere;}
  :host dialog.durable-library[data-permanent-delete]>p{margin-inline:0;}
  :host dialog.durable-library[data-permanent-delete]>footer{display:flex;flex-direction:row;justify-content:flex-end;align-items:center;margin-inline:0;}
  :host dialog.durable-library[data-permanent-delete]>footer>button:is([data-submit],[data-button-family="Destructive"]){min-width:72px;padding:8px 20px;background:var(--vh-text-error);border-color:var(--vh-text-error);color:var(--vh-text-on-accent);}
  .durable-library>.outcome:not(:has(button:not([hidden]))),.durable-library>[data-status]:empty{display:none;}
  .schedule-review .schedule-fields { grid-template-columns:minmax(0,2fr) minmax(0,1fr);align-items:end; }
  .schedule-review .schedule-fields>label { min-width:0; }
  .schedule-review .schedule-fields>label:first-child { grid-column:1/-1; }
  .schedule-review .schedule-fields :is(input,select) { width:100%;min-width:0; }
  .transition-graphic { display:grid;grid-template-columns:repeat(11,3px);gap:2px;padding:6px;border:1px solid var(--vh-accent-color);border-radius:1px; flex:none;background:var(--vh-surface-inset); }
  .transition-graphic span { width:3px;height:3px;background:var(--vh-text-primary); }
  .transition-graphic{width:68px;height:42px;place-content:center;}
  .alignment-controls { grid-row:3/span 2;border:0;padding:0;margin:0;min-width:0;flex:none;align-self:center; }
  .alignment-scope { grid-row:2;align-self:start;height:34px;box-sizing:border-box; }
  .alignment-scope>button { box-sizing:border-box;height:32px;min-height:32px;padding:4px 8px; }
  .alignment-controls>div { display:grid;grid-template-columns:repeat(3,44px);gap:4px; }
  .alignment-controls button { padding:8px;border:1px solid var(--divider-color);color:var(--vh-text-primary);background:var(--card-background-color); }
  .alignment-controls svg { width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.4;stroke-linecap:round;overflow:visible; }
  .alignment-controls path { vector-effect:non-scaling-stroke; }
  .saved-board-actions{gap:var(--vh-action-gap)!important;}
  .saved-board-actions button,.history-actions button,.settings-category-actions button{box-sizing:border-box;height:36px;min-height:36px;max-height:36px;flex-shrink:0;padding-block:6px;}
  .saved-inline-editor button{height:44px;min-height:44px;max-height:44px;}
  input:disabled { opacity:.45; }
  @media(max-width:1100px) { .command-bar { grid-template-columns:104px 160px minmax(0,1fr) 54px; } .publish-group { grid-column:2/4;grid-row:5;grid-template-rows:auto auto 44px;border-top:1px solid var(--divider-color);padding-top:12px; } .publish-group>div:not(.publish-actions) { grid-row:2; } .publish-actions { grid-row:3; } .action-rail { grid-column:4; } }
  @media(max-width:700px) { .command-bar { grid-template-columns:minmax(0,1fr) 54px;grid-template-rows:auto; } .library-actions { grid-column:1;grid-row:1;flex-direction:row; } .command-group { grid-column:1;grid-row:auto;grid-template-rows:auto auto 44px 44px;border-left:0;padding:0; } .publish-group { grid-template-rows:auto auto 44px;padding-top:12px; } .action-rail { grid-column:2;grid-row:1/span 4;justify-content:start; } }
  .history-panel { width:min(980px,calc(100% - 40px));max-width:980px;height:min(660px,calc(100dvh - 48px));max-height:calc(100dvh - 48px);overflow:hidden; }
  .history-panel[open]{display:flex;flex-direction:column;gap:8px}
  .history-panel [data-entries] { display:grid;gap:6px;flex:1;min-height:0;align-content:start;overflow:auto; }
  .history-panel .board.rotation-history-preview {display:block;aspect-ratio:auto;grid-template-columns:none;max-width:none;width:100%;box-sizing:border-box;background:transparent;padding:0;}
  .rotation-history-preview [data-thumbnail]>.author-preview{right:-3px;bottom:-4px;pointer-events:auto;}
  .history-panel [data-entries] button { text-align:left;overflow-wrap:anywhere; }
  .settings-board-card:focus-within{outline:2px solid var(--vh-text-accent);outline-offset:-2px}
  .history-panel .history-select{color:var(--vh-text-primary)}
  :host .history-panel button.history-select,:host .schedule-panel button.schedule-select{background:transparent;border-color:transparent;border-radius:0;color:var(--vh-text-primary);}
  .manage-panel .history-actions,.manage-panel .schedule-row>button:not(.schedule-select){align-self:center;}
  .durable-library input[aria-invalid="true"],.settings-panel input[aria-invalid="true"]{border:2px solid var(--vh-text-error);outline-color:var(--vh-text-error)}
  .durable-library input[aria-invalid="true"]:focus,.settings-panel input[aria-invalid="true"]:focus{outline:2px solid var(--vh-text-error);outline-offset:-2px;border-color:var(--vh-text-error)}
  .durable-library [data-items],.history-panel [data-entries],.schedule-panel [data-rows],.settings-board-list{scrollbar-gutter:stable both-edges;box-sizing:border-box;padding-inline:8px}
  .history-select { display:grid;grid-template-columns:46px 28px minmax(0,1fr);gap:15px;align-items:center;min-width:0;width:100%;background:transparent;padding:8px; }
  .history-actions { display:flex;gap:6px;padding-right:8px; }
  .history-actions [data-row-action="load"]{min-width:148px;justify-content:center;}
  @media(max-width:700px){
    .history-panel .history-row{grid-template-columns:minmax(0,1fr);}
    .history-panel .history-actions{justify-content:flex-end;padding:0 8px 8px;}
  }
  .history-initial { display:grid;place-items:center;width:38px;height:38px;border:1px solid var(--vh-accent-color);border-radius:4px;background:linear-gradient(to bottom,#242729 49%,#111 49%,#111 52%,#242729 52%);color:#fff;font-size:22px; }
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
  select[data-category-picker] option[data-category-add]{text-align:center;font-weight:600;background:var(--vh-accent-color);color:var(--vh-text-on-accent);}
  [data-save-board]>label>:is(input,select){box-sizing:border-box;width:calc(100% - 60px);margin-inline:30px;}[data-category-create]>footer{margin-top:42px;}
  select[data-category-picker] hr[data-category-add-separator]{border:0;border-top:1px solid var(--divider-color);margin:8px 0;}
  @supports(appearance:base-select){
    select[data-category-picker]{background-image:none;}
    select[data-category-picker]::picker-icon{color:var(--vh-text-accent);}
    select[data-category-picker],select[data-category-picker]::picker(select){appearance:base-select;}
    select[data-category-picker]::picker(select){background:var(--vh-surface-window);color:var(--vh-text-primary);border:1px solid var(--divider-color);border-radius:8px;padding:6px;}
    select[data-category-picker] option[data-category-add]{display:block;text-align:center;min-height:36px;margin:8px auto 2px;padding:6px 24px;border:1px solid var(--vh-accent-color);border-radius:6px;}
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
  .schedule-panel {box-sizing:border-box;width:min(920px,calc(100vw - 32px));max-width:920px;height:min(720px,85vh);overflow:auto;}.schedule-confirm{width:min(580px,90vw);max-width:580px;}
  .schedule-editor.schedule-editor-inline[open]{position:static;box-sizing:border-box;width:100%;max-width:none;max-height:60vh;min-height:0;overflow:auto;margin:0;flex:0 1 auto;}
  .schedule-editor .schedule-target-field,.schedule-editor .schedule-fields>label,.schedule-editor .schedule-date-field{display:block;margin-block-start:18px;}
  .schedule-editor .schedule-fields>label> :is(input,select){margin:6px 0 0 16px;width:calc(100% - 16px);}
  .schedule-editor .board-target-picker{--board-field-inset:16px;margin-block-start:6px;}
  .publish-group[data-schedule-mode]>div:has(>.publish-mode){grid-row:2;}
  .publish-group[data-schedule-mode]>div{grid-column:1;}
  .publish-group[data-schedule-mode]>.inline-schedule-date{grid-row:3;align-self:start;}
  .inline-schedule-date input{box-sizing:border-box;width:100%;min-width:0;}
  .schedule-editor .schedule-calendar-field{margin:6px 0 0 16px;}
  .schedule-calendar-field{min-width:0;}
  .schedule-calendar-field>input[hidden]{display:none!important;}
  .schedule-calendar-field>button{display:flex;width:100%;min-height:44px;align-items:center;justify-content:space-between;gap:8px;padding:0 10px;background:var(--vh-surface-inset);text-align:start;}
  .schedule-calendar-field>button svg{display:block;flex:none;width:18px;height:18px;fill:none;stroke:var(--vh-text-accent);stroke-width:1.7;}
  .schedule-calendar[popover]{position:fixed;inset:auto;margin:0;padding:10px;max-width:calc(100vw - 16px);border:1px solid var(--vh-text-accent);border-radius:8px;background:var(--vh-surface-window);color:var(--vh-text-primary);}
  .schedule-calendar-header{display:grid;grid-template-columns:auto 1fr auto;gap:8px;align-items:center;text-align:center;margin-bottom:6px;}
  .schedule-calendar-days{display:grid;grid-template-columns:repeat(7,minmax(32px,1fr));gap:2px;text-align:center;}
  .schedule-calendar-days>span{font-size:12px;color:var(--vh-text-secondary);}
  .schedule-calendar :is(button,.schedule-calendar-days>button){min-height:32px;padding:3px 6px;font-size:13px;}
  .schedule-calendar button[aria-pressed="true"]{border-color:var(--vh-text-accent);color:var(--vh-text-accent);background:var(--vh-surface-selected);}
  .schedule-calendar-time{display:flex;align-items:end;justify-content:space-between;gap:8px;margin-top:10px;}
  .schedule-calendar-time-fields{display:grid;gap:4px;}
  .schedule-calendar-time-options{display:flex;gap:6px;--board-field-inset:0px;}
  .schedule-calendar-time-options .area-picker{width:64px;}
  .schedule-calendar-hour .area-picker{width:max-content;min-width:96px;}
  .schedule-calendar-hour .area-trigger{white-space:nowrap;}
  .schedule-calendar-time-options .area-trigger{justify-content:space-between;}
  .schedule-calendar-time-options .area-picker .area-options button.area-option{justify-content:center;padding-inline:6px;white-space:nowrap;}
  .publish-group[data-schedule-mode]>.publish-actions{grid-row:4;grid-template-columns:44px minmax(0,1fr);gap:4px;}
  .publish-group[data-schedule-mode="false"] :is(.inline-schedule-date,.inline-schedule-recurrence){visibility:hidden;}
  .publish-group[data-schedule-mode="false"] .inline-schedule-recurrence{display:none;}
  .publish-group[data-schedule-mode="false"]>.publish-actions{grid-row:3 / 5;grid-template-columns:minmax(0,1fr);}
  .inline-schedule-recurrence{position:relative;display:grid;place-items:center;box-sizing:border-box;height:44px;border:1px solid var(--divider-color);border-radius:8px;background:var(--vh-surface-action);}
  .inline-schedule-recurrence:focus-within{outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  .inline-schedule-recurrence svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;pointer-events:none;}
  .inline-schedule-recurrence select{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer;}
  @media(max-width:1100px){.publish-group[data-schedule-mode]{grid-template-rows:auto auto 44px 44px;}}
  .manage-panel{width:min(980px,calc(100vw - 40px));max-width:980px;height:min(660px,calc(100dvh - 48px));max-height:calc(100dvh - 48px);overflow:hidden}.manage-panel[open]{display:flex;flex-direction:column;gap:8px}
  .manage-tabs{display:flex;gap:8px;flex:none;border-bottom:1px solid var(--divider-color)}
  .manage-panel .manage-header{display:flex;align-items:center;flex:none;min-height:44px;background:var(--vh-surface-card);border:1px solid var(--divider-color);border-radius:24px;padding:0 12px;gap:16px;}
  .manage-panel .manage-tabs{justify-content:start;align-items:center;border:0;gap:0;}
  .manage-calendar-link{margin-inline-start:auto;flex:none;display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;min-height:26px;padding:0 12px;border:1px solid var(--divider-color);border-radius:6px;background:var(--vh-surface-action);color:var(--vh-text-primary);text-decoration:none;}
  .manage-calendar-link:is(:hover,:focus-visible){border-color:var(--vh-text-accent);outline:2px solid var(--vh-accent-color);outline-offset:-2px;}
  [data-manage-body]{min-height:0;flex:1;display:flex;flex-direction:column}.manage-panel [data-managed-panel]{position:static;box-sizing:border-box;width:100%;max-width:none;height:auto;max-height:none;margin:0;padding:0;border:0;background:transparent;flex:1;min-height:0}
  .manage-panel [data-managed-panel]:not([open]){display:none}.manage-panel [data-managed-panel]>.dialog-titlebar{display:none}.manage-panel .schedule-panel[open]{display:flex;flex-direction:column;gap:8px}.manage-panel .schedule-panel [data-rows]{overflow:auto;min-height:0;flex:1}
  .manage-panel .manage-collection{display:flex;flex-direction:column;gap:8px;flex:1;min-height:0;border:1px solid var(--divider-color);border-radius:12px;padding:20px;background:var(--vh-surface-card);overflow:hidden;}
  .schedule-panel .note-schedule-kind{align-self:start}
  .manage-panel :is([data-rows],[data-entries]){border:1px solid var(--divider-color);border-radius:8px;background:var(--secondary-background-color,var(--card-background-color));padding:12px;}
  .manage-panel :is([data-list-state="empty"],[data-list-state="not-enabled"],[data-list-state="loading"]){display:flex;align-items:center;justify-content:center;text-align:center;color:var(--vh-text-secondary);padding:20px;}
  .manage-panel [data-managed-panel]>footer{margin:0;}
  .manage-panel footer :is([data-status],[data-notice]){flex:1 1 180px;min-width:0;max-height:44px;overflow:auto;margin:0;overflow-wrap:anywhere;}
  .manage-panel footer :is([data-status],[data-notice]):empty{display:none;}
  .manage-panel footer :is([data-status],[data-notice]).error:not(:empty){margin-top:10px;}
  .manage-panel [data-managed-panel]>footer button{flex-shrink:0;}
  .schedule-fields{display:grid;grid-template-columns:minmax(0,2fr) minmax(120px,1fr);gap:16px;}.schedule-fields input,.schedule-fields select{width:100%;box-sizing:border-box;}
  .schedule-editor .board .cell{font-size:10px;}
  .schedule-editor [data-quiet-approval-label]:not([hidden]){display:flex;align-items:center;gap:8px;}
  .schedule-editor [data-quiet-approval]{width:18px;height:18px;min-height:18px;flex:0 0 18px;margin:0;}
  .schedule-row span{overflow-wrap:anywhere;}
  .schedule-actions .edit-button{width:36px;height:36px;padding:7px;flex:none;}
  .schedule-actions .edit-button svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;}
  .schedule-row>.schedule-reason{grid-column:1/-1;grid-row:2;text-align:center;color:var(--vh-text-error);margin:10px 0 0;}
  .schedule-row:has(>.schedule-reason)>.schedule-inline-preview{grid-row:3;}
  .record-preview-caption{text-align:center;margin:10px 0;}
  .schedule-row .schedule-select{display:grid;grid-template-columns:46px 28px minmax(0,1fr) auto auto;gap:4px 15px;text-align:left;align-items:center;min-width:0;background:transparent;border-color:transparent}
  .schedule-select>.schedule-device-bit{grid-row:1 / span 2;grid-column:1}.schedule-select>.author-badge{grid-row:1 / span 2;grid-column:2;margin:3px 0}.history-select>.author-badge{margin:3px 0}
  .schedule-board-name{grid-row:1;grid-column:3}.schedule-time{grid-row:2;grid-column:3;margin-inline-start:10px;font-size:.85em;color:var(--vh-text-secondary)}
  .schedule-repeat{grid-row:1;grid-column:4}.schedule-state{grid-row:1;grid-column:5}.schedule-zone{grid-row:3;grid-column:3/-1;font-size:.85em;color:var(--vh-text-secondary)}.schedule-reason{grid-row:4;grid-column:1/-1;color:var(--vh-text-error)}
  .schedule-ownership{grid-row:4;grid-column:3/-1;color:var(--vh-text-secondary);font-size:.85em}.schedule-select:has(.schedule-ownership)>.schedule-reason{grid-row:5}
  .schedule-row .schedule-inline-preview{grid-column:1/-1;box-sizing:border-box;justify-self:center;width:min(calc(100% - 38px),var(--inline-board-preview-width,640px));margin:8px 38px 8px 0}
  .schedule-select[aria-expanded="true"]{outline:1px solid var(--vh-text-accent)}
  @media(max-width:700px){
    .schedule-panel .schedule-row{grid-template-columns:minmax(0,1fr);align-items:start;}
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
  .settings-panel{--settings-section-inset:15px;--settings-diagnostics-inset:calc(18px + 30px);--settings-about-inset:24px;--settings-footer-height:44px;width:min(975px,calc(100vw - 48px));max-width:975px;height:min(810px,calc(100dvh - 48px));max-height:calc(100dvh - 48px);overflow:hidden}
  .settings-panel[open]{display:grid;grid-template-rows:auto minmax(0,1fr) var(--settings-footer-height);gap:12px}
  .settings-panel>.dialog-titlebar,.settings-panel>p{margin:0}.settings-panel>p{color:var(--vh-text-secondary)}
  .settings-body .settings-animation{display:flex;align-items:center;gap:8px}.settings-body .settings-animation input{width:18px;min-height:18px;height:18px}.settings-speed{width:140px;max-width:100%}
  .settings-body [data-board-rows]{max-height:320px;overflow-y:auto;scrollbar-gutter:stable;padding-right:12px}.settings-body [data-board-rows] label{display:grid;grid-template-columns:minmax(0,1fr) minmax(100px,180px);align-items:center;gap:12px}.settings-body [data-board-rows] span{overflow-wrap:anywhere}
  .settings-body #settings-boards:not([hidden]){height:100%;min-height:0;display:flex;flex-direction:column;}
  [data-board-settings],[data-board-settings]>form{display:flex;flex-direction:column;flex:1;min-height:0;}
  .settings-body .settings-board-list{flex:1;min-height:0;max-height:none;}
  .settings-board-list>.settings-board-card[hidden]{display:none}
  .settings-board-card{display:grid;grid-template-columns:minmax(0,2.5fr) minmax(120px,1fr);gap:12px;align-items:start;padding:16px 12px;border-bottom:1px solid var(--divider-color);border-radius:6px;}
  .settings-board-card[data-editing="true"]{outline:1px solid var(--vh-text-accent);outline-offset:-1px;border-radius:8px;}
  .settings-board-identity{grid-column:1/-1;display:flex;gap:12px;align-items:center;justify-content:space-between;overflow-wrap:anywhere;}
  .settings-board-identity>strong{color:var(--vh-text-accent);font-size:16px;font-weight:500;}
  .settings-board-location{display:flex;align-items:center;gap:8px;text-align:right;max-width:45%;}
  .settings-board-location svg{width:19px;height:19px;flex:none;fill:none;stroke:var(--vh-text-accent);stroke-width:1.4;stroke-linecap:round;stroke-linejoin:round;}
  .settings-board-thumbnail{width:min(100%,480px);justify-self:end;pointer-events:none;container-type:inline-size;}.settings-board-thumbnail .cell{font-size:2.6cqi;}
  .settings-board-thumbnail{position:relative;}
  .settings-board-thumbnail[data-hidden-preview]::after{content:'';position:absolute;inset:0;background:rgb(0 0 0 / 65%);border-radius:inherit;z-index:1;}
  .settings-hidden-board-mark{position:absolute;inset:0;display:grid;place-items:center;color:var(--vh-text-secondary);z-index:2;}
  .settings-hidden-board-mark svg{width:56px;height:56px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;}
  .settings-board-card>.settings-board-thumbnail{margin-inline-start:25px;width:min(calc(100% - 25px),480px);}
  .settings-board-actions{--settings-board-action-size:36px;display:grid;grid-template-columns:repeat(4,var(--settings-board-action-size));grid-template-rows:minmax(var(--settings-board-action-size),auto) repeat(2,var(--settings-board-action-size));gap:var(--vh-action-gap);align-items:center;justify-content:center;align-self:center;}
  .settings-board-read-status{grid-column:1/-1;grid-row:1;font-size:12px;line-height:1.5;white-space:pre-line;}
  .settings-board-actions>.delete-button[data-icon-only="true"]{grid-column:1;grid-row:2;width:var(--settings-board-action-size);min-width:var(--settings-board-action-size);max-width:var(--settings-board-action-size);}
  .settings-board-actions>.edit-button{grid-column:2;grid-row:2;}
  .settings-board-actions>.settings-board-visibility{grid-column:3;grid-row:2;}
  .settings-board-actions>.settings-board-default{grid-column:4;grid-row:2;}
  .settings-board-actions .settings-board-test{grid-column:1/-1;grid-row:3;width:100%;min-width:0;padding:6px;white-space:nowrap;}
  @media(max-width:520px){.settings-board-card{grid-template-columns:minmax(0,1fr);}.settings-board-actions{justify-content:flex-start;}.settings-board-read-status{flex-basis:auto;}}
  .settings-board-actions button{box-sizing:border-box;display:grid;place-items:center;width:var(--settings-board-action-size);height:var(--settings-board-action-size);min-width:var(--settings-board-action-size);min-height:var(--settings-board-action-size);margin:0;padding:7px;border:1px solid var(--divider-color);background:var(--vh-surface-action);color:var(--vh-text-primary);}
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
  .board-connection-dialog[data-setup-form] [data-setup-discover] svg,.settings-board-editor [data-setup-discover] svg{display:block;flex:none;width:24px;height:24px;}
  .board-connection-dialog[data-setup-form]>div:not(.dialog-titlebar){scrollbar-gutter:auto;}
  .board-connection-dialog>div:not(.dialog-titlebar),.board-connection-dialog>.error{margin-inline:25px;}
  .board-connection-dialog label>input{width:calc(100% - 60px);margin-inline:30px;}
  .board-setup-options{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;width:100%;}
  .board-setup-options button{display:grid;grid-template-rows:24px 20px;gap:12px;align-items:center;justify-items:center;align-content:center;min-height:140px;font-size:18px;border:1px solid var(--vh-text-secondary);background:var(--vh-surface-card);}
  .board-setup-options small{font-size:13px;line-height:20px;}
  .board-connection-dialog [data-setup-stage="api"]{display:flex;align-items:safe center;justify-content:center;}
  .board-setup-options .board{width:min(100%,160px);}
  .board-type-preview{display:grid;align-items:center;width:100%;aspect-ratio:${flagshipPreviewGeometry.width}/${flagshipPreviewGeometry.height};}
  .board-import-configuration{display:flex;gap:8px;align-items:center;}.board-import-configuration svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.8;}footer>.board-import-configuration{margin-inline-end:auto;}
  dialog.board-connection-dialog[data-setup-types="true"]{width:min(1120px,calc(100vw - 48px));max-width:min(1120px,calc(100vw - 48px));}.board-type-cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;margin-block:20px;}.board-type-cards>button{display:flex;flex-direction:column;justify-content:center;align-items:center;gap:24px;min-height:270px;padding:20px;border:1px solid var(--divider-color);background:var(--vh-surface-window);color:var(--vh-text-primary);}.board-type-cards>button:not(:disabled){border-color:var(--vh-text-accent);}.board-type-cards small{font-style:italic;color:var(--vh-text-secondary);min-height:16px;}.board-type-cards .board{width:100%;box-sizing:border-box;}.board-type-array{display:grid;grid-template-columns:1fr 1fr;gap:3px;width:100%;}.board-type-array .board{gap:1px;padding:3px;}.board-setup-types>.board-type-playground{display:block;margin:40px auto 12px;}.settings-board-colors .board[data-appearance-sample],.settings-about-board{grid-template-rows:repeat(3,minmax(0,1fr));}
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
  .board[data-finish="White"]{background:#d4d3cb;}.board[data-finish="White"] .cell{color:#222526;background:var(--vh-bit-white-surface,linear-gradient(#f7f6f0 49%,#ecebe5 49%));}
  .board[data-finish="Black"]{background:#131516;}.board[data-finish="Black"] .cell{color:#f3f1e9;background:var(--vh-bit-surface,linear-gradient(#303233 49%,#252728 49%));}
  .settings-layout{display:grid;grid-template-columns:170px minmax(0,1fr);gap:20px;min-height:0;overflow:hidden}
  .settings-layout nav,.settings-body{border:1px solid var(--divider-color);border-radius:12px;padding:12px;min-width:0}
  .settings-layout nav{display:flex;flex-direction:column;gap:4px;align-items:stretch;overflow:auto;scrollbar-gutter:stable}
  .settings-body{overflow:auto;scrollbar-gutter:stable;min-height:0}.settings-body>section{min-width:0}
  #settings-home-assistant label{display:grid;gap:8px;margin:12px 0;}
  #settings-home-assistant select,#settings-home-assistant input{width:100%;max-width:none;min-width:0;}
  #settings-home-assistant select[size]{background-image:none;}
  #settings-home-assistant h3{color:var(--vh-accent-color);}
  .settings-navigation-divider{border:0;border-top:1px solid var(--divider-color);width:100%;margin:8px 0 14px;flex:none;}
  .settings-panel{--vestahome-accent-text:#000;--settings-title-subtitle-gap:6px;}
  .settings-vestahome-placeholder{margin-inline:10px;color:var(--vh-text-secondary);}
  .settings-body{overflow:hidden;scrollbar-gutter:auto;}
  .settings-body>section:not([hidden]){display:flex;flex-direction:column;height:100%;min-height:0;}
  .settings-page-header{flex:none;min-width:0;}
  .settings-page-content{flex:1;min-height:0;overflow:auto;scrollbar-gutter:stable;}
  .settings-panel{--settings-content-inset:25px;}
  .settings-page-header>.settings-subtitle{margin:0 var(--settings-content-inset) 12px;color:var(--vh-text-secondary);}
  .settings-body :is(.ha-settings-tabs,.diagnostics-tabs){display:flex;gap:0;justify-content:flex-start;min-height:40px;margin:0 0 16px;padding:0 10px;border:1px solid var(--divider-color);border-radius:24px;background:var(--vh-surface-card);}
  :host .settings-body :is(.ha-settings-tabs,.diagnostics-tabs)>[role="tab"]{min-height:38px;border:0;border-bottom:3px solid transparent;border-radius:0;padding:8px 15px;}
  :host .settings-body :is(.ha-settings-tabs,.diagnostics-tabs)>[aria-selected="true"]{background:var(--vh-surface-selected);border-bottom-color:var(--vh-text-accent);}
  .ha-settings-page{min-width:0;}.ha-settings-page>p,.ha-settings-page>.settings-subtitle{margin:0 0 14px;}
  .ha-settings-page details{padding:10px 0;border-bottom:1px solid var(--divider-color);}.ha-settings-page summary{cursor:pointer;}.ha-automation-content{margin-inline-start:16px;min-width:0;}.ha-automation-event{margin:14px 0;}.ha-automation-event p{margin:4px 0 4px 15px;}
  .ha-settings-help-footer{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;margin-block:12px;}.ha-settings-help-footer p{margin:0;}.ha-settings-help-footer a{color:var(--vh-text-accent);white-space:nowrap;}.ha-settings-page .automation-discovery-empty{text-align:center;color:var(--vh-text-secondary);margin-block:16px;}
  #settings-home-assistant .ha-settings-page{margin-inline:var(--settings-content-inset);}
  #settings-home-assistant :is(.ha-settings-subtext,.settings-subtitle,.ha-automation-content p){color:var(--vh-text-secondary);}
  #ha-settings-page-scripts :is(.publish-action-cards,form>div>label,form>div>p){margin-inline:0;}
  #settings-home-assistant>.settings-page-content{padding-inline-end:8px;margin-inline-end:8px;}
  #settings-home-assistant #ha-settings-page-activities>.ha-settings-subtext{margin-inline:0;}
  .ha-settings-page .activity-footnote{display:flex;align-items:center;justify-content:center;text-align:center;color:var(--vh-text-secondary);min-height:44px;margin-block:0;padding-block:8px;}
  .ha-trigger-code{position:relative;}.ha-trigger-code>pre{padding-inline-end:48px;}.ha-trigger-code-copy{position:absolute;inset-block-start:8px;inset-inline-end:8px;width:32px;height:32px;min-height:32px;display:grid;place-items:center;padding:6px;}.ha-trigger-code-copy>svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.7;}
  .settings-body .ha-trigger-code>textarea{width:100%;max-width:none;min-height:170px;resize:vertical;white-space:pre;padding:12px 48px 12px 12px;font:inherit;font-family:ui-monospace,monospace;}.ha-trigger-copy-notice{color:var(--vh-text-secondary);}.ha-trigger-copy-notice:empty{display:none;}
  .ha-settings-page pre{white-space:pre-wrap;padding:12px;background:var(--vh-surface-window);border-radius:6px;}.ha-settings-page code{color:var(--vh-text-accent);}
  .ha-settings-page table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:13px;}.ha-settings-page th,.ha-settings-page td{padding:11px 10px;text-align:start;vertical-align:top;border-bottom:1px solid var(--divider-color);overflow-wrap:anywhere;white-space:pre-line;}.ha-settings-page th{color:var(--vh-text-secondary);font-weight:400;background:var(--vh-surface-inset);}
  #settings-home-assistant.ha-activities-active>.settings-page-header{flex:1;min-height:0;display:flex;flex-direction:column;}
  #settings-home-assistant.ha-activities-active>.settings-page-content{display:none;}
  #ha-settings-page-activities{display:flex;flex-direction:column;flex:1;min-height:0;}
  #ha-settings-page-activities>p,#ha-settings-page-activities>.activity-scope,#ha-settings-page-activities>.settings-section-divider{flex:none;}
  .ha-settings-page .activity-options td:last-child{color:var(--vh-text-secondary);}
  .ha-settings-page .activity-options{display:flex;flex-direction:column;flex:1;min-height:0;width:calc(100% - 8px);margin-inline-end:8px;}
  .activity-options thead{display:block;flex:none;overflow:hidden;scrollbar-gutter:stable;padding-inline-end:8px;}
  .activity-options tbody{display:block;flex:1;min-height:0;overflow-y:auto;scrollbar-gutter:stable;padding-inline-end:8px;}
  .activity-options tr{display:grid;grid-template-columns:36px minmax(0,36fr) minmax(0,64fr);}
  .ha-settings-page .activity-options td{display:grid;align-content:center;}
  .ha-settings-page .activity-options td>label{display:flex;align-items:center;min-height:24px;margin:0;cursor:pointer;}
  #settings-home-assistant .activity-options input[type="checkbox"]{width:16px;min-height:16px;height:16px;margin:2px 0;}
  #settings-home-assistant .activity-scope{display:flex;align-items:center;gap:12px;}#settings-home-assistant .activity-scope select{width:280px;max-width:100%;margin:0;}
  .automation-references th:first-child{width:48%;}.automation-references th:last-child{width:65px;}.automation-enabled-glyph{position:relative;display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;}.automation-enabled-glyph[data-state="enabled"]{color:var(--vh-text-success);}.automation-enabled-glyph[data-state="disabled"],.automation-enabled-glyph[data-state="unknown"]{color:var(--vh-text-secondary);}
  .settings-footer-actions>footer{display:flex;align-items:center;gap:8px;}.settings-footer-actions>footer>a{color:var(--vh-text-accent);padding:8px 12px;}
  [data-gateway-actions] [data-computer-save]{margin-left:auto;}
  .settings-body h3{margin-top:0}.settings-body p{line-height:1.5}.settings-body label{display:grid;gap:8px;margin:16px 0}
  .settings-body input,.settings-body select{width:100%;max-width:320px;box-sizing:border-box}.settings-body footer{display:flex;gap:8px;justify-content:flex-end}
  .settings-body #settings-categories:not([hidden]){height:100%;min-height:0;display:flex;flex-direction:column}
  [data-category-settings]{display:flex;flex-direction:column;flex:1;min-height:0}[data-category-settings]>header:empty{display:none}
  .settings-section-heading{display:flex;justify-content:space-between;align-items:center;gap:12px;min-height:44px;flex:none;margin:0 0 var(--settings-title-subtitle-gap)}.settings-section-heading h3{margin:0}
  .settings-diagnostics-content{margin-inline:var(--settings-diagnostics-inset);min-width:0;}
  .settings-about-content{margin-inline:var(--settings-about-inset);min-width:0;}
  #settings-diagnostics .settings-subtitle{padding-block-end:12px;border-block-end:1px solid var(--divider-color);}
  .diagnostics-toolbar{display:flex;align-items:center;justify-content:flex-end;gap:10px;margin-block-end:10px;}
  .diagnostics-toolbar p{margin:0;margin-inline-end:auto;color:var(--vh-text-secondary);}
  .diagnostics-toolbar button{flex:none;min-height:32px;padding-block:4px;}
  .diagnostics-capacity{background:var(--vh-surface-inset);border:1px solid var(--divider-color);border-radius:9px;padding:11px 12px;margin-block-end:12px;}
  .diagnostics-capacity p{margin:0 0 6px;color:var(--vh-text-secondary);}
  .diagnostics-capacity-counts{display:flex;flex-wrap:wrap;justify-content:space-between;column-gap:12px;font-variant-numeric:tabular-nums;}
  .diagnostics-capacity-counts>p{margin:0;}
  .diagnostics-capacity-counts>[data-diagnostics-remaining]{margin-inline-start:auto;text-align:end;}
  .diagnostics-capacity [data-diagnostics-capacity]{color:var(--vh-text-primary);}
  .diagnostics-capacity meter{display:block;width:100%;margin-block:6px;accent-color:var(--vh-accent-color);}
  .diagnostics-capacity meter[hidden],#settings-diagnostics [data-diagnostics-tab][hidden]{display:none;}
  .diagnostics-capacity h4,.diagnostics-tables h4{margin:0 0 5px;}
  .diagnostics-tables{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,205px),1fr));gap:16px;}
  .diagnostics-tables h4{color:var(--vh-text-accent);}
  .diagnostics-table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;}
  .diagnostics-table tbody{font-size:.9em;}
  .diagnostics-table :is(th,td){padding:4px 5px;border-bottom:1px solid var(--divider-color);overflow-wrap:anywhere;}
  .diagnostics-table th{text-align:start;font-weight:500;}
  .diagnostics-table :is(td,thead th:not(:first-child)){text-align:end;}
  .diagnostics-table tbody th:first-child{padding-inline-start:17px;}
  .diagnostics-table tfoot{font-weight:600;background:color-mix(in srgb,var(--vh-accent-color) 18%,var(--vh-surface-card));}
  .settings-about-header{max-width:680px;margin:12px auto 0;text-align:center}.settings-about-header .settings-about-board{width:min(320px,100%);margin:auto;grid-template-columns:repeat(15,minmax(0,1fr));gap:2px;padding:4px;}
  .settings-about-board .cell{font-size:clamp(8px,3cqw,14px);}.settings-about-header p{color:var(--vh-text-secondary);margin:7px 0 9px;}.settings-about-divider{border:0;border-top:1px solid var(--divider-color);margin:0 0 16px;}
  .settings-section-heading button,.settings-category-actions button:not(.delete-button),.settings-footer-actions button:not(.primary):not(.delete-button){background:var(--secondary-background-color,var(--card-background-color));border:1px solid var(--divider-color)}
  .settings-category-list{flex:1;min-height:0;overflow:auto;scrollbar-gutter:stable;padding-right:8px}
  .settings-category-empty{display:grid;place-items:center;min-height:50px;margin:0;text-align:center;color:var(--vh-text-secondary);}
  .settings-category-section{margin-inline-start:var(--settings-section-inset);margin-block:5px;min-width:0;}
  .settings-category-section+.settings-category-section{border-top:1px solid var(--divider-color);padding-top:5px;}
  .settings-category-expander{display:inline-flex;align-items:center;gap:8px;border:1px solid transparent;background:transparent;color:var(--vh-text-accent);padding:8px 14px;min-height:40px;font-weight:700;}
  .settings-category-expander-icon{width:18px;height:18px;flex:none;fill:none;stroke:currentColor;stroke-width:1;}
  .settings-category-expander-icon>path{stroke-width:1.5;transform-origin:9px 9px;}
  .settings-category-expander[aria-expanded="true"]>.settings-category-expander-icon>path{transform:rotate(90deg);}
  .settings-category-card{margin:5px 0 0 15px;padding:15px;background:var(--vh-surface-card);border:1px solid var(--divider-color);border-radius:12px;min-width:0;container-type:inline-size;}
  .settings-category-toolbar{display:flex;justify-content:flex-end;margin-bottom:12px;}
  .settings-category-card .settings-category-list{margin-inline-start:15px;max-height:55dvh;}
  .settings-category-card [data-category-settings]>header{display:none;}
  [data-category-footer]{display:flex;align-items:center;flex-wrap:nowrap;gap:var(--vh-action-gap);width:100%;height:100%;min-width:0;overflow:auto;}
  [data-category-footer]>p{flex:1 1 220px;margin:0;max-height:100%;overflow:auto;}
  [data-category-footer]>p:empty{display:none;}
  .settings-footer-actions [data-category-footer]>[data-category-refresh]{order:-1;}
  dialog.category-delete-review{width:min(500px,calc(100% - 40px));max-width:500px;height:fit-content;max-height:90dvh;overflow:auto;}
  .category-delete-review>h2{color:var(--vh-text-accent);}
  .category-delete-review .dialog-titlebar h2{color:var(--vh-text-accent);}
  :host .settings-category-actions button.primary{border-color:var(--vh-accent-color);background:var(--vh-accent-color);color:var(--vh-text-on-accent);}
  .category-delete-review>p{color:var(--vh-text-primary);margin-inline:25px;}
  .category-delete-review>footer{display:flex;flex-direction:column;align-items:stretch;height:auto;min-height:0;max-height:none;overflow:visible;margin-inline:35px;}
  :host .category-delete-review>footer>button[data-button-family="Destructive"]{background:var(--vh-text-error);border-color:var(--vh-text-error);color:var(--vh-text-on-accent);}
  @media(max-width:600px){.settings-category-card{margin-inline-start:5px;padding:8px;}.settings-category-card .settings-category-list{margin-inline-start:0;}}
  @container(max-width:440px){.settings-category-row{grid-template-columns:20px minmax(0,1fr) 36px;}.settings-category-row>.settings-category-actions{grid-column:2 / -1;}}
  /* Reserve one action track for both icon and edit buttons so counts never shift. */
  .settings-category-row{display:grid;grid-template-columns:24px minmax(80px,1fr) 48px 168px;gap:8px;align-items:center;box-sizing:border-box;min-height:70px;padding:12px;border-bottom:1px solid var(--divider-color);border-radius:6px;}
  .settings-category-row>input{height:44px;min-height:44px;max-width:100%;}
  .settings-category-name{min-width:0;overflow-wrap:anywhere}.settings-category-grip{color:var(--vh-text-secondary);cursor:grab;font-size:24px}
  .settings-category-row.category-dragging{opacity:1;background:var(--vh-surface-action)}
  .library-drag-preview{position:fixed!important;z-index:10000;box-sizing:border-box;max-width:calc(100vw - 32px);pointer-events:none;opacity:1!important;background:var(--vh-surface-action)!important;color:var(--vh-text-primary);border:1px solid var(--vh-text-accent)!important;border-radius:8px;padding:12px;}
  .library-drag-preview.settings-category-row{grid-template-columns:24px minmax(0,1fr) auto;}
  .library-drag-preview.library-board-drag-preview{width:210px;height:70px;padding:3px;border:0!important;border-radius:3px;opacity:.6!important;background:var(--vh-surface-window)!important;}
  .settings-category-row[data-category-drop=before]{box-shadow:inset 0 2px var(--vh-text-accent)}.settings-category-row[data-category-drop=after]{box-shadow:inset 0 -2px var(--vh-text-accent)}
  .settings-category-row>.muted{font-size:12px;text-align:right;font-variant-numeric:tabular-nums}.settings-category-actions{display:flex;gap:8px;justify-content:flex-end;min-width:0}.settings-category-row button{min-height:36px;flex-shrink:0}
  .settings-category-actions{min-height:44px;}.settings-category-actions :is(.edit-button,.delete-button){width:46px;height:36px;min-width:46px;min-height:36px;padding:7px;flex:none;}
  .settings-category-row[data-editing="true"] .settings-category-actions>button{min-width:80px;}
  .settings-category-actions .edit-button{color:var(--vh-text-primary);}
  .settings-category-actions .edit-button svg{width:20px;height:20px;flex:none;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;}
  .settings-details{display:grid;grid-template-columns:minmax(100px,1fr) minmax(0,2fr);gap:12px 20px}.settings-details dt,.settings-details dd{margin:0;padding-bottom:10px;border-bottom:1px solid var(--divider-color);overflow-wrap:anywhere}
  .settings-library-recovery{margin-block:0 18px}
  .library-recovery-card{padding:16px;margin-block:10px;border:1px solid var(--divider-color);border-radius:10px;background:var(--vh-surface-card)}
  .library-recovery-card code{display:block;overflow-wrap:anywhere;margin-top:6px}
  .library-recovery-actions{display:flex;justify-content:flex-end;flex-wrap:wrap;gap:8px;margin-top:14px}
  .library-recovery-dialog{max-inline-size:min(440px,calc(100% - 32px));padding:20px}
  .library-recovery-identity{display:grid;grid-template-columns:28px minmax(0,1fr);gap:6px 10px;padding:12px;border:1px solid var(--divider-color);border-radius:8px;background:var(--vh-surface-card);overflow-wrap:anywhere;}
  .library-recovery-identity>[data-recovery-user]{display:grid;grid-template-columns:subgrid;grid-column:1/-1;align-items:center;}
  .library-recovery-identity>[data-recovery-computer]{grid-column:2;display:flex;gap:6px 8px;flex-wrap:wrap;}
  .library-recovery-identity>[data-recovery-computer]>span{color:var(--vh-text-secondary);}
  .library-recovery-card>.library-recovery-identity{margin-block-start:12px;}
  .library-recovery-identity>:is(dl,details){grid-column:2;margin:0;}
  .settings-links{display:flex;gap:16px;flex-wrap:wrap}.settings-body header{display:flex;justify-content:space-between;gap:12px}
  .settings-body .shared-quiet-hours label{display:flex;align-items:center;gap:8px;margin:0;min-width:0;}
  .shared-quiet-hours p{color:var(--vh-text-secondary);}
  .quiet-hours-badge{display:inline-flex;width:fit-content;max-width:100%;padding:2px 8px;border:1px solid var(--vh-text-warning);border-radius:4px;color:var(--vh-text-warning);overflow-wrap:anywhere;}
  .schedule-select>.quiet-hours-badge{grid-column:3/-1;grid-row:4;min-width:0;box-sizing:border-box;}
  .schedule-select:has(>.quiet-hours-badge)>.schedule-reason{grid-row:5;}
  @media(max-width:700px){.schedule-panel .schedule-select>.quiet-hours-badge{grid-column:3;grid-row:6;}.schedule-panel .schedule-select:has(>.quiet-hours-badge)>.schedule-reason{grid-row:7;}}
  .settings-body .shared-quiet-hours input[type="checkbox"]{width:18px;height:18px;min-height:18px;min-width:18px;padding:0;margin:0;accent-color:var(--vh-text-accent);flex:none;}
  #settings-scheduling .settings-page-content{display:flex;flex-direction:column;overflow:hidden;}
  [data-shared-quiet],.shared-quiet-hours,.shared-quiet-body{display:flex;flex-direction:column;flex:1;min-height:0;min-width:0;}
  .shared-quiet-hours{border:0;background:transparent;padding:0 25px;box-sizing:border-box;}
  .shared-quiet-intro{flex:none;}
  .shared-quiet-intro p{margin:0 0 8px;}
  .shared-quiet-intro .shared-quiet-zone{color:var(--vh-text-secondary);overflow-wrap:anywhere;border-bottom:1px solid var(--divider-color);padding-bottom:12px;margin-bottom:12px;}
  .settings-body .shared-quiet-hours .shared-quiet-enabled{margin-top:12px;padding-block:10px;border-block:1px solid var(--divider-color);}
  .shared-quiet-week{flex:1;min-height:0;overflow:auto;scrollbar-gutter:stable;margin-top:20px;}
  .shared-quiet-week table{width:100%;min-width:300px;table-layout:fixed;border-collapse:separate;border-spacing:0;}
  .shared-quiet-week th{font-weight:normal;text-align:start;}
  .shared-quiet-week :is(th,td){padding:0 0 0 12px;}
  .shared-quiet-week :is(th,td):first-child{padding:0;width:125px;}
  .shared-quiet-week thead th{position:sticky;top:0;z-index:1;background:var(--vh-surface-card);color:var(--vh-text-secondary);height:30px;vertical-align:top;}
  .shared-quiet-row{height:44px;}
  .shared-quiet-row input[type="time"]{box-sizing:border-box;width:100%;max-width:none;min-width:0;min-height:40px;font-variant-numeric:tabular-nums;}
  .shared-quiet-row td:has(input[type="time"]){position:relative;}
  .settings-footer [data-quiet-feedback].error:not(:empty){margin-top:10px;}
  .quiet-hours-review .settings-details{display:grid;grid-template-columns:minmax(90px,1fr) minmax(0,2fr);gap:8px 16px;}
  .quiet-hours-review .settings-details dd{margin:0;overflow-wrap:anywhere;}
  @media(max-width:600px){.shared-quiet-hours{padding:10px;}.shared-quiet-week :is(th,td):first-child{width:105px;}.shared-quiet-week :is(th,td){padding-inline-start:8px;}}
  @media(max-width:480px){.shared-quiet-week table{display:block;min-width:0;}.shared-quiet-week :is(thead,tbody){display:block;}.shared-quiet-week thead{position:sticky;top:0;z-index:2;background:var(--vh-surface-card);}.shared-quiet-week tr{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;}.shared-quiet-week thead th{position:static;}.shared-quiet-week thead th:first-child{display:none;}.shared-quiet-week :is(th,td){padding:0;}.shared-quiet-week tbody th:first-child{grid-column:1/-1;width:auto;}.shared-quiet-row{height:auto;margin-bottom:12px;}}
  @media(max-width:480px){.shared-quiet-row input[type="time"]{padding-inline:6px;font-size:12px;}.shared-quiet-row input[type="time"]::-webkit-calendar-picker-indicator{width:14px;padding:0;margin-inline:2px 0;}}
  .settings-application-controls{padding:0 var(--settings-content-inset)}.settings-application-options{border-block:1px solid var(--divider-color);padding-block:10px}.settings-nested-controls{margin:4px 0 0 30px}.settings-body .settings-nested-controls>label{margin:0 0 6px}.settings-body .settings-animation{margin:8px 0}
  .settings-accessible-help{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
  .settings-footer{height:var(--settings-footer-height);min-height:0;overflow:hidden}.settings-footer-page{height:100%;display:flex;flex-wrap:nowrap;gap:var(--vh-action-gap);align-items:center}.settings-footer-page[hidden]{display:none}
  .settings-footer-feedback{order:1;flex:1;min-width:0;max-height:100%;overflow:auto;overflow-wrap:anywhere}.settings-footer-feedback p{margin:0 0 4px}.settings-footer-actions{display:contents}.settings-footer-actions button{order:2}
  .settings-footer-actions :is([data-refresh],[data-board-refresh],[data-category-refresh],[data-diagnostics-refresh]){order:0;margin-inline-end:0;}
  .settings-footer [data-settings-refresh]{order:0!important;flex:none;box-sizing:border-box;height:var(--vh-action-height);min-height:var(--vh-action-height);max-height:var(--vh-action-height);overflow:visible;white-space:nowrap;}
  button[data-saved-feedback]{position:relative;background:var(--vh-success-fill)!important;border-color:var(--vh-success-fill)!important;color:transparent!important;opacity:1!important;}button[data-saved-feedback]::after{content:'✓';position:absolute;inset:0;display:grid;place-items:center;color:var(--vh-text-primary);font-size:22px;font-weight:600;pointer-events:none;}
  .settings-footer-actions>footer,.settings-footer-actions>.paging{display:contents}.settings-footer-actions button{flex:none;height:var(--vh-action-height);min-height:var(--vh-action-height);max-height:var(--vh-action-height);}
  .settings-category-create>form{display:contents}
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
  @media(max-width:600px){.settings-layout{grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr);gap:12px;}.settings-layout nav{flex-direction:row;flex-wrap:nowrap;overflow-x:auto;scrollbar-gutter:auto;padding:8px;}.settings-layout nav>button{flex:none;white-space:nowrap;}.settings-layout nav>.settings-navigation-divider{display:none;}}
  .durable-library[data-compact-category] label{margin-bottom:0}
  .durable-library[data-compact-category]>[data-error],dialog[data-add-library-category] form>[data-error]{box-sizing:border-box;height:44px;min-height:44px;overflow:auto;margin:8px 0 0}
  dialog[data-add-library-category]{border-color:var(--vh-text-accent)}
  dialog[data-add-library-category] [data-category-name]{box-sizing:border-box;width:100%;height:44px}
  dialog[data-add-library-category] footer{margin-top:20px}
  :is(.durable-library,.settings-panel,.manage-panel,.settings-board-editor) p{white-space:pre-line;}
  .settings-layout .settings-board-card:is(:focus-within,[data-selected="true"],[data-editing="true"]),.settings-layout .settings-category-row:is(:focus-within,[data-editing="true"]){outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  .settings-layout .settings-board-card[data-selected="true"],.settings-layout .settings-category-row[data-editing="true"]{background:var(--vh-surface-selected);}
  .settings-layout .settings-category-row{border-bottom:1px solid var(--vh-collection-divider);}
  .settings-category-row :is(button,input)[data-category-busy]{opacity:1;}
  .board-connection-dialog [data-setup-token-request]{position:absolute;grid-row:2 / 3;inset-inline-end:30px;top:5px;transform:translateY(-100%);width:36px;height:36px;min-width:36px;min-height:36px;padding:6px;border:1px solid var(--vh-text-accent);border-radius:6px;background:var(--vh-accent-color);color:var(--vh-text-on-accent);display:grid;place-items:center;}
  .board-connection-dialog [data-setup-token-request] svg,.board-setup-key-actions button svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.7;}
  .board-connection-dialog .board-setup-auth label.board-setup-token-field>input{width:calc(100% - 60px);margin-inline:30px;padding-inline-end:50px;}
  .board-connection-dialog .board-import-configuration{display:inline-flex;align-items:center;gap:8px;white-space:nowrap;}
  .board-connection-dialog .board-import-configuration svg{width:20px;height:20px;flex:none;fill:none;stroke:currentColor;stroke-width:1.7;}
  .board-connection-dialog .board-setup-credential-row{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start;gap:12px;margin-inline:30px;min-width:0;}
  .board-connection-dialog .board-setup-auth .board-setup-credential-row>input{width:100%;min-width:0;margin:0;}
  .board-connection-dialog .board-setup-credential-row>.board-setup-key-actions{position:static;margin:0;gap:12px;}
  .board-setup-key-actions button{box-sizing:border-box;width:36px;height:36px;min-width:36px;min-height:36px;padding:6px;border:1px solid var(--vh-text-accent);border-radius:6px;background:var(--vh-surface-window);}
  .board-connection-dialog .board-setup-auth .board-details-fields>[data-board-field="location"]{margin-top:15px;}
  :host .board-connection-dialog button.board-import-configuration{background:transparent;border:1px solid transparent;box-shadow:none;color:var(--vh-text-primary);padding:4px;}
  :host .board-connection-dialog button.board-import-configuration svg{stroke:var(--vh-accent-color);}
  :host .board-connection-dialog button.board-import-configuration:hover{border-color:var(--vh-accent-color);}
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
  .settings-customization-controls{padding:0 25px;}
  .settings-customization-controls .profile-fixed{font-size:22px;padding-block:20px;margin-block:0 20px;}
  .settings-customization-controls h4{margin:0 0 8px;}
  .settings-preview-choices{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:20px;}
  :host .settings-preview-choices>button{position:relative;display:flex;flex-direction:column;gap:12px;align-items:center;justify-content:center;padding:14px;min-width:0;min-height:140px;border:1px solid var(--divider-color);background:var(--vh-surface-inset);color:var(--vh-text-primary);}
  :host .settings-preview-choices>button[aria-checked="true"]{border-color:var(--vh-accent-color);}
  .settings-preview-choices>button[aria-checked="true"]::after{content:'✓';position:absolute;right:10px;bottom:8px;color:var(--vh-accent-color);}
  .settings-preview-choices .board{width:100%;max-width:320px;pointer-events:none;}
  .settings-preview-choices .board .cell{font-size:2.6cqi;}
  .settings-footer [data-customization-error].error:not(:empty){margin-top:10px;}
  @media(max-width:520px){.settings-customization-controls{padding-inline:12px;}.settings-preview-choices{grid-template-columns:minmax(0,1fr);}}
  .author-badge{position:relative;}.author-badge.author-preview{position:absolute;}
  .rotation-preview-attribution{display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:10px;}
  .rotation-preview-attribution>.author-badge.author-preview{position:relative;inset:auto;grid-column:2;grid-row:1;align-self:end;}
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
  :host .board[data-finish="Black"]{background:#131516;}:host .board[data-finish="Black"] .cell,.special-bit-choices[data-finish="Black"] .cell{color:#f3f1e9;background:var(--vh-bit-surface,linear-gradient(#303233 49%,#252728 49%));}
  :host .board[data-finish="White"]{background:#d4d3cb;}:host .board[data-finish="White"] .cell,.special-bit-choices[data-finish="White"] .cell{color:#222526;background:var(--vh-bit-white-surface,linear-gradient(#f7f6f0 49%,#ecebe5 49%));}
  :host .board[data-finish] .cell[data-color="Heart"],.special-bit-choices .cell[data-color="Heart"],.guide-bit-values .cell[data-color="Heart"][data-finish]{color:#c83034;}
  .record-identity{display:grid;align-content:center;min-width:0;min-height:44px;gap:3px;}
  .record-identity>*{grid-column:1;grid-row:auto;min-width:0;overflow-wrap:anywhere;}
  .record-identity-name{font-weight:600;}.record-identity-date{margin-inline-start:10px;font-size:.85em;}
  .saved-author-metadata>.record-identity{grid-column:2;grid-row:1 / span 2;}
  .history-select,.schedule-row .schedule-select{display:grid;grid-template-columns:46px 28px minmax(0,1fr);column-gap:15px;align-items:start;min-width:0;}
  .history-select>.history-initial,.schedule-select>.schedule-device-bit{grid-column:1;grid-row:1;align-self:center;}
  .history-select>.author-badge,.schedule-select>.author-badge{grid-column:2;grid-row:1;align-self:center;margin:3px 0;}
  .history-select>.record-identity,.schedule-select>.record-identity{grid-column:3;grid-row:1;}
  .schedule-select>.record-row-metadata{grid-column:3;grid-row:2;display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;min-width:0;font-size:.85em;}
  .schedule-select .record-row-metadata>.schedule-repeat{margin:0;}
  .schedule-panel .connected-schedule-row{align-items:start;}
  .connected-schedule-row>.schedule-actions{align-self:center;}
  .schedule-panel .connected-schedule-row .schedule-select{grid-template-columns:46px 28px minmax(0,1fr) minmax(0,1.25fr);padding-block:4px;}
  .schedule-panel .connected-schedule-row .schedule-select>.record-row-metadata{grid-column:4;grid-row:1;align-self:center;}
  :host dialog.schedule-panel .schedule-row-error{--record-row-accent:var(--vh-text-error);border-color:var(--record-row-accent);}
  .connected-schedule-row .record-row-metadata>.schedule-reason{flex-basis:100%;font-weight:600;}
  .connected-schedule-row .record-row-metadata>[data-board-status]{display:inline-flex;width:16px;height:16px;color:var(--vh-text-accent);}
  .connected-schedule-row .record-row-metadata>[data-board-status="synced"]{color:var(--vh-library-sync-color,#18bcf2);}
  .connected-schedule-row [data-board-status]>svg{width:100%;height:100%;}
  .connected-schedule-row:has(.schedule-select[aria-selected="true"]) [data-schedule-action="edit"]:enabled{border-color:var(--vh-text-accent);}
  :host .schedule-panel button[data-button-family="Primary"]{background:var(--vh-accent-color);border-color:var(--vh-text-accent);color:var(--vh-text-on-accent);}
  .rotation-add-action{display:grid;place-items:center;margin-block:6px;}
  .rotation-add-action>[data-add-rotation-board]:not([data-text-action=true]){display:grid;place-items:center;width:36px;height:36px;min-width:36px;min-height:36px;padding:0;}
  .rotation-add-action>[data-add-rotation-board][data-text-action=true]{width:auto;min-width:max-content;white-space:nowrap;}
  .rotation-add-action>[data-add-rotation-board]>svg{display:block;width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;}
  .rotation-empty{white-space:pre-line;text-align:center;min-height:120px;display:grid;place-content:center;}
  .rotation-carousel>.rotation-empty{grid-column:1/-1;min-width:0;margin:0;}
  .room-reconciliation>label{display:grid;gap:8px;margin-block:16px;}.room-reconciliation .area-picker{--board-field-inset:0px;margin-inline-start:0;width:100%;}
  .rotation-empty-carousel{display:flex;align-items:center;justify-content:center;box-sizing:border-box;width:100%;min-width:0;min-height:100%;padding:12px;}
  .rotation-preview-caption-row{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;min-height:28px;margin:6px 0 12px;}
  .rotation-preview-caption-row>[data-new]{grid-column:1;grid-row:1;justify-self:start;min-height:28px;padding:0 12px;}
  .rotation-preview-caption{grid-column:2;grid-row:1;text-align:center;margin:0;}.rotation-minimum{margin:8px 0;}
  .rotation-minimum:empty{display:none;}
  .rotation-draft-footer{flex:none;display:grid;grid-template-columns:var(--library-rail,170px) minmax(150px,1fr) minmax(180px,1fr) auto;align-items:end;gap:16px;background:var(--vh-surface-window);padding:12px 8px 0;min-width:0;}
  .rotation-draft-footer>*+*{border-inline-start:1px solid var(--divider-color);padding-inline-start:15px;min-width:0;}
  .desktop-library[data-rotation-composing="true"]>footer{height:auto;min-height:var(--vh-action-height);max-height:none;overflow:visible;container-type:inline-size;}
  .desktop-library[data-rotation-composing="true"]>footer>.rotation-draft-footer{grid-column:1/-1;grid-row:1;}
  .rotation-draft-footer :is(input,select){box-sizing:border-box;width:100%;min-width:0;}
  .rotation-draft-footer .rotation-publication{display:grid;grid-template-columns:minmax(0,1fr);gap:8px;align-content:end;margin:0;}
  .rotation-draft-footer .publish-mode{min-width:0;}
  .rotation-save-actions>[data-save]{width:44px;height:44px;padding:10px;}
  .rotation-save-actions>[data-save]>svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round;}
  @container(max-width:620px){.rotation-draft-footer{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;padding:12px;}.rotation-draft-footer>*+*{border-inline-start:0;padding-inline-start:0;}}
  @container(max-width:420px){.rotation-draft-footer{grid-template-columns:minmax(0,1fr);}}
  .rotation-timing-group{display:grid;gap:12px;}.desktop-library .rotation-timing-group>label{display:grid;gap:4px;margin:0;}
  .desktop-library .rotation-draft-footer .rotation-target{margin:0;gap:6px;}
  .rotation-target-identity:has(>.rotation-target-bit:empty):has(>span:last-child:empty){display:none;}
  .rotation-save-actions{display:grid;gap:8px;}.rotation-target{display:grid;gap:8px;align-content:end;margin:0;min-width:0;}
  .rotation-live-container{position:relative;display:block;min-width:0;}.rotation-live-container>.board{width:100%;min-width:0;aspect-ratio:22/6;box-sizing:border-box;}
  .rotation-connectivity{position:absolute;bottom:0;right:-10px;width:7px;height:7px;border-radius:50%;background:var(--vh-text-secondary);}
  .rotation-connectivity[data-state="connected"]{background:var(--vh-text-success);}.rotation-connectivity[data-state="stale"]{background:var(--vh-text-error);}
  .rotation-target-identity,.rotation-target-status{text-align:center;overflow-wrap:anywhere;}.rotation-target-identity{display:flex;align-items:center;justify-content:center;gap:8px;}
  .rotation-target-status{font-size:12px;}.rotation-target-status:empty{display:none;}
  @media(max-width:520px){.rotation-draft-footer{grid-template-columns:minmax(0,1fr);}.history-select,.schedule-row .schedule-select{grid-template-columns:38px 28px minmax(0,1fr);column-gap:8px;}.manage-panel .manage-collection{padding:10px;}.manage-panel :is([data-rows],[data-entries]){padding:6px;scrollbar-gutter:stable;}.manage-panel .record-identity{text-align:left;}.manage-panel .schedule-select>.record-row-metadata{grid-column:1/-1;}}
  .library-record-category-sections{display:flex;flex-direction:column;flex:1;min-height:0;overflow:hidden;}
  .library-record-category-sections>div{display:flex;flex-direction:column;flex:1;min-height:0;overflow:hidden;}
  .library-record-category-sections[hidden],.library-record-category-sections>div[hidden]{display:none;}
  .deleted-section-header{display:flex;align-items:center;gap:8px;flex:none;min-height:0;margin-block:5px;padding:5px 0;text-align:left;justify-content:flex-start;color:var(--vh-text-accent);font-weight:700;background:transparent;border:0;}
  .deleted-section-header[aria-expanded="true"]>.settings-category-expander-icon>path{transform:rotate(90deg);}
  .deleted-section-header:focus-visible{outline-offset:-2px;}
  .desktop-library .deleted-section-header:nth-of-type(2){border-top:1px solid var(--divider-color);border-radius:0;padding-top:10px;margin-top:5px;}
  .library-record-category-sections .library-record-rotation-categories{display:block;flex:1;min-height:0;overflow:auto;}
  .library-record-category-sections :is([data-add-category],[data-add-record-rotation-category]){flex:none;align-self:center;margin:10px auto;}
  .library-record-category-sections [data-drop-position="move"]{outline:2px solid var(--vh-text-accent);outline-offset:-2px;}
  .library-record-category-sections [data-drop-position="before"]{box-shadow:inset 0 2px var(--vh-text-accent);}
  .library-record-category-sections [data-drop-position="after"]{box-shadow:inset 0 -2px var(--vh-text-accent);}
  .library-record-rotation-categories>button{display:flex;width:100%;justify-content:space-between;gap:12px;text-align:left;margin-block:4px;}
  .library-record-rotation-categories>button>span:first-child{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}.library-record-rotation-categories .category-count{flex:none;}
  :host .library-record-rotation-categories>button[aria-pressed="true"]{border-color:var(--vh-text-accent);background:var(--vh-surface-selected);}
  :host .library-record-rotation-categories>button{box-sizing:border-box;min-width:0;min-height:44px;padding:9px 12px;background:transparent;border-color:transparent;}
  .desktop-library .record-identity-name{font-weight:400;}
  .desktop-library .record-identity{min-height:36px;gap:0;line-height:18px;}
  .desktop-library .record-row-header>.record-row-select{min-height:36px;padding-block:0;}
  .desktop-library .deleted-row-selection>[data-item]{min-height:36px;padding:0;}
  .desktop-library .library-record-board-row{padding:8px;}
  .rotation-record-timing{text-align:center;font-size:12px;color:var(--vh-text-secondary);margin:10px 0 0;}
  .screen-recovery-actions{display:flex;align-items:center;justify-content:flex-start;flex:none;grid-column:1;grid-row:1;margin-inline-end:auto;}
  .screen-recovery-actions[hidden],.manage-recovery-footer[hidden]{display:none;}
  .desktop-library[data-rotation-composing="true"]>footer>.screen-recovery-actions{grid-row:2;}
  .manage-panel>.manage-recovery-footer{justify-content:flex-start;flex:none;min-height:44px;margin:0;}
  /* Rotation borrows the Boards track. Give both tracks explicit grid slots;
     auto-placement must never consume the source's row or the footer. */
  .durable-library.desktop-library[data-rotation-active="true"][data-rotation-browsing="false"] [data-library-content]:has(>[data-rotation-editor]:not([hidden])){grid-template-rows:168px minmax(0,1fr);gap:0;padding-top:16px;}
  .desktop-library[data-rotation-active="true"] [data-library-content]>:is(.graphic-colors,.library-utilities){display:none!important;}
  .desktop-library[data-rotation-active="true"][data-rotation-browsing="true"] [data-library-content]>:is([data-items],[data-carousel],[data-empty]){display:none!important;}
  .desktop-library[data-rotation-active="true"][data-rotation-browsing="false"] [data-items]{display:flex;align-items:center;gap:8px;padding-block:4px;overflow-x:auto;overflow-y:hidden;}
  .desktop-library[data-rotation-active="true"] [data-items]>[data-item]{flex:0 0 230px;}
  .desktop-library [data-rotation-editor] .rotation-draft-body{padding:0 8px 12px;}
  .desktop-library [data-rotation-editor] .rotation-draft-preview{padding:14px 12px;}
  .desktop-library [data-rotation-editor] .rotation-empty{min-height:0;margin:0;}
  .desktop-library[data-rotation-active="true"] :is([data-empty],.rotation-empty,.rotation-preview-caption){font-size:14px;}
  .desktop-library [data-rotation-editor] [data-transition]{grid-template-columns:minmax(0,2fr) minmax(90px,1fr) minmax(100px,1fr);align-items:start;margin-top:0;gap:12px;}
  .desktop-library [data-rotation-editor] .transition-type{grid-row:auto;grid-template-rows:auto auto;gap:4px;}
  .desktop-library [data-rotation-editor] .transition-picker{grid-row:auto;}
  .desktop-library [data-rotation-editor] .transition-picker summary{box-sizing:border-box;min-height:44px;height:44px;padding:6px 8px;}
  .desktop-library [data-rotation-editor] .transition-picker summary .transition-board{width:66px;max-width:66px;}
  .desktop-library [data-rotation-editor] .transition-picker summary .transition-graphic{box-sizing:border-box;width:66px;height:30px;padding:4px;grid-template-columns:repeat(11,2px);gap:1px;}
  .desktop-library [data-rotation-editor] .transition-picker summary .transition-graphic span{width:2px;height:2px;}
  .desktop-library [data-rotation-editor] .transition-picker summary .transition-text{font-size:12px;}
  .desktop-library [data-rotation-editor] [data-transition]>label{display:grid;gap:4px;align-content:start;min-width:0;margin:0;color:var(--vh-text-secondary);font-size:12px;}
  .desktop-library .rotation-draft-footer{--rotation-target-width:265px;grid-template-columns:minmax(165px,calc((100% - 236px)/2 + 35px)) 140px minmax(145px,1fr) 48px;align-items:start;gap:16px;}
  .desktop-library .rotation-draft-footer>.rotation-save-actions{align-self:end;}
  .desktop-library[data-rotation-opening="true"] :is([data-rotation-editor],.rotation-draft-footer){pointer-events:none;}
  .desktop-library[data-rotation-opening="true"] [data-rotation-editor] [data-occurrence]{visibility:hidden;}
  .desktop-library .rotation-draft-footer .publish-mode{display:grid;grid-template-columns:1fr 1fr;gap:0;}
  .desktop-library .rotation-draft-footer .publish-mode>button{border:1px solid transparent;background:transparent;color:var(--vh-text-secondary);min-width:0;}
  .desktop-library .rotation-draft-footer .publish-mode>button[aria-pressed="true"]{color:var(--vh-text-primary);background:var(--vh-surface-selected);border-color:var(--vh-accent-color);box-shadow:none;}
  .desktop-library .rotation-draft-footer [data-publish-help]{display:none;}
  .desktop-library .rotation-draft-footer .rotation-publication{grid-template-rows:44px 44px 44px;gap:8px;}
  .rotation-draft-footer .rotation-publication>div{grid-column:1;align-self:stretch;}
  .rotation-draft-footer .rotation-publication>div:has(>.publish-mode){grid-row:1;}
  .rotation-draft-footer .rotation-publication>.inline-schedule-date{grid-row:2;}
  .rotation-draft-footer .rotation-publication>.publish-actions{display:grid;grid-row:3;grid-template-columns:44px minmax(0,1fr);gap:4px;align-items:stretch;}
  .rotation-draft-footer .rotation-publication>.publish-actions>[data-submit-rotation]{height:100%;min-height:44px;max-height:none;width:100%;align-self:stretch;}
  .rotation-draft-footer .rotation-publication[data-schedule-mode="false"]>.inline-schedule-date{visibility:hidden;}
  .rotation-draft-footer .rotation-publication[data-schedule-mode="false"] .inline-schedule-recurrence{display:none;}
  .rotation-draft-footer .rotation-publication[data-schedule-mode="false"]>.publish-actions{grid-row:2/4;grid-template-columns:minmax(0,1fr);}
  .desktop-library .rotation-draft-footer .rotation-target{padding-inline-end:12px;}
  .desktop-library .rotation-draft-footer .rotation-timing-group{gap:12px;}
  .desktop-library .rotation-draft-footer .rotation-target-status{display:none;}
  .desktop-library .rotation-draft-footer .rotation-target{width:100%;max-width:none;justify-self:center;}
  .rotation-draft-footer .rotation-live-container{width:100%;max-width:var(--rotation-target-width);justify-self:center;}
  .rotation-target-picker{--board-field-inset:0px;margin:0;width:100%;max-width:var(--rotation-target-width,265px);justify-self:center;}
  .rotation-target-picker>.area-trigger{min-height:44px;padding:6px;}
  .rotation-target-picker>.area-trigger .board-identity-details{display:none;}
  .rotation-target-picker>.area-trigger .board-identity{gap:6px;}
  .rotation-target-picker>.area-trigger .board-identity-bit{width:30px;height:32px;font-size:22px;}
  .rotation-target-picker>.area-trigger .board-identity-room{font-size:11px;}
  :host .area-picker.rotation-target-picker .area-options button.area-option{box-sizing:border-box;height:auto;min-height:48px;max-height:none;padding:6px 9px;line-height:1.2;}
  .rotation-target-picker .area-option .board-identity{gap:8px;}
  .rotation-target-picker .area-option .board-identity-bit{width:32px;height:36px;font-size:23px;}
  .rotation-target-picker .area-option .board-identity-room{min-width:0;font-size:11px;line-height:16px;}
  .rotation-target-picker .area-option .board-identity-room>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
  .rotation-target-picker .area-option .board-identity-details{flex-basis:48px;width:48px;font-size:11px;line-height:16px;}
  .desktop-library[data-rotation-active="true"] [data-library-content]{position:relative;}
  .desktop-library .rotation-notice{position:absolute;inset-block-start:12px;inset-inline:12px;z-index:2;
    width:fit-content;max-width:calc(100% - 24px);box-sizing:border-box;margin-inline:auto;padding:8px 12px;
    background:var(--vh-surface-window);border:1px solid var(--divider-color);border-radius:8px;}
  .desktop-library .rotation-notice[hidden],.desktop-library .rotation-notice:not(:has([data-rotation-status]:not(:empty),[data-check-original-publication]:not([hidden]))),
  .desktop-library .rotation-notice [data-rotation-status]:empty,.desktop-library .rotation-notice .rotation-actions:not(:has([data-check-original-publication]:not([hidden]))){display:none;}
  .desktop-library .rotation-notice [data-rotation-status]{margin:0;}
  @container(max-width:620px){.desktop-library .rotation-draft-footer{grid-template-columns:minmax(0,1fr) minmax(120px,1fr) 48px;gap:12px;}.rotation-draft-footer>.rotation-publication{grid-column:1/3;grid-row:2;}.rotation-draft-footer>.rotation-save-actions{grid-column:3;grid-row:2;}.rotation-draft-footer>.rotation-timing-group{grid-column:2/4;}.rotation-draft-footer>*+*{border-inline-start:0;padding-inline-start:0;}}
  @media(max-width:520px){.desktop-library [data-rotation-editor] [data-transition]{grid-template-columns:1fr 1fr;}.desktop-library [data-rotation-editor] .transition-type{grid-column:1/-1;}}
  .library-record-rotation-categories>button:hover:not(:disabled){background:var(--vh-surface-action);border-color:var(--divider-color);}
  .durable-library.desktop-library:is([data-library-view="saved"],[data-library-view="deleted"])[data-deleted-kind="rotations"] [data-library-content]{display:flex;flex-direction:column;}
  .desktop-library[data-deleted-kind="rotations"] [data-library-content]>:not([data-record-rotations]){display:none!important;}
  .desktop-library:is([data-library-view="saved"],[data-library-view="deleted"]) [data-library-content]>:is([data-items],[data-record-rotations]){margin-block-start:12px;}
  .desktop-library[data-deleted-kind="rotations"] [data-library-content]>[data-record-rotations]:not([hidden]){display:flex;flex:1;flex-direction:column;min-height:0;min-width:0;overflow:hidden;}
  .desktop-library{--deleted-preview-inset:15px;}
  .library-record-rotation-list{flex:1;min-height:0;min-width:0;overflow-y:auto;overflow-x:hidden;scrollbar-gutter:stable both-edges;padding-inline:8px;background:var(--vh-surface-inset);border:1px solid var(--divider-color);border-radius:6px;}
  /* Scrolling frames are not keyboard choices. The focused row/control owns
     the themed focus indicator; browser fallback focus must not frame the list. */
  :host :is(.durable-library [data-items],.library-record-rotation-list,.rotation-browser-rows,.history-panel [data-entries],.schedule-panel [data-rows],.activity-options tbody,.shared-quiet-week):focus{outline:none;}
  .library-record-rotation-row{margin:0;background:var(--vh-surface-card);}
  .library-record-rotation-row[data-selected="true"]{border-color:var(--vh-text-accent);background:var(--vh-surface-selected);}
  .library-record-rotation-row .record-row-select{background:transparent;border-color:transparent;}
  .desktop-library :is(.library-record-board-row .saved-row-selection>[data-item],.library-record-rotation-row .record-row-header>.record-row-select){
    display:grid;grid-template-columns:28px minmax(0,1fr) auto;align-items:center;gap:0 15px;min-height:36px;padding:0;
  }
  .desktop-library :is(.library-record-board-row,.library-record-rotation-row) .record-identity{grid-column:2;grid-row:1;gap:0;}
  .desktop-library :is(.library-record-board-row,.library-record-rotation-row) .record-identity-date{margin-block-start:0;font-size:12px;}
  .desktop-library .library-record-board-row .saved-author-metadata>.author-badge{grid-row:1;margin:0;}
  .library-record-rotation-row>.library-record-rotation-preview{width:min(calc(100% - 96px),var(--inline-board-preview-width,640px));margin:0 auto;min-width:0;grid-template-columns:minmax(0,1fr);position:relative;}
  .library-record-rotation-preview>.author-badge.author-preview{position:absolute;inset:112px -36px auto auto;grid-area:1 / 1 / 2 / 2;}
  .library-record-rotation-preview>.rotation-record-timing{margin-top:8px;}
  .durable-library :is(.rotation-browse-row,.library-record-rotation-row):hover:not([data-selected="true"]){box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--vh-text-accent) 55%,transparent);}
  .library-record-preview-status{position:absolute;right:0;bottom:0;}
  .desktop-library :is(.library-record-board-row>.saved-board-actions,.library-record-rotation-row .record-row-actions){align-self:center;align-items:center;gap:var(--vh-action-gap);}
  .desktop-library :is(.library-record-board-row>.saved-board-actions,.library-record-rotation-row .record-row-actions)>button{box-sizing:border-box;height:36px;min-height:36px;max-height:36px;}
  .desktop-library :is(.library-record-board-row>.saved-board-actions,.library-record-rotation-row .record-row-actions)>.delete-button{width:46px;min-width:46px;max-width:46px;flex:0 0 46px;padding:4px;}
  .desktop-library :is(.library-record-board-row>.saved-board-actions,.library-record-rotation-row .record-row-actions)>:is([data-deleted-action="restore"],[data-button-family="Secondary"]){width:80px;min-width:80px;padding-inline:8px;}
  .desktop-library .library-record-rotation-row .record-row-actions>[data-record-use]{width:auto;min-width:80px;white-space:nowrap;padding-inline:12px;}
  .desktop-library .library-record-rotation-row .record-row-actions svg{width:20px;height:20px;}
  .library-record-rotation-actions{display:flex;align-items:center;gap:var(--vh-action-gap);}.library-record-rotation-actions>p:empty{display:none;}
  .desktop-library[data-deleted-categories="true"] [data-library-sidebar]>.library-utilities{display:none;}
  ${buttonFamilyStyles}
  /* Same logical record geometry as WPF: 38px header, 8px card padding,
     4px outer margin plus 5px divider, 36px actions and 46px icon target. */
  :host :is(.durable-library [data-items]:not(.thumbnail-list),.library-record-rotation-list,.history-panel [data-entries],.schedule-panel [data-rows]){display:grid;grid-auto-rows:max-content;align-content:start;gap:0;}
  :host .desktop-library .library-record-rotation-row .record-row-actions>[data-record-use]{width:138px;min-width:138px;max-width:138px;}
  :host .desktop-library .library-record-rotation-row .record-row-actions>[data-record-edit]{width:46px;min-width:46px;max-width:46px;padding:4px;}
  ${boardDetailsStyles}
  .advanced-text-options{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;}
  .advanced-text-options>label{display:grid;gap:4px;min-width:0;color:var(--vh-text-secondary);}
  .advanced-text-options select{width:100%;min-width:0;}
  ${textThemeStyles}
  ${fieldValidationStyles}
  ${tabThemeStyles}
  :host .integer-stepper-buttons button,:host .rotation-draft-footer .integer-stepper-buttons button{color:var(--vh-text-accent);font-size:16px;font-weight:600;}
  :host .connected-role-controls>.connected-role-info{color:var(--vh-text-accent);}
${recordListStyles}
${flagshipPreviewStyles}
${boardFinishStyles}
${quietTimeStyles}
  :host [data-favorite-board][aria-pressed="true"] svg{fill:var(--vh-text-accent);stroke:var(--vh-text-accent);}
`;
