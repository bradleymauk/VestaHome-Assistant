// Independent color-field contract math. No HA, storage, timers or provider I/O.
import {COLOR_VALUES,ROWS,COLUMNS,NOTE_ROWS,NOTE_COLUMNS} from './editor.js';

export const PATTERN_COLORS=Object.freeze(COLOR_VALUES.filter(value=>value!=='Blank'));
export const FIELD_COLORS=Object.freeze(PATTERN_COLORS.filter(value=>value!=='Black'));
const MODULUS=2147483647;
function invalid(){const error=new Error('invalid_color_pattern');error.code=error.message;throw error;}
function validSeed(seed){return Number.isInteger(seed)&&seed>=-2147483648&&seed<=2147483647;}
function stream(seed){
  const state=Array(56).fill(0);let previous=161803398-(seed===-2147483648?MODULUS:Math.abs(seed)),following=1;
  state[55]=previous;
  for(let index=1;index<55;index++){const slot=(21*index)%55;state[slot]=following;following=(previous-following)|0;if(following<0)following+=MODULUS;previous=state[slot];}
  for(let pass=0;pass<4;pass++)for(let slot=1;slot<=55;slot++){state[slot]=(state[slot]-state[1+(slot+30)%55])|0;if(state[slot]<0)state[slot]+=MODULUS;}
  let left=0,right=21;
  return()=>{left=left%55+1;right=right%55+1;let value=(state[left]-state[right])|0;if(value===MODULUS)value--;if(value<0)value+=MODULUS;state[left]=value;return value*(1/MODULUS);};
}
export function createColorPattern(options,product='Flagship'){
  if(options===null||typeof options!=='object'||Array.isArray(options)||Object.keys(options).length!==4||!['color','randomColors','density','seed'].every(key=>Object.hasOwn(options,key)))invalid();
  const {color,randomColors,density,seed}=options;
  if(!PATTERN_COLORS.includes(color)||typeof randomColors!=='boolean'||typeof density!=='number'||!Number.isFinite(density)||density<0||density>1||!validSeed(seed))invalid();
  if(product!=='Flagship'&&product!=='Note')invalid();
  const rows=product==='Note'?NOTE_ROWS:ROWS,columns=product==='Note'?NOTE_COLUMNS:COLUMNS;
  const placement=stream(seed),paint=stream((seed^0x9e3779b9)|0);
  const drawColor=()=>randomColors?FIELD_COLORS[Math.floor(paint()*FIELD_COLORS.length)]:color;
  const bits=Array.from({length:rows},()=>Object.freeze(Array.from({length:columns},()=>placement()<density?drawColor():'Blank')));
  return Object.freeze({version:1,rows,columns,bits:Object.freeze(bits)});
}

export class ColorPatternState {
  constructor({color='Orange',seedSource=()=>Math.floor(Math.random()*MODULUS)}={}){
    if(!PATTERN_COLORS.includes(color)||typeof seedSource!=='function')invalid();
    this.color=color;this.randomColors=false;this.percent=100;this.seedSource=seedSource;this.seed=this.nextSeed();
  }
  nextSeed(){const seed=this.seedSource();if(!validSeed(seed))invalid();return seed;}
  snapshot(){return Object.freeze({color:this.color,randomColors:this.randomColors,density:this.percent/100,seed:this.seed});}
  configure(change){
    if(change===null||typeof change!=='object'||Array.isArray(change)||Object.keys(change).some(key=>!['color','randomColors','percent'].includes(key)))invalid();
    const color=Object.hasOwn(change,'color')?change.color:this.color,random=Object.hasOwn(change,'randomColors')?change.randomColors:this.randomColors,percent=Object.hasOwn(change,'percent')?change.percent:this.percent;
    if(!PATTERN_COLORS.includes(color)||typeof random!=='boolean'||typeof percent!=='number'||!Number.isFinite(percent)||percent<0||percent>100)invalid();
    if(color===this.color&&random===this.randomColors&&percent===this.percent)return false;
    // Validate entropy before changing any option; a failed density edit is atomic.
    const seed=percent===this.percent?this.seed:this.nextSeed();
    this.color=color;this.randomColors=random;this.percent=percent;this.seed=seed;return true;
  }
}
