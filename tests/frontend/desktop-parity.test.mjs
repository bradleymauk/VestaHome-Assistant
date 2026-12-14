import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {guideKeyColumns,GUIDE_HISTORY_TEXT} from '../../custom_components/vestahome/frontend/playground-guide.js';
import {LibraryPanel} from '../../custom_components/vestahome/frontend/library-panel.js';
import {styles} from '../../custom_components/vestahome/frontend/styles.js';
import {UI_LABELS} from '../../custom_components/vestahome/frontend/shared-labels.js';
import {BOARD_LABELS} from '../../custom_components/vestahome/frontend/board-labels.js';
import {BOARD_TEXT} from '../../custom_components/vestahome/frontend/board-management-text.js';
import {EDIT_TEXT,EDIT_HISTORY_CAPACITY} from '../../custom_components/vestahome/frontend/editor.js';
import {SchedulePanel} from '../../custom_components/vestahome/frontend/schedule-panel.js';
import {permanentBoardDeletePrompt} from '../../custom_components/vestahome/frontend/board-labels.js';
import {recordNode} from './record-test-dom.mjs';

test('Permanent-delete and overwrite reviews use pinned titles and singular board wording',()=>{
  assert.equal(BOARD_LABELS.DeleteManageItemsConfirmationTitle,'Delete permanently?');
  assert.equal(BOARD_LABELS.OverwriteExistingBoardHeading,'Overwrite existing board');
  assert.equal(BOARD_LABELS.Overwrite,'overwrite');
  assert.equal(permanentBoardDeletePrompt(1),'Delete the 1 selected board? This cannot be undone.');
  assert.equal(permanentBoardDeletePrompt(2),'Delete the 2 selected boards? This cannot be undone.');
  assert.match(styles,/button.delete-button\[data-icon-only="false"\][^}]*white-space:nowrap/);
  assert.match(styles,/dialog\[data-confirmation\][^}]*border-color:var\(--vh-text-error/);
});

