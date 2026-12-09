// DOM attributes used by the production navigation owner, not an alternate model.
export function navigationRoot(root) {
  root.dataset??={};root.attributes??={};
  root.setAttribute??=function(name,value){this.attributes[name]=value;};
  root.removeAttribute??=function(name){delete this.attributes[name];};
  return root;
}
