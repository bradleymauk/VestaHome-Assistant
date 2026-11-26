import {appendPrivacyBadge} from './record-row.js';

// Presentation-only reconciliation; the Library retains admission and actions.
export function reconcileBoardRecord(owner,item,button,context){
    const prior=owner.boardListRows?.get(item.id),signature=JSON.stringify([item.name,item.author,item.author_accent,item.captured_utc,item.deleted_utc,item.category_name,item.ownership?.private]);
    if(prior?.context===context&&prior.original===item.is_original&&prior.button===button&&prior.row.contains(button)){
      if(prior.signature!==signature){
        // Reuse action/focus targets; let the existing product builders own all
        // localized metadata and accessibility markup for the one changed row.
        const freshButton=document.createElement('button'),fresh=owner.view==='saved'?owner.savedBoardRow(item,freshButton):owner.deletedBoardRow(item,freshButton);
        button.replaceChildren(...freshButton.children);button.setAttribute('aria-describedby',freshButton.getAttribute('aria-describedby'));
        const category=prior.row.children[0].children[1];category.replaceChildren();category.textContent=item.category_name;appendPrivacyBadge(category,item);
        const actions=prior.row.children[1],updated=fresh.children[1];actions.setAttribute('aria-label',updated.getAttribute('aria-label'));
        const controls=[...actions.querySelectorAll('button')];
        [...updated.querySelectorAll('button')].forEach((source,index)=>{const target=controls[index];target.title=source.title;
          for(const attribute of ['aria-label','aria-description']){const value=source.getAttribute(attribute);if(value===null)target.removeAttribute(attribute);else target.setAttribute(attribute,value);}});
      }
      return {...prior,signature};
    }
    const row=owner.view==='saved'?owner.savedBoardRow(item,button):owner.deletedBoardRow(item,button);
    return {row,button,signature,context,original:item.is_original};
  }
