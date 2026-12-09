// Rotation-only presentation of the immutable source; never a Library row/write.
export const ROTATION_BLANK_ID='0fd4e1d3-afa4-5788-9408-0e1ca5c24eb2';
export const CAPTURED_BOARD_SOURCE_ID='33b96112-789e-4ee9-9fea-cc6c1072cd16';
export const CAPTURED_NOTE_SOURCE_ID=CAPTURED_BOARD_SOURCE_ID;
export const ROTATION_COLOR_FIELD_ID='b34fa6e0-4d76-4fcb-9f82-51dad74b0001';
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const counter=/^(0|[1-9][0-9]{0,18})$/;
const categoryPages=new WeakMap();

export function validateRotationBlank(value){
  const object=value!==null&&typeof value==='object'&&!Array.isArray(value);
  if(!object||Object.keys(value).sort().join(',')!=='excluded_source,generation,id,immutable,message,name'
    ||value.id!==ROTATION_BLANK_ID||value.name!=='blank'||value.immutable!==true
    ||typeof value.generation!=='string'||!counter.test(value.generation)||BigInt(value.generation)>9223372036854775807n)throw new TypeError('Invalid rotation source.');
  const message=value.message,excluded=value.excluded_source;
  if(!message||Object.keys(message).sort().join(',')!=='bits,columns,rows,version'||message.version!==1||message.rows!==6||message.columns!==22
    ||!Array.isArray(message.bits)||message.bits.length!==6||message.bits.some(row=>!Array.isArray(row)||row.length!==22||row.some(bit=>bit!=='Blank')))throw new TypeError('Invalid rotation source.');
  if(excluded!==null&&(!excluded||Object.keys(excluded).sort().join(',')!=='category_id,id'||excluded.id!==ROTATION_COLOR_FIELD_ID
    ||typeof excluded.category_id!=='string'||!uuid.test(excluded.category_id)||/^0{8}-0{4}-0{4}-0{4}-0{12}$/.test(excluded.category_id)))throw new TypeError('Invalid rotation source.');
  return value;
}

export function rotationSourceEntries(page,{category=null,cursor=null}={}){
  if(page.entries.some(entry=>entry.id===ROTATION_BLANK_ID))throw new TypeError('Invalid ordinary source row.');
  const entries=page.entries.filter(entry=>entry.id!==ROTATION_COLOR_FIELD_ID);
  const first=page.previous_cursor===null||page.previous_cursor===undefined&&cursor===null;
  if(!category&&first)entries.unshift({id:ROTATION_BLANK_ID,name:'blank',revision:'1',category_id:null,is_original:true});
  return entries;
}

export function rotationSourceCategories(page,blank){
  if(!page?.counts||!blank||page.generation!==blank.generation)return page;
  const cached=categoryPages.get(page);if(cached?.blank===blank)return cached.page;
  const excluded=blank.excluded_source;
  const adjusted={...page,counts:{...page.counts,active:String(BigInt(page.counts.active)+1n-(excluded?1n:0n))},
    entries:page.entries.map(entry=>excluded?.category_id===entry.id?{...entry,active_count:String(BigInt(entry.active_count)-1n)}:entry)};
  if(adjusted.entries.some(entry=>BigInt(entry.active_count)<0n))throw new TypeError('Invalid rotation source count.');
  categoryPages.set(page,{blank,page:adjusted});return adjusted;
}
