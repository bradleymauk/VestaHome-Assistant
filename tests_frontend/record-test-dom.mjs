// DOM boundary only. Tests exercise production rows, carousels and category owners.
export function recordNode(tag='div'){
  const node={tag,children:[],attributes:{},dataset:{},className:'',value:'',textContent:'',style:{setProperty(name,value){this[name]=value;}},isConnected:true,disabled:false,
    append(...children){for(const child of children){if(child.parentElement)child.parentElement.children=child.parentElement.children.filter(value=>value!==child);child.parentElement=this;this.children.push(child);}},replaceChildren(...children){for(const child of this.children)child.parentElement=null;this.children=[];this.append(...children);},insertBefore(child,before){child.remove?.();const index=this.children.indexOf(before);child.parentElement=this;child.isConnected=this.isConnected;this.children.splice(index<0?this.children.length:index,0,child);},
    remove(){if(this.parentElement){this.parentElement.children=this.parentElement.children.filter(child=>child!==this);this.parentElement=null;}this.isConnected=false;},before(child){this.parentElement.insertBefore(child,this);},after(child){this.parentElement.insertBefore(child,this.nextSibling);},
    setAttribute(name,value){this.attributes[name]=String(value);if(name.startsWith('data-'))this.dataset[name.slice(5).replace(/-([a-z])/g,(_,letter)=>letter.toUpperCase())]=String(value);},getAttribute(name){return this.attributes[name]??null;},removeAttribute(name){delete this.attributes[name];if(name.startsWith('data-'))delete this.dataset[name.slice(5).replace(/-([a-z])/g,(_,letter)=>letter.toUpperCase())];},focus(){this.focused=true;},click(){if(!this.disabled)return this.onclick?.({target:this,stopPropagation(){}});},
    contains(child){return this===child||this.children.some(value=>value.contains?.(child));},closest(selector){return matches(this,selector)?this:this.parentElement?.closest(selector)||null;},
    querySelectorAll(selector){return this.children.flatMap(child=>[...(matches(child,selector)?[child]:[]),...(child.querySelectorAll?.(selector)||[])]);},querySelector(selector){return this.querySelectorAll(selector)[0]||null;},
    addEventListener(type,handler){this.listeners??=new Map();this.listeners.set(type,handler);},removeEventListener(type){this.listeners?.delete(type);},showModal(){this.open=true;},close(){this.open=false;this.onclose?.();},getBoundingClientRect(){return {left:0,top:0,right:100,bottom:40,width:100,height:40};}};
  Object.defineProperty(node,'nextSibling',{get(){return this.parentElement?.children[this.parentElement.children.indexOf(this)+1]||null;}});
  node.hasAttribute=name=>matches(node,`[${name}]`);
  node.prepend=(...children)=>{for(const child of children.toReversed())node.insertBefore(child,node.children[0]||null);};
  if(tag==='select'){Object.defineProperty(node,'options',{get(){return this.children;}});Object.defineProperty(node,'selectedOptions',{get(){return this.children.filter(option=>option.value===this.value);}});}
  node.classList={add(...names){node.className=[...new Set([...node.className.split(' ').filter(Boolean),...names])].join(' ');},remove(...names){node.className=node.className.split(' ').filter(name=>!names.includes(name)).join(' ');}};
  return node;
}
function matches(node,selector){
  return selector.split(',').some(part=>{part=part.trim();if(part==='*')return true;if(part.startsWith('.'))return node.className?.split(' ').includes(part.slice(1));const attribute=/^\[([^=\]]+)(?:="([^"]*)")?\]$/.exec(part);if(attribute){const name=attribute[1],key=name.slice(5).replace(/-([a-z])/g,(_,letter)=>letter.toUpperCase()),value=name.startsWith('data-')?node.dataset?.[key]:node.attributes?.[name];return value!==undefined&&(attribute[2]===undefined||value===attribute[2]);}return node.tag===part;});
}
export async function withRecordDom(action){
  const previousDocument=globalThis.document,previousOption=globalThis.Option;
  const document={createElement:recordNode,defaultView:{innerWidth:1200,innerHeight:800,addEventListener(){},removeEventListener(){}}};globalThis.document=document;globalThis.Option=class{constructor(text,value){this.text=text;this.textContent=text;this.value=value;this.dataset={};}};
  try{return await action(document);}finally{if(previousDocument===undefined)delete globalThis.document;else globalThis.document=previousDocument;if(previousOption===undefined)delete globalThis.Option;else globalThis.Option=previousOption;}
}
