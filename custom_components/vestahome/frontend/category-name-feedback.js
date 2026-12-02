import {UI_LABELS} from './board-labels.js';
import {setFieldError} from './field-validation.js';

export function showCategoryNameConflict(input,error,conflict){
  const message=conflict?UI_LABELS.LibraryCategoryNameExists:'';
  error.textContent=message;
  setFieldError(input,message);
}

export function addCategoryOnEnter(event,add){
  if(event.key!=='Enter'||event.defaultPrevented||event.isComposing||event.keyCode===229
    ||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
  event.preventDefault();
  event.stopPropagation();
  if(!event.repeat&&!add.disabled)add.click();
}