test('Overwrite review stages the parent Save collision error without losing its draft',()=>{
  const input={setAttribute(name,value){this[name]=value;}},error={textContent:''},save={open:true,dataset:{},querySelector:key=>key==='[data-library-name],[data-category-name]'?input:error};
  const nodes=new Map(),overwrite={dataset:{},querySelectorAll:()=>[],querySelector:key=>{if(!nodes.has(key))nodes.set(key,{textContent:''});return nodes.get(key);},showModal(){this.open=true;}};
  const panel=Object.assign(Object.create(LibraryPanel.prototype),{save,overwrite,epoch:0,client:{cancelReads(){}},markNameError:LibraryPanel.prototype.markNameError,cancelLibraryHover(){},closeLibraryContext(){},closeInlineCategory(){},closeInlineSaved(){},buttons(){}});
  LibraryPanel.prototype.show.call(panel,overwrite);
  assert.equal(error.textContent,BOARD_LABELS.SaveMessageNameExists);assert.equal(save.open,true);assert.equal(overwrite.open,true);
  assert.equal(save.dataset.validationError,'duplicate_name');
  assert.equal(input['aria-invalid'],'true');
  assert.match(styles,/dialog\[data-compact-save\]>\[data-error\]\{min-height:42px/);
  assert.match(styles,/\.durable-library>\[data-error\]\{font-weight:700/);
});

test('HA alignment and transition illustrations use WPF geometry and a distinct selected dot',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/index.js',import.meta.url),'utf8');
  for(const glyph of ['M4 20L4 4 20 4 20 20 M7 7L17 7','M4 20L4 4 20 4 20 20 M7 12L17 12','M4 20L4 4 20 4 20 20 M7 17L17 17','M3 4L19 4 M3 9L15 9 M3 14L19 14 M3 19L12 19'])assert.ok(source.includes(glyph));
  assert.match(source,/transition-selection-dot/);
  assert.match(styles,/\[aria-pressed="true"\] \.transition-selection-dot\{visibility:visible/);
  assert.match(styles,/\.transition-graphic\{width:68px;height:42px;place-content:center/);
});

test('A cancelled collision is validation, not a storage retry, while unresolved work keeps recovery available',()=>{
  const retry={hidden:false},outcome={hidden:false},error={textContent:BOARD_LABELS.SaveMessageNameExists};
  const dialog={dataset:{validationError:'duplicate-name'},querySelector:selector=>selector==='[data-retry-library]'?retry:selector==='.outcome'?outcome:error};
  const panel={client:{unresolved:false}};
  LibraryPanel.prototype.syncRecoveryControls.call(panel,dialog);
  assert.equal(retry.hidden,true);assert.equal(outcome.hidden,true);
  panel.client.unresolved=true;
  LibraryPanel.prototype.syncRecoveryControls.call(panel,dialog);
  assert.equal(retry.hidden,false);assert.equal(outcome.hidden,false);
});

test('Compact actions share 36 px geometry and Vestaboards tabs reuse the Library tab surface',()=>{
  assert.match(styles,/\.saved-board-actions button,\.history-actions button,\.settings-category-actions button\{[^}]*height:36px;min-height:36px;max-height:36px/);
  const layout=readFileSync(new URL('../../custom_components/vestahome/frontend/library-layout.js',import.meta.url),'utf8');
  const settings=readFileSync(new URL('../../custom_components/vestahome/frontend/board-settings-panel.js',import.meta.url),'utf8');
  const library=readFileSync(new URL('../../custom_components/vestahome/frontend/library-panel.js',import.meta.url),'utf8');
  assert.match(settings,/class="library-tab-strip" data-board-tabs/);
  assert.match(library,/tabStrip\.classList\.add\('library-tab-strip'\)/);
  assert.match(styles,/\.library-tab-strip>\[role="tab"\]:is\([^)]*aria-selected="true"[^)]*\)[^}]*border-bottom-color:var\(--vh-text-accent/);
  assert.match(layout,/data-library-layout\]\{[^}]*background:var\(--vh-surface-card\)/);
});

test('Transition delay uses WPF-equivalent 25 ms steps while step size remains one',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/index.js',import.meta.url),'utf8');
  const delay=source.match(/<input id="transition-step-delay"[^>]+>/)?.[0];
  const size=source.match(/<input id="transition-step-size"[^>]+>/)?.[0];
  assert.ok(delay);assert.ok(size);
  assert.match(delay,/min="0" max="10000" step="25" value="0"/);
  assert.match(size,/min="1" step="1" value="1"/);
  const shared=readFileSync(new URL('../../custom_components/vestahome/frontend/transition-controls.js',import.meta.url),'utf8');
  assert.match(shared,/integerStepper\(input\)/);
  const stepper=readFileSync(new URL('../../custom_components/vestahome/frontend/integer-stepper.js',import.meta.url),'utf8');
  assert.match(stepper,/if\(input\.disabled\)return;/);assert.match(stepper,/else input\.stepUp\(direction\)/);
  assert.match(source,/wireTransitionTuning\(\[this.stepSize,this.stepDelay\]/);
});

test('Random color mode reserves swatch geometry without exposing hidden controls or density tick marks',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/library-panel.js',import.meta.url),'utf8');
  assert.match(styles,/\[hidden\]\s*\{ display:none!important/);
  assert.doesNotMatch(source,/swatches\.hidden=|\.graphic-swatches\[hidden\]/);
  assert.match(source,/hidden=!active\|\|controls\.random\.checked/);
  assert.match(source,/swatches\.style\.visibility=hidden\?'hidden':'visible'/);
  assert.match(source,/swatches\.inert=hidden/);
  assert.doesNotMatch(source,/library-density-ticks|createElement\('datalist'\)/);
});

