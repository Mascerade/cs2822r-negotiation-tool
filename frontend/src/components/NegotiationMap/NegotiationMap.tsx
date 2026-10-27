import { useMemo, useState } from 'react'
import type { GraphNode, GraphState, NodeChange } from '../../api/caseTypes'
import { cx } from '../../lib/cx'
import styles from './NegotiationMap.module.scss'

const W = 1000
const H = 520

interface Props {
  before: GraphState
  after?: GraphState | null
  changes?: NodeChange[]
  /** 0 = before, 1 = after; animated by the parent. */
  t: number
}

// Colors for "leans toward you" (blue) .. neutral (gray) .. "leans toward them" (amber).
const YOU = [47, 111, 181]
const NEUTRAL = [142, 142, 147]
const THEM = [183, 121, 31]
const mix = (a: number[], b: number[], k: number) => a.map((v, i) => Math.round(v + (b[i] - v) * k))
const rgb = (c: number[], alpha = 1) => `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${alpha})`
const lerp = (a: number, b: number, k: number) => a + (b - a) * k

function towardUser(leaning: number, userSide: string) {
  return userSide === 'p1' ? leaning : -leaning // -1 = with you
}

function color(leaning: number, userSide: string): number[] {
  const v = towardUser(leaning, userSide)
  return v < 0 ? mix(NEUTRAL, YOU, Math.min(1, -v)) : mix(NEUTRAL, THEM, Math.min(1, v))
}

function wrap(label: string, max = 16): string[] {
  const words = label.split(/\s+/)
  const lines: string[] = ['']
  for (const w of words) {
    const last = lines[lines.length - 1]
    if ((last + ' ' + w).trim().length > max && last && lines.length < 2) lines.push(w)
    else lines[lines.length - 1] = (last + ' ' + w).trim()
  }
  if (lines.length === 2 && lines[1].length > max + 2) lines[1] = lines[1].slice(0, max) + '…'
  return lines
}

interface Placed extends GraphNode {
  px: number
  py: number
  r: number
  fromX: number
  fromY: number
  changed: boolean
}

function radius(n: GraphNode): number {
  if (n.kind === 'stakeholder') return 14 + 22 * n.size
  if (n.kind === 'batna') return 9 + 13 * n.size
  if (n.kind === 'issue') return 18
  return 30
}

function leaningWords(n: GraphNode, userSide: string): string {
  const v = towardUser(n.leaning, userSide)
  if (Math.abs(v) < 0.2) return 'Neutral'
  return `${Math.abs(v) > 0.6 ? 'Strongly with' : 'Leans toward'} ${v < 0 ? 'you' : 'them'}`
}

