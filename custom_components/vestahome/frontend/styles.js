export const styles = `
  :host { display:block; color:var(--primary-text-color); font:14px/1.5 var(--paper-font-body1_-_font-family,Roboto,system-ui,sans-serif); }
  :host([hidden]) { display:none; }
  :host([workspace]) { height:100%; overflow:auto; }
  * { box-sizing:border-box; }
  header { display:flex; align-items:center; gap:12px; padding:16px 20px; background:var(--app-header-background-color,var(--card-background-color)); color:var(--app-header-text-color,var(--primary-text-color)); }
  h1 { font-size:20px; font-weight:500; margin:0; } h2 { font-size:16px; font-weight:500; margin:0; }
  main { padding:20px; max-width:1100px; margin:auto; }
  .target,.heading,.foot,.actions { display:flex; flex-wrap:wrap; align-items:center; gap:12px; justify-content:space-between; }
  .target { margin-bottom:18px; } label { display:grid; gap:5px; color:var(--secondary-text-color); font-size:13px; }
  .target label { max-width:100%; min-width:0; } [data-name],.notice { overflow-wrap:anywhere; min-width:0; max-width:100%; }
  select,button,a,input { font:inherit; min-height:44px; border-radius:8px; padding:8px 12px; }
  select,input { color:var(--primary-text-color); background:var(--card-background-color); border:1px solid var(--divider-color); max-width:100%; }
  button,a { border:0; background:transparent; color:var(--primary-color,#03a9f4); display:inline-flex; align-items:center; justify-content:center; gap:8px; cursor:pointer; }
  button:disabled { opacity:.45; cursor:not-allowed; }
  :is(button,select,a,input):focus-visible { outline:2px solid var(--primary-color,#03a9f4); outline-offset:3px; }
  .primary { background:var(--primary-color,#03a9f4); color:var(--text-primary-color,#fff); }
  .panel { padding:18px; border:1px solid var(--divider-color); border-radius:12px; background:var(--card-background-color); margin-bottom:18px; }
  .heading { margin-bottom:14px; } .muted { color:var(--secondary-text-color); font-size:12px; } .accent { color:var(--primary-color,#03a9f4); font-size:12px; }
  .board { display:grid; grid-template-columns:repeat(22,minmax(0,1fr)); gap:2px; padding:9px; border-radius:6px; background:#131516; container-type:inline-size; }
  .cell { aspect-ratio:1.03; min-width:0; display:grid; place-items:center; color:#f3f1e9; background:linear-gradient(#303233 49%,#252728 49%); font:500 clamp(10px,2.2cqw,20px)/1 ui-monospace,monospace; border-radius:1px; }
  :host([finish="White"]) .board { background:#d4d3cb; } :host([finish="White"]) .cell { color:#222526; background:linear-gradient(#f7f6f0 49%,#ecebe5 49%); }
  .cell[data-color="Red"] { background:#d8292f!important; } .cell[data-color="Orange"] { background:#ee7722!important; } .cell[data-color="Yellow"] { background:#f9cb24!important; } .cell[data-color="Green"] { background:#258c4b!important; } .cell[data-color="Blue"] { background:#2267b2!important; } .cell[data-color="Violet"] { background:#794098!important; } .cell[data-color="White"] { background:#f5f3ec!important; } .cell[data-color="Black"] { background:#151617!important; }
  .active { box-shadow:inset 0 0 0 2px var(--primary-color,#03a9f4); }
  .selected { outline:2px solid var(--primary-color,#03a9f4);outline-offset:-2px; }
  .edit { position:relative; } .capture { position:absolute; inset:0; opacity:.01; width:100%; height:100%; resize:none; font-size:16px; cursor:text; }
  .edit:focus-within { outline:2px solid var(--primary-color,#03a9f4); outline-offset:3px; border-radius:6px; }
  .foot { margin-top:8px; } .actions { border-top:1px solid var(--divider-color); margin-top:16px; padding-top:16px; align-items:end; }
  .error { color:var(--error-color,#db4437); } .notice { min-height:24px; } ha-icon { width:20px; height:20px; }
  .sr-only { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; border:0; }
  [hidden] { display:none!important; } .card-shell { padding:18px; } a { text-decoration:none; }
  dialog { max-width:560px; width:calc(100% - 48px); border:1px solid var(--divider-color); border-radius:12px; padding:20px; color:var(--primary-text-color); background:var(--card-background-color); }
  dialog::backdrop { background:rgb(0 0 0 / .6); }
  dialog textarea { width:100%; min-height:140px; margin:8px 0; font:16px/1.4 ui-monospace,monospace; color:var(--primary-text-color); background:var(--card-background-color); border:1px solid var(--divider-color); white-space:pre; }
  .color-picker { position:fixed; margin:0; width:300px; } .color-picker h2 { margin-bottom:10px; }
  .color-choices { display:grid; grid-template-columns:repeat(3,1fr);gap:4px; } .color-choices button { display:grid; gap:5px; padding:8px; color:var(--primary-text-color); }
  .color-swatch { width:30px; height:30px; border:1px solid var(--divider-color); justify-self:center; }
  .command-bar { display:grid;grid-template-columns:104px 160px minmax(0,1fr) minmax(160px,.65fr) 54px;grid-template-rows:auto auto 52px 44px;gap:8px 16px;align-items:stretch; }
  .command-group { display:grid;grid-row:1/span 4;grid-template-rows:subgrid;min-width:0;gap:8px 0;border-left:1px solid var(--divider-color);padding-left:16px; }
  [data-alignment-group] { grid-column:2; } .transition-group { grid-column:3; } .publish-group { grid-column:4; }
  .command-group h3 { grid-row:1;margin:0;color:var(--secondary-text-color);font-size:12px;font-weight:400; }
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
  .field-label,.transition-tuning label { color:var(--secondary-text-color);font-size:12px; }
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
  .publish-mode button[aria-pressed="true"] { box-shadow:inset 0 0 0 1px var(--primary-color);background:var(--secondary-background-color,transparent); }
  [data-schedule-help] { display:none; }
  .publish-actions { grid-row:4;display:grid; } .publish-actions [data-send] { min-height:44px;height:100%; }
  .transition-picker { position:relative;min-width:0;grid-row:2/span 2; }
  .transition-picker summary { display:flex; align-items:center; gap:8px; cursor:pointer; padding:8px; min-height:92px;height:100%; border:1px solid var(--divider-color); border-radius:8px; background:var(--card-background-color); list-style:none; }
  .transition-picker summary::after { content:'▾';margin-left:auto;color:var(--primary-color); } .transition-picker summary:focus-visible { outline:2px solid var(--primary-color);outline-offset:3px; }
  .transition-picker summary .transition-text small { display:none; }
  .transition-options { position:absolute; bottom:100%; left:0; z-index:3; width:max(100%,min(360px,calc(100vw - 48px))); max-height:360px; overflow:auto; padding:6px; border:1px solid var(--divider-color);border-radius:8px;background:var(--card-background-color);box-shadow:0 6px 24px rgb(0 0 0 / .35); }
  .transition-options button { display:flex;width:100%;gap:12px;text-align:left;justify-content:start;color:var(--primary-text-color); }
  .transition-options button[aria-pressed="true"] { outline:1px solid var(--primary-color);outline-offset:-2px; }
  .transition-text { display:grid;gap:2px;min-width:0;overflow-wrap:anywhere; } .transition-text small { color:var(--secondary-text-color);font-size:12px; }
  .transition-detail { display:flex;flex-wrap:wrap;gap:6px 20px;line-height:1.7;margin:12px 0; }
  .durable-library .library-browser { display:grid;grid-template-columns:190px minmax(0,1fr);gap:16px;margin-top:12px; }
  .durable-library .category-sidebar,.durable-library .library-content { min-width:0; }
  .durable-library .category-sidebar { border-right:1px solid var(--divider-color);padding-right:12px;max-height:calc(90vh - 180px);overflow-y:auto;scrollbar-gutter:stable; }
  .durable-library .category-sidebar select { width:100%; }
  .durable-library [data-purge-selected] { color:var(--error-color); }
  .durable-library [data-purge-selected] svg { width:18px;height:18px;vertical-align:middle;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round; }
  .durable-library .category-rail { display:grid;gap:4px;max-height:360px;overflow:auto; }
  .durable-library .category-rail button { display:flex;justify-content:space-between;gap:10px;width:100%;text-align:left;border:1px solid var(--divider-color); }
  .durable-library .category-rail button>span:first-child { min-width:0;overflow-wrap:anywhere; }
  .durable-library .category-count { color:var(--secondary-text-color);font-variant-numeric:tabular-nums;flex:none; }
  .durable-library [draggable="true"] { cursor:grab; }
  .durable-library [data-drop-position="before"] { box-shadow:inset 0 3px var(--primary-color); }
  .durable-library [data-drop-position="after"] { box-shadow:inset 0 -3px var(--primary-color); }
  .durable-library .thumbnail-list [data-drop-position="before"] { box-shadow:inset 3px 0 var(--primary-color); }
  .durable-library .thumbnail-list [data-drop-position="after"] { box-shadow:inset -3px 0 var(--primary-color); }
  .durable-library [data-drop-position="move"] { outline:2px dashed var(--primary-color);outline-offset:-2px; }
  .library-review [draggable="true"] { cursor:grab; }
  .library-review [data-drop-position="before"] { box-shadow:inset 0 3px var(--primary-color); }
  .library-review [data-drop-position="after"] { box-shadow:inset 0 -3px var(--primary-color); }
  .library-review .library-cards [data-drop-position="before"] { box-shadow:inset 3px 0 var(--primary-color); }
  .library-review .library-cards [data-drop-position="after"] { box-shadow:inset -3px 0 var(--primary-color); }
  .library-review [data-drop-position="move"] { outline:2px dashed var(--primary-color);outline-offset:-2px; }
  dialog[data-compact-save] { width:min(320px,calc(100% - 40px));max-width:320px; }
  dialog[data-compact-save] :is(input,select) { width:100%;min-width:0; }
  .schedule-review .schedule-fields { grid-template-columns:minmax(0,2fr) minmax(0,1fr);align-items:end; }
  .schedule-review .schedule-fields>label { min-width:0; }
  .schedule-review .schedule-fields>label:first-child { grid-column:1/-1; }
  .schedule-review .schedule-fields :is(input,select) { width:100%;min-width:0; }
  .transition-graphic { display:grid;grid-template-columns:repeat(11,3px);gap:2px;padding:6px;border:1px solid var(--divider-color);border-radius:3px; flex:none; }
  .transition-graphic span { width:3px;height:3px;background:var(--primary-text-color); }
  .alignment-controls { grid-row:3/span 2;border:0;padding:0;margin:0;min-width:0;flex:none;align-self:end; }
  .alignment-controls>div { display:grid;grid-template-columns:repeat(3,44px);gap:4px; }
  .alignment-controls button { padding:8px;border:1px solid var(--divider-color);color:var(--primary-text-color);background:var(--card-background-color); }
  .alignment-controls svg { width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.5; }
  input:disabled { opacity:.45; }
  @media(max-width:1100px) { .command-bar { grid-template-columns:104px 160px minmax(0,1fr) 54px; } .publish-group { grid-column:2/4;grid-row:5;grid-template-rows:auto auto 44px;border-top:1px solid var(--divider-color);padding-top:12px; } .publish-group>div:not(.publish-actions) { grid-row:2; } .publish-actions { grid-row:3; } .action-rail { grid-column:4; } }
  @media(max-width:700px) { .command-bar { grid-template-columns:minmax(0,1fr) 54px;grid-template-rows:auto; } .library-actions { grid-column:1;grid-row:1;flex-direction:row; } .command-group { grid-column:1;grid-row:auto;grid-template-rows:auto auto 52px 44px;border-left:0;padding:0; } .publish-group { grid-template-rows:auto auto 44px;padding-top:12px; } .action-rail { grid-column:2;grid-row:1/span 4;justify-content:start; } }
  .history-panel { width:min(960px,calc(100% - 40px));max-height:90vh;overflow:auto; }
  .history-panel [data-entries] { display:grid;gap:6px;max-height:220px;overflow:auto; }
  .history-panel [data-entries] button { text-align:left;overflow-wrap:anywhere; }
  .history-panel [aria-selected="true"] { outline:2px solid var(--primary-color);outline-offset:-2px; }
  .history-panel [data-detail] { margin-top:16px; }
  .history-panel footer { display:flex;gap:8px;justify-content:end;flex-wrap:wrap;margin-top:16px; }
  @media(max-width:500px) { main { padding:12px; } .panel,.card-shell { padding:12px; } .board { gap:1px; padding:6px; } header { padding:14px; } }
  @media(max-width:480px) { .schedule-review .schedule-fields { grid-template-columns:minmax(0,1fr); } }
  @media(max-width:700px) { .durable-library .library-browser { grid-template-columns:minmax(0,1fr); } .durable-library .category-sidebar { border-right:0;padding-right:0;max-height:none;overflow-y:visible; } }
`;
