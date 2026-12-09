import {validateMessage,EDIT_HISTORY_CAPACITY} from './editor.js';

export const SOURCE_LIMIT=128*1024;
export const DEFAULT_TEXT_OPTIONS=Object.freeze({horizontal_alignment:'Center',vertical_alignment:'Center',unsupported_character_policy:'AutoReplace'});
const sourceErrors=new Set(['text_overflow','unsupported_character','invalid_json','invalid_logical_message','source_too_large','invalid_source_request','duplicate_json_member','vbml_dimensions','vbml_bounds','vbml_overflow','template_data','template_input','template_syntax','template_variable_missing','template_limit']);
function sourceError(error){try{const code=Object.getOwnPropertyDescriptor(error,'code')?.value;return sourceErrors.has(code)?code:'source_unavailable';}catch{return 'source_unavailable';}}
// One compiler request at a time; retain only the latest requested projection.
// Source never enters browser storage, the Library writer or a publish command.
export class AdvancedSource {
  constructor(call,values,changed=()=>{}){this.call=call;this.values=values;this.changed=changed;this.epoch=0;this.opened=false;this.busy=false;this.sources={};}
  open(message,product='Flagship'){this.product=product;this.textOptions={...DEFAULT_TEXT_OPTIONS};this.templateData='{}';this.sources={text:'',vbml:'',template:'',logical_json:JSON.stringify(message,null,2)};this.histories=Object.fromEntries(Object.keys(this.sources).map(mode=>[mode,{undo:[],redo:[]}]));this.mode=product==='Note'?'logical_json':'text';this.opened=true;this.revise();}
  configureText(options){if(!this.opened)return;const choices={horizontal_alignment:['Left','Center','Right'],vertical_alignment:['Top','Center','Bottom'],unsupported_character_policy:['AutoReplace','Reject']};if(!options||Object.keys(options).length!==3||Object.entries(choices).some(([key,values])=>!values.includes(options[key])))throw new TypeError('Invalid text options');this.textOptions={...options};this.revise();}
  setTemplateData(value){if(!this.opened||this.templateData===value)return;if(value.length>SOURCE_LIMIT){this.rejectOversizedEdit();return;}this.templateData=value;this.revise();}
  get usesTextFormatting(){return this.mode==='text'||this.mode==='template';}
  close(){this.opened=false;this.templateData='';this.epoch++;this.sources={};this.histories={};this.message=null;this.error=null;this.failureStage=null;this.queued=false;this.notify();}
  get source(){return this.sources[this.mode]??'';}
  get emptyVbml(){return this.mode==='vbml'&&!this.source.trim();}
  get valid(){return this.opened&&!this.busy&&Boolean(this.message)&&this.validEpoch===this.epoch;}
  revise(){this.epoch++;this.rejected=false;this.message=null;this.error=null;this.failureStage=null;this.queued=true;this.notify();}
  rejectOversizedEdit(){this.epoch++;this.rejected=true;this.message=null;this.error='source_too_large';this.failureStage='validation';this.queued=false;this.notify();}
  notify(){try{this.changed();return true;}catch{this.queued=false;if(this.opened){this.message=null;this.error='source_unavailable';this.failureStage='presentation';}return false;}}
  get canUndo(){return Boolean(this.histories?.[this.mode]?.undo.length);}
  get canRedo(){return Boolean(this.histories?.[this.mode]?.redo.length);}
  edit(value){if(!this.opened||value===this.source)return;if(value.length>SOURCE_LIMIT){this.rejectOversizedEdit();return;}const history=this.histories[this.mode];history.undo.push(this.source);if(history.undo.length>EDIT_HISTORY_CAPACITY)history.undo.shift();history.redo=[];this.sources[this.mode]=value;this.revise();}
  history(redo=false){if(!this.opened)return;const history=this.histories[this.mode],from=history[redo?'redo':'undo'],to=history[redo?'undo':'redo'];if(!from.length)return;to.push(this.source);this.sources[this.mode]=from.pop();this.revise();}
  select(mode){if(!this.opened||!Object.hasOwn(this.sources,mode))return;this.mode=mode;this.revise();}
  async run(action='preview'){
    if(!this.opened||this.rejected)return;
    if(this.busy){if(action==='preview')this.queued=true;return;}
    this.busy=true;
    try{
      // A loop keeps one retained request frame even during sustained typing.
      // Recursive await would retain every superseded source until the queue idles.
      do{
        this.queued=false;
        const epoch=this.epoch,mode=this.mode,source=this.source;
        if(action==='preview'&&this.emptyVbml){this.message=null;this.error=null;this.failureStage=null;}
        else if(source.length>SOURCE_LIMIT||(mode==='template'&&this.templateData.length>SOURCE_LIMIT)){this.message=null;this.error='source_too_large';this.failureStage='validation';}
        else{
          if(!this.notify()||!this.opened)break;
          if(epoch!==this.epoch){action='preview';continue;}
          let stage='request';
          try{
            const product=this.product;
            const result=await this.call({type:'vestahome/source_preview',mode,source,action,...(product==='Note'?{product}:{}),...(this.usesTextFormatting?{text_options:{...this.textOptions}}:{}),...(mode==='template'?{template_data:this.templateData}:{})});
            if(!this.opened||epoch!==this.epoch){action='preview';continue;}
            stage='reply';
            if(action==='preview'){
              validateMessage(result?.message,this.values,product);
              if(!Number.isSafeInteger(result.warning_count)||result.warning_count<0)throw new Error('invalid_source_reply');
              this.message=structuredClone(result.message);this.validEpoch=epoch;this.warnings=result.warning_count;this.error=null;this.failureStage=null;
            }else{
              if(typeof result?.source!=='string'||result.source.length>SOURCE_LIMIT)throw new Error('invalid_source_reply');
              this.edit(result.source);
            }
          }catch(error){if(this.opened&&epoch===this.epoch){this.message=null;this.error=sourceError(error);this.failureStage=stage;}}
        }
        if(!this.notify())break;
        action='preview';
      }while(this.opened&&this.queued);
    }finally{this.busy=false;this.notify();}
  }
}
