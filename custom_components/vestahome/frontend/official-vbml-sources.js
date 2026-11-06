// Presentation samples copied from WPF OfficialVbmlTemplateCatalog.cs, 2026-11-05.
// Existing reviewed VBML examples only; no new native mapping or compiler logic.
export const OFFICIAL_VBML_SOURCES = [
  {
    "name": "default",
    "source": "{\n  \"components\": [\n    {\n      \"style\": {\n        \"justify\": \"center\",\n        \"align\": \"center\",\n        \"width\": 22,\n        \"height\": 6\n      },\n      \"template\": \"Vestaboard Markup Language\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "plainText",
    "source": "{\n  \"components\": [\n    {\n      \"template\": \"Hello World!\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "centered",
    "source": "{\n  \"components\": [\n    {\n      \"style\": {\n        \"justify\": \"center\",\n        \"align\": \"center\"\n      },\n      \"template\": \"Hello World!\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "newLine",
    "source": "{\n  \"components\": [\n    {\n      \"style\": {\n        \"justify\": \"center\",\n        \"align\": \"center\"\n      },\n      \"template\": \"Hello\\nWorld!\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "characterCodes",
    "source": "{\n  \"components\": [\n    {\n      \"template\": \"{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}{63}\\n{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}{64}\\n{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}{65}\\n{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}{66}\\n{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}{67}\\n{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}{68}\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "characterCodesWithCharacters",
    "source": "{\n  \"components\": [\n    {\n      \"template\": \"{63} First\\n{64} Second\\n{65} Third\\n{66} Fourth\\n{67} Fifth\\n{68} Sixth\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "dynamicProps",
    "source": "{\n  \"props\": {\n    \"hours\": \"07\",\n    \"minutes\": \"35\"\n  },\n  \"components\": [\n    {\n      \"style\": {\n        \"justify\": \"center\",\n        \"align\": \"center\"\n      },\n      \"template\": \"{{hours}}:{{minutes}}\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "dynamicPropsWithCharacterCodes",
    "source": "{\n  \"props\": {\n    \"hours\": \"{36}{33}\",\n    \"minutes\": \"{29}{31}\"\n  },\n  \"components\": [\n    {\n      \"style\": {\n        \"justify\": \"center\",\n        \"align\": \"center\"\n      },\n      \"template\": \"{{hours}}:{{minutes}}\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "multipleComponents",
    "source": "{\n  \"props\": {\n    \"hours\": \"{36}{33}\",\n    \"minutes\": \"{29}{31}\",\n    \"quote\": \"The world is too much with us\",\n    \"author\": \"William Wordsworth\"\n  },\n  \"components\": [\n    {\n      \"style\": {\n        \"justify\": \"center\",\n        \"align\": \"center\",\n        \"height\": 3,\n        \"width\": 22\n      },\n      \"template\": \"{{hours}}:{{minutes}}\"\n    },\n    {\n      \"style\": {\n        \"justify\": \"center\",\n        \"align\": \"center\",\n        \"height\": 3,\n        \"width\": 22\n      },\n      \"template\": \"{{quote}} - {{author}}\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "rawCharactersArray",
    "source": "{\n  \"components\": [\n    {\n      \"rawCharacters\": [\n        [\n          68,\n          68,\n          68,\n          68,\n          68,\n          69,\n          69,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68\n        ],\n        [\n          68,\n          68,\n          68,\n          68,\n          69,\n          69,\n          69,\n          69,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          65,\n          65,\n          65,\n          65,\n          68,\n          68\n        ],\n        [\n          63,\n          63,\n          63,\n          69,\n          66,\n          69,\n          66,\n          69,\n          69,\n          63,\n          63,\n          63,\n          63,\n          63,\n          63,\n          65,\n          65,\n          65,\n          65,\n          65,\n          65,\n          63\n        ],\n        [\n          63,\n          63,\n          66,\n          66,\n          66,\n          69,\n          66,\n          66,\n          66,\n          66,\n          63,\n          63,\n          63,\n          63,\n          63,\n          65,\n          65,\n          65,\n          65,\n          65,\n          65,\n          63\n        ],\n        [\n          64,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          64,\n          64,\n          64,\n          64,\n          64,\n          65,\n          65,\n          65,\n          65,\n          64,\n          64\n        ],\n        [\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          64,\n          64,\n          64,\n          64,\n          64,\n          64,\n          64,\n          64,\n          64,\n          64\n        ]\n      ]\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "absolutePositionComponents",
    "source": "{\n  \"props\": {\n    \"time\": \"7:00 PM\"\n  },\n  \"components\": [\n    {\n      \"style\": {\n        \"width\": 7,\n        \"height\": 1,\n        \"justify\": \"center\",\n        \"absolutePosition\": {\n          \"x\": 11,\n          \"y\": 0\n        }\n      },\n      \"template\": \"{{time}}\"\n    },\n    {\n      \"style\": {\n        \"width\": 13,\n        \"height\": 1,\n        \"justify\": \"center\",\n        \"absolutePosition\": {\n          \"x\": 0,\n          \"y\": 5\n        }\n      },\n      \"template\": \"Mountain Time\"\n    },\n    {\n      \"rawCharacters\": [\n        [\n          68,\n          68,\n          68,\n          68,\n          68,\n          69,\n          69,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68\n        ],\n        [\n          68,\n          68,\n          68,\n          68,\n          69,\n          69,\n          69,\n          69,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          68,\n          65,\n          65,\n          65,\n          65,\n          68,\n          68\n        ],\n        [\n          63,\n          63,\n          63,\n          69,\n          66,\n          69,\n          66,\n          69,\n          69,\n          63,\n          63,\n          63,\n          63,\n          63,\n          63,\n          65,\n          65,\n          65,\n          65,\n          65,\n          65,\n          63\n        ],\n        [\n          63,\n          63,\n          66,\n          66,\n          66,\n          69,\n          66,\n          66,\n          66,\n          66,\n          63,\n          63,\n          63,\n          63,\n          63,\n          65,\n          65,\n          65,\n          65,\n          65,\n          65,\n          63\n        ],\n        [\n          64,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          64,\n          64,\n          64,\n          64,\n          64,\n          65,\n          65,\n          65,\n          65,\n          64,\n          64\n        ],\n        [\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          66,\n          64,\n          64,\n          64,\n          64,\n          64,\n          64,\n          64,\n          64,\n          64,\n          64\n        ]\n      ]\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "complexMultipleComponents",
    "source": "{\n  \"components\": [\n    {\n      \"style\": {\n        \"justify\": \"left\",\n        \"align\": \"top\",\n        \"height\": 1,\n        \"width\": 2\n      },\n      \"template\": \"{67}{63}\"\n    },\n    {\n      \"style\": {\n        \"justify\": \"center\",\n        \"align\": \"top\",\n        \"height\": 1,\n        \"width\": 18\n      },\n      \"template\": \"Chewbacca\"\n    },\n    {\n      \"style\": {\n        \"justify\": \"left\",\n        \"align\": \"top\",\n        \"height\": 1,\n        \"width\": 2\n      },\n      \"template\": \"{67}{63}\"\n    },\n    {\n      \"style\": {\n        \"justify\": \"left\",\n        \"align\": \"top\",\n        \"height\": 1,\n        \"width\": 22\n      },\n      \"template\": \"\"\n    },\n    {\n      \"style\": {\n        \"justify\": \"left\",\n        \"align\": \"top\",\n        \"height\": 4,\n        \"width\": 22\n      },\n      \"template\": \"A legendary Wookiee warrior and Han Solo's longtime co-pilot.\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "complexLayoutFaqs",
    "source": "{\n  \"components\": [\n    {\n      \"style\": {\n        \"justify\": \"left\",\n        \"align\": \"top\",\n        \"height\": 1,\n        \"width\": 2\n      },\n      \"template\": \"{63}{65}\"\n    },\n    {\n      \"style\": {\n        \"justify\": \"center\",\n        \"align\": \"top\",\n        \"height\": 1,\n        \"width\": 18\n      },\n      \"template\": \"Chewbacca\"\n    },\n    {\n      \"style\": {\n        \"justify\": \"left\",\n        \"align\": \"top\",\n        \"height\": 1,\n        \"width\": 2\n      },\n      \"template\": \"{63}{65}\"\n    },\n    {\n      \"style\": {\n        \"justify\": \"left\",\n        \"align\": \"top\",\n        \"height\": 1,\n        \"width\": 22\n      },\n      \"template\": \"\"\n    },\n    {\n      \"style\": {\n        \"justify\": \"right\",\n        \"align\": \"top\",\n        \"height\": 4,\n        \"width\": 9\n      },\n      \"template\": \"Species: \\nHeight: \\nSkills: \\nWeapon: \"\n    },\n    {\n      \"style\": {\n        \"justify\": \"left\",\n        \"align\": \"top\",\n        \"height\": 4,\n        \"width\": 13\n      },\n      \"template\": \"Wookie\\n8 ft\\nCo-Pilot\\nBowcaster\"\n    }\n  ]\n}",
    "supported": true
  },
  {
    "name": "vestaboardNote",
    "source": "{\n  \"style\": {\n    \"height\": 3,\n    \"width\": 15\n  },\n  \"components\": [\n    {\n      \"style\": {\n        \"justify\": \"center\",\n        \"align\": \"center\"\n      },\n      \"template\": \"I ❤️VBML\"\n    }\n  ]\n}",
    "supported": false
  }
];
