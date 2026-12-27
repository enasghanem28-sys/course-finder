export interface Point2D {
  x: number;
  y: number;
}

export interface PresetLayout {
  width: number;
  height: number;
  positions: Record<string, Point2D>;
  edgeCurves?: Record<string, Point2D>;
}

export const PRESET_LAYOUTS: Record<string, PresetLayout> = {
  // Slide 2: P1, P2 top; P3 center; P4, P5 bottom
  slide2_web: {
    width: 480,
    height: 300,
    positions: {
      P1: { x: 100, y: 78 },
      P2: { x: 375, y: 72 },
      P3: { x: 240, y: 155 },
      P4: { x: 92, y: 235 },
      P5: { x: 388, y: 222 },
    },
  },
  // Slide 4: p -> q
  slide4_vote: {
    width: 340,
    height: 120,
    positions: {
      p: { x: 75, y: 60 },
      q: { x: 265, y: 60 },
    },
  },
  // Slide 7: Authority A in center, 5 surrounding nodes
  slide7_authority: {
    width: 400,
    height: 230,
    positions: {
      A: { x: 200, y: 115 },
      P1: { x: 64, y: 52 },
      P2: { x: 64, y: 115 },
      P3: { x: 64, y: 178 },
      P4: { x: 336, y: 62 },
      P5: { x: 336, y: 168 },
    },
  },
  // Slide 7: Hub H in center, 5 surrounding nodes
  slide7_hub: {
    width: 400,
    height: 230,
    positions: {
      H: { x: 200, y: 115 },
      P1: { x: 64, y: 52 },
      P2: { x: 64, y: 115 },
      P3: { x: 64, y: 178 },
      P4: { x: 336, y: 62 },
      P5: { x: 336, y: 168 },
    },
  },
  // Slide 8: 4 Hubs on left, 4 Authorities on right
  slide8_bipartite: {
    width: 480,
    height: 300,
    positions: {
      H1: { x: 110, y: 52 },
      H2: { x: 110, y: 118 },
      H3: { x: 110, y: 184 },
      H4: { x: 110, y: 250 },
      A1: { x: 370, y: 52 },
      A2: { x: 370, y: 118 },
      A3: { x: 370, y: 184 },
      A4: { x: 370, y: 250 },
    },
  },
  // Slide 16: Bubble PageRank example (11 nodes)
  slide16_example: {
    width: 560,
    height: 340,
    positions: {
      A: { x: 84, y: 112 },
      B: { x: 214, y: 120 },
      C: { x: 404, y: 116 },
      D: { x: 86, y: 206 },
      E: { x: 286, y: 222 },
      F: { x: 410, y: 202 },
      U1: { x: 108, y: 294 },
      U2: { x: 166, y: 308 },
      U3: { x: 230, y: 312 },
      U4: { x: 356, y: 294 },
      U5: { x: 392, y: 262 },
    },
  },
  // Slides 18–19: 5-page pentagon (v2 top, v1 left, v3 right, v5 bottom-left, v4 bottom-right)
  five_page: {
    width: 480,
    height: 340,
    positions: {
      v2: { x: 240, y: 66 },
      v1: { x: 96, y: 162 },
      v3: { x: 384, y: 162 },
      v5: { x: 140, y: 280 },
      v4: { x: 340, y: 280 },
    },
  },
  // Slides 20–22: 8-page hierarchy with clean curved return links to A
  eight_page: {
    width: 520,
    height: 330,
    positions: {
      A: { x: 290, y: 52 },
      B: { x: 175, y: 132 },
      C: { x: 390, y: 132 },
      D: { x: 92, y: 214 },
      E: { x: 256, y: 214 },
      F: { x: 374, y: 214 },
      G: { x: 468, y: 214 },
      H: { x: 175, y: 286 },
    },
    edgeCurves: {
      'D->A': { x: 86, y: 68 },
      'G->A': { x: 462, y: 74 },
      'H->A': { x: 326, y: 266 },
    },
  },
  // Slide 23: 4-page assignment in a clean square (0 top-left, 1 top-right, 3 bottom-left, 2 bottom-right)
  assignment: {
    width: 440,
    height: 300,
    positions: {
      '0': { x: 118, y: 78 },
      '1': { x: 322, y: 78 },
      '3': { x: 118, y: 222 },
      '2': { x: 322, y: 222 },
    },
  },
};

export function computeCircleLayout(nodes: string[], width = 460, height = 310): Record<string, Point2D> {
  const cx = width / 2;
  const cy = height / 2;
  const radius = Math.min(width, height) * 0.36;
  const positions: Record<string, Point2D> = {};

  if (nodes.length === 1) {
    positions[nodes[0]] = { x: cx, y: cy };
    return positions;
  }

  nodes.forEach((node, idx) => {
    const angle = -Math.PI / 2 + (2 * Math.PI * idx) / nodes.length;
    positions[node] = {
      x: cx + radius * Math.cos(angle),
      y: cy + radius * Math.sin(angle),
    };
  });
  return positions;
}

export function computeStarLayout(center: string, outer: string[], width = 420, height = 300): Record<string, Point2D> {
  const cx = width / 2;
  const cy = height / 2;
  const radius = Math.min(width, height) * 0.37;
  const positions: Record<string, Point2D> = {
    [center]: { x: cx, y: cy },
  };
  outer.forEach((node, idx) => {
    const angle = -Math.PI / 2 + (2 * Math.PI * idx) / Math.max(outer.length, 1);
    positions[node] = {
      x: cx + radius * Math.cos(angle),
      y: cy + radius * Math.sin(angle),
    };
  });
  return positions;
}
