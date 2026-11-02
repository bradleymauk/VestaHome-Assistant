import {SharedBoardSettingsClient,sharedBoardDraft,SHARED_BOARD_TEXT as T} from './shared-board-settings-client.js';
import {boardDetailsEditor} from './board-details-editor.js';
import {boardFeedback} from './board-feedback.js';
import {dialogChrome} from './dialog-chrome.js';
const element=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
const button=(text,action)=>{const node=element('button',text);node.type='button';node.onclick=action;return node;};

export class SharedBoardSettingsPanel{
  constructor(parent){
    this.parent=parent;this.workspace=parent.workspace;this.client=new SharedBoardSettingsClient(()=>this.workspace.hass);this.busy=false;this.epoch=0;
    this.host=element('details');this.host.className='shared-board-settings';this.host.append(element('summary',T.title));parent.host.append(this.host);
    this.host.ontoggle=()=>{if(this.host.open&&!this.client.current&&!this.busy)this.refresh();};this.draw();
  }
  active(epoch){return epoch===this.epoch&&this.parent.settings.dialog.open&&this.workspace.isConnected;}
  close(){this.epoch++;this.busy=false;this.client.close();this.editor?.close();this.editor?.remove();this.editor=null;this.confirmation?.close();this.confirmation?.remove();this.confirmation=null;this.host.open=false;}
  async run(action,success){
    if(this.busy)return;const epoch=this.epoch;this.busy=true;this.lock();
    try{await action();if(this.active(epoch)){this.draw();if(success)boardFeedback(this.feedback,success,'success');}}
    catch(error){if(this.active(epoch)){this.draw();boardFeedback(this.feedback,this.client.pending?T.uncertain:error?.message===T.missing||error?.message===T.session?error.message:T.unavailable,'error');}}
    finally{if(this.active(epoch)){this.busy=false;this.lock();}}
  }
  refresh(){return this.run(()=>this.client.refresh());}
  lock(){for(const node of this.host.querySelectorAll('button'))node.disabled=this.busy||node.dataset.unavailable==='true'||Boolean(this.client.pending)&&node!==this.originalButton;}
  draw(){
    const summary=element('summary',T.title),body=element('div');body.className='connected-detail-block';body.append(element('p',T.help));this.host.replaceChildren(summary,body);
    const page=this.client.current;
    if(page?.state==='uninitialized'){
      body.append(element('p',T.unavailable));
      if(page.can_initialize)body.append(button(T.enable,async()=>{const current=this.client.current;if(await this.confirm(T.enableTitle,T.enableHelp)&&current===this.client.current)await this.run(()=>this.client.initialize(),T.saved);}));
    }else if(page?.state==='ready'){
      if(!page.snapshot.boards.length)body.append(element('p',T.empty));
      for(const profile of page.snapshot.boards){
        const row=element('section'),actions=element('div');row.className='connected-group';actions.className='connected-access-actions';
        row.append(element('h4',profile.name),element('p',profile.location),element('p',`${profile.board_id} · ${profile.appearance} · ${profile.special_bit}`));
        const available=page.available.includes(profile.board),edit=button(T.edit,()=>this.edit(profile)),apply=button(T.apply,async()=>{
          this.applicationStatus=null;const current=this.client.current;if(await this.confirm(T.applyTitle,T.applyHelp,profile)&&this.client.current===current)await this.run(async()=>{const status=await this.client.apply(profile.board);this.applicationStatus=status;},T.applied);
          if(this.applicationStatus==='saved_requires_credentials')boardFeedback(this.feedback,T.needsCredentials,'error');
        });
        for(const action of [edit,apply]){action.dataset.unavailable=String(!available||action===apply&&!page.can_apply);if(!available||action===apply&&!page.can_apply)action.title=T.unavailableBoard;actions.append(action);}row.append(actions);body.append(row);
      }
      const registration=element('section');registration.className='connected-group';registration.append(element('h4',T.registrationTitle),element('p',T.registrationHelp));
      const find=button(T.registrationFind,()=>this.run(()=>this.client.findBoards()));find.dataset.unavailable=String(!this.client.canRegister);registration.append(find);
      if(this.client.registrations){
        if(!this.client.registrations.candidates.length)registration.append(element('p',T.registrationNone));
        for(const candidate of this.client.registrations.candidates){
          const row=element('section'),actions=element('div');row.className='connected-detail-block';actions.className='connected-access-actions';
          row.append(element('h4',candidate.profile.name),element('p',`${candidate.profile.board_id} · ${candidate.profile.location}`));
          const register=button(T.registrationConfirm,async()=>{const expected=this.client.registrations,current=this.client.current;
            if(await this.confirm(T.registrationReview,T.registrationReviewHelp,candidate.profile)&&this.client.registrations===expected&&this.client.current===current)
              await this.run(()=>this.client.register(candidate),T.registrationSaved);
          });register.className='primary';actions.append(register);row.append(actions);registration.append(row);
        }
      }
      body.append(registration);
    }else body.append(element('p',T.unavailable));
    this.feedback=element('p');boardFeedback(this.feedback);this.originalButton=button(T.original,()=>this.run(()=>this.client.original(),T.saved));this.originalButton.hidden=!this.client.pending;
    this.host.append(body,this.feedback,button(T.refresh,()=>this.refresh()),this.originalButton);this.lock();
  }
  confirm(title,text,profile){
    const epoch=this.epoch,dialog=this.confirmation=element('dialog'),footer=element('footer');dialog.append(element('h2',title),element('p',text));
    if(profile){const values=element('dl');for(const [label,value]of [[T.name,profile.name],[T.boardId,profile.board_id],[T.location,profile.location],[T.address,profile.endpoint],[T.color,profile.appearance],[T.bit,profile.special_bit]])values.append(element('dt',label),element('dd',value));dialog.append(values);}
    let resolve;const result=new Promise(done=>{resolve=done;}),cancel=button(T.cancel,()=>dialog.close()),apply=button(T.confirm,()=>{dialog.returnValue='confirmed';dialog.close();});cancel.dataset.close='';apply.className='primary';footer.append(cancel,apply);dialog.append(footer);this.workspace.shadowRoot.append(dialog);dialogChrome(dialog);
    dialog.onclose=()=>{const accepted=dialog.returnValue==='confirmed'&&this.active(epoch);dialog.remove();if(this.confirmation===dialog)this.confirmation=null;resolve(accepted);};dialog.showModal();cancel.focus();return result;
  }
  edit(profile){
    if(this.busy||this.client.pending||!this.client.current?.available.includes(profile.board))return;
    const page=this.client.current,dialog=this.editor=element('dialog'),footer=element('footer'),fields={};dialog.className='settings-board-editor';dialog.append(element('h2',T.title),element('p',`${profile.board_id}`));
    for(const [key,value]of Object.entries({name:profile.name,origin:profile.endpoint,area:profile.location,appearance:profile.appearance,bit:profile.special_bit})){const input=element('input');input.value=value;fields[key]=input;}
    const body=boardDetailsEditor({fields,physical:true,preferences:false,locationLabel:T.location,thumbnail:finish=>this.parent.thumbnail(finish,null,finish,true)});
    fields.name.maxLength=fields.area.maxLength=100;fields.area.required=true;
    const feedback=element('p');boardFeedback(feedback);const cancel=button(T.cancel,()=>dialog.close()),save=button(T.save,async()=>{
      if(this.busy||this.client.current!==page)return;
      let proposed;try{proposed=sharedBoardDraft(profile,{name:fields.name.value,location:fields.area.value,endpoint:fields.origin.value,appearance:fields.appearance.value,special_bit:fields.bit.value});}
      catch{boardFeedback(feedback,T.invalid,'error');return;}
      if(!await this.confirm(T.saveTitle,T.saveHelp,proposed))return;
      if(this.client.current!==page)return;
      await this.run(()=>this.client.save(proposed),T.saved);
      if(!this.client.pending&&this.client.current?.snapshot?.revision!==page.snapshot.revision)dialog.close();else boardFeedback(feedback,T.uncertain,'error');
    });cancel.dataset.close='';save.className='primary';footer.append(cancel,save);dialog.append(body,feedback,footer);this.workspace.shadowRoot.append(dialog);dialogChrome(dialog);dialog.onclose=()=>{dialog.remove();if(this.editor===dialog)this.editor=null;};dialog.showModal();fields.name.focus();
  }
}
