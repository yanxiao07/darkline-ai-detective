import { Icons } from '../ui/icons'
import type { CaseListItem } from '../../types'

type CaseArchiveCardProps = {
  item: CaseListItem
  index: number
  active: boolean
  score: string | null
  crimeLabel: string
  difficultyLabel: string
  onOpen: () => void
  onDelete: () => void
}

function formatDate(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '待确认'
  return date.toLocaleDateString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' })
}

function formatTokens(count?: number) {
  if (!count || count <= 0) return null
  return count >= 1000 ? `${(count / 1000).toFixed(1)}k` : String(count)
}

export function CaseArchiveCard({ item, index, active, score, crimeLabel, difficultyLabel, onOpen, onDelete }: CaseArchiveCardProps) {
  const tokens = formatTokens(item.generation_tokens)
  const solvedScore = item.solved ? (item.best_score ?? (score ? Number(score) : null)) : null
  return (
    <article className={`archive-record${active ? ' is-active' : ''}${item.solved ? ' is-solved' : ''}`}>
      <button className="archive-record-main" type="button" onClick={onOpen}>
        <span className="archive-record-folio">
          <small>CASE</small>
          <b>{item.id === 'tutorial_001' ? 'T-01' : `A-${String(index + 1).padStart(2, '0')}`}</b>
        </span>
        <span className="archive-record-content">
          <span className="archive-record-heading">
            <strong>{item.title}</strong>
            {item.is_tutorial && <em><Icons.badgeCheck size={12} />入门档案</em>}
          </span>
          <span className="archive-record-description">{crimeLabel}调查 · {difficultyLabel}级 · 建档于 {formatDate(item.generated_at)}</span>
          <span className="archive-record-line">
            <span><Icons.search size={13} /> {item.clue_count} 条线索</span>
            <span><Icons.users size={13} /> {item.character_count} 位相关人物</span>
            {tokens && <span className="archive-record-score" title={`生成该案卷消耗约 ${item.generation_tokens} tokens`}><Icons.sparkles size={13} /> {tokens} tokens</span>}
            {solvedScore != null && <span className="archive-record-score"><Icons.trophy size={13} /> {solvedScore} 分</span>}
          </span>
          {item.solved && <span className="archive-stamp" aria-label="此案已侦破">已侦破</span>}
        </span>
        <span className="archive-record-arrow"><Icons.arrowLeft size={16} /></span>
      </button>
      {item.id !== 'tutorial_001' && item.id !== 'short_001' && (
        <button className="archive-record-delete" type="button" onClick={onDelete} aria-label={`删除案件 ${item.title}`} title="删除案件">
          <Icons.trash size={14} />
        </button>
      )}
    </article>
  )
}
