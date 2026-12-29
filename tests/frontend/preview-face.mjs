import {flagshipPreviewGeometry as g} from '../../custom_components/vestahome/frontend/preview-geometry.js';

// Project the layout percentages into measured CSS pixels for hit-test assertions.
export function previewBitFace(width,height,row,column){
  return {x:(g.firstFaceX+column*g.columnPitch)*width/g.width,y:(g.firstFaceY+row*g.rowPitch)*height/g.height,
    width:g.faceWidth*width/g.width,height:g.faceHeight*height/g.height};
}
