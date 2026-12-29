import {deletedFixture} from './deleted-rotation-fixture.mjs';
import {libraryRecordRotationPolicy,rotationRecordScope} from '../../custom_components/vestahome/frontend/library-record-rotation-reader.js';

// Product clients and owners; only carrier/data/DOM boundaries are synthetic.
export async function recordTabLoadFixture(document,{saved=false,count=129,product=null}={}){
  const f=await deletedFixture(document,count,product);
  if(saved){
    f.owner.view='saved';
    for(const entry of f.state.entries)Object.assign(entry,{trashed:false,deleted_utc:null,available:true,
      ownership:{owner_group:null,creator_computer:null,lineage:entry.id,private:entry.private}});
  }
  f.admit=()=>f.owner.run(f.owner.library,async check=>{
    f.view.begin();const policy=await f.client.ownedPolicy();check();
    f.owner.pageScope={generation:policy.generation,authority:{collection:policy.collection,policy_revision:policy.policy_revision}};
    const stage=await f.view.prepare(policy,check,{visibleOnly:true});await libraryRecordRotationPolicy(f.client,rotationRecordScope(policy),check);f.view.commit(stage,check);
  },{readOnly:true});return f;
}
