import { useEffect, useState } from 'react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'
import { flushWorkspace, useInvestigationStore } from '../stores/investigationStore'
import { api } from '../services/api'
import { useTutorialStore } from '../stores/tutorialStore'
import { Icons, SiteIcon } from '../components/ui/icons'
import { playerVisibleClueTags } from '../types'

const CARD_W = 182
const CARD_H = 116

const TAG_CN: Record<string, string> = {
  alibi: '不在场',
  motive: '动机',
  method: '手法',
  identity: '身份',
  timeline: '时间',
  forensic: '法医',
  financial: '财务',
  witness: '目击',
  suspect: '嫌疑',
  relationship: '关系',
  secret: '秘密',
  evidence: '物证',
  location: '地点',
  weapon: '凶器',
}

export default function EvidenceWallPage() {
  useEffect(() => { useTutorialStore.getState().checkAutoComplete('board_visited') }, [])
  const { caseId } = useParams()
  const nav = useNavigate()
  const { caseData, boardClues, boardConnections, moveBoardClue, addConnection, removeConnection, addClueToBoard, setActiveSite, phase, discoveredClueIds, investigationId } = useInvestigationStore()
  const [drawingLine, setDrawingLine] = useState<string | null>(null)
  const [dragId, setDragId] = useState<string | null>(null)
  const [dragStart, setDragStart] = useState<{ x: number; y: number } | null>(null)
  const [moved, setMoved] = useState(false)
  const [deduceMode, setDeduceMode] = useState(false)
  const [deduceSelection, setDeduceSelection] = useState<string[]>([])
  const [deduceFeedback, setDeduceFeedback] = useState<string | null>(null)
  const [deducing, setDeducing] = useState(false)
  const archived = phase === 'case_closed'

  if (!caseData) return <Navigate to="/" replace />

  // 联想推理进度：已解锁的高级线索 / 联想链总数
  const deductions = caseData.deductions || []
  const discoveredSet = new Set(discoveredClueIds)
  const unlockedChains = deductions.filter(d => discoveredSet.has(d.result_clue_id)).length

  const pinnedClues = boardClues
    .map(bc => ({ ...bc, clue: caseData.clues.find(c => c.id === bc.clueId) }))
    .filter(bc => bc.clue)

  const handleMouseDown = (clueId: string, e: React.MouseEvent) => {
    if (archived || deduceMode) return
    e.stopPropagation()
    setDragId(clueId)
    setDragStart({ x: e.clientX, y: e.clientY })
    setMoved(false)
  }

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!dragId || !dragStart) return
    const dx = Math.abs(e.clientX - dragStart.x)
    const dy = Math.abs(e.clientY - dragStart.y)
    if (dx > 3 || dy > 3) setMoved(true)
    if (!moved && dx <= 3 && dy <= 3) return
    const wall = e.currentTarget as HTMLElement
    const rect = wall.getBoundingClientRect()
    moveBoardClue(dragId, Math.max(0, e.clientX - rect.left - CARD_W / 2), Math.max(0, e.clientY - rect.top - CARD_H / 2))
  }

  const handleMouseUp = () => {
    setDragId(null)
    setDragStart(null)
  }

  const handleClick = (clueId: string) => {
    if (moved || archived) return
    // 联想模式：点选线索组成推理组合（最多 3 条）
    if (deduceMode) {
      setDeduceFeedback(null)
      setDeduceSelection(prev =>
        prev.includes(clueId) ? prev.filter(id => id !== clueId) : (prev.length >= 3 ? prev : [...prev, clueId])
      )
      return
    }
    if (!drawingLine) {
      setDrawingLine(clueId)
    } else if (drawingLine !== clueId) {
      const exists = boardConnections.some(
        c => (c.from === drawingLine && c.to === clueId) || (c.from === clueId && c.to === drawingLine)
      )
      if (exists) {
        const conn = boardConnections.find(
          c => (c.from === drawingLine && c.to === clueId) || (c.from === clueId && c.to === drawingLine)
        )
        if (conn) removeConnection(conn.id)
      } else {
        addConnection(drawingLine, clueId)
      }
      setDrawingLine(null)
    } else {
      setDrawingLine(null)
    }
  }

  const handleDeduce = async () => {
    if (!investigationId || deduceSelection.length < 2) return
    setDeducing(true)
    setDeduceFeedback(null)
    try {
      const result = await api.deduce(investigationId, deduceSelection)
      if (result.hit && result.clue) {
        const newClue = result.clue as unknown as import('../types').Clue
        // 新线索进入案件数据与已发现列表，并自动上墙
        const clueExists = useInvestigationStore.getState().caseData?.clues.some(c => c.id === newClue.id)
        if (!clueExists) {
          const caseDataRef = useInvestigationStore.getState().caseData
          if (caseDataRef) useInvestigationStore.setState({ caseData: { ...caseDataRef, clues: [...caseDataRef.clues, newClue] } })
        }
        if (!useInvestigationStore.getState().discoveredClueIds.includes(newClue.id)) {
          useInvestigationStore.setState({ discoveredClueIds: [...useInvestigationStore.getState().discoveredClueIds, newClue.id] })
        }
        const count = useInvestigationStore.getState().boardClues.length
        addClueToBoard(newClue.id, 60 + (count % 3) * 180, 60 + Math.floor(count / 3) * 120)
        setDeduceFeedback(`联想成功！解锁新线索「${newClue.title}」`)
        setDeduceSelection([])
        const tutorialStep = useTutorialStore.getState().currentStep
        useTutorialStore.getState().checkAutoComplete(
          'deduction_unlocked',
          () => (tutorialStep === 6 && result.deduction_id === 'tut_deduction_01')
            || (tutorialStep === 7 && result.deduction_id === 'tut_deduction_02'),
        )
      } else {
        setDeduceFeedback(result.message || '这些线索暂时推不出新的东西。')
      }
    } catch {
      setDeduceFeedback('联想失败，请稍后再试。')
    }
    setDeducing(false)
  }

  const centerOf = (clueId: string) => {
    const card = boardClues.find(b => b.clueId === clueId)
    return card ? { x: card.x + CARD_W / 2, y: card.y + CARD_H / 2 } : null
  }

  return (
    <div className="dt-board-page">
      <header className="dt-board-header">
        <button className="wb-button" type="button" onClick={() => { setActiveSite(null); flushWorkspace(); nav(`/case/${caseId}`, { replace: true }) }}>
          <span className="dt-icon-label"><Icons.arrowLeft size={14} />返回调查</span>
        </button>
        <div className="dt-board-title-wrap">
          <div className="dt-board-title">
            <Icons.pin size={17} />
            <span>线索推理板</span>
          </div>
          <div className="dt-board-subtitle">{caseData.title}</div>
        </div>
        <div className="dt-board-status">
          <span><Icons.pin size={13} />{pinnedClues.length} 条线索</span>
          <span><Icons.link size={13} />{boardConnections.length} 条连线</span>
          {deductions.length > 0 && (
            <span className="board-progress" title={`联想推理进度：已解锁 ${unlockedChains} / ${deductions.length} 条推理链`}>
              <Icons.brain size={13} />推理链 {unlockedChains}/{deductions.length}
            </span>
          )}
          <span><Icons.clock size={13} />{archived ? '已归档' : '可编辑'}</span>
        </div>
        {!archived && deductions.length > 0 && (
          <button
            type="button"
            className={`wb-button ${deduceMode ? 'is-active' : ''}`}
            onClick={() => { setDeduceMode(m => !m); setDeduceSelection([]); setDeduceFeedback(null); setDrawingLine(null) }}
          >
            <Icons.brain size={14} />{deduceMode ? '退出联想' : '联想推理'}
          </button>
        )}
      </header>

      <div
        className="dt-cork-board"
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseUp}
      >
        <div className="dt-board-instruction" role="status">
          {archived
            ? '案件已归档，推理板保留最终线索关系。'
            : deduceMode
              ? '联想模式：点选 2-3 张线索卡组成推理组合，然后点击下方"开始联想"。'
              : drawingLine
                ? '点击另一张线索卡完成连线。重复点击已存在连线可删除。'
                : '拖动卡片整理位置，点击两张卡片建立或删除关系。'}
        </div>

        {deduceMode && (
          <div className="dt-board-deduce-bar">
            <span>已选 {deduceSelection.length} / 3 条线索</span>
            <button
              type="button"
              className="wb-primary"
              disabled={deduceSelection.length < 2 || deducing}
              onClick={() => { void handleDeduce() }}
            >
              {deducing ? '联想中...' : '开始联想'}
            </button>
            {deduceFeedback && <span className="dt-board-deduce-feedback">{deduceFeedback}</span>}
          </div>
        )}

        <svg className="dt-board-lines" aria-hidden="true">
          {boardConnections.map(conn => {
            const from = centerOf(conn.from)
            const to = centerOf(conn.to)
            if (!from || !to) return null
            return (
              <g key={conn.id}>
                <line
                  x1={from.x}
                  y1={from.y}
                  x2={to.x}
                  y2={to.y}
                  className="dt-board-line-shadow"
                />
                <line
                  x1={from.x}
                  y1={from.y}
                  x2={to.x}
                  y2={to.y}
                  className="dt-board-line"
                />
              </g>
            )
          })}
          {drawingLine && (() => {
            const from = centerOf(drawingLine)
            if (!from) return null
            return (
              <circle cx={from.x} cy={from.y} r={7} className="dt-board-pulse">
                <animate attributeName="r" values="7;13;7" dur="1s" repeatCount="indefinite" />
              </circle>
            )
          })()}
        </svg>

        {pinnedClues.map(({ clueId, x, y, clue }, index) => clue && (
          <div
            key={clueId}
            onMouseDown={e => handleMouseDown(clueId, e)}
            onClick={() => handleClick(clueId)}
            className={`dt-board-card dt-board-card-rich${drawingLine === clueId ? ' dt-board-card-active' : ''}${deduceSelection.includes(clueId) ? ' dt-board-card-selected' : ''}`}
            style={{
              left: x,
              top: y,
              width: CARD_W,
              minHeight: CARD_H,
              cursor: archived ? 'default' : 'pointer',
              transform: `rotate(${[-1.2, 0.8, -0.4, 1.1][index % 4]}deg)`,
            }}
          >
            <div className="dt-board-pin" />
            <div className="dt-board-card-kicker">
              <span><SiteIcon siteType={clue.site_type} size={12} />{clue.site_type}</span>
              <span>
                {(clue.tier || 1) >= 3 ? '核心' : clue.tier === 2 ? '推理' : ''}
                #{clue.id.slice(-4)}
              </span>
            </div>
            <div className="dt-board-card-title">{clue.title}</div>
            <div className="dt-board-card-desc">{clue.description.slice(0, 64)}</div>
            <div className="dt-board-card-tags">
              {playerVisibleClueTags(clue.tags).slice(0, 3).map(tag => (
                <span key={tag}>{TAG_CN[tag] || tag}</span>
              ))}
              {clue.difficulty_to_find === 'hidden' && <span>隐藏</span>}
            </div>
          </div>
        ))}

        {pinnedClues.length === 0 && (
          <div className="dt-board-empty">
            <Icons.link size={36} strokeWidth={1.3} />
            <div className="dt-board-empty-title">推理板还是空的</div>
            <div className="dt-board-empty-copy">
              在调查中发现线索后，点击“贴到线索墙”将线索钉在这里，再拖拽卡片和建立连线。
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
