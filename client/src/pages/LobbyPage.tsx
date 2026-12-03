import { ApiError, type GenerationStatus } from '../services/api'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArchiveInspector } from '../components/archive/ArchiveInspector'
import { ArchiveSidebar } from '../components/archive/ArchiveSidebar'
import { ArchiveTopbar } from '../components/archive/ArchiveTopbar'
import { CaseArchiveCard } from '../components/archive/CaseArchiveCard'
import { Icons } from '../components/ui/icons'
import { api } from '../services/api'
import { getMuted, playLobbyAmbient, playUiSound, toggleMute } from '../services/audioManager'
import type { CaseListItem, CrimeType } from '../types'

const DIFFICULTY_LABELS: Record<string, string> = {
  easy: '简单',
  medium: '中等',
  hard: '困难',
}

const DIFFICULTY_NOTES: Record<string, string> = {
  easy: '单层真相，适合热身',
  medium: '双层误导，推荐体验',
  hard: '多重反转，线索更隐蔽',
}

const CRIME_LABELS: Record<string, string> = {
  murder: '谋杀',
  theft: '盗窃',
  kidnapping: '绑架',
  fraud: '欺诈',
  conspiracy: '阴谋',
  missing_person: '失踪',
  arson: '纵火',
  accident: '事故',
  blackmail: '勒索',
}

const CRIME_TYPE_OPTIONS: Array<{ value: CrimeType; note: string }> = [
  { value: 'theft', note: '失物、调包与侵入痕迹' },
  { value: 'fraud', note: '资金、身份与数字骗局' },
  { value: 'missing_person', note: '失联轨迹与隐藏去向' },
  { value: 'kidnapping', note: '勒索、行踪与营救窗口' },
  { value: 'blackmail', note: '秘密、胁迫与利益交换' },
  { value: 'arson', note: '火场、纵火与毁损证据' },
  { value: 'accident', note: '意外表象下的责任链条' },
  { value: 'conspiracy', note: '多人协作与利益网络' },
  { value: 'murder', note: '死亡真相与作案闭环' },
]

const RUN_KEY = 'darkline.generationRun'
const STEP_NAMES: Record<string, string> = {
  skeleton: '案件骨架', characters: '人物', timeline: '时间线', clues: '证据与推理',
  sites: '站点', site: '站点', validate: '剧情审核', review: '剧情审核',
  assemble: '组装案卷', title: '案名', case_validation: '发布校验', publication: '写入案卷',
}

const PAGE_SIZE = 8

const DIFFICULTY_FILTERS: { key: 'all' | 'easy' | 'medium' | 'hard'; label: string }[] = [
  { key: 'all', label: '全部' },
  { key: 'easy', label: '简单' },
  { key: 'medium', label: '中等' },
  { key: 'hard', label: '困难' },
]

function readableError(error: unknown) {
  if (error instanceof Error && error.message) return error.message
  return '操作暂时没有完成，请检查服务端和模型连接。'
}

