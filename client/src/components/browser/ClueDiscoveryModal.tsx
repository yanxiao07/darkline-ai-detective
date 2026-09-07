import { useUIStore, useInvestigationStore } from '../../stores/investigationStore'
import { useTutorialStore } from '../../stores/tutorialStore'
import { useState } from 'react'
import { Icons } from '../ui/icons'
import { playerVisibleClueTags } from '../../types'

const TAG_CN: Record<string, string> = {
  alibi: '不在场证明', motive: '作案动机', method: '作案手法',
  identity: '身份', timeline: '时间线', forensic: '法医证据',
  financial: '财务', witness: '目击', suspect: '嫌疑人',
  victim: '受害者', relationship: '人际关系', secret: '秘密',
  evidence: '物证', location: '地点', weapon: '凶器',
}

export default function ClueDiscoveryModal() {
  const { clueDiscoveryModal } = useUIStore()
  const { clue } = clueDiscoveryModal

  if (!clueDiscoveryModal.open || !clue) return null

  return <ClueDiscoveryDialog key={clue.id} />
}

function ClueDiscoveryDialog() {
  const { clueDiscoveryModal, closeClueDiscovery } = useUIStore()
  const { investigationId, discoveredClueIds, addClueToBoard, phase } = useInvestigationStore()
  const [pinning, setPinning] = useState(false)
  const [recording, setRecording] = useState(false)
  const [recorded, setRecorded] = useState(false)

  const { clue, analysis } = clueDiscoveryModal
  if (!clue) return null

  const discovered = discoveredClueIds.includes(clue.id) || recorded
  const archived = phase === 'case_closed'

  const handleDiscover = async () => {
    if (!investigationId || discovered || archived) return
    setRecording(true)
    try {
      await useInvestigationStore.getState().discoverClue(clue.id)
      setRecorded(true)
      useTutorialStore.getState().checkAutoComplete('clue_discovered')
      useTutorialStore.getState().checkAutoComplete('clues_enough',
        () => useInvestigationStore.getState().discoveredClueIds.length >= 3
      )
    } catch { /* handled by store */ }
    setRecording(false)
  }

  const handlePinToBoard = () => {
    if (archived) return
    setPinning(true)
    const existingCount = useInvestigationStore.getState().boardClues.length
    const col = existingCount % 3
    const row = Math.floor(existingCount / 3)
    const x = 60 + col * 180
    const y = 60 + row * 120
    addClueToBoard(clue.id, x, y)
    setTimeout(() => setPinning(false), 800)
  }

  return (
    <div className="clue-layer" onClick={closeClueDiscovery}>
      <section
        className="clue-sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby="clue-sheet-title"
        onClick={e => e.stopPropagation()}
      >
        <div className="clue-head">
          <div className="clue-head-label" id="clue-sheet-title">
            <i aria-hidden="true">{discovered ? <Icons.fileText size={12} /> : <Icons.search size={12} />}</i>
            {discovered ? '线索详情' : '发现线索'}
          </div>
          <button className="wb-round" type="button" onClick={closeClueDiscovery} aria-label="关闭"><Icons.x size={16} /></button>
        </div>

        <div className="clue-title">
          {clue.title}
          {(clue.tier || 1) >= 3 && <span className="dt-tier-badge is-core" style={{ marginLeft: 8 }}>核心线索</span>}
          {clue.tier === 2 && <span className="dt-tier-badge" style={{ marginLeft: 8 }}>推理线索</span>}
        </div>
        <div className="clue-desc">{clue.description}</div>

        <div className="clue-tags">
          {playerVisibleClueTags(clue.tags).map(t => (
            <span key={t} className="wb-tag">{TAG_CN[t] || t}</span>
          ))}
          <span className={`wb-tag ${clue.difficulty_to_find === 'hidden' ? 'clue-tag-hidden' : 'clue-tag-open'}`}>
            {{easy:'简单',medium:'中等',hard:'困难',hidden:'隐藏'}[clue.difficulty_to_find] || clue.difficulty_to_find}
          </span>
        </div>

        {analysis && (
          <div className="clue-analysis">
            <div className="clue-analysis-label"><Icons.brain size={13} />分析</div>
            <div className="clue-analysis-text">{analysis}</div>
          </div>
        )}

        <div className="clue-actions">
          {!discovered ? (
            <button
              className="wb-primary"
              type="button"
              onClick={handleDiscover}
              disabled={recording || archived}
            >
              <span className="dt-icon-label"><Icons.check size={14} />{archived ? '案件已结案' : recording ? '记录中...' : '记录线索'}</span>
            </button>
          ) : (
            <span className="clue-recorded"><Icons.check size={14} />已记录</span>
          )}
          <button
            className="wb-button"
            type="button"
            onClick={handlePinToBoard}
            disabled={pinning || archived}
          >
            <span className="dt-icon-label"><Icons.pin size={14} />{archived ? '已归档' : pinning ? '已固定' : '贴到线索墙'}</span>
          </button>
        </div>
        <div className="clue-footnote">
          记录 = 加入已发现列表 · 贴到线索墙 = 在证据墙上钉成卡片，可连线分析
        </div>
      </section>
    </div>
  )
}
