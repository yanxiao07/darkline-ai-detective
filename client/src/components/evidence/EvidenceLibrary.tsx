import { useState } from 'react'
import type { Clue, Deduction } from '../../types'
import { clueLevel, SITE_LABELS } from './evidencePresentation'

const layers = [
  { tier: 0, label: '全部线索' },
  { tier: 1, label: '基础记录' },
  { tier: 2, label: '推理判断' },
  { tier: 3, label: '核心线索' },
]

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
  const [layer, setLayer] = useState(0)
  const visibleClues = clues.filter(clue => layer === 0 || Math.min(clue.tier || 1, 3) === layer)
  const changeTab = (key: 'clues' | 'chains') => {
    setTab(key)
    document.getElementById(`evidence-tab-${key}`)?.focus()
  }
  return (
    <aside className="evidence-library" aria-label="已发现的证据与推理链">
      <span className="evidence-library-eyebrow">EVIDENCE REGISTER</span>
      <h2>从痕迹到暗线</h2>
      <p>{deduceMode ? '阅读后挑选两到三条记录，可跨层组合。切换目录会保留已选证据。' : '展开阅读已记录的证据，钉上墙整理，或回看已成立的关联。'}</p>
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
        {tab === 'clues' && <div className="evidence-layer-filters" role="group" aria-label="线索层级">
          {layers.map(item => <button key={item.tier} type="button" aria-label={`筛选${item.label}`}
            aria-pressed={layer === item.tier} onClick={() => setLayer(item.tier)}>
            <span>{item.label}</span><span>{clues.filter(clue => item.tier === 0 || Math.min(clue.tier || 1, 3) === item.tier).length}</span>
          </button>)}
        </div>}
        <div className="evidence-library-list">
          {tab === 'clues' ? visibleClues.map(clue => {
            const selected = selection.includes(clue.id)
            const pinned = pinnedIds.includes(clue.id)
            return (
              <article key={clue.id} className="evidence-library-record">
                <button type="button" className="evidence-library-item"
                  aria-label={`${deduceMode ? '选择线索' : '钉上线索'} ${clue.title}`}
                  aria-pressed={deduceMode ? selected : undefined}
                  disabled={archived || busy || (deduceMode ? selection.length >= 3 && !selected : pinned)}
                  onClick={() => deduceMode ? onSelect(clue.id) : onPin(clue.id)}>
                  <small><span>{SITE_LABELS[clue.site_type]}</span><span data-tier={clue.tier}>{clueLevel(clue)}</span></small>
                  <strong>{clue.title}</strong>
                  <small>{selected ? `已选 · 第 ${selection.indexOf(clue.id) + 1} 条` : deduceMode ? '点击加入组合' : pinned ? '已在推理板' : '钉到推理板'}</small>
                </button>
                <details className="evidence-clue-details">
                  <summary aria-label={`阅读线索 ${clue.title}`}>阅读全文</summary>
                  <p>{clue.description}</p>
                </details>
              </article>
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
        {(tab === 'clues' ? visibleClues.length : chains.length) === 0 && <p className="evidence-library-empty">
          {tab === 'clues' ? clues.length ? '尚未发现这一层的线索。' : '先在信息源里记录线索，再带到推理板。' : '关联成功后，推理链会保存在这里。未解锁的判断留待你自己发现。'}
        </p>}
      </div>
    </aside>
  )
}
