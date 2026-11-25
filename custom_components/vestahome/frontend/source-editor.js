// The textarea owns editing, selection, IME and undo. The bounded, inaccessible
// mirror paints source only; user text never becomes markup or executable code.
const MAX_HIGHLIGHT_LENGTH=128*1024,MAX_LINES=4096,MAX_PARTS=8192;
const keywords=new Set(('break continue delete else for function if in let new return this typeof var void while with abstract boolean byte case catch char class const debugger default do double enum export extends final finally float goto implements import instanceof int interface long native package private protected public short static super switch synchronized throw throws transient try volatile Array Boolean Date Function Global Math Number Object RegExp String false null true NaN Infinity eval parseInt parseFloat escape unescape isNaN isFinite').split(' '));

// Match WPF's AvalonEdit JavaScript palette for data-source strings, numbers,
// keywords and comments. This is presentation, never a parser or validator.
export function sourceTokens(source){
  if(source.length>MAX_HIGHLIGHT_LENGTH)return null;
  const pattern=/\/\*[\s\S]*?(?:\*\/|$)|\/\/[^\n]*|"(?:\\[\s\S]|[^"\\])*(?:"|$)|'(?:\\[^\n]|[^'\\\n])*(?:'|$)|\b0[xX][\da-fA-F]+|(?:\b\d+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[A-Za-z_$][\w$]*|[^\w$/'".]+|[\s\S]/gy;
  const tokens=[];let lines=1,parts=0;
  for(const match of source.matchAll(pattern)){
    const text=match[0],kind=text.startsWith('//')||text.startsWith('/*')?'comment':text[0]==='"'||text[0]==="'"?'string':/^(?:\d|\.\d)/.test(text)?'number':keywords.has(text)?'keyword':'plain';
    const breaks=text.split('\n').length-1;lines+=breaks;parts+=breaks+1;
    if(lines>MAX_LINES||parts>MAX_PARTS)return null;
    const previous=tokens.at(-1);
    if(previous?.kind===kind)previous.text+=text;else tokens.push({kind,text});
  }
  return tokens;
}

export function sourcePosition(source,position){const before=source.slice(0,Math.max(0,Math.min(position,source.length)));return {line:before.split('\n').length,column:before.length-before.lastIndexOf('\n')};}

export class SourceEditor {
  constructor(input,positionChanged=()=>{}){
    this.input=input;this.positionChanged=positionChanged;
    this.host=document.createElement('div');this.host.className='source-editor';input.before(this.host);
    this.lines=document.createElement('pre');this.lines.className='source-editor-lines';this.lines.setAttribute('aria-hidden','true');this.host.append(input,this.lines);
    for(const name of ['input','click','keyup','select','scroll'])input.addEventListener(name,()=>this.update());
    const root=input.getRootNode();
    if(!root.querySelector('[data-source-editor-style]')){const style=document.createElement('style');style.dataset.sourceEditorStyle='';style.textContent=`
      .source-editor{position:relative;display:flex;flex:1;min-width:0;min-height:100px;overflow:hidden;border:1px solid var(--divider-color);border-radius:6px;background:var(--vh-source-canvas,#eef0f2);font:13px/normal Consolas,monospace;color:var(--vh-source-text,#171a1d)}
      .source-editor>textarea,.source-editor-lines{box-sizing:border-box;margin:0;padding:6px 6px 6px 38px;font:inherit;white-space:pre-wrap;overflow-wrap:break-word;tab-size:2;letter-spacing:normal;text-indent:0;font-variant-ligatures:none}
      .source-editor>textarea{position:relative;z-index:1;flex:1;min-width:0;min-height:0;width:100%;height:100%;resize:none;border:0;outline:0;border-radius:0;background:transparent;color:inherit;caret-color:var(--vh-source-text,#171a1d);overflow-y:scroll;overflow-x:hidden}
      .source-editor[data-highlighted="true"]>textarea{color:transparent}
      .source-editor>textarea::selection{color:var(--vh-source-text,#171a1d);background:#b5d5ff}
      .source-editor:focus-within{outline:1px solid var(--vh-text-accent)}.source-editor-lines{position:absolute;top:0;left:0;pointer-events:none;user-select:none;transform-origin:top left}
      .source-logical-line{display:block;position:relative}.source-logical-line::before{content:attr(data-line);position:absolute;left:-32px;width:24px;text-align:right;color:#6b6f74}
      .source-token-string{color:#a0522d}.source-token-number{color:#00008b}.source-token-keyword{color:#0000ff}.source-token-comment{color:#008000}
      @media(forced-colors:active){.source-editor[data-highlighted="true"]>textarea{color:CanvasText;caret-color:CanvasText}.source-editor-lines{visibility:hidden}}
    `;root.append(style);}
  }
  start(){this.observer??=new ResizeObserver(()=>this.update());this.observer.observe(this.input);this.update();}
  pause(){this.observer?.disconnect();}
  clear(){this.pause();this.input.value='';this.value=null;this.lines.replaceChildren();this.host.dataset.highlighted='false';this.positionChanged(sourcePosition('',0));}
  update(){
    const value=this.input.value;
    if(value!==this.value){
      this.value=value;const tokens=sourceTokens(value);
      // Large/pathological input stays fully visible and editable natively.
      // Scroll/caret updates retain the adornments without tokenizing again.
      this.host.dataset.highlighted=String(tokens!==null);this.lines.replaceChildren();
      if(tokens){
        const lines=[];let line;
        const addLine=()=>{line=document.createElement('span');line.className='source-logical-line';line.dataset.line=String(lines.length+1);lines.push(line);};addLine();
        for(const token of tokens)for(const [index,text]of token.text.split('\n').entries()){
          if(index)addLine();
          if(text){const span=document.createElement('span');span.className='source-token-'+token.kind;span.textContent=text;line.append(span);}
        }
        for(const item of lines)if(!item.children.length)item.textContent='\u200b';
        this.lines.replaceChildren(...lines);
      }
    }
    this.lines.style.width=this.input.clientWidth+'px';this.lines.style.transform=`translateY(${-this.input.scrollTop}px)`;
    this.positionChanged(sourcePosition(value,this.input.selectionStart??0));
  }
}
