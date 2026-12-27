import { useId } from 'react';
import { computeCircleLayout, type Point2D } from './graphLayouts';

export interface GraphNodeStyle {
  label?: string;
  sublabel?: string;
  outerLabel?: string;
  radius?: number;
  fill?: string;
  textColor?: string;
  stroke?: string;
  dimmed?: boolean;
}

export interface GraphEdgeStyle {
  from: string;
  to: string;
  label?: string;
  color?: string;
  dashed?: boolean;
  dimmed?: boolean;
  controlPoint?: Point2D;
}

interface DirectedGraphSvgProps {
  nodes: string[];
  edges: Array<[string, string] | GraphEdgeStyle>;
  positions?: Record<string, Point2D>;
  edgeCurves?: Record<string, Point2D>;
  width?: number;
  height?: number;
  defaultRadius?: number;
  defaultNodeFill?: string;
  defaultEdgeColor?: string;
  nodeStyles?: Record<string, GraphNodeStyle>;
  selectedNode?: string | null;
  onSelectNode?: (node: string) => void;
  highlightMode?: 'inout' | 'none';
  ariaLabel: string;
  className?: string;
  showEdgeSharesForSelected?: boolean;
}

export function DirectedGraphSvg({
  nodes,
  edges,
  positions,
  edgeCurves,
  width = 480,
  height = 310,
  defaultRadius = 22,
  defaultNodeFill = '#1D4ED8',
  defaultEdgeColor = '#334155',
  nodeStyles = {},
  selectedNode = null,
  onSelectNode,
  highlightMode = 'inout',
  ariaLabel,
  className = 'w-full h-auto rounded-lg border border-slate-200 bg-slate-50/70',
  showEdgeSharesForSelected = false,
}: DirectedGraphSvgProps) {
  const uid = useId().replace(/:/g, '');
  const resolvedPositions = positions ?? computeCircleLayout(nodes, width, height);

  const normalizedEdges: GraphEdgeStyle[] = edges.map((e) =>
    Array.isArray(e) ? { from: e[0], to: e[1] } : e
  );

  // Count out-degrees for optional share labels (1/d_out)
  const outCounts: Record<string, number> = {};
  for (const edge of normalizedEdges) {
    outCounts[edge.from] = (outCounts[edge.from] || 0) + 1;
  }

  // Detect bidirectional pairs so arrows curve neatly apart instead of colliding
  const edgeSet = new Set(normalizedEdges.map((e) => `${e.from}->${e.to}`));

  // Collect all unique marker colors we need
  const markerColors = new Map<string, string>();
  const getMarkerId = (color: string): string => {
    const key = color.toLowerCase();
    const existing = markerColors.get(key);
    if (existing) return existing;
    const id = `arrow-${uid}-${markerColors.size}`;
    markerColors.set(key, id);
    return id;
  };

  // Pre-compute visual attributes for every edge
  const renderedEdges = normalizedEdges
    .map((edge) => {
      const p1 = resolvedPositions[edge.from];
      const p2 = resolvedPositions[edge.to];
      if (!p1 || !p2) return null;

      const r1 = nodeStyles[edge.from]?.radius ?? defaultRadius;
      const r2 = nodeStyles[edge.to]?.radius ?? defaultRadius;
      const key = `${edge.from}->${edge.to}`;
      const isReverse = edgeSet.has(`${edge.to}->${edge.from}`);
      const customCtrl = edge.controlPoint ?? edgeCurves?.[key];

      const isIncoming = Boolean(selectedNode && highlightMode === 'inout' && edge.to === selectedNode);
      const isOutgoing = Boolean(selectedNode && highlightMode === 'inout' && edge.from === selectedNode);
      const isConnected = isIncoming || isOutgoing;

      let strokeColor = edge.color ?? defaultEdgeColor;
      let strokeWidth = 1.9;
      let opacity = edge.dimmed ? 0.2 : 0.88;

      if (selectedNode && highlightMode === 'inout') {
        if (isIncoming) {
          strokeColor = '#0F766E';
          strokeWidth = 2.6;
          opacity = 1;
        } else if (isOutgoing) {
          strokeColor = '#D97706';
          strokeWidth = 2.6;
          opacity = 1;
        } else {
          opacity = 0.22;
        }
      }

      const markerId = getMarkerId(strokeColor);

      let pathD = '';
      let labelX = (p1.x + p2.x) / 2;
      let labelY = (p1.y + p2.y) / 2;

      if (customCtrl || isReverse) {
        let ctrl: Point2D;
        if (customCtrl) {
          ctrl = customCtrl;
        } else {
          const dx = p2.x - p1.x;
          const dy = p2.y - p1.y;
          const dist = Math.hypot(dx, dy) || 1;
          // Offset perpendicular to edge direction
          const offset = Math.min(34, Math.max(18, dist * 0.14));
          ctrl = {
            x: (p1.x + p2.x) / 2 - (dy / dist) * offset,
            y: (p1.y + p2.y) / 2 + (dx / dist) * offset,
          };
        }

        const startDx = ctrl.x - p1.x;
        const startDy = ctrl.y - p1.y;
        const startDist = Math.hypot(startDx, startDy) || 1;
        const sx = p1.x + (startDx / startDist) * (r1 + 1);
        const sy = p1.y + (startDy / startDist) * (r1 + 1);

        const endDx = p2.x - ctrl.x;
        const endDy = p2.y - ctrl.y;
        const endDist = Math.hypot(endDx, endDy) || 1;
        const ex = p2.x - (endDx / endDist) * (r2 + 6);
        const ey = p2.y - (endDy / endDist) * (r2 + 6);

        pathD = `M ${sx.toFixed(1)} ${sy.toFixed(1)} Q ${ctrl.x.toFixed(1)} ${ctrl.y.toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}`;
        // Quadratic Bezier midpoint at t = 0.5
        labelX = 0.25 * sx + 0.5 * ctrl.x + 0.25 * ex;
        labelY = 0.25 * sy + 0.5 * ctrl.y + 0.25 * ey;
      } else {
        const dx = p2.x - p1.x;
        const dy = p2.y - p1.y;
        const dist = Math.hypot(dx, dy) || 1;
        const sx = p1.x + (dx / dist) * (r1 + 1);
        const sy = p1.y + (dy / dist) * (r1 + 1);
        const ex = p2.x - (dx / dist) * (r2 + 6);
        const ey = p2.y - (dy / dist) * (r2 + 6);

        pathD = `M ${sx.toFixed(1)} ${sy.toFixed(1)} L ${ex.toFixed(1)} ${ey.toFixed(1)}`;
        labelX = (sx + ex) / 2;
        labelY = (sy + ey) / 2;
      }

      let edgeLabel = edge.label;
      if (!edgeLabel && showEdgeSharesForSelected && isConnected) {
        const dOut = outCounts[edge.from] || 1;
        edgeLabel = dOut === 1 ? '1' : `1/${dOut}`;
      }

      return {
        key,
        pathD,
        strokeColor,
        strokeWidth,
        opacity,
        dashed: edge.dashed,
        markerId,
        edgeLabel,
        labelX,
        labelY,
        isConnected,
      };
    })
    .filter((item): item is NonNullable<typeof item> => item !== null);

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className={className}
      role="img"
      aria-label={ariaLabel}
    >
      <defs>
        {Array.from(markerColors.entries()).map(([color, id]) => (
          <marker
            key={id}
            id={id}
            viewBox="0 0 10 10"
            refX="7"
            refY="5"
            markerWidth="6.5"
            markerHeight="6.5"
            orient="auto-start-reverse"
          >
            <path d="M 0 1.2 L 8.5 5 L 0 8.8 z" fill={color} />
          </marker>
        ))}
      </defs>

      {/* Draw edges first (unhighlighted before highlighted) */}
      {renderedEdges
        .slice()
        .sort((a, b) => Number(a.isConnected) - Number(b.isConnected))
        .map((edge) => (
          <g key={edge.key} opacity={edge.opacity}>
            <path
              d={edge.pathD}
              fill="none"
              stroke={edge.strokeColor}
              strokeWidth={edge.strokeWidth}
              strokeDasharray={edge.dashed ? '6 4' : undefined}
              markerEnd={`url(#${edge.markerId})`}
            />
            {edge.edgeLabel && (
              <g>
                <rect
                  x={edge.labelX - (edge.edgeLabel.length * 3.8 + 5)}
                  y={edge.labelY - 10}
                  width={edge.edgeLabel.length * 7.6 + 10}
                  height={18}
                  rx={4}
                  fill="#FFFFFF"
                  stroke="#E2E8F0"
                  strokeWidth={1}
                />
                <text
                  x={edge.labelX}
                  y={edge.labelY + 3}
                  textAnchor="middle"
                  fontSize="11"
                  fontWeight="600"
                  fontFamily="JetBrains Mono, monospace"
                  fill={edge.strokeColor}
                >
                  {edge.edgeLabel}
                </text>
              </g>
            )}
          </g>
        ))}

      {/* Draw nodes */}
      {nodes.map((node) => {
        const pos = resolvedPositions[node];
        if (!pos) return null;
        const st = nodeStyles[node] || {};
        const r = st.radius ?? defaultRadius;
        const fill = st.fill ?? defaultNodeFill;
        const textColor = st.textColor ?? '#FFFFFF';
        const isSelected = selectedNode === node;
        const label = st.label !== undefined ? st.label : node;
        const hasSublabel = Boolean(st.sublabel);
        const fontSize = r < 16 ? 10 : label.length > 5 ? 10 : r >= 30 ? 13 : 12;

        const handleKeyDown = (e: React.KeyboardEvent) => {
          if (onSelectNode && (e.key === 'Enter' || e.key === ' ')) {
            e.preventDefault();
            onSelectNode(node);
          }
        };

        return (
          <g
            key={node}
            opacity={st.dimmed ? 0.35 : 1}
            onClick={onSelectNode ? () => onSelectNode(node) : undefined}
            onKeyDown={onSelectNode ? handleKeyDown : undefined}
            role={onSelectNode ? 'button' : undefined}
            tabIndex={onSelectNode ? 0 : undefined}
            aria-label={onSelectNode ? `Inspect page ${node}` : undefined}
            className={onSelectNode ? 'cursor-pointer focus:outline-none' : undefined}
          >
            {isSelected && (
              <circle
                cx={pos.x}
                cy={pos.y}
                r={r + 5}
                fill="none"
                stroke="#0F172A"
                strokeWidth={2.2}
                strokeDasharray="4 3"
              />
            )}
            <circle
              cx={pos.x}
              cy={pos.y}
              r={r}
              fill={fill}
              stroke={st.stroke ?? '#FFFFFF'}
              strokeWidth={2.5}
            />
            {label && (
              <text
                x={pos.x}
                y={hasSublabel ? pos.y - 3 : pos.y + 4}
                textAnchor="middle"
                fontSize={fontSize}
                fontWeight="700"
                fontFamily="Plus Jakarta Sans, sans-serif"
                fill={textColor}
              >
                {label}
              </text>
            )}
            {st.sublabel && (
              <text
                x={pos.x}
                y={label ? pos.y + 12 : pos.y + 4}
                textAnchor="middle"
                fontSize={r < 17 ? 9.5 : 10.5}
                fontWeight="600"
                fontFamily="JetBrains Mono, monospace"
                fill={textColor}
              >
                {st.sublabel}
              </text>
            )}
            {st.outerLabel && (
              <text
                x={pos.x}
                y={pos.y + r + 15}
                textAnchor="middle"
                fontSize="11"
                fontWeight="600"
                fontFamily="JetBrains Mono, monospace"
                fill="#0F172A"
              >
                {st.outerLabel}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
