import {rotationMetadataPages,rotationCategoryOptions} from './rotation-metadata.js';

const owners=new WeakMap(),MAX=20000,MAX_TEXT=800100;
const uuid=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value)&&value!=='00000000-0000-0000-0000-000000000000';
const changed=()=>Object.assign(new Error('Rotation category order changed.'),{code:'stale_generation'});
function identities(values){if(!Array.isArray(values)||values.length>MAX||values.some(value=>!uuid(value))||new Set(values).size!==values.length)throw changed();return [...values];}

// Identity-only preference scoped to the Library collection in this browser
// profile. Storage denial retains the confirmed local choice for this session.
export class RotationCategoryOrder{
  constructor(storage=()=>globalThis.localStorage){this.storage=storage;this.states=new Map();}
  state(collection){
    if(!uuid(collection))throw changed();
    if(!this.states.has(collection)){
      let order=[];
      try{const raw=this.storage()?.getItem(this.key(collection));if(typeof raw==='string'&&raw.length<=MAX_TEXT){const value=JSON.parse(raw);if(value?.version===1&&Object.keys(value).sort().join(',')==='identities,version')order=identities(value.identities);}}catch{/* Invalid or denied preferences never block metadata browsing. */}
      this.states.set(collection,{identities:order,revision:0});
    }
    return this.states.get(collection);
  }
  key(collection){return 'vestahome.rotation-category-order.v1.'+collection;}
  revision(collection){return this.state(collection).revision;}
  project(collection,rows,protectedId){
    const preference=this.state(collection),byId=new Map(rows.map(row=>[row.id,row]));
    const custom=preference.identities.filter(id=>id!==protectedId&&byId.has(id)),seen=new Set(custom);
    return [...rows.filter(row=>row.id===protectedId),...custom.map(id=>byId.get(id)),...rows.filter(row=>row.id!==protectedId&&!seen.has(row.id))];
  }
  write(collection,order,expectedRevision){
    const state=this.state(collection),admitted=identities(order);if(state.revision!==expectedRevision)throw changed();
    const raw=JSON.stringify({version:1,identities:admitted});let stored=false;
    try{const storage=this.storage();if(storage){storage.setItem(this.key(collection),raw);stored=storage.getItem(this.key(collection))===raw;}}catch{/* Keep the choice locally, with explicit session-only feedback. */}
    state.identities=admitted;state.revision++;return stored;
  }
}
export function rotationCategoryOrder(workspace){let owner=owners.get(workspace);if(!owner){owner=new RotationCategoryOrder(()=>workspace.ownerDocument?.defaultView?.localStorage??globalThis.localStorage);owners.set(workspace,owner);}return owner;}

// A flat display permutation never changes a category's shared parent.
export function reorderedRotationCategories(entries,source,{direction=null,target=null,after=false}={}){
  const custom=entries.filter(row=>row.parent!==null).map(row=>row.id),index=custom.indexOf(source);
  if(index<0)return null;
  if(direction!==null){if(![-1,1].includes(direction))return null;const next=index+direction;if(next<0||next>=custom.length)return null;[custom[index],custom[next]]=[custom[next],custom[index]];return custom;}
  if(target===source||!custom.includes(target))return null;
  const result=custom.filter(id=>id!==source),position=result.indexOf(target)+(after?1:0);result.splice(position,0,source);
  return result.every((id,index)=>id===custom[index])?null:result;
}

export async function readRotationCategoryOrder(client,check){
  const before=await client.ownedPolicy();check();
  const page=await rotationMetadataPages((op,args)=>client.transport('request',{version:2,op,collection:before.collection,...(client.product==='Note'?{product:'Note'}:{}),...args}),check,'rotation_categories');
  const after=await client.ownedPolicy();check();
  if(before.collection!==after.collection||before.policy_revision!==after.policy_revision||before.generation!==page.generation||after.generation!==page.generation)throw changed();
  rotationCategoryOptions(page.entries);
  if(page.entries.filter(row=>row.parent===null).length!==1)throw changed();
  return {...page,collection:before.collection,policyRevision:before.policy_revision};
}
