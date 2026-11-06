// Local browser-profile preferences, never board configuration or sync records.
const KEY='vestahome.presentation.v2';
const LEGACY_KEY='vestahome.presentation.v1';
export const PREFERENCE_ERROR='Choose an animation speed from 1 to 5 and a valid animation setting.';
export const DEFAULT_PRESENTATION=Object.freeze({version:2,finish:'Black',animationEnabled:true,animationSpeed:4,previewStyle:'realistic'});

// WPF PhysicalFlapTiming at the authenticated 1671875 source checkpoint.
// These are simulated visual intervals, not measured hardware timing.
export function flapIntervalMilliseconds(speed){
  if(!Number.isInteger(speed)||speed<1||speed>5)throw new Error(PREFERENCE_ERROR);
  const slowest=126*1.25,fastest=slowest/5*1.35;
  return slowest-(speed-1)*(slowest-fastest)/4;
}
export function presentationSettings(value){
  if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).filter(key=>key!=='previewStyle').sort().join(',')!=='animationEnabled,animationSpeed,finish,version'||value.version!==2||!['Black','White'].includes(value.finish)||typeof value.animationEnabled!=='boolean'||Object.hasOwn(value,'previewStyle')&&!['simple','realistic'].includes(value.previewStyle))throw new Error(PREFERENCE_ERROR);
  flapIntervalMilliseconds(value.animationSpeed);
  return Object.freeze({...value,previewStyle:value.previewStyle||'realistic'});
}
function legacySettings(value){
  if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).sort().join(',')!=='animationSpeed,finish,version'||value.version!==1||!['Black','White'].includes(value.finish)||!Number.isInteger(value.animationSpeed)||value.animationSpeed<25||value.animationSpeed>400)throw new Error(PREFERENCE_ERROR);
  const interval=18*9.6*100/value.animationSpeed;
  const speeds=[1,2,3,4,5];
  const animationSpeed=speeds.reduce((best,speed)=>Math.abs(flapIntervalMilliseconds(speed)-interval)<Math.abs(flapIntervalMilliseconds(best)-interval)?speed:best,1);
  return presentationSettings({version:2,finish:value.finish,animationEnabled:true,animationSpeed});
}
export function presentationPreference(storage=()=>globalThis.window?.localStorage){
  return {
    read(){
      try{
        const owner=storage(),raw=owner?.getItem(KEY);
        if(raw!==null&&raw!==undefined)return typeof raw==='string'&&raw.length<=256?presentationSettings(JSON.parse(raw)):DEFAULT_PRESENTATION;
        const legacy=owner?.getItem(LEGACY_KEY);
        if(typeof legacy==='string'&&legacy.length<=256)return legacySettings(JSON.parse(legacy));
      }catch{/* Denied or invalid storage never blocks the workspace. */}
      return DEFAULT_PRESENTATION;
    },
    write(value){const admitted=presentationSettings(value);try{const owner=storage();if(!owner)return false;owner.setItem(KEY,JSON.stringify(admitted));return true;}catch{return false;}}
  };
}