export function NegotiationMap({ before, after, changes = [], t }: Props) {
  const [hover, setHover] = useState<string | null>(null)
  const user = before.user_side
  const changed = useMemo(() => new Set(changes.map((c) => c.node_id)), [changes])
  const badges = useMemo(() => new Map(changes.map((c) => [c.node_id, c.badge])), [changes])

  const nodes: Placed[] = useMemo(() => {
    const afterById = new Map((after?.nodes ?? []).map((n) => [n.id, n]))
    return before.nodes.map((b) => {
      const a = afterById.get(b.id) ?? b
      const n: GraphNode = {
        ...b,
        x: lerp(b.x, a.x, t),
        y: lerp(b.y, a.y, t),
        size: lerp(b.size, a.size, t),
        leaning: lerp(b.leaning, a.leaning, t),
        grounded: t > 0.5 ? a.grounded : b.grounded,
      }
      return { ...n, px: n.x * W, py: n.y * H, r: radius(n), fromX: b.x * W, fromY: b.y * H, changed: changed.has(b.id) }
    })
  }, [before, after, t, changed])

  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes])
  const dimOthers = changes.length > 0 && t > 0
  const hovered = hover ? byId.get(hover) : undefined

  return (
    <div className={styles['negotiation-map']}>
      <div className={styles['negotiation-map__canvas']}>
        <svg viewBox={`0 0 ${W} ${H}`} className={styles['negotiation-map__svg']} role="img" aria-label="Map of the negotiation">
          <defs>
            <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0 0 10 5 0 10z" fill="#aeaeb2" />
            </marker>
          </defs>

          <line x1={W * 0.12} y1={H / 2} x2={W * 0.88} y2={H / 2} className={styles['negotiation-map__axis']} />

          {before.edges.map((e) => {
            const s = byId.get(e.source)
            const d = byId.get(e.target)
            if (!s || !d) return null
            const dx = d.px - s.px
            const dy = d.py - s.py
            const len = Math.hypot(dx, dy) || 1
            const pad = d.kind === 'principal' ? 40 : d.r + 4
            const x2 = d.px - (dx / len) * pad
            const y2 = d.py - (dy / len) * pad
            const x1 = s.px + (dx / len) * (s.kind === 'principal' ? 40 : s.r + 2)
            const y1 = s.py + (dy / len) * (s.kind === 'principal' ? 40 : s.r + 2)
            const faded = dimOthers && !s.changed && !d.changed
            return (
              <line
                key={e.id}
                x1={x1}
                y1={y1}
                x2={x2}
                y2={y2}
                className={cx(styles['negotiation-map__edge'], e.kind === 'coalition' && styles['negotiation-map__edge--coalition'])}
                strokeWidth={e.kind === 'coalition' ? 1.5 : 1 + 2.5 * e.strength}
                strokeDasharray={e.kind === 'coalition' ? '2 5' : e.grounded ? undefined : '6 5'}
                markerEnd={e.kind === 'influence' ? 'url(#arrow)' : undefined}
                opacity={faded ? 1 - 0.6 * t : 1}
              />
            )
          })}

          {/* Ghosts at the old position of nodes that moved. */}
          {t > 0 &&
            nodes
              .filter((n) => n.changed && Math.hypot(n.px - n.fromX, n.py - n.fromY) > 4)
              .map((n) => (
                <circle
                  key={`ghost-${n.id}`}
                  cx={n.fromX}
                  cy={n.fromY}
                  r={n.kind === 'issue' ? 16 : n.r}
                  className={styles['negotiation-map__ghost']}
                  opacity={0.6 * t}
                />
              ))}

          {nodes.map((n) => {
            const c = color(n.leaning, user)
            const opacity = dimOthers && !n.changed && n.kind !== 'principal' ? 1 - 0.55 * t : 1
            const dash = n.grounded ? undefined : '5 4'
            const lines = wrap(n.label, n.kind === 'principal' ? 18 : 16)
            const common = {
              onMouseEnter: () => setHover(n.id),
              onMouseLeave: () => setHover(null),
              opacity,
              className: styles['negotiation-map__node'],
            }
            if (n.kind === 'principal') {
              const you = n.owner === user
              const fill = you ? '#eaf1f9' : '#f8efe0'
              const stroke = you ? rgb(YOU) : rgb(THEM)
              return (
                <g key={n.id} {...common}>
                  <rect x={n.px - 78} y={n.py - 30} width={156} height={60} rx={14} fill={fill} stroke={stroke} strokeWidth={1.5} />
                  <text x={n.px} y={n.py - 40} className={styles['negotiation-map__role']} fill={stroke}>
                    {you ? 'You' : 'Them'}
                  </text>
                  {lines.map((line, i) => (
                    <text key={i} x={n.px} y={n.py + 5 + (i - (lines.length - 1) / 2) * 16} className={styles['negotiation-map__principal']}>
                      {line}
                    </text>
                  ))}
                </g>
              )
            }
            if (n.kind === 'issue') {
              const width = Math.max(96, Math.min(160, n.label.length * 7.2 + 28))
              return (
                <g key={n.id} {...common}>
                  <rect
                    x={n.px - width / 2}
                    y={n.py - 16}
                    width={width}
                    height={32}
                    rx={16}
                    fill="#fff"
                    stroke={rgb(c)}
                    strokeWidth={1.5 + n.size}
                    strokeDasharray={dash}
                  />
                  <text x={n.px} y={n.py + 4.5} className={styles['negotiation-map__issue']}>
                    {n.label.length > 20 ? n.label.slice(0, 19) + '…' : n.label}
                  </text>
                </g>
              )
            }
            const below = n.kind === 'batna' || n.y >= 0.5
            return (
              <g key={n.id} {...common}>
                <circle cx={n.px} cy={n.py} r={n.r} fill={rgb(c, n.kind === 'batna' ? 0.08 : 0.16)} stroke={rgb(c)} strokeWidth={1.5} strokeDasharray={dash} />
                {(n.kind === 'batna' ? ['Walk-away'] : lines).map((line, i) => (
                  <text
                    key={i}
                    x={n.px}
                    y={below ? n.py + n.r + 16 + i * 15 : n.py - n.r - 10 - (lines.length - 1 - i) * 15}
                    className={styles['negotiation-map__label']}
                  >
                    {line}
                  </text>
                ))}
              </g>
            )
          })}

          {t > 0.05 &&
            nodes
              .filter((n) => badges.has(n.id))
              .map((n) => {
                const text = badges.get(n.id)!
                const width = Math.min(260, text.length * 6.6 + 20)
                // Issue chips sit side by side, so their badges alternate above and below the line.
                const issueIndex = nodes
                  .filter((m) => m.kind === 'issue')
                  .sort((a, b) => a.px - b.px)
                  .findIndex((m) => m.id === n.id)
                const issueY = issueIndex % 2 === 0 ? n.py - 40 : n.py + 40
                const y = n.kind === 'issue' ? issueY : n.y < 0.5 ? n.py + n.r + 34 : n.py - n.r - 44
                return (
                  <g key={`badge-${n.id}`} opacity={Math.min(1, t * 1.5)}>
                    <rect x={n.px - width / 2} y={y - 13} width={width} height={22} rx={11} className={styles['negotiation-map__badge']} />
                    <text x={n.px} y={y + 2} className={styles['negotiation-map__badge-text']}>
                      {text}
                    </text>
                  </g>
                )
              })}
        </svg>

        {hovered && (hovered.note || hovered.kind !== 'principal') && (
          <div
            className={styles['negotiation-map__tip']}
            style={{ left: `${(hovered.px / W) * 100}%`, top: `${(hovered.py / H) * 100}%` }}
            role="tooltip"
          >
            <strong>{hovered.kind === 'batna' ? 'Walk-away alternative' : hovered.label}</strong>
            {hovered.kind !== 'principal' && hovered.kind !== 'batna' && <span>{leaningWords(hovered, user)}</span>}
            {hovered.note && <span>{hovered.note}</span>}
            {!hovered.grounded && <span className={styles['negotiation-map__tip-fine']}>Inferred, not in your documents</span>}
          </div>
        )}
      </div>
    </div>
  )
}
