import { useState } from 'react'
import type { Clue, Deduction } from '../../types'
import { clueLevel, SITE_LABELS } from './evidencePresentation'

type Props = {
  clues: Clue[]
  chains: Deduction[]
  pinnedIds: string[]
  selection: string[]
  deduceMode: boolean
  busy: boolean
  archived: boolean
  onSelect: (id: string) => void
  onPin: (id: string) => void
  onReplay: (chain: Deduction) => void
}

export function EvidenceLibrary({ clues, chains, pinnedIds, selection, deduceMode, busy, archived, onSelect, onPin, onReplay }: Props) {
  const [tab, setTab] = useState<'clues' | 'chains'>('clues')
  const changeTab = (key: 'clues' | 'chains') => {
    setTab(key)
    document.getElementById(`evidence-tab-${key}`)?.focus()
  }
  return (
    <aside className="evidence-library" aria-label="已发现的证据与推理链">
      <span className="evidence-library-eyebrow">EVIDENCE REGISTER</span>
      <h2>从痕迹到暗线</h2>
      <p>{deduceMode ? '挑选两到三条记录。新的判断也可以成为下一层推理的证据。' : '已记录的线索都在这里。把证据钉上墙，或回看已经成立的关联。'}</p>
      <div className="evidence-library-tabs" role="tablist" aria-label="证据目录" onKeyDown={event => {
        if (['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(event.key)) {
          event.preventDefault()
          changeTab(event.key === 'Home' ? 'clues' : event.key === 'End' ? 'chains' : tab === 'clues' ? 'chains' : 'clues')
        }
      }}>
        {(['clues', 'chains'] as const).map(key => (
          <button key={key} id={`evidence-tab-${key}`} type="button" role="tab" aria-selected={tab === key}
            aria-controls="evidence-library-panel" tabIndex={tab === key ? 0 : -1} onClick={() => changeTab(key)}>
            {key === 'clues' ? `线索 ${clues.length}` : `推理链 ${chains.length}`}
          </button>
        ))}
      </div>
      <div id="evidence-library-panel" role="tabpanel" aria-labelledby={`evidence-tab-${tab}`}>
        <div className="evidence-library-list">
          {tab === 'clues' ? clues.map(clue => {
            const selected = selection.includes(clue.id)
            const pinned = pinnedIds.includes(clue.id)
            return (
              <button key={clue.id} type="button" className="evidence-library-item"
                aria-label={`${deduceMode ? '选择线索' : '钉上线索'} ${clue.title}`}
                aria-pressed={deduceMode ? selected : undefined}
                disabled={archived || busy || (deduceMode ? selection.length >= 3 && !selected : pinned)}
                onClick={() => deduceMode ? onSelect(clue.id) : onPin(clue.id)}>
                <small><span>{SITE_LABELS[clue.site_type]}</span><span data-tier={clue.tier}>{clueLevel(clue)}</span></small>
                <strong>{clue.title}</strong>
                <small>{selected ? `已选 · 第 ${selection.indexOf(clue.id) + 1} 条` : deduceMode ? '点击加入组合' : pinned ? '已在推理板' : '钉到推理板'}</small>
              </button>
            )
          }) : chains.map(chain => {
            const result = clues.find(clue => clue.id === chain.result_clue_id)
            if (!result) return null
            return <button key={chain.id} type="button" className="evidence-library-item" disabled={busy}
              aria-label={`回看推理 ${result.title}`} onClick={() => onReplay(chain)}>
              <small><span>{chain.requires.length} 条证据 → {clueLevel(result)}</span><span>回看</span></small>
              <strong>{result.title}</strong>
            </button>
          })}
        </div>
        {(tab === 'clues' ? clues.length : chains.length) === 0 && <p className="evidence-library-empty">
          {tab === 'clues' ? '先在信息源里记录线索，再带到推理板。' : '关联成功后，推理链会保存在这里。未解锁的判断留待你自己发现。'}
        </p>}
      </div>
    </aside>
  )
}
