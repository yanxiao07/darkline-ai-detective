import { useState } from 'react'
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'
import { useTutorialStore } from '../../stores/tutorialStore'
import { api } from '../../services/api'
import type { Case } from '../../types'
import { playerVisibleClueTags } from '../../types'
import { Icons, SiteIcon } from '../ui/icons'
import ImagePreviewDialog from '../sites/ImagePreviewDialog'
import { formatRemaining, useCountdown } from '../../hooks/useCountdown'

export default function Sidebar({ caseData }: { caseData: Case }) {
  const { activeSidebarTab, setActiveTab } = useUIStore()
  const { discoveredClueIds, timelineUnlocked, theories } = useInvestigationStore()

  const discovered = new Set(discoveredClueIds)
  const timelineRevealed = timelineUnlocked
    ? caseData.timeline.filter(e => !e.source_clue_id || discovered.has(e.source_clue_id)).length
    : 0

  const tabs = [
    { key: 'clues' as const, label: '线索', count: `${discoveredClueIds.length}/${caseData.total_clues ?? caseData.clues.length}`, icon: Icons.search },
    { key: 'characters' as const, label: '人物', count: String(caseData.characters.length), icon: Icons.users },
    { key: 'timeline' as const, label: '时间线', count: timelineUnlocked ? `${timelineRevealed}/${caseData.timeline.length}` : '锁定', icon: Icons.clock },
    { key: 'theories' as const, label: '推理', count: String(theories.length), icon: Icons.brain },
    { key: 'assist' as const, label: '线人', count: 'AI', icon: Icons.messageSquare },
  ]

  return (
    <aside className="dt-sidebar">
      <div className="dt-sidebar-tabs" role="tablist" aria-label="调查侧栏">
        {tabs.map(tab => {
          const Icon = tab.icon
          return (
            <button
              key={tab.key}
              type="button"
              className={`dt-sidebar-tab${activeSidebarTab === tab.key ? ' dt-sidebar-tab-active' : ''}`}
              onClick={() => {
                setActiveTab(tab.key)
                if (tab.key === 'timeline') useTutorialStore.getState().checkAutoComplete('timeline_viewed')
              }}
              role="tab"
              aria-selected={activeSidebarTab === tab.key}
            >
              <Icon size={15} strokeWidth={1.9} />
              <span>{tab.label}</span>
              <span className="dt-sidebar-count">{tab.count}</span>
            </button>
          )
        })}
      </div>
      <div className="dt-sidebar-content">
        {activeSidebarTab === 'clues' && <ClueList caseData={caseData} />}
        {activeSidebarTab === 'characters' && <CharacterList caseData={caseData} />}
        {activeSidebarTab === 'timeline' && <TimelineList caseData={caseData} />}
        {activeSidebarTab === 'theories' && <TheoryHistory />}
        {activeSidebarTab === 'assist' && <AIAssist caseData={caseData} />}
      </div>
    </aside>
  )
}

const TAG_CN: Record<string, string> = {
  alibi: '不在场证明',
  motive: '作案动机',
  method: '作案手法',
  identity: '身份',
  timeline: '时间线',
  forensic: '法医证据',
  financial: '财务',
  witness: '目击',
  suspect: '嫌疑人',
  victim: '受害者',
  relationship: '人际关系',
  secret: '秘密',
  evidence: '物证',
  location: '地点',
  weapon: '凶器',
}

function tagLabel(t: string) {
  return TAG_CN[t] || t
}

const SITE_CN: Record<string, string> = {
  email: 'QQ邮箱',
  chat: '微信',
  social: '新浪微博',
  news: '热点新闻',
  police_db: '公安系统',
  bank: '网上银行',
  map: '地图',
  generic: '其他',
}

