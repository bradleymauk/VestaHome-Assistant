// Public identity projection of the admitted graphic-catalog-v1.json assets.
// Tested against the packaged catalog. This identifies a bundled mark only;
// it never grants source access, author attribution or publishing permission.
const identities = [
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0001",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0002",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0003",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0004",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0005",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0006",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0007",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0008",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0009",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b000a",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b000b",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b000c",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b000d",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b000e",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b000f",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0010",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0011",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0012",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0013",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0014",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0015",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0016",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0017",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0018",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b0019",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b001a",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b001b",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b001c",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b001d",
  "b34fa6e0-4d76-4fcb-9f82-51dad74b001e"
];
const bundled=new Set(identities);
export function isBundledSource(identity){return bundled.has(identity);}
