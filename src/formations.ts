export const formationRoles = {
  "3-1-4-2": [
    "DC DC",
    "MI MC MC MD",
    "MCD",
    "DFC DFC DFC",
    "POR"
  ],
  "3-4-1-2": [
    "DC DC",
    "MCO",
    "MI MC MC MD",
    "DFC DFC DFC",
    "POR"
  ],
  "3-4-2-1": [
    "DC",
    "MCO MCO",
    "MI MC MC MD",
    "DFC DFC DFC",
    "POR"
  ],
  "3-4-3": [
    "EI DC ED",
    "MI MC MC MD",
    "DFC DFC DFC",
    "POR"
  ],
  "3-5-2": [
    "DC DC",
    "MCO",
    "MI MCD MCD MD",
    "DFC DFC DFC",
    "POR"
  ],
  "4-1-2-1-2": [
    "DC DC",
    "MCO",
    "MI MD",
    "MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-1-2-1-2 (2)": [
    "DC DC",
    "MCO",
    "MC MC",
    "MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-1-3-2": [
    "DC DC",
    "MI MC MD",
    "MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-1-4-1": [
    "DC",
    "MI MC MC MD",
    "MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-2-1-3": [
    "EI DC ED",
    "MCO",
    "MCD MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-2-2-2": [
    "DC DC",
    "MCO MCO",
    "MCD MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-2-3-1": [
    "DC",
    "MCO MCO MCO",
    "MCD MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-2-3-1 (2)": [
    "DC",
    "MI MCO MD",
    "MCD MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-2-4": [
    "EI DC DC ED",
    "MC MC",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-3-1-2": [
    "DC DC",
    "MCO",
    "MC MC MC",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-3-2-1": [
    "DC",
    "MCO MCO",
    "MC MC MC",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-3-3": [
    "EI DC ED",
    "MC MC MC",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-3-3 (2)": [
    "EI DC ED",
    "MC MC",
    "MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-3-3 (3)": [
    "EI DC ED",
    "MC",
    "MCD MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-3-3 (4)": [
    "EI DC ED",
    "MCO",
    "MC MC",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-3-3 (5)": [
    "EI SD ED",
    "MC MC",
    "MCD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-4-1-1": [
    "DC",
    "SD",
    "MI MC MC MD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-4-1-1 (2)": [
    "DC",
    "MCO",
    "MI MC MC MD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-4-2": [
    "DC DC",
    "MI MC MC MD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-4-2 (2)": [
    "DC DC",
    "MI MCD MCD MD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-5-1": [
    "DC",
    "MCO MCO",
    "MI MC MD",
    "LI DFC DFC LD",
    "POR"
  ],
  "4-5-1 (2)": [
    "DC",
    "MI MC MC MC MD",
    "LI DFC DFC LD",
    "POR"
  ],
  "5-1-2-2": [
    "DC DC",
    "MC MC",
    "MCD",
    "CAI DFC DFC DFC CAD",
    "POR"
  ],
  "5-2-1-2": [
    "DC DC",
    "MCO",
    "MC MC",
    "CAI DFC DFC DFC CAD",
    "POR"
  ],
  "5-2-2-1": [
    "DC",
    "MCO MCO",
    "MC MC",
    "CAI DFC DFC DFC CAD",
    "POR"
  ],
  "5-2-3": [
    "EI DC ED",
    "MC MC",
    "CAI DFC DFC DFC CAD",
    "POR"
  ],
  "5-3-2": [
    "DC DC",
    "MC MC MC",
    "CAI DFC DFC DFC CAD",
    "POR"
  ],
  "5-4-1": [
    "DC",
    "MI MC MC MD",
    "CAI DFC DFC DFC CAD",
    "POR"
  ]
} as const;
export type Formation = keyof typeof formationRoles;
export const formationNames=Object.keys(formationRoles) as Formation[];
export const formationRows=(name:Formation)=>formationRoles[name].map(row=>row.split(' '));
