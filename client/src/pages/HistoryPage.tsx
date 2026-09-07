import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../services/api'
import { Icons } from '../components/ui/icons'
import type { InvestigationListItem } from '../types'

const PAGE_SIZE = 20

const PHASE_LABELS: Record<string, string> = {
  briefing: '简报', exploration: '调查中', analysis: '分析中', theory_building: '推理中',
  case_closed: '已关闭',
}

function formatDuration(seconds: number) {
  const totalSeconds = Math.max(0, Math.round(seconds || 0))
  if (totalSeconds < 60) return `${totalSeconds} 秒`
  return `${Math.floor(totalSeconds / 60)} 分钟`
}

export default function HistoryPage() {
  const [items, setItems] = useState<InvestigationListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [page, setPage] = useState(1)
  const navigate = useNavigate()

  useEffect(() => {
    api.listInvestigations().then(setItems).catch(console.error).finally(() => setLoading(false))
  }, [])

  const pageCount = Math.max(1, Math.ceil(items.length / PAGE_SIZE))
  const safePage = Math.min(page, pageCount)
  const pageItems = items.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  return (
    <div className="hist-page">
      <header className="hist-header">
        <button className="wb-button" type="button" onClick={() => navigate('/')}>
          <Icons.arrowLeft size={14} />返回首页
        </button>
        <div className="hist-title-group">
          <span className="wb-eyebrow">INVESTIGATION LOG</span>
          <h1 className="hist-title">调查记录</h1>
        </div>
        <span style={{ width: 92 }} aria-hidden="true" />
      </header>

      {loading ? (
        <div className="hist-empty" role="status" aria-busy="true">正在调阅记录簿...</div>
      ) : items.length === 0 ? (
        <div className="hist-empty">
          <Icons.archive size={30} strokeWidth={1.3} />
          <span>记录簿上还没有条目。<br />在大厅建立一份案卷并开始调查后，记录会出现在这里。</span>
        </div>
      ) : (
        <>
          <div className="hist-register" role="list">
            {pageItems.map(item => {
              const archived = item.phase === 'case_closed'
              return (
                <button
                  key={item.id}
                  type="button"
                  role="listitem"
                  className="hist-row"
                  onClick={() => navigate(`/case/${item.case_id}?investigation=${item.id}`)}
                >
                  <div className="hist-row-main">
                    <span className="hist-row-title">{item.case_title}</span>
                    <span className="hist-row-sub">
                      {PHASE_LABELS[item.phase] || item.phase}
                      {item.completed_at ? ` · 用时 ${formatDuration(item.elapsed_seconds)}` : ''}
                    </span>
                  </div>
                  <div className="hist-row-side">
                    <span className="hist-row-clues">线索 {item.discovered_count}/{item.total_clues}</span>
                    {item.score != null && (
                      <span className={`hist-row-score ${item.solved ? 'is-pass' : 'is-fail'}`}>{item.score} 分</span>
                    )}
                    <span className={`hist-row-action ${archived ? 'is-archived' : ''}`}>
                      {archived ? '查看档案' : '继续调查'}
                    </span>
                  </div>
                </button>
              )
            })}
          </div>
          {pageCount > 1 && (
            <nav className="archive-pagination" style={{ maxWidth: 760, margin: '15px auto 0' }} aria-label="记录分页">
              <button type="button" disabled={safePage <= 1} onClick={() => setPage(safePage - 1)}>上一页</button>
              <span>第 {safePage} / {pageCount} 页 · 共 {items.length} 条</span>
              <button type="button" disabled={safePage >= pageCount} onClick={() => setPage(safePage + 1)}>下一页</button>
            </nav>
          )}
        </>
      )}
    </div>
  )
}
