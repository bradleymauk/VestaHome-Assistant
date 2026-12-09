import {BOARD_TEXT as T} from './board-management-text.js';
import {dialogChrome} from './dialog-chrome.js';

export function showConfigurationError(actions,message=T.importFailed){
  actions.importError?.close();const parent=actions.dialog;if(!parent?.open)return;
  const dialog=document.createElement('dialog');dialog.className='configuration-import-error';actions.importError=dialog;
  const title=document.createElement('h2'),text=document.createElement('p'),footer=document.createElement('footer'),close=document.createElement('button');title.textContent=T.importConfiguration;text.textContent=message;text.className='error';text.setAttribute('role','alert');close.type='button';close.textContent='close';close.className='primary';close.onclick=()=>dialog.close();footer.append(close);dialog.append(title,text,footer);actions.panel.workspace.shadowRoot.append(dialog);dialogChrome(dialog);dialog.oncancel=event=>{event.preventDefault();event.stopPropagation();dialog.close();};dialog.onclose=()=>{dialog.remove();if(actions.importError===dialog)actions.importError=null;if(parent.open)parent.querySelector('.board-import-configuration')?.focus();};dialog.showModal();close.focus();
}

export const CONFIGURATION_EXTENSION='.vestahome';
export const CONFIGURATION_MAX_BYTES=16384;
export const PLUG_ZAP_PATH='M13 2 10 7h4l-3 5 M8 8l-3 3 M11 11l-3 3 M5 11l-2 2c-2 2 0 5 2 5l3-3 M3 18l-2 2 M8 8l4 4-4 4-4-4Z';
export function configurationFile(values){
  const fields=['Name','Board ID','Location','Product','Color','API','Endpoint','Enablement Token','Local API Key'];
  for(const name of fields){const value=values[name];if(typeof value!=='string'||!value||/[\x00-\x1f\x7f-\x9f]/.test(value)||value.trim()!==value)throw Error(T.importFailed);}
  if(values.Name.length>100||values.Location.length>100||!['Flagship','Note'].includes(values.Product)||values.API!=='Local'||!['Black','White'].includes(values.Color))throw Error(T.importFailed);
  if(!/^[A-Za-z0-9_-]{1,128}$/.test(values['Board ID']))throw Error(T.importFailed);
  for(const name of ['Enablement Token','Local API Key'])if(!/^[\x21-\x7e]{1,512}$/.test(values[name]))throw Error(T.importFailed);
  const bit=values.Bit??'Heart',note=values.Product==='Note';
  if(!['Heart','Degree'].includes(bit)||note&&bit!=='Heart')throw Error(T.importFailed);
  const text=['Vestaboard API key backup','PRIVATE: This file contains an unencrypted enablement token and API key. Keep it in a safe location.','Format: vestahome.board-configuration',note?'Version: 2':'Version: 1','',...fields.map(name=>`${name}: ${values[name]}`),`Bit: ${bit}`,''].join('\r\n');
  if(new TextEncoder().encode(text).length>CONFIGURATION_MAX_BYTES)throw Error(T.importFailed);return text;
}
export function chooseConfigurationFile(actions,host,submit,{initial=false,buttonHost=host,before=null}={}){
  const input=document.createElement('input'),error=document.createElement('p');input.type='file';input.accept=CONFIGURATION_EXTENSION;input.hidden=true;error.className='error';host.append(input,error);
  const generation=actions.generation,dialog=actions.dialog;
  input.oncancel=event=>{event.stopPropagation();input.value='';};
  input.onchange=async()=>{
    const file=input.files?.[0];if(!file)return;
    try{
      if(!file.name.toLowerCase().endsWith(CONFIGURATION_EXTENSION)||file.size>CONFIGURATION_MAX_BYTES)throw Error();
      const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());
      if(actions.dialog!==dialog||!dialog.open||actions.generation!==generation||actions.busy)return;
      if(initial){actions.pendingImport=text;return submit({next_step_id:'import_configuration'});}
      return submit({configuration_file:text});
    }catch{if(actions.dialog===dialog&&dialog.open)showConfigurationError(actions);}
    finally{input.value='';}
  };
  const button=document.createElement('button');button.type='button';button.className='board-import-configuration';button.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7h7l2 3h9v11H3Z M12 2v11m-4-4 4 4 4-4"/></svg>';const label=document.createElement('span');label.textContent=T.importConfiguration;button.append(label);button.onclick=()=>input.click();if(before)buttonHost.insertBefore(button,before);else buttonHost.append(button);
}
export function importConfigurationForm(actions,result,content,submit){
  chooseConfigurationFile(actions,content,submit);
  const captured=actions.pendingImport,dialog=actions.dialog,generation=actions.generation;actions.pendingImport=null;
  if(captured)queueMicrotask(()=>{if(actions.dialog===dialog&&dialog.open&&actions.generation===generation&&!actions.busy)submit({configuration_file:captured});});
}