function ClueList({ caseData }: { caseData: Case }) {
  const { discoveredClueIds } = useInvestigationStore()
  const { showClueDiscovery } = useUIStore()
  const discovered = caseData.clues.filter(c => discoveredClueIds.includes(c.id))
  const undiscovered = caseData.clues.filter(c => !discoveredClueIds.includes(c.id))
  const isHard = caseData.difficulty === 'hard'

  const handleClick = (clue: typeof caseData.clues[number]) => {
    showClueDiscovery(clue, clue.analysis || '暂无分析')
    useTutorialStore.getState().checkAutoComplete('sidebar_clue_clicked')
  }

  return (
    <div className="dt-sidebar-pane">
      {discovered.length === 0 && (
        <div className="dt-sidebar-empty">
          <Icons.search size={28} strokeWidth={1.5} />
          <strong>尚未发现线索</strong>
          <span>浏览虚拟网站，点击高亮内容收集证据。</span>
        </div>
      )}

      {discovered.map(clue => (
        <button
          key={clue.id}
          type="button"
          className="dt-sidebar-card dt-clue-card-found"
          onClick={() => handleClick(clue)}
        >
          <div className="dt-sidebar-card-title">
            <Icons.pin size={14} />
            <span>{clue.title}</span>
            {(clue.tier || 1) >= 3 && <span className="dt-tier-badge is-core">核心</span>}
            {clue.tier === 2 && <span className="dt-tier-badge">推理</span>}
          </div>
          <div className="dt-sidebar-tags">
            {playerVisibleClueTags(clue.tags).map(t => (
              <span key={t} className="dt-sidebar-tag">{tagLabel(t)}</span>
            ))}
          </div>
          <div className="dt-sidebar-meta">
            <SiteIcon siteType={clue.site_type} size={13} />
            <span>{SITE_CN[clue.site_type] || clue.site_type}</span>
            {clue.difficulty_to_find === 'hidden' && <span>隐藏</span>}
          </div>
        </button>
      ))}

      {undiscovered.length > 0 && discovered.length > 0 && (
        <section className="dt-sidebar-section">
          <div className="dt-sidebar-section-head">
            <span>未发现线索</span>
            <span>{undiscovered.length}</span>
            {isHard && <span className="dt-sidebar-warn">自行探索</span>}
          </div>
          {undiscovered.map(clue => (
            <div key={clue.id} className="dt-sidebar-card dt-sidebar-card-locked">
              <div className="dt-sidebar-card-title">
                <Icons.lock size={14} />
                <span>未知线索</span>
              </div>
              {!isHard && (
                <div className="dt-sidebar-meta">
                  <SiteIcon siteType={clue.site_type} size={13} />
                  <span>{SITE_CN[clue.site_type] || clue.site_type}</span>
                </div>
              )}
            </div>
          ))}
        </section>
      )}
    </div>
  )
}

function CharacterList({ caseData }: { caseData: Case }) {
  const ROLE_LABELS: Record<string, string> = {
    victim: '受害者',
    suspect: '嫌疑人',
    witness: '证人',
    perpetrator: '真凶',
    bystander: '旁观者',
  }
  const { phase } = useInvestigationStore()
  const [preview, setPreview] = useState<{ src: string; description: string } | null>(null)

  return (
    <div className="dt-sidebar-pane">
      {caseData.characters.map(char => (
        <div key={char.id} className="dt-person-card">
          <div className="dt-person-avatar">
            {(char as unknown as { portrait_url?: string }).portrait_url
              ? <button
                  type="button"
                  className="dt-person-portrait-trigger"
                  onClick={() => setPreview({ src: (char as unknown as { portrait_url: string }).portrait_url, description: `${char.name} · 人物肖像` })}
                  aria-label={`放大查看${char.name}的人物肖像`}
                  title="点击放大查看人物肖像"
                >
                  <img src={(char as unknown as { portrait_url?: string }).portrait_url} alt={char.name} style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: '50%' }} />
                </button>
              : char.name[0]}
          </div>
          <div className="dt-person-main">
            <div className="dt-person-name">{char.name}</div>
            <div className="dt-person-sub">{char.age}岁 · {char.occupation}</div>
            <span className="dt-sidebar-tag">{
              char.role_in_case === 'perpetrator' && phase !== 'case_closed'
                ? ROLE_LABELS.suspect
                : ROLE_LABELS[char.role_in_case] || char.role_in_case
            }</span>
          </div>
        </div>
      ))}
      {preview && <ImagePreviewDialog src={preview.src} description={preview.description} onClose={() => setPreview(null)} />}
    </div>
  )
}

