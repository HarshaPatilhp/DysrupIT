import React, { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ExternalLink, ZoomIn, ZoomOut, RotateCcw } from 'lucide-react'
import type { CandidateRelationshipOut, GraphEdgeOut, GraphNodeOut, RelationshipGraphOut } from '../../types'
import { Badge } from '../common/Badge'

const NODE_COLORS: Record<string, string> = {
  Investigation: '#0284c7',
  Evidence: '#10b981',
  OSINTFinding: '#f59e0b',
  Entity: '#8b5cf6',
}

export function RelationshipGraphPanel({
  graph,
  relationships,
}: {
  graph: RelationshipGraphOut | null
  relationships: CandidateRelationshipOut[]
}) {
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [dragging, setDragging] = useState<{ x: number; y: number } | null>(null)
  const [edgeFilter, setEdgeFilter] = useState<string>('ALL')
  const [selectedNode, setSelectedNode] = useState<GraphNodeOut | null>(null)
  const [selectedRel, setSelectedRel] = useState<CandidateRelationshipOut | null>(null)

  const filteredEdges = useMemo(() => {
    if (!graph) return []
    if (edgeFilter === 'ALL') return graph.edges
    if (edgeFilter === 'CANDIDATE_ONLY') {
      return graph.edges.filter((e) => Boolean(e.relationship_id) || e.edge_type === 'ANALYST_LINK')
    }
    return graph.edges.filter((e) => e.edge_type === edgeFilter)
  }, [graph, edgeFilter])

  const positions = useMemo(() => {
    const map: Record<string, { x: number; y: number }> = {}
    if (!graph) return map
    const cx = 420
    const cy = 240
    const byType: Record<string, GraphNodeOut[]> = {}
    graph.nodes.forEach((n) => {
      byType[n.node_type] = byType[n.node_type] || []
      byType[n.node_type].push(n)
    })

    const invList = byType.Investigation || []
    invList.forEach((n) => {
      map[n.id] = { x: cx, y: cy }
    })

    const placeArc = (list: GraphNodeOut[], radius: number, startAngle: number, endAngle: number) => {
      if (list.length === 0) return
      list.forEach((n, idx) => {
        const t = list.length === 1 ? 0.5 : idx / (list.length - 1)
        const angle = startAngle + t * (endAngle - startAngle)
        map[n.id] = {
          x: cx + Math.cos(angle) * radius,
          y: cy + Math.sin(angle) * radius,
        }
      })
    }

    placeArc(byType.Evidence || [], 145, Math.PI * 0.65, Math.PI * 1.35)
    placeArc(byType.OSINTFinding || [], 145, -Math.PI * 0.35, Math.PI * 0.35)
    placeArc(byType.Entity || [], 225, -Math.PI * 0.9, Math.PI * 0.9)
    return map
  }, [graph])

  if (!graph || graph.nodes.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-xs text-slate-500">
        No graph nodes available yet. Run TOI Intelligence Correlation to populate entities and candidate relationships.
      </div>
    )
  }

  const handleEdgeClick = (edge: GraphEdgeOut) => {
    setSelectedNode(null)
    if (edge.relationship_id) {
      const found = relationships.find((r) => r.id === edge.relationship_id) || null
      setSelectedRel(found)
    } else {
      setSelectedRel(null)
    }
  }

  return (
    <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
      <div className="xl:col-span-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden flex flex-col">
        <div className="px-4 py-2.5 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs">
            <span className="font-semibold">NetworkX Relationship Graph</span>
            <span className="text-slate-500">
              ({graph.stats.node_count} nodes, {graph.stats.edge_count} edges)
            </span>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={edgeFilter}
              onChange={(e) => setEdgeFilter(e.target.value)}
              className="px-2 py-1 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
            >
              <option value="ALL">All Edges</option>
              <option value="CANDIDATE_ONLY">Candidate &amp; Analyst Leads Only</option>
              <option value="MENTIONS_ENTITY">Entity Occurrences</option>
              <option value="HAS_EVIDENCE">Case Evidence</option>
              <option value="HAS_OSINT">Case OSINT</option>
            </select>
            <button
              onClick={() => setZoom((z) => Math.min(2.2, z + 0.2))}
              className="p-1 rounded border border-slate-300 dark:border-slate-700"
              title="Zoom In"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={() => setZoom((z) => Math.max(0.5, z - 0.2))}
              className="p-1 rounded border border-slate-300 dark:border-slate-700"
              title="Zoom Out"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={() => {
                setZoom(1)
                setPan({ x: 0, y: 0 })
              }}
              className="p-1 rounded border border-slate-300 dark:border-slate-700"
              title="Reset View"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div
          className="h-[480px] bg-slate-50 dark:bg-slate-950 relative cursor-grab active:cursor-grabbing select-none"
          onMouseDown={(e) => setDragging({ x: e.clientX - pan.x, y: e.clientY - pan.y })}
          onMouseMove={(e) => {
            if (dragging) setPan({ x: e.clientX - dragging.x, y: e.clientY - dragging.y })
          }}
          onMouseUp={() => setDragging(null)}
          onMouseLeave={() => setDragging(null)}
        >
          <svg className="w-full h-full">
            <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
              {filteredEdges.map((edge) => {
                const p1 = positions[edge.source]
                const p2 = positions[edge.target]
                if (!p1 || !p2) return null
                const isLead = Boolean(edge.relationship_id)
                const stroke = edge.has_contradiction
                  ? '#e11d48'
                  : isLead
                  ? '#0284c7'
                  : edge.edge_type === 'ANALYST_LINK'
                  ? '#10b981'
                  : '#64748b'
                return (
                  <g
                    key={edge.id}
                    onClick={(e) => {
                      e.stopPropagation()
                      handleEdgeClick(edge)
                    }}
                    className="cursor-pointer"
                  >
                    <line
                      x1={p1.x}
                      y1={p1.y}
                      x2={p2.x}
                      y2={p2.y}
                      stroke={stroke}
                      strokeWidth={isLead ? 2.4 : 1.2}
                      strokeDasharray={isLead && edge.review_status === 'Unresolved' ? '5,4' : undefined}
                      opacity={isLead ? 0.9 : 0.45}
                    />
                    {isLead && (
                      <text
                        x={(p1.x + p2.x) / 2}
                        y={(p1.y + p2.y) / 2 - 4}
                        textAnchor="middle"
                        fontSize="9"
                        fill={stroke}
                        className="font-mono font-semibold"
                      >
                        {edge.relationship_code} ({edge.score.toFixed(2)})
                      </text>
                    )}
                  </g>
                )
              })}

              {graph.nodes.map((node) => {
                const p = positions[node.id]
                if (!p) return null
                const fill = NODE_COLORS[node.node_type] || '#64748b'
                const isSelected = selectedNode?.id === node.id
                return (
                  <g
                    key={node.id}
                    transform={`translate(${p.x}, ${p.y})`}
                    onClick={(e) => {
                      e.stopPropagation()
                      setSelectedNode(node)
                      setSelectedRel(null)
                    }}
                    className="cursor-pointer"
                  >
                    <circle
                      r={node.node_type === 'Investigation' ? 20 : node.node_type === 'Entity' ? 11 : 15}
                      fill={fill}
                      stroke={isSelected ? '#ffffff' : '#0f172a'}
                      strokeWidth={isSelected ? 3 : 1.5}
                    />
                    <text
                      y={node.node_type === 'Investigation' ? 32 : 26}
                      textAnchor="middle"
                      fontSize="10"
                      className="fill-slate-700 dark:fill-slate-200 font-medium"
                    >
                      {node.code}
                    </text>
                  </g>
                )
              })}
            </g>
          </svg>

          <div className="absolute bottom-2 left-2 flex flex-wrap gap-2 bg-white/90 dark:bg-slate-900/90 px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-800 text-[10px]">
            {Object.entries(NODE_COLORS).map(([k, color]) => (
              <span key={k} className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />
                {k}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Inspector Panel */}
      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <h3 className="text-sm font-semibold">Graph Selection Inspector</h3>
        {selectedNode ? (
          <div className="space-y-2.5 text-xs">
            <div className="flex items-center gap-2">
              <span className="font-mono font-bold">{selectedNode.code}</span>
              <Badge label={selectedNode.node_type} />
            </div>
            <div className="font-medium text-sm">{selectedNode.label}</div>
            <div className="text-slate-500">
              Status: {selectedNode.status} • Degree: {selectedNode.degree ?? 0} • Centrality:{' '}
              {selectedNode.centrality ?? 0}
            </div>
            <Link
              to={selectedNode.link_path}
              className="inline-flex items-center gap-1 text-sky-600 dark:text-sky-400 hover:underline font-medium"
            >
              Open Underlying Record <ExternalLink className="w-3 h-3" />
            </Link>
          </div>
        ) : selectedRel ? (
          <div className="space-y-2.5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono font-bold">{selectedRel.relationship_code}</span>
              <Badge label={selectedRel.review_status} />
            </div>
            <div className="font-semibold">
              {selectedRel.source_code} &harr; {selectedRel.target_code}
            </div>
            <div className="text-slate-500">
              Type: {selectedRel.relationship_type} • Similarity: {selectedRel.similarity_score.toFixed(3)}
            </div>
            <p className="text-slate-600 dark:text-slate-300">{selectedRel.explanation}</p>
            <div className="space-y-1">
              <div className="font-semibold">Matching Signals:</div>
              {selectedRel.signals.map((s) => (
                <div key={s.id} className="p-2 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                  <div className="font-medium">{s.signal_name} ({s.signal_score.toFixed(2)})</div>
                  <div className="text-slate-500">{s.evidence_detail}</div>
                </div>
              ))}
            </div>
            {selectedRel.contradictory_info.length > 0 && (
              <div className="p-2 rounded bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300">
                <strong>Contradictions / Cautions:</strong> {selectedRel.contradictory_info.join('; ')}
              </div>
            )}
          </div>
        ) : (
          <p className="text-xs text-slate-500">
            Click any node or candidate relationship edge in the graph to inspect provenance, matching signals, contradictions, and review status.
          </p>
        )}
      </div>
    </div>
  )
}
