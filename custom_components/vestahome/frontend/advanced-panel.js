import {AdvancedSource,SOURCE_LIMIT} from './advanced-source.js';
import {ADVANCED_LABELS as TEXT,UI_LABELS} from './board-labels.js';
import {blankLibraryMessage} from './library-layout.js';
import {buttonFamily} from './button-families.js';
import {SHARED_LINKS} from './settings-resources.js';
import {OFFICIAL_VBML_SOURCES} from './official-vbml-sources.js';
import {sourceEditorIcon} from './library-icons.js';
import {SourceEditor} from './source-editor.js';
import {installTabNavigation} from './tab-theme.js';

const errors={text_overflow:TEXT.Overflow,unsupported_character:TEXT.UnsupportedInput,duplicate_json_member:TEXT.Duplicate,source_too_large:TEXT.TooLarge,invalid_source_request:TEXT.Invalid,invalid_json:TEXT.InvalidJson,invalid_logical_message:TEXT.InvalidLogical};
export class AdvancedPanel {
  constructor(owner){
    this.owner=owner;this.workspace=owner.workspace;
    this.tab=document.createElement('button');this.tab.type='button';this.tab.dataset.advancedTab='';this.tab.dataset.view='advanced';this.tab.textContent=TEXT.Tab;this.tab.setAttribute('role','tab');owner.library.querySelector('[data-view="deleted"]').before(this.tab);
    this.tab.setAttribute('aria-selected','false');this.tab.setAttribute('aria-pressed','false');this.tab.onclick=()=>this.open();
  }
  build(){
    if(this.host)return;
    const owner=this.owner;
    this.host=document.createElement('section');this.host.className='advanced-workbench';this.host.hidden=true;
    this.host.innerHTML='<div class="advanced-heading"><h3></h3><p></p></div><div class="advanced-modes" role="tablist"></div><div class="advanced-columns"><section class="advanced-source-card"><h3></h3><div class="advanced-tools"></div><textarea spellcheck="false"></textarea><div class="advanced-source-status"><p role="status"></p><button data-source-validate></button></div></section><section class="advanced-preview-card"><h3></h3><div class="board" data-source-preview></div><p></p></section></div>';
    owner.library.querySelector('footer').before(this.host);
    const [title,help]=this.host.querySelector('.advanced-heading').children;title.textContent=TEXT.Heading;help.textContent=TEXT.Help;
    help.hidden=true;
    for(const [label,href]of [[TEXT.VbmlGuide,SHARED_LINKS.VestaboardVbmlUri],[TEXT.Characters,SHARED_LINKS.VestaboardCharacterCodesUri],[TEXT.ApiReference,SHARED_LINKS.VestaboardMessageEndpointsUri]]){
      const link=document.createElement('a');link.textContent=label;link.href=href;link.target='_blank';link.rel='noopener noreferrer';this.host.querySelector('.advanced-heading').append(link);
    }
    this.input=this.host.querySelector('textarea');this.input.setAttribute('aria-label',TEXT.Source);
    this.caret=document.createElement('span');this.caret.className='advanced-caret';this.caret.setAttribute('aria-hidden','true');this.host.querySelector('.advanced-tools').append(this.caret);
    this.sourceEditor=new SourceEditor(this.input,({line,column})=>{this.caret.textContent=TEXT.LineColumn.replace('{line}',String(line)).replace('{column}',String(column));});
    this.host.querySelector('.advanced-source-card>h3').textContent=TEXT.Source;this.host.querySelector('.advanced-preview-card>h3').textContent=TEXT.Preview;this.host.querySelector('.advanced-preview-card>p').textContent=TEXT.PreviewHelp;
    this.host.querySelector('.advanced-preview-card>p').hidden=true;
    this.status=this.host.querySelector('[role="status"]');this.preview=this.host.querySelector('[data-source-preview]');
    this.templateLabel=document.createElement('label');this.templateLabel.className='advanced-template';this.templateLabel.textContent=TEXT.OfficialTemplate;
    this.template=document.createElement('select');this.template.setAttribute('aria-label',TEXT.OfficialTemplate);this.template.append(new Option(TEXT.ChooseTemplate,''));
    for(const sample of OFFICIAL_VBML_SOURCES){const option=new Option(sample.name,sample.name);option.disabled=!sample.supported;if(!sample.supported)option.title=TEXT.NoteUnsupported;this.template.append(option);}
    this.templateLabel.append(this.template);this.host.querySelector('.advanced-source-card>h3').after(this.templateLabel);
    this.validate=this.host.querySelector('[data-source-validate]');this.validate.textContent=TEXT.Validate;
    this.use=buttonFamily(document.createElement('button'),'Primary');this.use.classList.add('primary');this.use.dataset.advancedUse='';this.use.textContent=UI_LABELS.UseInPlayground;this.use.hidden=true;owner.library.querySelector('[data-library-footer-actions]').append(this.use);
    this.session=new AdvancedSource(async command=>{
      const hass=this.workspace._hass,connection=hass?.connection;
      if(!connection?.connected)throw new Error('source_unavailable');
      const result=await hass.callWS(command);
      if(this.workspace._hass?.connection!==connection||!connection.connected)throw new Error('source_unavailable');
      return result;
    },this.workspace.values,()=>this.sync());
    for(const [mode,label]of [['text',TEXT.Text],['vbml',TEXT.Vbml],['logical_json',TEXT.LogicalJson]]){
      const tab=document.createElement('button');tab.type='button';tab.textContent=label;tab.dataset.sourceMode=mode;tab.setAttribute('role','tab');tab.onclick=()=>{this.session.select(mode);this.input.value=this.session.source;this.validateNow();};this.host.querySelector('.advanced-modes').append(tab);
    }
    this.modeNavigation=installTabNavigation(this.host.querySelector('.advanced-modes'),'[data-source-mode]',tab=>tab.dataset.sourceMode===this.session.mode,TEXT.Heading,()=>this.host.querySelector('.advanced-columns'));
    this.textOptions=document.createElement('div');this.textOptions.className='advanced-text-options';this.textOptionsControls={};
    for(const [key,label,choices]of [['horizontal_alignment',TEXT.Horizontal,['Left','Center','Right']],['vertical_alignment',TEXT.Vertical,['Top','Center','Bottom']],['unsupported_character_policy',TEXT.Unsupported,['AutoReplace','Reject']]]){
      const field=document.createElement('label'),select=document.createElement('select');field.textContent=label;select.setAttribute('aria-label',label);for(const value of choices)select.append(new Option(value,value));field.append(select);this.textOptions.append(field);this.textOptionsControls[key]=select;
      select.onchange=()=>{if(!this.active)return;this.session.configureText(Object.fromEntries(Object.entries(this.textOptionsControls).map(([name,control])=>[name,control.value])));this.validateNow();};
    }
    this.host.querySelector('.advanced-tools').before(this.textOptions);
    for(const [action,label]of [['format',TEXT.Format],['compact',TEXT.Compact],['repair',TEXT.Repair]]){
      const button=buttonFamily(document.createElement('button'),'Icon');button.type='button';button.innerHTML=sourceEditorIcon(action);button.setAttribute('aria-label',label);button.title=TEXT[label+'Help'];button.dataset.sourceAction=action;button.onclick=async()=>{await this.session.run(action);if(this.active){this.input.value=this.session.source;this.sourceEditor.update();}};this.host.querySelector('.advanced-tools').insertBefore(button,this.caret);
    }
    for(const [action,label]of [['undo',TEXT.Undo],['redo',TEXT.Redo]]){
      const button=buttonFamily(document.createElement('button'),'Icon');button.type='button';button.innerHTML=sourceEditorIcon(action);button.setAttribute('aria-label',label);button.title=TEXT[label+'Help'];button.dataset.sourceHistory=action;button.onclick=()=>this.history(action==='redo');this.host.querySelector('.advanced-tools').insertBefore(button,this.caret);
    }
    this.template.onchange=()=>{const sample=OFFICIAL_VBML_SOURCES.find(row=>row.name===this.template.value);if(!sample?.supported||this.session.busy)return;this.session.edit(sample.source);this.input.value=this.session.source;this.validateNow();};
    this.input.oninput=()=>{this.session.edit(this.input.value);clearTimeout(this.timer);this.timer=setTimeout(()=>this.validateNow(),250);};
    const guardInsertion=(event,text)=>{if(typeof text==='string'&&this.input.value.length-(this.input.selectionEnd-this.input.selectionStart)+text.length>SOURCE_LIMIT){event.preventDefault();clearTimeout(this.timer);this.session.rejectOversizedEdit();}};
    this.input.addEventListener('paste',event=>guardInsertion(event,event.clipboardData?.getData('text/plain')));
    this.input.addEventListener('beforeinput',event=>{if(event.inputType?.startsWith('insert'))guardInsertion(event,event.data??event.dataTransfer?.getData('text/plain'));});
    this.input.onkeydown=event=>{if(!event.isComposing&&!event.altKey&&Boolean(event.ctrlKey)!==Boolean(event.metaKey)&&['z','y'].includes(event.key.toLowerCase())){event.preventDefault();event.stopPropagation();this.history(event.key.toLowerCase()==='y'||event.shiftKey);}};
    this.validate.onclick=()=>this.validateNow(true);this.use.onclick=()=>this.apply();
    owner.library.addEventListener('click',event=>{const target=event.target.closest('[data-view],[data-rotation-tab]');if(this.active&&target&&target!==this.tab)this.leave();},true);
    owner.library.addEventListener('close',()=>{if(owner.library.open)return;this.retire();});
    const style=document.createElement('style');style.textContent=`
      .advanced-workbench{flex:1;min-height:0;display:flex;flex-direction:column;gap:16px;overflow:hidden}.advanced-workbench[hidden]{display:none}
      .advanced-heading{display:flex;align-items:center;gap:16px;flex-wrap:wrap;margin:4px 20px}.advanced-heading h3{font-size:12px;font-weight:400;color:var(--vh-text-secondary);margin:0}.advanced-heading a{font-size:12px;color:var(--vh-text-accent);text-decoration:none}
      .advanced-modes{display:flex;flex:none}
      .advanced-columns{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:16px;flex:1;min-height:0}.advanced-source-card,.advanced-preview-card{padding:16px;border:1px solid var(--divider-color);border-radius:12px;background:var(--card-background-color);min-width:0;min-height:0;display:flex;flex-direction:column;gap:12px}.advanced-columns h3,.advanced-columns p{margin:0}
      .advanced-tools{display:flex;gap:8px}.advanced-source-status{display:flex;align-items:center;gap:8px}.advanced-source-status p{flex:1;font-size:12px}.advanced-preview-card{justify-content:center}.advanced-preview-card h3{align-self:start;margin-bottom:auto}.advanced-preview-card .board{width:100%;box-sizing:border-box}.advanced-preview-card>p{margin-top:auto;color:var(--vh-text-secondary);font-size:12px;text-align:center}
      .advanced-template{display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;gap:8px;margin:0;font-size:12px}.advanced-template[hidden]{display:none}.advanced-template select{width:100%;max-width:210px;justify-self:center;min-width:0;min-height:32px;height:32px;padding:4px 8px}.advanced-tools{flex-wrap:wrap}
      .advanced-tools button{height:32px;min-height:32px;width:32px;padding:6px;display:grid;place-items:center}.advanced-tools svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
      .advanced-caret{margin-left:auto;align-self:center;font-size:12px;color:var(--vh-text-secondary)}
      .advanced-modes{margin:0 20px}.advanced-columns{margin:0 20px 16px}
      .advanced-preview-card{display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:32px minmax(0,1fr);gap:16px;justify-content:stretch;align-content:stretch}.advanced-preview-card h3{margin:0;align-self:center;justify-self:start}.advanced-preview-card .board{grid-row:2;align-self:center;aspect-ratio:1080/344;max-height:100%;height:auto}.advanced-preview-card>p{display:none}
      .advanced-source-card>h3{min-height:32px;display:flex;align-items:center}.advanced-source-status p{white-space:pre-line}.advanced-source-status .success{color:var(--vh-text-success);}
      .desktop-library[data-advanced-active="true"]>[data-library-layout],.desktop-library[data-advanced-active="true"]>.screen-actions-menu{display:none}
      .desktop-library[data-advanced-active="true"] .dialog-titlebar>.screen-actions-menu{display:none}
      .desktop-library[data-advanced-active="true"] [data-library-footer-info],.desktop-library[data-advanced-active="true"] [data-library-footer-actions]>:not([data-advanced-use]),.desktop-library[data-advanced-active="true"]>[data-outcome]{display:none!important}
    `;owner.library.append(style);
  }
  open(){
    if(this.active||this.owner.working||this.owner.client.unresolved)return;
    this.build();
    this.owner.rotation.close();this.owner.cancelLibraryHover();this.owner.closeLibraryContext(false);this.owner.closeInlineCategory(false);this.owner.closeInlineSaved(false);
    this.active=true;this.owner.view='advanced';this.capture={revision:this.workspace.draft.revision,load:this.workspace.loadGeneration};
    this.session.open(this.workspace.draft.message());
    this.template.value='';
    this.input.value=this.session.source;this.sourceEditor.start();this.sync();this.input.focus();this.validateNow();
  }
  retire(){clearTimeout(this.timer);this.active=false;this.session?.close();this.sourceEditor?.clear();this.sync();}
  leave(){if(!this.active)return;this.retire();this.owner.buttons();}
  validateNow(explicit=false){clearTimeout(this.timer);if(this.active){if(explicit)this.session.revise();return this.session.run();}}
  history(redo){this.session.history(redo);this.input.value=this.session.source;this.validateNow();this.input.focus();}
  sync(){
    const active=Boolean(this.active),session=this.session;if(!session)return;
    this.host.hidden=this.use.hidden=!active;this.owner.library.dataset.advancedActive=String(active);this.tab.setAttribute('aria-selected',String(active));this.tab.setAttribute('aria-pressed',String(active));
    if(active)for(const tab of this.owner.library.querySelectorAll('.library-tabs>button:not([data-refresh-library])')){tab.setAttribute('aria-selected',String(tab===this.tab));tab.setAttribute('aria-pressed',String(tab===this.tab));}
    for(const tab of this.host.querySelectorAll('[data-source-mode]'))tab.setAttribute('aria-selected',String(tab.dataset.sourceMode===session.mode));
    this.modeNavigation?.sync();this.owner.tabNavigation?.sync();
    for(const button of this.host.querySelectorAll('[data-source-action]'))button.disabled=session.busy||session.mode==='text';
    for(const button of this.host.querySelectorAll('[data-source-history]'))button.disabled=button.dataset.sourceHistory==='undo'?!session.canUndo:!session.canRedo;
    this.templateLabel.hidden=session.mode!=='vbml';this.template.disabled=session.busy;
    this.textOptions.hidden=session.mode!=='text';for(const [key,control]of Object.entries(this.textOptionsControls)){control.value=session.textOptions[key];control.disabled=session.busy;}
    this.validate.disabled=session.busy||!active;
    const unchanged=this.capture?.revision===this.workspace.draft.revision&&this.capture?.load===this.workspace.loadGeneration;
    this.use.disabled=!active||!session.valid||!unchanged||this.owner.working||this.owner.client.unresolved||!this.workspace._hass?.connection?.connected;
    this.status.textContent=!unchanged&&active?TEXT.PlaygroundChanged:session.busy?TEXT.Checking:session.failureStage==='presentation'?TEXT.PresentationFailed:session.error?(errors[session.error]||TEXT.Invalid):session.valid?(session.warnings?TEXT.Replacements:TEXT.Valid.replace(/ · ([^·]+)$/,'\n$1')):session.emptyVbml?TEXT.EmptyVbml:TEXT.Ready;
    this.status.classList.toggle('error',Boolean(session.error)||!unchanged&&active);
    this.status.classList.toggle('success',active&&unchanged&&session.valid&&!session.warnings);
    this.use.title=this.use.disabled?this.status.textContent:UI_LABELS.UseInPlayground;
    if(active){this.owner.board(this.preview,session.message||blankLibraryMessage());this.sourceEditor.update();}else this.preview.replaceChildren();
  }
  apply(){this.sync();if(this.use.disabled)return;this.workspace.stopPreview();this.workspace.edit(()=>this.workspace.draft.load(this.session.message,this.workspace.values));this.owner.loaded=true;this.owner.library.close();this.workspace.input.focus();}
}