function TimelineList({ caseData }: { caseData: Case }) {
  const { discoveredClueIds, timelineUnlocked } = useInvestigationStore()
  const discovered = new Set(discoveredClueIds)

  if (!timelineUnlocked) {
    return (
      <div className="dt-sidebar-empty">
        <Icons.lock size={30} strokeWidth={1.5} />
        <strong>时间线已锁定</strong>
        <span>提交正确的推理后，将解锁完整案件时间线。</span>
      </div>
    )
  }

  const visibleEvents = caseData.timeline.map((event, i) => {
    const isLocked = event.source_clue_id && !discovered.has(event.source_clue_id)
    return { event, index: i, isLocked }
  })

  const revealedCount = visibleEvents.filter(e => !e.isLocked).length

  return (
    <div className="dt-sidebar-pane">
      <div className="dt-sidebar-section-head">
        <span className="dt-icon-label"><Icons.unlock size={13} />时间线已解锁</span>
        <span>{revealedCount}/{caseData.timeline.length}</span>
      </div>
      {revealedCount === 0 && (
        <div className="dt-sidebar-empty">
          <Icons.clock size={28} strokeWidth={1.5} />
          <strong>等待更多事件</strong>
          <span>发现相关线索后，这里会显示可确认的时间节点。</span>
        </div>
      )}
      {visibleEvents.map(({ event, index: i, isLocked }) => (
        <div key={event.id} className="dt-timeline-row">
          <div className="dt-timeline-rail">
            <div className={`dt-timeline-dot${isLocked ? ' dt-timeline-dot-locked' : event.confirmed ? ' dt-timeline-dot-confirmed' : ''}`} />
            {i < caseData.timeline.length - 1 && <div className="dt-timeline-line" />}
          </div>
          <div className="dt-timeline-body">
            {isLocked ? (
              <>
                <div className="dt-timeline-time">未知时间</div>
                <div className="dt-timeline-text dt-muted-text">未解锁，需要发现相关线索。</div>
              </>
            ) : (
              <>
                <div className="dt-timeline-time">{event.timestamp}</div>
                <div className={`dt-timeline-text${event.confirmed ? ' dt-timeline-text-confirmed' : ''}`}>
                  {event.description}
                </div>
              </>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}

function TheoryHistory() {
  const { theories } = useInvestigationStore()

  if (theories.length === 0) {
    return (
      <div className="dt-sidebar-empty">
        <Icons.brain size={30} strokeWidth={1.5} />
        <strong>尚未提交推理</strong>
        <span>在顶部点击“提交推理”，留下你的当前判断。</span>
      </div>
    )
  }

  return (
    <div className="dt-sidebar-pane">
      {[...theories].reverse().map((t, i) => (
        <div key={t.id || i} className="dt-theory-history-card">
          <div className="dt-theory-history-score">
            <span>评分 {t.score}/10</span>
            {i === 0 && (t.score || 0) >= 7 && <span className="dt-sidebar-tag dt-tag-green">正确</span>}
            {i === 0 && (t.score || 0) < 7 && <span className="dt-sidebar-tag">可重试</span>}
          </div>
          <div className="dt-theory-content">{t.content}</div>
          {t.ai_evaluation && <div className="dt-theory-eval">{t.ai_evaluation}</div>}
          {t.submitted_at && (
            <div className="dt-sidebar-meta">
              <Icons.clock size={12} />
              <span>{new Date(t.submitted_at).toLocaleString('zh-CN')}</span>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

function AIAssist({ caseData }: { caseData: Case }) {
  const {
    investigationId,
    discoveredClueIds,
    addClueToBoard,
    boardClues,
    reasoningDeadline,
    setReasoningDeadline,
  } = useInvestigationStore()
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState('')
  const [loading, setLoading] = useState(false)
  const [analyzeLoading, setAnalyzeLoading] = useState(false)
  const [briefingLoading, setBriefingLoading] = useState(false)
  const remaining = useCountdown(reasoningDeadline)

  const quickQuestions = [
    '这些线索有什么猫腻？',
    '你觉得谁最可疑？',
    '时间对得上吗？',
    '下一步我该查什么？',
    '有没有我漏掉的细节？',
  ]

  const handleAsk = async (q?: string) => {
    const qText = q || question
    if (!qText.trim() || !investigationId) return
    setLoading(true)
    setAnswer('')
    try {
      const res = await api.assistPlayer(investigationId, qText.trim())
      setAnswer(res.answer)
    } catch {
      setAnswer('老鬼不在，回头再来找。')
    }
    setLoading(false)
  }

  const handleAnalyze = async () => {
    if (!investigationId) return
    setAnalyzeLoading(true)
    try {
      const result = await api.analyzeConnections(investigationId)
      setAnswer(
        '老鬼翻了翻他的消息本...\n\n' +
        result.summary +
        '\n\n' +
        result.groups.map((g: { theme: string; explanation: string; clue_ids: string[] }) =>
          `**▸ ${g.theme}**: ${g.explanation}`
        ).join('\n') +
        (result.contradictions.length > 0
          ? '\n\n**有矛盾**:\n' + result.contradictions.map((c: { description: string }) => `• ${c.description}`).join('\n')
          : '') +
        '\n\n抓紧时间，情报会过期的。'
      )
      const timeMap: Record<string, number> = { easy: 10, medium: 7, hard: 5 }
      const minutes = timeMap[caseData.difficulty] || 8
      const deadline = Date.now() + minutes * 60 * 1000
      if (setReasoningDeadline) setReasoningDeadline(deadline)
      if (result.suggested_connections?.length > 0) {
        result.suggested_connections.forEach((conn: { from: string; to: string; reason: string }, i: number) => {
          const existingFrom = boardClues.find(bc => bc.clueId === conn.from)
          const existingTo = boardClues.find(bc => bc.clueId === conn.to)
          const col = i % 3
          const row = Math.floor(i / 3)
          if (!existingFrom) addClueToBoard(conn.from, 80 + col * 140, 80 + row * 100)
          if (!existingTo) addClueToBoard(conn.to, 80 + col * 140, 80 + row * 100)
        })
      }
    } catch {
      setAnswer('老鬼说他今天不方便...回头再试。')
    }
    setAnalyzeLoading(false)
  }

  const handleParallelBriefing = async () => {
    if (!investigationId) return
    setBriefingLoading(true)
    setAnswer('')
    try {
      const result = await api.parallelAnalysis(investigationId)
      const agentLines = result.agents.map(agent => {
        const output = typeof agent.output === 'string'
          ? agent.output
          : JSON.stringify(agent.output, null, 2)
        return `【${agent.name}】\n${output}`
      })
      setAnswer(
        `并发调查简报 ${result.discovered_count}/${result.total_clues}\n\n` +
        agentLines.join('\n\n') +
        '\n\n下一步:\n' +
        result.next_actions.map(item => `• ${item}`).join('\n')
      )
    } catch {
      setAnswer('并发简报暂时生成失败，可能是模型连接或后端服务忙。')
    }
    setBriefingLoading(false)
  }

  return (
    <div className="dt-assist-pane">
      <div className="dt-assist-contact">
        <div className="dt-assist-avatar">OG</div>
        <div className="dt-person-main">
          <div className="dt-person-name">线人 · 老鬼</div>
          <div className="dt-person-sub">情报贩子，消息不一定可靠</div>
        </div>
        {reasoningDeadline && remaining > 0 && (
          <div className="dt-sidebar-tag">
            <Icons.clock size={12} />
            {formatRemaining(remaining)}
          </div>
        )}
      </div>

      <div className="dt-quick-list">
        <div className="dt-sidebar-section-head">
          <span>找老鬼打听</span>
        </div>
        {quickQuestions.map((q, i) => (
          <button key={i} type="button" className="dt-quick-question" onClick={() => handleAsk(q)}>
            <Icons.message size={13} />
            <span>{q}</span>
          </button>
        ))}
      </div>

      <div className="dt-assist-input-row">
        <input
          className="dt-assist-input"
          placeholder="想问老鬼什么..."
          value={question}
          onChange={e => setQuestion(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') handleAsk() }}
        />
        <button className="dt-assist-send" onClick={() => handleAsk()} disabled={loading}>
          {loading ? '...' : <><Icons.send size={13} />打听</>}
        </button>
      </div>

      <button className="dt-assist-analyze" onClick={handleParallelBriefing} disabled={briefingLoading}>
        {briefingLoading ? '并发分析中...' : <><Icons.sparkles size={14} />生成并发调查简报</>}
      </button>

      {discoveredClueIds.length >= 3 && (
        <button className="dt-assist-analyze" onClick={handleAnalyze} disabled={analyzeLoading}>
          {analyzeLoading ? '老鬼在查...' : <><Icons.brain size={14} />让老鬼理一理线索</>}
        </button>
      )}

      {reasoningDeadline && remaining > 0 && (
        <div className="dt-assist-deadline">
          老鬼的情报有时效，请在 {Math.ceil(remaining / 60000)} 分钟内提交推理
        </div>
      )}

      {answer ? (
        <div className="dt-assist-answer">{answer}</div>
      ) : (
        <div className="dt-sidebar-empty dt-assist-empty">
          <Icons.eye size={30} strokeWidth={1.5} />
          <strong>老鬼的消息铺子</strong>
          <span>打听情报、理线索、找破绽，但他的话不一定靠谱。</span>
        </div>
      )}
    </div>
  )
}
