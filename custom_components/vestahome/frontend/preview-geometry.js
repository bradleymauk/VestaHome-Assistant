import {FLAGSHIP_PREVIEW_PROFILE as profile} from './preview-geometry-profile.js';

// Match VestaboardPreviewGeometry.FitPreview: reduce measured gaps by 10%,
// halve vertical housing margins and preserve the measured housing aspect.
const rowGap=(profile.rowPitch-profile.faceHeight)*.9;
const gridHeight=profile.height-(profile.height-profile.faceHeight-5*profile.rowPitch)*.5;
const faceHeight=(gridHeight-5*rowGap)/6,faceWidth=profile.faceWidth*faceHeight/profile.faceHeight;
const columnPitch=faceWidth+(profile.columnPitch-profile.faceWidth)*.9,rowPitch=faceHeight+rowGap;
export const flagshipPreviewGeometry=Object.freeze({width:profile.width,height:profile.height,faceWidth,faceHeight,columnPitch,rowPitch,
  firstFaceX:(profile.width-faceWidth-21*columnPitch)/2,firstFaceY:(profile.height-faceHeight-5*rowPitch)/2});

export function previewBitFace(width,height,row,column){
  const value=flagshipPreviewGeometry,scale=height/value.height;
  return {x:value.firstFaceX*scale+column*value.columnPitch*scale,y:value.firstFaceY*scale+row*value.rowPitch*scale,
    width:value.faceWidth*scale,height:value.faceHeight*scale};
}

// Pointer coordinates are CSS viewport pixels, just like the rendered housing
// rectangle. Use the fitted face centers/pitches instead of a uniform 22x6 grid;
// housing margins and inter-bit gaps otherwise select a neighbouring bit.
const g=flagshipPreviewGeometry,percent=(value,total)=>value/total*100+'%';
const noteWidth=g.width-7*g.columnPitch,noteHeight=g.height-3*g.rowPitch;

export function previewBitAt(rect,clientX,clientY,product='Flagship'){
  if(!(rect.width>0&&rect.height>0))return 0;
  const note=product==='Note';
  const columns=note?15:22,rows=note?3:6;
  const x=(clientX-rect.left)*(note?noteWidth:g.width)/rect.width;
  const y=(clientY-rect.top)*(note?noteHeight:g.height)/rect.height;
  const column=Math.max(0,Math.min(columns-1,Math.round((x-g.firstFaceX-g.faceWidth/2)/g.columnPitch)));
  const row=Math.max(0,Math.min(rows-1,Math.round((y-g.firstFaceY-g.faceHeight/2)/g.rowPitch)));
  return row*columns+column;
}
const columns=Array.from({length:22},(_,column)=>`.board[data-flagship-preview]>.cell:nth-child(22n+${column+1}){left:${percent(g.firstFaceX+column*g.columnPitch,g.width)}}`).join('\n');
const rows=Array.from({length:6},(_,row)=>`.board[data-flagship-preview]>.cell:nth-child(n+${row*22+1}):nth-child(-n+${(row+1)*22}){top:${percent(g.firstFaceY+row*g.rowPitch,g.height)}}`).join('\n');
const noteColumns=Array.from({length:15},(_,column)=>`.board[data-note-preview-frame]>.cell:nth-child(15n+${column+1}){left:${percent(g.firstFaceX+column*g.columnPitch,noteWidth)}}`).join('\n');
const noteRows=Array.from({length:3},(_,row)=>`.board[data-note-preview-frame]>.cell:nth-child(n+${row*15+1}):nth-child(-n+${(row+1)*15}){top:${percent(g.firstFaceY+row*g.rowPitch,noteHeight)}}`).join('\n');
export const flagshipPreviewStyles=`
  .board{aspect-ratio:${g.width}/${g.height};}
  .board[data-flagship-preview]{position:relative;display:block;box-sizing:border-box;height:auto;aspect-ratio:${g.width}/${g.height};padding:0;}
  .board[data-flagship-preview]>.cell{position:absolute;aspect-ratio:auto;width:${percent(g.faceWidth,g.width)};height:${percent(g.faceHeight,g.height)};}
  ${columns}
  ${rows}
  .board[data-note-preview-frame]{position:relative;display:block;box-sizing:border-box;height:auto;aspect-ratio:${noteWidth}/${noteHeight};padding:0;}
  .board[data-note-preview-frame]>.cell{position:absolute;aspect-ratio:auto;width:${percent(g.faceWidth,noteWidth)};height:${percent(g.faceHeight,noteHeight)};}
  ${noteColumns}
  ${noteRows}
  .rotation-carousel-items>[data-occurrence]>.board[data-flagship-preview]{height:auto;aspect-ratio:${g.width}/${g.height};padding:0;}
  .desktop-library .thumbnail-list [data-thumbnail]{height:auto;aspect-ratio:${g.width}/${g.height};}
  .desktop-library .thumbnail-list [data-thumbnail][data-flagship-preview]{height:auto;aspect-ratio:${g.width}/${g.height};}
  .advanced-preview-card .board[data-flagship-preview],.rotation-live-container>.board[data-flagship-preview]{aspect-ratio:${g.width}/${g.height};}
  .workspace-board:has(>.board[data-flagship-preview])::before{height:calc((100cqw - 70px) * ${g.height/g.width});}
`;