test('Rotation remove action binds the same hook used by the editor markup',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/rotation-editor.js',import.meta.url),'utf8');
  assert.match(source,/<button data-remove-rotation-occurrence>remove<\/button>/);
  assert.match(source,/\['remove-rotation-occurrence',\(\)=>this\.remove\(\)\]/);
});

test('Reviewed WPF board labels preserve current owner wording, casing and punctuation',()=>{
  assert.deepEqual(BOARD_LABELS,{
    RetryRead:'Retry',
    RefreshLibrary:'Refresh Library',
    RefreshCurrentBoard:'Refresh current board',
    RefreshNeedsSavedDraft:'Save or cancel your changes before refreshing.',
    DeletedDatePrefix:'deleted: ',
    DeletedDateUnavailable:'date unavailable',
    KeepBoardsInSaved:'Keep boards in Saved',
    DeleteAllBoards:'Delete all boards',
    EditLibraryBoard:'edit board',
    SaveMessageRenameCollision:'This name is already used by another saved board',
    ProtectedLibraryBoardName:'This built-in board name is protected, including while deleted',
    LibraryCategoryNameExists:'Category already exists',
    DeleteHistoryConfirmationTitle:'Delete history?',
    DeleteHistoryConfirmationHelp:'This permanently removes the selected publishes from history',
    SettingsVestaboards:'Vestaboards',
    SettingsDescription:'Manage your Vestaboards and application preferences.',
    OverwriteRecoveryHelp:'The previous contents will be kept in Deleted\nThe existing category and position will stay unchanged.',
    GraphicDensityTooltip:'Adjust how many board positions the board fills.',
    LibraryCategoryEdit:'edit',
    GraphicColorField:'Color Field',
    DeleteTitleCase:'delete',
    LibraryGraphicsTab:'Boards',PreviousBoard:'Previous boards',NextBoard:'Next boards',
    ApplyGraphicTooltip:'Select a board to load it into the playground.',DeleteGraphicTooltip:'Move this board to Deleted.',
    RestoreOriginalHeading:'Restore bundled original?',RestoreOriginalAction:'restore original',
    RestoreSelectedBoardsHeading:'Restore deleted boards?',
    RestoreSelectedBoardsHelp:'Restore the selected boards in one action. Bundled originals return with their bundled names. Active replacements stay in Saved as name - revised, with a sequence number if needed; their contents, category and position are unchanged. Selected saved boards are restored after originals, with unused names. Newer boards are never overwritten. Already-deleted replacements stay in Deleted unless selected.',
    RestoreOriginalHelp:'Restore the bundled original with its bundled name. Any active saved replacement stays in Saved as name - revised, with a sequence number if needed. Its contents, category and position are unchanged. Already-deleted replacements stay in Deleted.',
    DeleteSavedMessages:'Delete saved boards',
    DeleteSavedMessagesConfirmationTitle:'Delete saved boards?',
    DeleteManageItemsConfirmationTitle:'Delete permanently?',
    OverwriteExistingBoardHeading:'Overwrite existing board',
    Overwrite:'overwrite',
    SaveMessageNameExists:'A saved board with this name already exists',
    PermanentlyDeleteItem:'Permanently delete board',
    BundledRestoreOnly:'Bundled boards can be restored; permanent deletion is unavailable.',
    NoTemplatesAvailable:'no templates are available',
    NoBoardsInCategory:'no boards are available in this category',
    NoDeletedItems:'no deleted boards',
  });
  assert.ok(Object.isFrozen(BOARD_LABELS));
});

test('Library omits its redundant catalog/storage description without bypassing admission',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/library-panel.js',import.meta.url),'utf8');
  assert.doesNotMatch(source,/data-library-kind|Bundled graphics and saved boards\. Changes are stored|Checking bundled catalog availability/);
  assert.match(source,/async admitted\(valid\) \{const status=await this\.client\.statusWhenIdle\(valid\);valid\(\);if\(status\.state!=='ready'\)throw libraryError\(status\.error\);\}/);
});

