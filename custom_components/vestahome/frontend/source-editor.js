// Native accessible editing with presentation-only logical line numbers. Source
// remains in the textarea; the noninteractive mirror never handles input.
export function sourcePosition(source,position){const before=source.slice(0,Math.max(0,Math.min(position,source.length)));return {line:before.split('\n').length,column:before.length-before.lastIndexOf('\n')};}

export class SourceEditor {
  constructor(input,positionChanged=()=>{}){
    this.input=input;this.positionChanged=positionChanged;
    this.host=document.createElement('div');this.host.className='source-editor';input.before(this.host);
    this.lines=document.createElement('pre');this.lines.className='source-editor-lines';this.lines.setAttribute('aria-hidden','true');this.host.append(input,this.lines);
    for(const name of ['input','click','keyup','select','scroll'])input.addEventListener(name,()=>this.update());
    const root=input.getRootNode();
    if(!root.querySelector('[data-source-editor-style]')){const style=document.createElement('style');style.dataset.sourceEditorStyle='';style.textContent=`
      .source-editor{position:relative;display:flex;flex:1;min-width:0;min-height:100px;overflow:hidden;border:1px solid var(--divider-color);border-radius:6px;background:var(--vh-source-canvas,#eef0f2);font:14px/21px Consolas,monospace;color:var(--vh-source-text,#171a1d)}
      .source-editor>textarea,.source-editor-lines{box-sizing:border-box;margin:0;padding:6px 6px 6px 38px;font:inherit;line-height:21px;white-space:pre-wrap;overflow-wrap:break-word;tab-size:2;letter-spacing:normal;text-indent:0}
      .source-editor>textarea{flex:1;min-width:0;min-height:0;width:100%;height:100%;resize:none;border:0;outline:0;border-radius:0;background:transparent;color:inherit;overflow-y:scroll;overflow-x:hidden}
      .source-editor:focus-within{outline:1px solid var(--vh-text-accent)}.source-editor-lines{position:absolute;top:0;left:0;color:transparent;pointer-events:none;user-select:none;transform-origin:top left}
      .source-logical-line{display:block;position:relative;min-height:21px}.source-logical-line::before{content:attr(data-line);position:absolute;left:-32px;width:24px;text-align:right;color:#6b6f74}
    `;root.append(style);}
  }
  start(){this.observer??=new ResizeObserver(()=>this.update());this.observer.observe(this.input);this.update();}
  pause(){this.observer?.disconnect();}
  clear(){this.pause();this.input.value='';this.value=null;this.lines.replaceChildren();this.positionChanged(sourcePosition('',0));}
  update(){
    const value=this.input.value;
    if(value!==this.value){
      this.value=value;const lines=value.split('\n');
      // Pathological newline-only inputs retain full native editing without
      // allocating an unbounded adornment tree. Compilation limits are separate.
      if(lines.length>4096)this.lines.textContent=value;
      else this.lines.replaceChildren(...lines.map((text,index)=>{const line=document.createElement('span');line.className='source-logical-line';line.dataset.line=String(index+1);line.textContent=text||'\u200b';return line;}));
    }
    this.lines.style.width=this.input.clientWidth+'px';this.lines.style.transform=`translateY(${-this.input.scrollTop}px)`;
    this.positionChanged(sourcePosition(value,this.input.selectionStart??0));
  }
}
