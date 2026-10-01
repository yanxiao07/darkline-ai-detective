import type { CSSProperties, PointerEvent } from 'react'
import type { Clue } from '../../types'
import { playerVisibleClueTags } from '../../types'
import { SiteIcon } from '../ui/icons'
import { CARD_HEIGHT, CARD_WIDTH, clueLevel, SITE_LABELS } from './evidencePresentation'

const TAG_LABELS: Record<string, string> = {
  alibi: '不在场', motive: '动机', method: '手法', identity: '身份', timeline: '时间',
  forensic: '法医', financial: '财务', witness: '目击', suspect: '嫌疑', relationship: '关系',
  secret: '秘密', evidence: '物证', location: '地点', weapon: '凶器',
}

type EvidenceCardProps = {
  clue: Clue
  x: number
  y: number
  index: number
  selectedIndex: number
  drawing: boolean
  archived: boolean
  onClick: () => void
  onPointerDown: (event: PointerEvent<HTMLButtonElement>) => void
  onPointerMove: (event: PointerEvent<HTMLButtonElement>) => void
  onPointerUp: (event: PointerEvent<HTMLButtonElement>) => void
}

export function EvidenceCard({ clue, x, y, index, selectedIndex, drawing, archived, ...handlers }: EvidenceCardProps) {
  const selected = selectedIndex >= 0
  return (
    <button type="button" aria-label={`线索卡 ${clue.title}`} aria-pressed={selected || drawing} disabled={archived}
      className={`dt-board-card dt-board-card-rich${drawing ? ' dt-board-card-active' : ''}${selected ? ' dt-board-card-selected' : ''}`}
      data-tier={clue.tier || 1}
      style={{ left: x, top: y, width: CARD_WIDTH, minHeight: CARD_HEIGHT, transform: `rotate(${[-1.2, .8, -.4, 1.1][index % 4]}deg)` } as CSSProperties}
      onClick={handlers.onClick} onPointerDown={handlers.onPointerDown} onPointerMove={handlers.onPointerMove}
      onPointerUp={handlers.onPointerUp} onPointerCancel={handlers.onPointerUp}>
      <span className="dt-board-pin" aria-hidden="true" />
      <span className="dt-board-card-kicker"><span><SiteIcon siteType={clue.site_type} size={12} />{SITE_LABELS[clue.site_type]}</span><span className="evidence-level">{clueLevel(clue)}</span></span>
      <span className="dt-board-card-title">{clue.title}</span>
      <span className="dt-board-card-desc">{clue.description}</span>
      <span className="dt-board-card-tags">{playerVisibleClueTags(clue.tags).slice(0, 3).map(tag => <span key={tag}>{TAG_LABELS[tag] || tag}</span>)}</span>
      {selected && <span className="evidence-card-selection" aria-label={`已选，第 ${selectedIndex + 1} 条`}>{selectedIndex + 1}</span>}
    </button>
  )
}
