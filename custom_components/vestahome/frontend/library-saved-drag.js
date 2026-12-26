import {libraryError} from './library-client.js';
import {ROTATION_LABELS} from './board-labels.js';
import {libraryDragPreview} from './library-layout.js';
import {rotationCategoryCreation} from './rotation-category-creation.js';
import {beginSavedMoveTiming} from './library-timing.js';
import {readRotationCategoryOrder,reorderedRotationCategories,rotationCategoryOrder} from './rotation-category-order.js';
import {rotationMetadataChange,verifyRotationTargets,writeRotation} from './rotation-commands.js';
import {verifiedMoveRows} from './library-move-projection.js';
import {commitLibraryMoves} from './library-move-batch.js';

const TYPE='application/x-vestahome-saved-records';
const changed=()=>libraryError('stale_revision');
// Saved owns gesture scope only. Existing clients retain fresh admission,
// verified receipts and original-only recovery; a suffix is never retained.
export class LibrarySavedDrag{
  constructor(records){this.records=records;this.owner=records.owner;this.source=null;}
  get client(){return this.records.client??this.owner.client;}
  get boardScope(){return this.records.pageScope??(this.owner.boardNavigation?null:this.owner.pageScope);}
  get boardRows(){return this.owner.boardNavigation?.visibleEntries()??this.owner.pageEntries;}
  get boardCategories(){return this.owner.boardNavigation?.categoryProjection??this.owner.categoryPage;}
  get boardFolder(){return this.owner.boardNavigation?.category??this.owner.pageScope?.category_id;}
  ready(){const r=this.records,o=this.owner,b=o.boardNavigation;return r.active()&&r.saved&&!o.working&&!this.client.unresolved&&!o.client.unresolved&&!o.inlineSaved&&!o.inlineCategory&&!r.refreshing&&!r.visibilityPending
    &&(r.section!=='boards'||!b||Boolean(b.reviewPage)&&b.canEdit(b.epoch)&&!b.rename&&!b.loading&&!b.appending);}
  createCategory(kind){
    const entry=kind==='boards'?this.boardCategories?.entries[0]:this.records.catalog?.categories[0];
    const source=entry&&this.capture(kind,entry,true);if(source)return this.drop({...source,category:false,entries:[]},{create:true});
  }
  capture(kind,entry,category=false){
    const r=this.records,o=this.owner,page=this.boardScope,scope=kind==='boards'?page?.authority&&{collection:page.authority.collection,policyRevision:page.authority.policy_revision,generation:page.generation}:r.scope;
    if(!this.ready()||!scope)return null;
    const values=kind==='boards'?this.boardRows:r.filtered(),selection=kind==='boards'?o.boardNavigation?.selected??o.savedSelection:r.selection;
    const entries=category?[entry]:(selection?.has(entry.id)?values.filter(row=>selection.has(row.id)):[entry]);
    if(!entries.length||entries.length>1000||entries.some(row=>category?!row.id:row.trashed||row.can_move===false||kind==='rotations'&&!row.can_edit))return null;
    return {kind,category,entries:entries.map(row=>({...row})),scope,epoch:o.epoch,session:o.librarySession,recordEpoch:r.epoch,section:r.section,
      client:this.client,connection:this.client.generation,page:kind==='boards'?o.boardNavigation?.reviewPage:null,folder:kind==='boards'?this.boardFolder:r.category};
  }
  check(source,valid=()=>{}){
    valid();const r=this.records,o=this.owner;
    if(!r.active()||!r.saved||!o.library.open||source.epoch!==o.epoch||source.session!==o.librarySession||source.recordEpoch!==r.epoch||source.section!==r.section
      ||source.client!==this.client||source.connection!==this.client.generation
      ||source.kind==='boards'&&source.page!==o.boardNavigation?.reviewPage
      ||source.folder!==(source.kind==='boards'?this.boardFolder:r.category))throw libraryError('owned_cancelled');
  }
  install(){
    if(this.installed)return;this.installed=true;const root=this.owner.library;
    root.addEventListener('dragstart',event=>{
      if(!this.records.saved||!this.records.active())return;
      // A new native gesture supersedes the previous one, even if admission fails.
      this.clear();
      const target=event.target.closest?.('[data-saved-row],[data-record],[data-category-id],[data-deleted-rotation-category]');if(!target)return;
      const category=target.hasAttribute('data-category-id')||target.hasAttribute('data-deleted-rotation-category'),kind=target.closest('[data-record-rotations]')||target.hasAttribute('data-deleted-rotation-category')?'rotations':'boards';
      const id=category?target.dataset.categoryId??target.dataset.deletedRotationCategory:target.dataset.savedRow??target.dataset.record;
      const entries=category?kind==='boards'?this.boardCategories?.entries:this.records.catalog?.categories:kind==='boards'?this.boardRows:this.records.filtered();
      const entry=entries?.find(row=>row.id===id),protectedId=kind==='boards'?this.owner.savedId:this.records.catalog?.categories.find(row=>row.parent===null)?.id;
      const source=entry&&(!category||id!==protectedId)?this.capture(kind,entry,category):null;
      event.stopImmediatePropagation();if(!source||!event.dataTransfer){event.preventDefault();return;}
      this.source=source;event.dataTransfer.clearData();event.dataTransfer.setData(TYPE,'internal');event.dataTransfer.effectAllowed='move';
      this.preview=libraryDragPreview(target,event,category?undefined:{label:kind==='rotations'?'':entry.name,board:kind==='rotations'?null:undefined,loadBoard:()=>this.previewBoard(source,entry,target.ownerDocument)});
    },true);
    root.addEventListener('dragover',event=>{
      if(!this.source)return;
      event.stopImmediatePropagation();this.clearMark();
      if(!event.dataTransfer)return;
      const target=this.plan(event);
      if(!target){event.dataTransfer.dropEffect='none';return;}
      event.preventDefault();event.dataTransfer.dropEffect='move';
      target.element.dataset.dropPosition=this.source.category?(target.after?'after':'before'):'move';
    },true);
    root.addEventListener('drop',event=>{if(!this.source)return;event.stopImmediatePropagation();const source=this.source,target=this.plan(event);this.clear();if(!target)return;event.preventDefault();return this.drop(source,target);},true);
    root.addEventListener('dragleave',event=>{
      if(!this.source)return;
      const marked=event.target.closest?.('[data-drop-position]');
      if(!root.contains(event.relatedTarget)||marked&&!marked.contains(event.relatedTarget))this.clearMark();
    });
    root.addEventListener('dragend',()=>this.clear());root.addEventListener('close',()=>this.clear());
    root.addEventListener('keydown',event=>{if(event.key==='Escape'&&this.source){event.preventDefault();event.stopPropagation();this.clear();}});
  }
  async previewBoard(source,entry,document){
    const check=()=>{if(this.source!==source||!this.ready())throw libraryError('owned_cancelled');this.check(source);};
    check();let message;
    if(source.kind==='boards'){
      const current=await this.client.get(entry.id,'get',check);check();
      if(current.id===entry.id&&current.revision===entry.revision&&current.category_id===entry.category_id&&!current.trashed&&!current.is_original)message=current.message;
    }else{
      const current=this.records.payloads.get(entry.id)??(await this.records.readPayloads(source.scope,[entry],check)).get(entry.id);check();
      if(current?.revision===entry.revision)message=current.definition.entries[0]?.message;
    }
    if(!message)return null;
    const board=document.createElement('div');board.className='board';this.owner.board(board,message);return board;
  }
  plan(event){
    const source=this.source;if(!source||!this.ready()||!event.dataTransfer?.types.includes(TYPE))return null;
    try{this.check(source);}catch{return null;}
    const element=event.target.closest?.('[data-category-id],[data-deleted-rotation-category],[data-add-category],[data-add-record-rotation-category]');if(!element)return null;
    const kind=element.hasAttribute('data-deleted-rotation-category')||element.hasAttribute('data-add-record-rotation-category')?'rotations':'boards';if(kind!==source.kind)return null;
    const create=element.hasAttribute('data-add-category')||element.hasAttribute('data-add-record-rotation-category'),id=element.dataset.categoryId??element.dataset.deletedRotationCategory;
    if(create)return source.category?null:{element,create:true};if(!id||source.category&&source.entries[0].id===id||!source.category&&source.entries.every(row=>row.category_id===id))return null;
    const root=kind==='boards'?this.owner.savedId:this.records.catalog?.categories.find(row=>row.parent===null)?.id;
    if(source.category&&id===root)return null;
    const destination=(kind==='boards'?this.boardCategories?.entries:this.records.catalog?.categories)?.find(row=>row.id===id);
    if(!destination)return null;
    const box=element.getBoundingClientRect();return {element,id,revision:destination.revision,after:event.clientY>box.top+box.height/2};
  }
  clearMark(){for(const node of this.owner.library.querySelectorAll('[data-drop-position]'))delete node.dataset.dropPosition;}
  clear(){const {preview,source}=this;this.preview=null;this.source=null;this.clearMark();preview?.();if(source)this.owner.boardNavigation?.watcher?.poke();}
  async drop(source,target){
    if(!this.ready())return;
    try{this.check(source);}catch{return;}
    if(source.category&&source.kind==='boards'){
      const entry=source.entries[0];return this.owner.applyDrop({kind:'category',id:entry.id,revision:entry.revision,generation:source.scope.generation,epoch:source.epoch,session:source.session,view:'saved'},{kind:'category',...target});
    }
    const moving=source.entries.filter(entry=>entry.category_id!==target.id),note=this.client.product==='Note';
    const presentation=source.kind==='boards'?this.owner.boardNavigation:null;
    let move,failure,latest=source.scope.generation;
    const hass=this.owner.workspace.hass;
    const report=hass?.callWS? summary=>hass.callWS({type:'vestahome/library',action:'bulk_timing',payload:summary}):null;
    const timing=!source.category&&!target.create?beginSavedMoveTiming(source.kind,moving.length,report):null;
    let admission,completed,settledGeneration=null;
    try{completed=await this.owner.run(this.owner.library,async valid=>{
      const check=()=>{
        if(!admission&&!move){this.check(source,valid);return;}
        valid();
        const o=this.owner;
        if(!o.workspace.isConnected||o.epoch!==source.epoch||o.librarySession!==source.session||this.client!==source.client||source.client.generation!==source.connection
          ||(move?presentation.moveAuthority!==move||move.draft!==presentation.draft||presentation.host.hidden:o.savedMoveBrowsing!==admission))
          throw libraryError('owned_cancelled');
      };check();
      if(source.category)return this.sortRotations(source,target,check);
      let scope=await this.policy(source.scope,check),destination=target.id;
      await this.verify(source,scope.generation,check);
      if(target.create){
        const creation=rotationCategoryCreation(this.owner.rotation);
        if(source.kind==='rotations'){
          const created=await creation.create(check);check();if(!created)return;
          if(created.collection!==scope.collection||created.policyRevision!==scope.policyRevision)throw changed();
          destination=created.category.id;scope={...scope,generation:created.generation};
        }else{
          const existing=[ROTATION_LABELS.DefaultCategory,...(this.boardCategories?.entries??[]).map(row=>row.name)];
          const name=await creation.name(null,{existing});check();if(name===null)return;
          await this.policy(scope,check);await this.verify(source,scope.generation,check);
          // Board categories have a collection-wide writer and original, even for typed Board lists.
          const categories=this.owner.client,options=await this.owner.admitBoardCategory(this.owner.captureCategoryScope(),check);check();
          if(options?.expectedGeneration!==scope.generation||options.expectedCollection!==scope.collection||options.expectedPolicyRevision!==scope.policyRevision)throw changed();
          const result=await categories.mutate('add_category',{name},options);check();
          if(result.status!=='committed'||result.references?.length!==1||result.references[0].revision!=='1'||result.affected!==null
            ||result.generation!==String(BigInt(scope.generation)+1n))throw libraryError('library_action_pending');
          const folder=await categories.get(result.references[0].id,'get_category',check);check();if(folder.name!==name||folder.revision!=='1')throw changed();
          destination=folder.id;scope={...scope,generation:result.generation};
        }
        scope=await this.policy(scope,check);await this.verify(source,scope.generation,check);
      }
      const pendingRows=[];
      try{
        if(presentation)move=presentation.beginMovePresentation(source.page);
        else if(source.entries.length)admission=this.owner.beginSavedMoveBrowsing?.(source.kind,source.entries,destination,check,this.client);
        for(const entry of source.entries){
          if(entry.category_id===destination)continue;
          const row=source.kind==='boards'?this.owner.library.querySelector(`[data-saved-row="${entry.id}"]`):this.records.rows.get(entry.id)?.row;
          if(!row)continue;
          pendingRows.push(row);row.dataset.savedMovePending='';
          row.inert=true;
        }
        let visible=false;
        await commitLibraryMoves(source.entries,destination,scope.generation,{
          check,
          write:(entry,generation)=>{
            if(admission)admission.activeIdentity=entry.id;
            const category=source.kind==='boards'?this.boardFolder:this.records.category;
            visible=(this.records.view??this.owner.view)==='saved'&&this.records.section===source.kind&&(!category||category===destination);
            if(source.kind==='rotations')return writeRotation(this.client,{...scope,generation},check,
              rotationMetadataChange(entry,entry.name,destination),{savedMove:true,requestDelta:visible});
            return this.client.mutate('move',{identity:entry.id,revision:entry.revision,category_id:destination},
              {expectedGeneration:generation,expectedCollection:scope.collection,expectedPolicyRevision:scope.policyRevision,checkCurrent:check,savedMove:true,requestDelta:visible});
          },
          publish:(entry,result,base)=>{
            timing?.receipt();
            if(move){
              latest=result.generation;
              move.projection.record(entry,destination,latest);
              presentation.paintMoveReceipt(move.source,base,result,move.projection,entry,destination);
              scope={...scope,generation:latest};
              return;
            }
            if(admission)admission.activeIdentity=null;
            const projected=note&&this.records.applyCommittedMetadata(entry,destination,scope,result);
            if(visible&&admission&&!projected)this.queueSettledRow(source.kind,entry,destination,scope,result,admission,check);
            scope={...scope,generation:result.generation};
            if(source.kind==='boards'&&admission)this.owner.settleSavedMoveSourceBoard?.(entry,scope,admission);
            if(source.kind==='rotations'&&admission)this.records.settleSavedMoveSourceRotation?.(entry,scope,admission);
            if(admission)this.owner.publishSavedMoveCounts(admission,entry,destination,scope.generation,scope);
            this.owner.loadSavedMoveTab?.(admission,check);
          },
        });
        await this.policy(scope,check,true);
        settledGeneration=scope.generation;
        if(admission&&!admission.recovery&&(admission.rowPaint||admission.galleryRefresh||admission.navigationTask||admission.navigation)){
          admission.refreshAfterSettlement=true;
          return;
        }
        if(move)return;
        if(note){
          if(this.records.active()&&this.records.section==='rotations'&&this.records.scope?.generation!==scope.generation)
            await this.records.openCatalog({waitForPreview:false});
          return;
        }
        await admission?.galleryRefresh;
        check();
        await this.owner.settleSavedMoveNavigation?.(admission,check);
        if(!admission?.navigation&&this.owner.view!=='advanced'){
          if(!admission?.navigated)await this.owner.categories(this.owner.library,null,valid);
          if(admission?.navigated&&this.owner.rotation?.active&&this.owner.rotation.rotationsNav?.open)
            void this.owner.rotation.refreshRotationBrowse();
          else if(admission?.navigated&&this.records.active()&&this.records.section==='rotations')
            void this.records.openCatalog({waitForPreview:false});
           else if(!admission?.navigated||admission.navigationDeferred||admission.rowPaintFailed||this.owner.pageScope?.generation!==scope.generation)
            await this.owner.items(null,valid,0,{reason:'mutation-fallback'});
        }
      }catch(error){
        failure=error;
        // Advanced hides the Library recovery surface. Bring it back when a
        // move needs attention, without triggering a read or replaying a write.
        if(admission?.navigated&&this.owner.view==='advanced'&&this.owner.savedMoveBrowsing===admission){
          this.owner.advanced?.leave();
          this.owner.view=admission.catalogView;
          this.owner.libraryLayout?.view(this.owner.view);
        }
        throw error;
      }finally{if(!this.client.unresolved)for(const row of pendingRows)if(row.isConnected){
        row.inert=false;
        delete row.dataset.savedMovePending;
      }}
    });return completed;}finally{
      const owner=this.owner,records=this.records;
      const countTargets=timing&&new Set([...moving.map(row=>row.category_id),target.id]);
      timing?.finish(completed===true,()=>{
        if(!completed||!settledGeneration||owner.view!=='saved'||records.section!==source.kind
          ||owner.librarySession!==source.session||owner.epoch!==source.epoch||!owner.library.open
          ||(source.kind==='boards'?this.boardScope?.generation:records.scope?.generation)!==settledGeneration)return false;
        const selector=source.kind==='boards'?'[data-category-id]':'[data-deleted-rotation-category]';
        return [...owner.library.querySelectorAll(selector)].filter(button=>
          countTargets.has(button.dataset.categoryId??button.dataset.deletedRotationCategory)
          &&button.getClientRects().length).length===countTargets.size;
      });
      if(admission)await owner.finishSavedMoveBrowsing(admission,completed);
      if(move)await presentation.finishMovePresentation(move,latest,failure);
      else if(note)owner.boardPresentation.recoveryControls();
    }
  }
  queueSettledRow(kind,entry,destination,scope,result,move,check){
    (move.rowChanges??=[]).push({kind,entry,destination,scope,result});
    if(move.rowPaint)return;
    move.rowPaint=Promise.resolve().then(async()=>{
      const current=()=>{
        if(this.owner.savedMoveBrowsing!==move||move.finished)throw libraryError('owned_cancelled');
        check();
      };
      while(move.rowChanges.length&&this.owner.savedMoveBrowsing===move){
        const change=move.rowChanges.shift();
        try{
          current();
          await this.projectSettledRow(change.kind,change.entry,change.destination,change.scope,change.result,move,current);
        }catch(error){
          if(error.code!=='owned_cancelled')move.rowPaintFailed=true;
        }
      }
    }).finally(()=>{move.rowPaint=null;});
  }
  async projectSettledRow(kind,entry,destination,scope,result,admission,check){
    const delta=result.delta;
    if(result.references.length!==1)return;
    const changes=verifiedMoveRows(delta,kind,scope.generation,{collection:scope.collection,
      policy_revision:scope.policyRevision,generation:result.generation});
    if(changes?.length!==1)return;
    const [moved]=changes;
    if(moved?.id!==entry.id||moved.revision!==result.references[0].revision||moved.category_id!==destination
      ||moved.name!==entry.name||moved.trashed!==false)return;
    if(kind==='boards'){
      if(moved.is_original!==false||moved.captured_utc!==entry.captured_utc)return;
      await this.owner.projectSettledSavedBoard(moved,scope,admission,check);
    }else if(delta.definition_unchanged===true&&moved.kind==='rotation'&&moved.created_utc===entry.created_utc){
      this.records.projectSettledSavedRotation(entry,moved,scope,admission);
    }
  }
  async policy(expected,check,settlingMove=false){const p=await this.client.ownedPolicy(false,check,'policy-total',settlingMove);check();if(p.collection!==expected.collection||p.policy_revision!==expected.policyRevision||p.generation!==expected.generation)throw changed();return expected;}
  async verify(source,generation,check){
    if(source.kind==='rotations')return verifyRotationTargets(this.client,{...source.scope,generation},source.entries,'move',check);
    if(this.client.owned){
      // Prove every captured row before the first write, with the same bounded
      // generation-scoped read used by other owned Board operations.
      for(let offset=0;offset<source.entries.length;offset+=16){
        check();
        const entries=source.entries.slice(offset,offset+16);
        const fresh=await this.client.boardDetails(entries,generation,check,{metadataOnly:true});
        check();
        for(const [index,entry] of entries.entries()){
          this.verifyBoard(entry,fresh[index]);
          if(!fresh[index].can_move)throw changed();
        }
      }
      return;
    }
    for(const entry of source.entries){
      const fresh=await this.client.get(entry.id,'get',check);check();
      this.verifyBoard(entry,fresh);
    }
  }
  verifyBoard(expected,fresh){
    if(fresh?.id!==expected.id||fresh.revision!==expected.revision||fresh.category_id!==expected.category_id||fresh.trashed!==false||fresh.is_original)throw changed();
  }
  async sortRotations(source,target,check){
    await this.policy(source.scope,check);const fresh=await readRotationCategoryOrder(this.client,check);check();
    if(fresh.collection!==source.scope.collection||fresh.policyRevision!==source.scope.policyRevision||fresh.generation!==source.scope.generation)throw changed();
    const order=rotationCategoryOrder(this.records.workspace),revision=order.revision(fresh.collection),rows=order.project(fresh.collection,fresh.entries,fresh.entries.find(row=>row.parent===null).id);
    const identities=reorderedRotationCategories(rows,source.entries[0].id,{target:target.id,after:target.after});if(!identities)return;
    await this.policy(source.scope,check);order.write(fresh.collection,identities,revision);this.records.renderCategories();
  }
}
