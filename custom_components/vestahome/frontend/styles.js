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
  .command-bar { display:grid;grid-template-columns:140px minmax(0,1fr) minmax(180px,.55fr);grid-template-rows:auto 1fr auto;row-gap:8px;column-gap:16px;align-items:stretch; }
  .command-group { display:grid;grid-row:span 3;grid-template-rows:subgrid;min-width:0;row-gap:8px;column-gap:0; }
  .command-group+.command-group { border-left:1px solid var(--divider-color);padding-left:16px; }
  .command-group h3 { margin:0;color:var(--secondary-text-color);font-size:12px;font-weight:400; }
  .transition-body { display:grid;grid-template-columns:minmax(140px,1fr) minmax(170px,1fr);gap:12px;align-items:start;min-width:0; }
  .command-group>div:last-child button { width:100%; }
  [data-transition-footer] button { min-height:52px; }
  .publish-mode { display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--divider-color);border-radius:8px; }
  .publish-mode button[aria-pressed="true"] { box-shadow:inset 0 0 0 1px var(--primary-color);background:var(--secondary-background-color,transparent); }
  .publish-actions { display:grid;gap:4px; } .publish-actions [data-send] { min-height:52px; }
  .transition-picker { position:relative;min-width:0; }
  .transition-picker::before { content:'Type';display:block;color:var(--secondary-text-color);font-size:13px;margin-bottom:5px; }
  .transition-picker summary { display:flex; align-items:center; gap:12px; cursor:pointer; padding:10px; min-height:60px; border:1px solid var(--divider-color); border-radius:8px; background:var(--card-background-color); list-style:none; }
  .transition-picker summary::after { content:'▾';margin-left:auto;color:var(--primary-color); } .transition-picker summary:focus-visible { outline:2px solid var(--primary-color);outline-offset:3px; }
  .transition-options { position:absolute; bottom:100%; left:0; z-index:3; width:100%; max-height:360px; overflow:auto; padding:6px; border:1px solid var(--divider-color);border-radius:8px;background:var(--card-background-color);box-shadow:0 6px 24px rgb(0 0 0 / .35); }
  .transition-options button { display:flex;width:100%;gap:12px;text-align:left;justify-content:start;color:var(--primary-text-color); }
  .transition-options button[aria-pressed="true"] { outline:1px solid var(--primary-color);outline-offset:-2px; }
  .transition-text { display:grid;gap:2px;min-width:0;overflow-wrap:anywhere; } .transition-text small { color:var(--secondary-text-color);font-size:12px; }
  .transition-graphic { display:grid;grid-template-columns:repeat(11,3px);gap:2px;padding:6px;border:1px solid var(--divider-color);border-radius:3px; flex:none; }
  .transition-graphic span { width:3px;height:3px;background:var(--primary-text-color); }
  .alignment-controls { border:0;padding:0;margin:0;min-width:0;flex:none; }
  .alignment-controls>div { display:grid;grid-template-columns:repeat(3,44px);gap:4px; }
  .alignment-controls button { padding:8px;border:1px solid var(--divider-color);color:var(--primary-text-color);background:var(--card-background-color); }
  .alignment-controls svg { width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.5; }
  .transition-controls { display:grid;gap:8px;min-width:0; }
  .transition-tuning { display:grid;grid-template-columns:1fr 1fr;gap:12px; }
  .transition-tuning input { width:100%;min-width:0; } input:disabled { opacity:.45; }
  @media(max-width:850px) { .command-bar { grid-template-columns:140px minmax(0,1fr); } .transition-body { grid-template-columns:minmax(0,1fr); } .publish-group { grid-column:1/-1;grid-row:auto;grid-template-rows:auto auto auto;border-left:0!important;border-top:1px solid var(--divider-color);padding:12px 0 0!important; } }
  @media(max-width:620px) { .command-bar { grid-template-columns:minmax(0,1fr); } .command-group { grid-row:auto;grid-template-rows:auto auto auto;border-left:0!important;padding-left:0!important; } .transition-body { grid-template-columns:minmax(0,1fr); } }
  @media(max-width:500px) { main { padding:12px; } .panel,.card-shell { padding:12px; } .board { gap:1px; padding:6px; } header { padding:14px; } }
`;
