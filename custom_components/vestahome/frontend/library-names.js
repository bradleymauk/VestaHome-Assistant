// Shared frontend consumer of the authenticated naming metadata; the backend is
// still authoritative. No locale-dependent comparison or ASCII-only trimming.
function fail(code) {const error=new Error(code);error.code=code;throw error;}
export function categoryNameConflict(names,value,existing){
  if(!existing.length||!value)return false;
  try{const key=names.key(value);return existing.some(name=>names.key(name)===key);}
  catch(error){if(error.code==='invalid_library_name')return false;throw error;}
}
export class LibraryNames {
  constructor(rules) {this.rules=rules;this.spaces=new Set(rules.trimCodePoints);this.upper=new Map(rules.ordinalUpperPairs);}
  normalize(value) {
    if(typeof value!=='string')fail('invalid_library_name');
    const chars=[...value];while(chars.length&&this.spaces.has(chars[0].codePointAt(0)))chars.shift();while(chars.length&&this.spaces.has(chars.at(-1).codePointAt(0)))chars.pop();
    const name=chars.join('');
    if(!name.length||name.length>this.rules.maximumUtf16Units||chars.some(char=>{const point=char.codePointAt(0);return point>=0xd800&&point<=0xdfff;}))fail('invalid_library_name');
    return name;
  }
  key(value) {return [...this.normalize(value)].map(char=>String.fromCodePoint(this.upper.get(char.codePointAt(0))??char.codePointAt(0))).join('');}
  restored(value,occupied) {
    const name=this.normalize(value);if(!occupied.has(this.key(name)))return name;
    for(let count=1;count<=occupied.size+1;count++) {
      const suffix=` (restored ${count})`;let base='';for(const char of name){if(base.length+char.length+suffix.length>this.rules.maximumUtf16Units)break;base+=char;}
      const candidate=base+suffix;if(!occupied.has(this.key(candidate)))return candidate;
    }
    fail('invalid_library_name');
  }
}
