import {captureBrowserAuthority} from './record-read-scope.js';

export class SharedSettingsTransport {
  constructor(getHass, unavailable) {
    this.getHass=getHass;
    this.unavailable=unavailable;
    this.epoch=0;
  }

  retire(){this.epoch++;}

  capture(){return captureBrowserAuthority(this.getHass());}

  current(authority){
    const hass=this.getHass();
    return Boolean(authority?.(hass)&&hass?.connection&&hass.connection.connected!==false);
  }

  async request(payload,authority=this.capture()){
    const hass=this.getHass(),epoch=this.epoch;
    const current=()=>epoch===this.epoch&&this.current(authority);
    if(!current()||!hass?.callWS)throw Error(this.unavailable);
    const reply=await hass.callWS({type:'vestahome/library',action:'request',payload:JSON.stringify({version:2,...payload})});
    if(!current()||Object.keys(reply??{}).length!==1||typeof reply.payload!=='string'||
      new TextEncoder().encode(reply.payload).length>262144)throw Error(this.unavailable);
    const value=JSON.parse(reply.payload);
    if(value?.version!==2||!Object.hasOwn(value,'result')||Object.keys(value).length!==2)throw Error(this.unavailable);
    return value.result;
  }
}
