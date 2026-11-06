export const scheduleRecurrenceHelp='Daily and weekly schedules follow wall time in this zone, including daylight saving time.';
export function scheduleZoneLabel(zone,shared=false){return (shared?'Shared time zone: ':'Time zone: ')+zone;}

// Display only: never use friendly text as a wire value or scheduling input.
export function friendlyDateTime(value,locale=undefined,timeZone=undefined){
  return new Intl.DateTimeFormat(locale,{year:'numeric',month:'long',day:'numeric',hour:'numeric',minute:'2-digit',...(timeZone?{timeZone}:{})}).format(new Date(value));
}

export function friendlyDate(value,locale=undefined){
  if(typeof value!=='string'||Number.isNaN(Date.parse(value)))return 'date unavailable';
  return new Intl.DateTimeFormat(locale,{year:'numeric',month:'long',day:'numeric'}).format(new Date(value));
}

// A schedule's local fields belong to its declared zone, not this browser's zone.
export function friendlyScheduleTime(local,locale=undefined){
  return friendlyDateTime(local+'Z',locale,'UTC');
}