export default function LobbyPage() {
  const [cases, setCases] = useState<CaseListItem[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [runId, setRunId] = useState(() => sessionStorage.getItem(RUN_KEY))
  const [status, setStatus] = useState<GenerationStatus | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [disconnected, setDisconnected] = useState(false)
  const activePost = useRef<string | null>(null)
  const generating = submitting || (!!runId && (disconnected || !status || (status.status === 'running' && status.writer_active)))
  const [difficulty, setDifficulty] = useState('medium')
  const [crimeType, setCrimeType] = useState<CrimeType>('theft')
  const [error, setError] = useState('')
  const [createOpen, setCreateOpen] = useState(Boolean(runId))
  const [inspectorOpen, setInspectorOpen] = useState(false)
  const [muted, setMuted] = useState(getMuted())
  const [query, setQuery] = useState('')
  const [difficultyFilter, setDifficultyFilter] = useState<'all' | 'easy' | 'medium' | 'hard'>('all')
  const [page, setPage] = useState(1)
  const navigate = useNavigate()

  const loadCases = useCallback(async () => {
    try {
      const data = await api.listCases()
      setCases(data.cases)
      setError('')
    } catch (loadError: unknown) {
      setError(readableError(loadError))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const loadTimer = window.setTimeout(() => { void loadCases() }, 0)
    playLobbyAmbient()
    return () => window.clearTimeout(loadTimer)
  }, [loadCases])

  useEffect(() => {
    if (!runId) return
    let stopped = false
    let timer: number
    const poll = async () => {
      try {
        const current = await api.generationStatus(runId)
        if (stopped) return
        setStatus(current)
        setDisconnected(false)
        if (current.status === 'completed' && current.case_id && !activePost.current) {
          sessionStorage.removeItem(RUN_KEY)
          navigate(`/case/${current.case_id}`)
          return
        }
        if (current.status !== 'running' && !activePost.current) return
      } catch (reason) {
        if (!stopped && !activePost.current) {
          if (reason instanceof ApiError && reason.status === 404) {
            sessionStorage.removeItem(RUN_KEY)
            setRunId(null)
            setStatus(null)
            return
          }
          setDisconnected(true)
        }
      }
      if (!stopped) timer = window.setTimeout(poll, 2000)
    }
    void poll()
    return () => { stopped = true; window.clearTimeout(timer) }
  }, [runId, navigate, submitting])

  const totals = useMemo(() => {
    const clueCount = cases.reduce((sum, item) => sum + item.clue_count, 0)
    const solvedCount = cases.filter(item => item.solved || localStorage.getItem(`best_score_${item.id}`)).length
    return { caseCount: cases.length, clueCount, solvedCount }
  }, [cases])

  const selectedCase = cases.find(item => item.id === selectedId) ?? cases[0]
  const effectiveSelectedId = selectedCase?.id ?? null

  // 卷宗目录：搜索 + 难度筛选 + 分页（案件增多时保持页面长度稳定）
  const filteredCases = cases.filter(item => {
    const matchQuery = !query.trim()
      || item.title.toLowerCase().includes(query.trim().toLowerCase())
      || item.id.toLowerCase().includes(query.trim().toLowerCase())
    const matchDifficulty = difficultyFilter === 'all' || item.difficulty === difficultyFilter
    return matchQuery && matchDifficulty
  })
  const pageCount = Math.max(1, Math.ceil(filteredCases.length / PAGE_SIZE))
  const safePage = Math.min(page, pageCount)
  const pageCases = filteredCases.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  const handleGenerate = async (resume = false) => {
    if (activePost.current) return
    const id = resume && runId ? runId : Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, '0')).join('')
    activePost.current = id
    sessionStorage.setItem(RUN_KEY, id)
    setRunId(id)
    setStatus(null)
    setSubmitting(true)
    setDisconnected(false)
    setError('')
    try {
      playUiSound('submit')
      const result = resume ? await api.resumeGeneration(id) : await api.generateCase(difficulty, crimeType, id)
      sessionStorage.removeItem(RUN_KEY)
      navigate(`/case/${result.case_id}`)
    } catch (generateError: unknown) {
      setDisconnected(true)
      setError(readableError(generateError))
    } finally {
      activePost.current = null
      setSubmitting(false)
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await api.deleteCase(id)
      setCases(previous => previous.filter(item => item.id !== id))
      setError('')
    } catch (deleteError: unknown) {
      setError(readableError(deleteError))
    }
  }

  const openCase = (item: CaseListItem | undefined = selectedCase) => {
    if (item) navigate(`/case/${item.id}`)
  }

  return (
    <main className="archive-workspace">
      <ArchiveSidebar
        cases={cases}
        selectedId={effectiveSelectedId}
        onSelect={setSelectedId}
        onCreate={() => { setError(''); setCreateOpen(true) }}
        onNavigate={navigate}
        muted={muted}
        onToggleMute={() => { toggleMute(); setMuted(getMuted()) }}
      />

      <div className="archive-app-shell">
        <ArchiveTopbar
          selectedCase={selectedCase}
          caseCount={totals.caseCount}
          onCreate={() => { setError(''); setCreateOpen(true) }}
          onNavigate={navigate}
          onOpenInspector={() => setInspectorOpen(true)}
        />

        <div className="archive-content">
          <section className="archive-reading-pane" aria-labelledby="archive-page-title">
            <div className="archive-page-intro">
              <div className="archive-page-copy">
                <span className="archive-eyebrow">SHADOW THREAD / CASE LIBRARY</span>
                <h2 id="archive-page-title">每一份案卷，<br /><em>都藏着另一条暗线。</em></h2>
                <p>在分散的数字痕迹之间建立联系。阅读人物说法，核对时间，进入虚拟网站，逐步还原事实。</p>
                <div className="archive-page-actions">
                  <button className="archive-primary-action" type="button" onClick={() => openCase()} disabled={!selectedCase}>
                    <Icons.eye size={16} />查看当前案卷
                  </button>
                  <span className="archive-page-caption"><Icons.lock size={13} /> 调查过程会保留在本地</span>
                </div>
              </div>
              <div className="archive-page-art archive-page-art-original" aria-hidden="true">
                <img src="/assets/archive/darkline-bookplate-v1.png" alt="" />
                <span className="archive-art-caption">TRACES INTO THREADS<br /><b>DARKLINE / ARCHIVE ROOM</b></span>
              </div>
            </div>

            <div className="archive-rule" aria-hidden="true"><i /><span>档案目录</span><i /></div>

            <section className="archive-library" aria-labelledby="case-library-title">
              <header className="archive-section-header">
                <div>
                  <span className="archive-eyebrow">CASE REGISTER</span>
                  <h3 id="case-library-title">案件卷宗</h3>
                </div>
                <span className="archive-section-count">{String(filteredCases.length).padStart(2, '0')} 份记录</span>
              </header>

              <div className="archive-toolbar">
                <div className="archive-search">
                  <Icons.search size={14} />
                  <input
                    value={query}
                    onChange={e => { setQuery(e.target.value); setPage(1) }}
                    placeholder="搜索案件标题或编号..."
                    aria-label="搜索案件"
                  />
                  {query && (
                    <button type="button" onClick={() => { setQuery(''); setPage(1) }} aria-label="清空搜索"><Icons.x size={13} /></button>
                  )}
                </div>
                <div className="archive-filter-tabs" role="group" aria-label="按难度筛选">
                  {DIFFICULTY_FILTERS.map(f => (
                    <button
                      key={f.key}
                      type="button"
                      className={difficultyFilter === f.key ? 'is-active' : ''}
                      onClick={() => { setDifficultyFilter(f.key); setPage(1) }}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              </div>

              {error && !createOpen && <div className="archive-error" role="alert"><Icons.warning size={15} />{error}</div>}
              {loading ? (
                <div className="archive-record-skeleton" aria-busy="true" aria-label="正在读取档案">
                  {[1, 2, 3].map(item => <div className="archive-skeleton-line" key={item}><i /><span><b /><em /></span></div>)}
                </div>
              ) : filteredCases.length === 0 ? (
                query || difficultyFilter !== 'all' ? (
                  <div className="archive-empty-state">
                    <img src="/assets/archive/goya-sleep-of-reason.jpg" alt="" />
                    <div><Icons.search size={25} /><strong>没有匹配的卷宗</strong><p>换个关键词，或清除筛选条件再试。</p><button type="button" onClick={() => { setQuery(''); setDifficultyFilter('all'); setPage(1) }}><Icons.x size={15} />清除筛选</button></div>
                  </div>
                ) : (
                  <div className="archive-empty-state">
                    <img src="/assets/archive/goya-sleep-of-reason.jpg" alt="" />
                    <div><Icons.archive size={25} /><strong>档案柜还没有记录</strong><p>建立第一份调查案卷，暗线才会开始浮出水面。</p><button type="button" onClick={() => setCreateOpen(true)}><Icons.plus size={15} />新建调查</button></div>
                  </div>
                )
              ) : (
                <>
                  <div className="archive-record-list" role="list">
                    {pageCases.map((item, index) => (
                      <CaseArchiveCard
                        key={item.id}
                        item={item}
                        index={(safePage - 1) * PAGE_SIZE + index}
                        active={item.id === effectiveSelectedId}
                        score={localStorage.getItem(`best_score_${item.id}`)}
                        crimeLabel={CRIME_LABELS[item.crime_type] || item.crime_type}
                        difficultyLabel={DIFFICULTY_LABELS[item.difficulty] || item.difficulty}
                        onOpen={() => { setSelectedId(item.id); openCase(item) }}
                        onDelete={() => { void handleDelete(item.id) }}
                      />
                    ))}
                  </div>
                  {pageCount > 1 && (
                    <nav className="archive-pagination" aria-label="卷宗分页">
                      <button type="button" disabled={safePage <= 1} onClick={() => setPage(safePage - 1)}>上一页</button>
                      <span>第 {safePage} / {pageCount} 页</span>
                      <button type="button" disabled={safePage >= pageCount} onClick={() => setPage(safePage + 1)}>下一页</button>
                    </nav>
                  )}
                </>
              )}
            </section>
          </section>

          <aside className="archive-overview-rail" aria-label="当前档案概览">
            <div className="archive-rail-heading"><span>档案概览</span><Icons.fileClock size={16} /></div>
            <div className="archive-rail-selected">
              <span className="archive-eyebrow">CURRENT FILE</span>
              <strong>{selectedCase?.title || '等待选中案卷'}</strong>
              <p>{selectedCase ? `${CRIME_LABELS[selectedCase.crime_type] || selectedCase.crime_type}调查 / ${DIFFICULTY_LABELS[selectedCase.difficulty] || selectedCase.difficulty}级` : '从左侧目录选择一个案件。'}</p>
              {selectedCase && <button type="button" onClick={() => openCase()}><span>进入调查</span><Icons.arrowLeft size={15} /></button>}
            </div>
            <div className="archive-rail-metrics">
              <div><span>案卷</span><strong>{totals.caseCount}</strong><small>已建档</small></div>
              <div><span>线索</span><strong>{totals.clueCount}</strong><small>总计</small></div>
              <div><span>调查</span><strong>{totals.solvedCount}</strong><small>有评分</small></div>
            </div>
            <div className="archive-rail-note">
              <Icons.lightbulb size={15} />
              <p>先找时间线里的不一致，再回到人物关系中寻找动机。</p>
            </div>
            <button className="archive-open-console" type="button" onClick={() => setInspectorOpen(true)}><Icons.briefcase size={15} />打开控制台</button>
          </aside>
        </div>
      </div>

      {createOpen && (
        <div className="archive-create-layer" onMouseDown={event => { if (event.target === event.currentTarget && !generating) setCreateOpen(false) }}>
          <section className="archive-create-drawer" role="dialog" aria-modal="true" aria-labelledby="create-case-title">
            <header className="archive-create-header">
              <div><span className="archive-eyebrow">NEW INVESTIGATION / 01</span><h2 id="create-case-title">建立一份新案卷</h2></div>
              <button className="archive-round-button" type="button" onClick={() => setCreateOpen(false)} disabled={generating} aria-label="关闭新建案卷" title="关闭"><Icons.x size={18} /></button>
            </header>
            <div className="archive-create-body">
              <p className="archive-create-lead">选择调查密度。案件中的人物、时间线、数字痕迹和误导线索将由推理引擎共同编排。</p>
              <div className="archive-difficulty-list" role="group" aria-label="选择案件难度">
                {(['easy', 'medium', 'hard'] as const).map(level => (
                  <button key={level} type="button" className={difficulty === level ? 'is-active' : ''} onClick={() => setDifficulty(level)} disabled={generating}>
                    <span className="archive-difficulty-mark"><i /></span><span><strong>{DIFFICULTY_LABELS[level]}</strong><small>{DIFFICULTY_NOTES[level]}</small></span><Icons.arrowLeft size={15} />
                  </button>
                ))}
              </div>
              <div className="archive-crime-type-picker" role="group" aria-labelledby="crime-type-label">
                <span className="archive-picker-label" id="crime-type-label">案件类型</span>
                <div className="archive-crime-type-list">
                  {CRIME_TYPE_OPTIONS.map(option => (
                    <button
                      key={option.value}
                      type="button"
                      className={crimeType === option.value ? 'is-active' : ''}
                      onClick={() => setCrimeType(option.value)}
                      disabled={generating}
                    >
                      <span>{CRIME_LABELS[option.value]}</span>
                      <small>{option.note}</small>
                    </button>
                  ))}
                </div>
              </div>
              {runId && (
                <div className="archive-generation-status" aria-live="polite" aria-busy={generating}>
                  <div>{disconnected ? '等待重新连接生成记录…' : status ? `${STEP_NAMES[status.step?.split(':')[0] ?? ''] ?? '生成任务'} · 已完成 ${status.completed_stages.length}/7 个作者阶段` : '等候运行记录'}</div>
                  {status && <small>已知用量 {status.usage.known_total_tokens} token · 未知用量 {status.usage.unknown_usage_calls} 次</small>}
                  {status && !generating && <p>{status.resumable ? '运行已暂停，可从已保存的阶段继续。' : '运行已结束。'}</p>}
                  {status?.resumable && !generating && <button type="button" onClick={() => void handleGenerate(true)}>继续此任务（可能产生费用）</button>}
                </div>
              )}
              {error && <div className="archive-error" role="alert"><Icons.warning size={15} />{error}</div>}
              <button className="archive-generate-action" type="button" onClick={() => { void handleGenerate() }} disabled={generating}><Icons.sparkles size={16} />{generating ? '正在整理案卷...' : '开始生成案件'}</button>
              <small className="archive-create-footnote"><Icons.shield size={13} /> API 密钥和调查数据不会显示在档案目录中</small>
            </div>
          </section>
        </div>
      )}

      <ArchiveInspector open={inspectorOpen} cases={cases} selectedCase={selectedCase} clueCount={totals.clueCount} solvedCount={totals.solvedCount} onClose={() => setInspectorOpen(false)} onOpenCase={() => { setInspectorOpen(false); openCase() }} />
    </main>
  )
}
