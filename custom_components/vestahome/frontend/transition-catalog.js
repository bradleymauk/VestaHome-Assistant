// Generated from the authenticated shared transition catalog; do not edit.
export const TRANSITIONS=Object.freeze([
  {
    "value": "",
    "name": "Classic",
    "description": "Clear all at once, then build the new characters."
  },
  {
    "value": "column",
    "name": "Wave",
    "description": "Smooth left-to-right, one step at a time."
  },
  {
    "value": "reverse-column",
    "name": "Drift",
    "description": "Smooth right-to-left, one step at a time."
  },
  {
    "value": "edges-to-center",
    "name": "Curtain",
    "description": "Smooth outside-in as columns meet at the center."
  },
  {
    "value": "row",
    "name": "Rows",
    "description": "Reveal the message one row step at a time."
  },
  {
    "value": "diagonal",
    "name": "Diagonal",
    "description": "Reveal the message diagonally."
  },
  {
    "value": "random",
    "name": "Random",
    "description": "Reveal bits in a randomized order."
  }
].map(choice=>Object.freeze(choice)));
