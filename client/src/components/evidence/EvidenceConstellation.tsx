import { useEffect, useRef, useState } from 'react'
import type { CSSProperties, PointerEvent, ReactNode } from 'react'
import type { Clue } from '../../types'
import { clueLevel, SITE_LABELS } from './evidencePresentation'

type Point = { x: number; y: number }
const CENTER = { x: 500, y: 235 }
const POSITIONS = [{ x: 175, y: 220 }, { x: 825, y: 220 }, { x: 500, y: 420 }]
function thread(from: Point, to: Point, taut = false) {
  const sag = taut ? 12 : Math.min(90, Math.hypot(to.x - from.x, to.y - from.y) * .24)
  return `M ${from.x} ${from.y} Q ${(from.x + to.x) / 2} ${(from.y + to.y) / 2 + sag} ${to.x} ${to.y}`
}

type Props = {
  sources: Clue[]
  connected: string[]
  focused: string | null
  locked: boolean
  onConnect: (id: string) => void
  onFocus: (id: string) => void
  children: ReactNode
}

/** Pointer coordinates and SVG share one normalized, persistent desk. */
export function EvidenceConstellation({ sources, connected, focused, locked, onConnect, onFocus, children }: Props) {
  const desk = useRef<HTMLDivElement>(null)
  const looseThread = useRef<SVGPathElement>(null)
  const gesture = useRef<{ id: string; origin: Point; start: Point; moved: boolean } | null>(null)
  const suppressClick = useRef(false)
  const [dragging, setDragging] = useState<string | null>(null)
  const [anchors, setAnchors] = useState<Point[]>(POSITIONS)
  useEffect(() => {
    const element = desk.current
    if (!element) return
    const observer = new ResizeObserver(() => {
      const box = element.getBoundingClientRect()
      setAnchors([...element.querySelectorAll('.association-pin')].map(pin => {
        const bounds = pin.getBoundingClientRect()
        return { x: (bounds.x + bounds.width / 2 - box.x) / box.width * 1000, y: (bounds.y + bounds.height / 2 - box.y) / box.height * 560 }
      }))
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [sources])

  const point = (event: PointerEvent): Point => {
    const box = desk.current!.getBoundingClientRect()
    return { x: (event.clientX - box.left) / box.width * 1000, y: (event.clientY - box.top) / box.height * 560 }
  }
  const end = (event: PointerEvent<HTMLButtonElement>, cancelled = false) => {
    const active = gesture.current
    if (!active) return
    const target = point(event)
    suppressClick.current = active.moved
    if (!cancelled && active.moved && Math.hypot(target.x - CENTER.x, target.y - CENTER.y) < 145 && !connected.includes(active.id)) onConnect(active.id)
    gesture.current = null
    setDragging(null)
    looseThread.current?.setAttribute('d', '')
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId)
  }

  return <div className={`association-space ${sources.length === 3 ? 'has-three-sources' : ''} ${dragging ? 'is-dragging' : ''}`} ref={desk} aria-label="关联桌"
    onPointerMove={event => {
      if (event.pointerType !== 'mouse') return
      const location = point(event)
      event.currentTarget.style.setProperty('--look-x', `${(location.x / 1000 - .5) * -6}px`)
      event.currentTarget.style.setProperty('--look-y', `${(location.y / 560 - .5) * -6}px`)
    }} onPointerLeave={event => { event.currentTarget.style.setProperty('--look-x', '0px'); event.currentTarget.style.setProperty('--look-y', '0px') }}>
    <div className="association-desk-art" aria-hidden="true" />
    <svg className="association-threads" viewBox="0 0 1000 560" preserveAspectRatio="none" aria-hidden="true">
      {sources.map((source, index) => connected.includes(source.id) && <g key={source.id}>
        <path className="thread-shadow" d={thread(anchors[index] || POSITIONS[index], CENTER, true)} />
        <path className="thread-fixed" pathLength="1" d={thread(anchors[index] || POSITIONS[index], CENTER, true)} />
        <circle className="thread-knot" cx={(anchors[index] || POSITIONS[index]).x} cy={(anchors[index] || POSITIONS[index]).y} r="5" />
      </g>)}
      <path ref={looseThread} className="thread-loose" />
    </svg>
    <div className="association-core" data-testid="association-target">
      <div className="association-orbit" aria-hidden="true"><i /><i /></div>
      {children}
    </div>
    {sources.map((source, index) => <article key={source.id}
      className={`association-evidence ${focused === source.id ? 'is-focused' : ''} ${connected.includes(source.id) ? 'is-connected' : ''}`}
      style={{ '--card-x': `${POSITIONS[index].x / 10}%`, '--card-y': `${POSITIONS[index].y / 5.6}%`, '--card-angle': `${index === 0 ? -5 : index === 1 ? 4 : -2}deg` } as CSSProperties}>
      <button type="button" className="association-paper" aria-label={`查阅 ${source.title}`} aria-pressed={focused === source.id} onClick={() => onFocus(source.id)}>
        <span className="association-paper-number">0{index + 1} / {SITE_LABELS[source.site_type] || '记录'}</span>
        <strong>{source.title}</strong>
        <span className="association-excerpt">{source.description}</span>
        <span className="association-paper-foot">{clueLevel(source)}<span>展开查阅 ↗</span></span>
      </button>
      <button type="button" className="association-pin" disabled={locked}
        aria-label={`${connected.includes(source.id) ? '断开' : '接入'} ${source.title}`} aria-pressed={connected.includes(source.id)}
        onClick={() => { if (!suppressClick.current) onConnect(source.id); suppressClick.current = false }}
        onPointerDown={event => {
          if (locked || event.button !== 0) return
          suppressClick.current = false
          gesture.current = { id: source.id, origin: anchors[index] || POSITIONS[index], start: point(event), moved: false }
          event.currentTarget.setPointerCapture(event.pointerId)
        }}
        onPointerMove={event => {
          const active = gesture.current
          if (!active || active.id !== source.id) return
          const target = point(event)
          if (Math.hypot(target.x - active.start.x, target.y - active.start.y) < 8 && !active.moved) return
          active.moved = true
          if (dragging !== source.id) setDragging(source.id)
          looseThread.current?.setAttribute('d', thread(active.origin, target))
        }}
        onPointerUp={event => end(event)} onPointerCancel={event => end(event, true)}
        onLostPointerCapture={() => { gesture.current = null; setDragging(null); looseThread.current?.setAttribute('d', '') }}>
        <i aria-hidden="true" />{connected.includes(source.id) ? '已接入 · 断开' : '牵线 · 接入'}
      </button>
    </article>)}
    <p className="association-table-note">{dragging ? '把线头放到中央关联点' : '拖动线头至中央，或点击接入 · 点击纸页查阅全文'}</p>
  </div>
}
