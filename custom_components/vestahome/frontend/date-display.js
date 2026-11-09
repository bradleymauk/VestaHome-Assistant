
const recentDays=new Map([[-1,'Tomorrow'],[0,'Today'],[1,'Yesterday'],[2,'2 days ago']]);

function calendarDay(value,timeZone){
  const parts=new Intl.DateTimeFormat('en-US',{year:'numeric',month:'numeric',day:'numeric',timeZone}).formatToParts(value);
  const field=type=>Number(parts.find(part=>part.type===type).value);
  return Date.UTC(field('year'),field('month')-1,field('day'))/86400000;
}

// Display only: never use friendly text as a wire value or scheduling input.
export function friendlyDateTime(value,locale=undefined,timeZone=undefined,now=new Date()){
  return formatDisplay(new Date(value),locale,timeZone,calendarDay(now,timeZone));
}

function formatDisplay(date,locale,timeZone,today){
  const day=recentDays.get(today-calendarDay(date,timeZone));
  const time={hour:'numeric',minute:'2-digit',timeZone};
  if(day)return day+', '+new Intl.DateTimeFormat(locale,time).format(date);
  return fullDateTime(date,locale,timeZone);
}

export function fullDateTime(value,locale=undefined,timeZone=undefined){
  return new Intl.DateTimeFormat(locale,{year:'numeric',month:'long',day:'numeric',hour:'numeric',minute:'2-digit',timeZone}).format(new Date(value));
}

export function friendlyDate(value,locale=undefined){
  if(typeof value!=='string'||Number.isNaN(Date.parse(value)))return 'date unavailable';
  return new Intl.DateTimeFormat(locale,{year:'numeric',month:'long',day:'numeric'}).format(new Date(value));
}

// A schedule's local fields belong to its declared zone, not this browser's zone.
export function friendlyScheduleTime(local,locale=undefined,zone=undefined,now=new Date()){
  return formatDisplay(new Date(local+'Z'),locale,'UTC',calendarDay(now,zone));
}
