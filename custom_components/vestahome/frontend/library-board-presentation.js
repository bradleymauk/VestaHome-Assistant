import {libraryError,readLibraryBoardPage,readLibraryBoardProjection,readLibraryBoardWindow,verifyLibraryPresentation} from './library-client.js';
import {LibraryReadSlot} from './library-navigation.js';
import {LibraryBoardPreviewOwner} from './library-record-selection-reads.js';

// The panel owns navigation and writes. This read window only admits a
// projection while the initiating session and its view still own it.
export class LibraryBoardPresentation {
  constructor(){
    this.pageReads=new LibraryReadSlot();
    this.previews=new LibraryBoardPreviewOwner();
  }
  startPage(capture){
    return this.pageReads.start(capture);
  }
  finishPage(ticket){
    this.pageReads.finish(ticket);
  }
  async loadWindow(capture,begin,ticket=null){
    const read=ticket??this.startPage(capture);
    let stage;
    try{
      read.check();
      stage=begin(read);
      const projection=await stage.prepare();
      read.check();
      if(projection.admission){
        const {client,policy,pages,closing,check}=projection.admission;
        await verifyLibraryPresentation(client,policy,pages,check,{closing});
      }
      read.check();
      stage.adopt(projection);
      read.check();
      return await stage.paint(projection);
    }catch(error){
      if(!stage?.failed)throw error;
      return await stage.failed(error);
    }finally{
      try{stage?.settled?.();}
      finally{if(!ticket)this.finishPage(read);}
    }
  }
  retirePage(){
    this.pageReads.retire();
  }
  async readBoardObservation(client,category,authority,options,minimumGeneration,check){
    check();
    const page=await client.boardObservationPage(category,authority,options,check);
    check();
    if(minimumGeneration!=null&&BigInt(page.generation)<BigInt(minimumGeneration))
      throw libraryError('stale_page');
    return page;
  }
  readBoardPage(client,args,check){
    return readLibraryBoardPage(client,args,check);
  }
  readPageProjection(client,policy,check,{
    position,query,extent=()=>0,allowEmptyAnchor=false,readCategories,overlaps,readCatalog,
  }){
    return readLibraryBoardProjection(client,policy,check,{
      position,overlaps,readCategories,readCatalog,
      readPage:window=>readLibraryBoardWindow(client,query(window),check,policy,extent(window),{allowEmptyAnchor}),
    });
  }
}