test('Workspace header uses the rendered V bit instead of a sidebar menu button',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/index.js',import.meta.url),'utf8');
  assert.match(source,/brandMark\('workspace-brand'\)/);
  assert.doesNotMatch(source,/<img class="workspace-brand"/);
  assert.doesNotMatch(source,/data-menu|hass-toggle-menu|mdi:menu/);
});

test('Board-only bulk delete actions and confirmations use shared board labels while mixed recovery remains generic',()=>{
  assert.equal(UI_LABELS.DeleteSelectedHistoryEntries,'Delete selected History entries');
  assert.equal(UI_LABELS.PermanentlyDeleteSelectedBoards,'Permanently delete selected boards');
  assert.equal(UI_LABELS.NoSavedBoards,'no saved boards');
  const root='../../custom_components/vestahome/frontend/';
  const library=['library-panel.js','library-recovery.js'].map(name=>readFileSync(new URL(root+name,import.meta.url),'utf8')).join('\n');
  const history=readFileSync(new URL(root+'history-panel.js',import.meta.url),'utf8');
  const mixed=readFileSync(new URL(root+'template-panel.js',import.meta.url),'utf8');
  assert.match(library,/purge\.title=UI_LABELS.PermanentlyDeleteSelectedBoards/);
  assert.match(library,/setAttribute\('aria-label',BOARD_LABELS.DeleteManageItemsConfirmationTitle\)/);
  assert.match(history,/trashButton\(this\.q\('\[data-delete-selected\]'\),UI_LABELS.DeleteSelectedHistoryEntries\)/);
  assert.match(history,/kind==='delete'\?\[UI_LABELS.DeleteHistoryConfirmationTitle,UI_LABELS.DeleteHistoryConfirmationHelp/);
  assert.doesNotMatch(library,/Delete selected items|Permanently delete selected items/);
  assert.match(mixed,/Permanently delete selected items\?/);
});

test('Shared fields, alignment and clipboard validation retain WPF wording',()=>{
  assert.equal(UI_LABELS.Category,'Category');assert.equal(UI_LABELS.Recurrence,'Recurrence');
  assert.equal(BOARD_TEXT.appearance,'Board appearance');
  assert.equal(UI_LABELS.SaveMessageNamePlaceholder,'Name');assert.equal(UI_LABELS.AddLibraryCategory,'add category');
  assert.equal(UI_LABELS.DeletedHeading,'Deleted');assert.equal(UI_LABELS.Overwrite,'overwrite');
  for(const direction of ['Left','Center','Right','Top','Middle','Bottom'])assert.equal(UI_LABELS['Align'+direction],'Align '+direction.toLowerCase());
  assert.equal(EDIT_TEXT.pasteOverflow,UI_LABELS.SelectionPasteOverflow);assert.equal(EDIT_TEXT.invalidClipboard,UI_LABELS.InvalidClipboardBitValue);
});

test('Schedule empty state uses its pinned WPF message, not initialization guidance',()=>{
  const nodes=new Map(),value=Object.create(SchedulePanel.prototype);
  value.client={generation:1};value.workspace={capabilities:{display:{}}};
  value.q=selector=>{if(!nodes.has(selector))nodes.set(selector,recordNode());return nodes.get(selector);};
  value.adopt({state:'ready',entries:[],quiet:{enabled:false,periods:[]}});
  assert.equal(value.q('[data-rows]').textContent,UI_LABELS.NoScheduledMessages);
  assert.equal(value.q('[data-rows]').dataset.listState,'empty');
  value.adopt({state:'uninitialized'});
  assert.match(value.q('[data-rows]').textContent,/Existing or damaged stores will not be overwritten/);
  assert.notEqual(value.q('[data-rows]').textContent,UI_LABELS.NoScheduledMessages);
  assert.equal(value.q('[data-rows]').dataset.listState,'not-enabled');
});

test('Shared WPF strings and Guide/inline-preview geometry have one production owner',()=>{
  assert.equal(UI_LABELS.Cancel,'cancel');assert.equal(UI_LABELS.ScheduleHeading,'Schedule');assert.equal(UI_LABELS.SaveBoardHeading,'Save board');
  assert.match(styles,/--inline-board-preview-width:640px/);
  assert.match(styles,/\.history-panel \[data-detail\]>\.board,\.schedule-editor \.board\{width:min\(100%,var\(--inline-board-preview-width\)\);margin:8px auto/);
  assert.match(styles,/\.guide-tabs button\{[^}]*justify-content:flex-start;text-align:left/);
  assert.match(styles,/\.guide-tabs \[aria-selected="true"\]\{border-color:var\(--vh-text-accent\)/);
  assert.doesNotMatch(styles,/\.guide-tabs \[aria-selected="true"\]\{border-bottom/);
});

test('Settings headings share one reserved row and Diagnostics/About use their approved content insets',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  for(const page of ['boards','categories','general','diagnostics','vestahome','scheduling']){
    const section=source.match(new RegExp('<section id="settings-'+page+'"[^>]*>([\\s\\S]*?)</section>'));
    assert.ok(section,page);assert.match(section[1],/^<div class="settings-section-heading"><h3>/);
  }
  assert.match(styles,/--settings-title-subtitle-gap:6px/);
  assert.match(styles,/\.settings-section-heading\{[^}]*align-items:center;[^}]*min-height:44px;flex:none;margin:0 0 var\(--settings-title-subtitle-gap\)/);
  assert.match(styles,/\.settings-section-heading h3\{margin:0\}/);
  assert.match(styles,/--settings-diagnostics-inset:calc\(18px \+ 30px\);--settings-about-inset:24px/);
  assert.match(source,/class="settings-diagnostics-content"/);assert.match(source,/class="settings-about-content"/);
  assert.match(styles,/\.settings-diagnostics-content\{margin-inline:var\(--settings-diagnostics-inset\)/);
  assert.match(styles,/\.settings-about-content\{margin-inline:var\(--settings-about-inset\)/);
});

test('About starts with its board instead of a duplicate heading, retaining its navigation name',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  const section=source.match(/<section id="settings-about" role="tabpanel" aria-labelledby="settings-tab-about"[^>]*>([\s\S]*?)<\/section>/);
  assert.ok(section);assert.match(section[1],/^<div class="settings-about-content">/);
  assert.doesNotMatch(section[1],/settings-section-heading|<h3>/);
  assert.match(section[1],/data-about-board role="img" aria-label="ABOUT"/);
  assert.match(source,/id="settings-tab-about"[^>]*>\$\{UI_LABELS.About\}<\/button>/);
});

test('Refresh action text, icon tooltip and accessible name are lowercase across HA',()=>{
  assert.equal(UI_LABELS.DiagnosticsRefresh,'refresh');
  const controls={'board-settings-panel.js':['data-board-refresh'],'category-settings-panel.js':['data-category-refresh'],'settings-panel.js':['data-diagnostics-refresh'],'index.js':['data-refresh'],'history-panel.js':['data-refresh'],'schedule-panel.js':['data-refresh'],'library-panel.js':['data-refresh-library']};
  for(const [file,attributes] of Object.entries(controls)){
    const source=readFileSync(new URL('../../custom_components/vestahome/frontend/'+file,import.meta.url),'utf8');
    for(const attribute of attributes){
      const buttons=[...source.matchAll(new RegExp('<button[^>]*'+attribute+'[^>]*>([\\s\\S]*?)</button>','g'))];
      assert.ok(buttons.length,file+' '+attribute);
      for(const [markup,label] of buttons){
        if(label.includes('<svg'))assert.match(markup,/title="refresh" aria-label="refresh"/);
        else assert.ok(label==='refresh'||label==='${UI_LABELS.DiagnosticsRefresh}',file+' '+label);
      }
    }
  }
});

test('Managed Schedule and History use the same centered card treatment and reserved feedback footer',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/manage-panel.js',import.meta.url),'utf8');
  assert.match(source,/footer\.prepend\(feedback\)/);
  assert.match(source,/installManageCollection\(panel\.dialog,footer\)/);
  assert.match(source,/footer=panel\.dialog\.querySelector\(':scope > footer'\)/);
  assert.match(styles,/\.manage-panel \.manage-collection\{[^}]*border:1px solid var\(--divider-color\);border-radius:12px;padding:20px/);
  assert.match(styles,/\.manage-panel \[data-managed-panel\]>footer\{margin:0/);
  assert.doesNotMatch(styles,/\.manage-panel \[data-managed-panel\]\{border:1px solid/);
  assert.equal(UI_LABELS.NoHistoryMessages,'no board publishes yet');
  assert.match(styles,/\.manage-panel :is\(\[data-rows\],\[data-entries\]\)\{border:1px solid/);
  assert.match(styles,/\.manage-panel :is\(\[data-list-state="empty"\],\[data-list-state="not-enabled"\],\[data-list-state="loading"\]\)\{display:flex;align-items:center;justify-content:center;text-align:center;color:var\(--vh-text-secondary\)/);
  assert.match(styles,/\.manage-panel footer :is\(\[data-status\],\[data-notice\]\)\{flex:1 1 180px;min-width:0;max-height:44px/);
});

test('Settings omits the redundant description and reserves one WPF-height footer action row',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/settings-panel.js',import.meta.url),'utf8');
  assert.doesNotMatch(source,/UI_LABELS.SettingsDescription/);
  assert.match(styles,/--settings-footer-height:44px/);
  assert.match(styles,/\.settings-panel\[open\]\{display:grid;grid-template-rows:auto minmax\(0,1fr\) var\(--settings-footer-height\)/);
  assert.match(styles,/\.settings-footer\{height:var\(--settings-footer-height\)/);
});

test('All HA dialog action rows share fixed geometry and avoid footer wrapping overrides',()=>{
  assert.match(styles,/--vh-action-height:44px;--vh-action-gap:8px;--vh-action-feedback-gap:16px;--vh-action-section-gap:16px/);
  assert.match(styles,/dialog footer\{[^}]*height:var\(--vh-action-height\);min-height:var\(--vh-action-height\);max-height:var\(--vh-action-height\);[^}]*flex-wrap:nowrap;overflow:auto/);
  assert.match(styles,/dialog footer button\{[^}]*height:var\(--vh-action-height\);min-height:var\(--vh-action-height\);max-height:var\(--vh-action-height\);flex-shrink:0/);
  const library=readFileSync(new URL('../../custom_components/vestahome/frontend/library-layout.js',import.meta.url),'utf8');
  assert.match(library,/data-library-footer-info\]\{[^}]*max-height:var\(--vh-action-height\)/);
  assert.match(library,/data-library-footer-actions\]\{[^}]*flex-wrap:nowrap/);
  assert.match(styles,/settings-footer-page\{[^}]*flex-wrap:nowrap/);
  assert.match(styles,/settings-footer-actions\{display:contents\}/);
  assert.doesNotMatch(styles,/\.schedule-editor footer[^}]*flex-wrap:wrap|\.history-panel footer[^}]*flex-wrap:wrap/);
});

test('HA surfaces use WPF neutral tiers with the HA primary theme without recoloring physical boards',()=>{
  for(const tier of ['window','card','inset','action','selected'])assert.ok(styles.includes('--vh-surface-'+tier+':'));
  for(const [name,color]of Object.entries({window:'#111315',card:'#1b1e21',inset:'#262a2e',action:'#3a3f44'}))assert.ok(styles.includes(`--vh-surface-${name}:${color};`));
  assert.ok(styles.includes('--vh-accent-color:var(--primary-color,#18bcf2);'));assert.ok(styles.includes('--vh-text-accent:var(--vh-accent-color);'));assert.ok(styles.includes('color-scheme:dark;'));
  assert.match(styles,/\.panel,\.card-shell,\.settings-layout nav,\.settings-body,[^}]*background:var\(--vh-surface-card\)/);
  assert.match(styles,/\.transition-controls \[data-play\]\[data-preview-active="true"\]\{background:var\(--vh-text-error/);
  assert.doesNotMatch(styles,/\.board\s*\{[^}]*background:var\(--vh-surface/);
});

test('Guide bit content uses an inner flex wrapper without breaking shared table-row borders',()=>{
  assert.match(styles,/\.guide-bits\s*\{\s*vertical-align:middle;/);
  assert.match(styles,/\.guide-bit-values\{display:flex;/);
  assert.match(styles,/\.guide-keymap tr\{height:40px;/);
  assert.match(styles,/\.guide-bit-values\{[^}]*justify-content:center;/);
  assert.match(styles,/\.guide-keymap td,\.guide-keymap th\{padding:4px 6px;/);
  assert.match(styles,/\.playground-guide \.guide-keymap \.cell\{width:20px;height:28px;font-size:13px;/);
  assert.match(styles,/\.guide-body\{[^}]*overflow:auto/);
  assert.match(styles,/\.guide-keymap th:first-child\{text-align:center;/);
  assert.match(styles,/\.playground-guide table\{align-self:start;/);
  assert.doesNotMatch(styles,/\.guide-bits\s*\{[^}]*display:flex/);
});

test('Guide History describes actual editor history rather than listing context-disabled transition controls',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/playground-guide.js',import.meta.url),'utf8');
  assert.ok(GUIDE_HISTORY_TEXT.includes(`Up to ${EDIT_HISTORY_CAPACITY} undo and ${EDIT_HISTORY_CAPACITY} redo`));
  assert.match(GUIDE_HISTORY_TEXT,/separate from published-board History in Manage/);
  assert.match(GUIDE_HISTORY_TEXT,/Undo and redo do not publish/);
  assert.doesNotMatch(source,/Currently unavailable controls|button:disabled,input:disabled,select:disabled/);
  assert.match(source,/Choose a non-Classic transition to set its timing/);
});

test('Transition preview reserves button bounds and uses a red stop state with decorative icons',()=>{
  const source=readFileSync(new URL('../../custom_components/vestahome/frontend/index.js',import.meta.url),'utf8');
  assert.match(styles,/\[data-play\]\{width:100%;height:44px;/);
  assert.match(styles,/\[data-play\]\[data-preview-active="true"\]\{background:var\(--vh-text-error\);color:var\(--vh-text-on-accent\);/);
  assert.match(source,/aria-hidden="true"><path data-preview-play/);
  assert.match(source,/data-preview-stop/);
  assert.match(source,/dataset\.previewActive=String\(active\)/);
  assert.match(source,/\[data-preview-label\]'\)\.textContent=active\?UI_LABELS.StopTransitionPreview:UI_LABELS.PreviewTransition/);
});

test('Guide uses WPF summary and canonical punctuation columns, not aliases or unsupported Heart',()=>{
  const glyphs={A:'A',Z:'Z',0:'Zero',9:'Nine',' ':'Blank','!':'ExclamationMark','*':'Degree','°':'Degree','ſ':'S'},values=new Set(['Red','Blue','Heart']);
  const columns=guideKeyColumns(glyphs,values);assert.equal(columns.length,3);assert.deepEqual(columns[0].map(entry=>entry.key),['A – Z','0 – 9','Shift + R','Shift + B']);
  assert.deepEqual(columns.slice(1).flat().map(entry=>entry.key),['!','*','Space']);
  const heart=guideKeyColumns(glyphs,values,{supportsHeart:true});
  assert.equal(heart[0].at(-1).key,'Shift + H');
  assert.equal(heart.flat().filter(entry=>entry.values.includes('Heart')).length,1);
  assert.equal(heart[2].some(entry=>entry.values.includes('Degree')),false);
});

test('Add category while saving retains the captured board and name and selects the new category',async()=>{
  const previous=globalThis.Option;globalThis.Option=class {constructor(text,value){this.text=text;this.value=value;}};
  try{
    const select={options:[{value:'saved'}],add(option){this.options.push(option);}},input={value:'Pending board'},calls=[];
    const value=Object.create(LibraryPanel.prototype),save={open:true,querySelector:selector=>selector==='[data-category]'?select:input};
    Object.assign(value,{save,library:{open:false},categoryParent:save,capture:{message:{retained:true}},categoryCreate:{close(){calls.push('close');}},client:{get:async()=>({id:'new-category',name:'New category'})}});
    const capture=value.capture;value.categories=async parent=>{assert.equal(parent,save);calls.push('categories');};value.items=()=>assert.fail('Saving must not refresh a hidden Library');
    await value.finishCategoryCreation({references:[{id:'new-category'}]},()=>{});
    assert.equal(select.value,'new-category');assert.equal(input.value,'Pending board');assert.equal(value.capture,capture);assert.equal(value.focusAfter,save);assert.deepEqual(calls,['categories','close']);
  }finally{if(previous===undefined)delete globalThis.Option;else globalThis.Option=previous;}
});

test('Opening or cancelling the Save category dialog cannot write a category or draft',()=>{
  const value=Object.create(LibraryPanel.prototype),input={value:'old',focus(){}},save={open:true},library={open:false};
  Object.assign(value,{save,library,client:{unresolved:false},categoryCreate:{querySelector:()=>input},working:false});
  value.show=dialog=>assert.equal(dialog,value.categoryCreate);value.mutation=()=>assert.fail('Opening is not a mutation');value.openAddCategory(save);assert.equal(value.categoryParent,save);assert.equal(input.value,'');
  value.working=true;input.value='retain';value.openAddCategory(save);assert.equal(input.value,'retain');
});

test('Both workspace boards reserve the same action rail without reducing the command row',()=>{
  assert.match(styles,/\.workspace-board\s*\{[^}]*grid-template-columns:54px minmax\(0,1fr\) 54px/);
  assert.match(styles,/\.workspace-board::before\s*\{[^}]*height:calc\(\(100cqw - 70px - 60px\)/);
  assert.match(styles,/\.workspace-board>\.board-action-rail\s*\{[^}]*grid-column:3;grid-row:1/);
  assert.match(styles,/\.board-action-rail button,\.action-rail :is\(button,a\)\s*\{[^}]*width:36px;height:36px;min-width:36px;min-height:36px/);
  assert.match(styles,/\.guide-keymap\{[^}]*repeat\(3,minmax\(0,1fr\)\)/);
});

test('Schedule preview has one effective width/margin owner shared with History',()=>{
  const rules=[...styles.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter(([,selectors])=>selectors.split(',').some(selector=>selector.trim()==='.schedule-editor .board'));
  assert.equal(rules.length,1);
  assert.match(rules[0][2],/width:min\(100%,var\(--inline-board-preview-width\)\)/);
  assert.match(rules[0][2],/margin:8px auto/);
  assert.match(rules[0][1],/\.history-panel \[data-detail\]>\.board/);
});
test('Scheduled multi-selection keeps the hidden action group in the row layout',()=>{
  assert.match(styles,/>\[data-record-list-actions\]\[hidden\]\{display:flex!important;visibility:hidden;\}/);
});

test('Rotation source carousel reserves a fixed tile track and space for its focus edges',()=>{
  assert.match(styles,/\[data-library-content\]:has\(>\[data-rotation-editor\]:not\(\[hidden\]\)\)\{grid-template-rows:168px minmax\(0,1fr\);/);
  assert.match(styles,/\[data-rotation-browsing="false"\] \[data-items\]\{[^}]*padding-block:4px;overflow-x:auto;overflow-y:hidden;/);
});
