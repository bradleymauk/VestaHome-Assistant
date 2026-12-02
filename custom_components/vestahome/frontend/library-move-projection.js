// One journal per admitted move. Entries arrive only after the writer has
// verified the receipt. Views project newer memberships onto their own page.
export class LibraryMoveProjection {
  constructor(kind){
    this.kind=kind;
    this.receipts=new Map();
  }
  record(prior,destination,generation){
    this.receipts.set(generation,{prior,destination});
  }
  counts(kind,generation,baseline){
    if(kind!==this.kind||generation==null)return null;
    const counts=new Map(baseline);
    for(const [revision,{prior,destination}]of this.receipts){
      if(BigInt(revision)<=BigInt(generation))continue;
      for(const [id,change]of [[prior.category_id,-1n],[destination,1n]]){
        const value=counts.get(id);
        if(value!=null&&BigInt(value)+change>=0n)counts.set(id,String(BigInt(value)+change));
      }
    }
    return counts;
  }
  projectRotations(rows,generation){
    if(this.kind!=='rotations')return rows;
    const changes=new Map();
    for(const [revision,change]of this.receipts){
      if(BigInt(revision)>BigInt(generation))changes.set(change.prior.id,change);
    }
    if(!changes.size)return rows;
    return rows.map(row=>{
      const change=changes.get(row.id);
      if(!change||row.revision!==change.prior.revision||row.category_id!==change.prior.category_id)return row;
      return {...row,category_id:change.destination,revision:String(BigInt(row.revision)+1n)};
    });
  }
}
