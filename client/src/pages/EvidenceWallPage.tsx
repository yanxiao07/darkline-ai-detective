import { useState } from 'react'
import { Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { flushWorkspace, useInvestigationStore } from '../stores/investigationStore'
import { useTutorialProgress } from '../hooks/useTutorialProgress'
import TutorialOverlay from '../components/tutorial/TutorialOverlay'
import { useDeduction } from '../hooks/useDeduction'
import { useEvidenceDrag } from '../hooks/useEvidenceDrag'
import { useBoardInvestigation } from '../hooks/useBoardInvestigation'
import { Icons } from '../components/ui/icons'
import { EvidenceCard } from '../components/evidence/EvidenceCard'
import { EvidenceLibrary } from '../components/evidence/EvidenceLibrary'
import { DeductionStage } from '../components/evidence/DeductionStage'
import { CARD_HEIGHT, CARD_WIDTH, clueLevel } from '../components/evidence/evidencePresentation'
import '../styles/evidence.css'

export default function EvidenceWallPage() {
  const { caseId } = useParams()
  const [searchParams] = useSearchParams()
  const nav = useNavigate()
  const store = useInvestigationStore()
  const session = useBoardInvestigation(caseId, searchParams.get('investigation'))
  const [drawingLine, setDrawingLine] = useState<string | null>(null)
  const [deduceMode, setDeduceMode] = useState(false)
  const deduction = useDeduction()
  const archived = store.phase === 'case_closed'
  const drag = useEvidenceDrag(archived || deduceMode || deduction.busy)

  useTutorialProgress(session.ready, true)

  if (!caseId || !session.hasInvestigation) return <Navigate to={caseId ? `/case/${caseId}` : '/'} replace />
  if (!session.ready || !store.caseData) return <div className="evidence-loading" role="status">
    <span>{session.error || '正在恢复案卷与推理板…'}</span>
    {session.error && <button type="button" onClick={() => nav(`/case/${caseId}`)}>返回调查</button>}
  </div>

  const { caseData, boardClues, boardConnections, discoveredClueIds } = store
  const discovered = new Set(discoveredClueIds)
  const visibleClues = caseData.clues.filter(clue => discovered.has(clue.id))
  const chains = (caseData.deductions || []).filter(chain => discovered.has(chain.result_clue_id))
  const chainCount = caseData.deduction_count ?? caseData.deductions?.length ?? 0
  const pinned = boardClues.flatMap(card => {
    const clue = visibleClues.find(item => item.id === card.clueId)
    return clue ? [{ ...card, clue }] : []
  })

  const pin = (clueId: string) => {
    const count = boardClues.length
    store.addClueToBoard(clueId, 48 + (count % 3) * 236, 112 + Math.floor(count / 3) * 196)
  }

  const clickCard = (clueId: string) => {
    if (drag.consumeDrag() || archived || deduction.busy) return
    if (deduceMode) { deduction.toggle(clueId); return }
    if (!drawingLine || drawingLine === clueId) { setDrawingLine(drawingLine === clueId ? null : clueId); return }
    const existing = boardConnections.find(connection =>
      (connection.from === drawingLine && connection.to === clueId) || (connection.from === clueId && connection.to === drawingLine))
    if (existing) store.removeConnection(existing.id)
    else store.addConnection(drawingLine, clueId)
    setDrawingLine(null)
  }

  const center = (clueId: string) => {
    const card = pinned.find(item => item.clueId === clueId)
    return card ? { x: card.x + CARD_WIDTH / 2, y: card.y + CARD_HEIGHT / 2 } : null
  }

  return (
    <div className="dt-board-page">
      <header className="dt-board-header">
        <button className="wb-button" type="button" onClick={() => {
          store.setActiveSite(null); flushWorkspace()
          nav(`/case/${caseId}?investigation=${store.investigationId}`, { replace: true })
        }}><Icons.arrowLeft size={14} />返回调查</button>
        <div className="dt-board-title-wrap">
          <h1 className="dt-board-title"><Icons.pin size={17} />线索推理板</h1>
          <div className="dt-board-subtitle">{caseData.title}</div>
        </div>
        <div className="dt-board-status">
          <span><Icons.pin size={13} />{pinned.length} 条线索</span>
          <span><Icons.link size={13} />{boardConnections.length} 条连线</span>
          <span className="board-progress"><Icons.brain size={13} />推理链 {chains.length}/{chainCount}</span>
          <span>{archived ? '已归档' : '可编辑'}</span>
        </div>
        {!archived && chainCount > 0 && <button type="button" className={`wb-button ${deduceMode ? 'is-active' : ''}`}
          aria-pressed={deduceMode} disabled={deduction.busy} onClick={() => {
            setDeduceMode(mode => !mode); deduction.clear(); setDrawingLine(null)
          }}><Icons.brain size={14} />{deduceMode ? '退出联想' : '联想推理'}</button>}
      </header>
      <TutorialOverlay />
      <div className="evidence-workspace">
        <div className="dt-cork-board" aria-label="线索关系画布" tabIndex={0}>
          <div className="evidence-canvas" style={{
            width: Math.max(760, ...pinned.map(card => card.x + CARD_WIDTH + 40)),
            height: Math.max(480, ...pinned.map(card => card.y + CARD_HEIGHT + 60)),
          }}>
            <div className="dt-board-instruction" role="status">
              {archived ? '案件已归档，可以回看已成立的推理链。' : deduceMode ? '选择两到三条证据，让记录之间的暗线浮现。'
                : drawingLine ? '点击另一张卡片完成连线，再次连接可删除。' : '拖动整理证据，点击两张卡片建立联系。也可用键盘选择。'}
            </div>
            <svg className="dt-board-lines" aria-hidden="true">
              {boardConnections.map(connection => {
                const from = center(connection.from), to = center(connection.to)
                if (!from || !to) return null
                return <g key={connection.id}>
                  <line x1={from.x} y1={from.y} x2={to.x} y2={to.y} className="dt-board-line-shadow" />
                  <line x1={from.x} y1={from.y} x2={to.x} y2={to.y} className={connection.label === '推导' ? 'evidence-derived-line' : 'dt-board-line'} />
                  {connection.label && <text x={(from.x + to.x) / 2} y={(from.y + to.y) / 2 - 8} textAnchor="middle" className="evidence-edge-label">{connection.label}</text>}
                </g>
              })}
            </svg>
            {pinned.map(({ clueId, x, y, clue }, index) => <EvidenceCard key={clueId} clue={clue} x={x} y={y} index={index}
              selectedIndex={deduction.selection.indexOf(clueId)} drawing={drawingLine === clueId} archived={archived}
              onClick={() => clickCard(clueId)} onPointerDown={event => drag.start(clueId, event)}
              onPointerMove={drag.move} onPointerUp={drag.end} />)}
            {pinned.length === 0 && <div className="dt-board-empty">
              <Icons.link size={36} strokeWidth={1.3} /><div className="dt-board-empty-title">给线索一个位置</div>
              <div className="dt-board-empty-copy">从右侧目录钉上已记录的证据，或进入联想推理直接组合。新的判断会自动留在这里。</div>
            </div>}
          </div>
        </div>
        <EvidenceLibrary clues={visibleClues} chains={chains} pinnedIds={pinned.map(card => card.clueId)}
          selection={deduction.selection} deduceMode={deduceMode} busy={deduction.busy} archived={archived}
          onSelect={deduction.toggle} onPin={pin} onReplay={deduction.replay} />
      </div>
      {deduceMode && <div className="evidence-dock">
        <div className="evidence-dock-copy">
          <strong>已选 {deduction.selection.length} / 3 条线索</strong>
          {deduction.selection.length > 0 ? <ul className="evidence-selected-list" aria-label="已选联想线索">
            {deduction.selection.map(id => {
              const clue = visibleClues.find(item => item.id === id)
              return clue ? <li key={id}>
                <span><strong>{clue.title}</strong><small>{clueLevel(clue)}</small></span>
                <button type="button" aria-label={`移除所选线索 ${clue.title}`} disabled={deduction.busy}
                  onClick={() => deduction.toggle(id)}><Icons.x size={14} /></button>
              </li> : null
            })}
          </ul> : <p>基础记录 → 推理判断 → 核心线索</p>}
        </div>
        <button type="button" className="wb-button" disabled={deduction.busy || !deduction.selection.length} onClick={deduction.clear}>清空组合</button>
        <button type="button" className="wb-primary" disabled={deduction.selection.length < 2 || deduction.busy}
          onClick={() => { void deduction.run() }}>{deduction.busy ? '联想中…' : '开始联想'}</button>
      </div>}
      {deduction.feedback && <div className="evidence-feedback" role="status">{deduction.feedback}</div>}
      {store.error === '工作区同步失败，请稍后重试。' && <div className="evidence-feedback" role="alert">
        {store.error} <button type="button" className="wb-button" onClick={() => { void flushWorkspace() }}>重试保存</button>
      </div>}
      {deduction.scene && <DeductionStage scene={deduction.scene} onClose={deduction.closeScene} />}
    </div>
  )
}
