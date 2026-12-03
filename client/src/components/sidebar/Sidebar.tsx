import { useEffect, useRef, useState } from 'react'
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'
import { useTutorialStore } from '../../stores/tutorialStore'
import { api } from '../../services/api'
import type { Case } from '../../types'
import { playerVisibleClueTags } from '../../types'
import { Icons, SiteIcon } from '../ui/icons'
import ImagePreviewDialog from '../sites/ImagePreviewDialog'

export default function Sidebar({ caseData }: { caseData: Case }) {
  const { activeSidebarTab, setActiveTab } = useUIStore()
  const { discoveredClueIds, theories, activeSiteType } = useInvestigationStore()
  const [expanded, setExpanded] = useState(false)
  const toggleButton = useRef<HTMLButtonElement>(null)
  const chatMode = activeSiteType === 'chat'
  const collapsed = chatMode && !expanded

  const tabs = [
    { key: 'clues' as const, label: '线索', count: `${discoveredClueIds.length}/${caseData.total_clues ?? caseData.clues.length}`, icon: Icons.search },
    { key: 'characters' as const, label: '人物', count: String(caseData.characters.length), icon: Icons.users },
    { key: 'timeline' as const, label: '时间线', count: String(caseData.timeline.length), icon: Icons.clock },
    { key: 'theories' as const, label: '推理', count: String(theories.length), icon: Icons.brain },
    { key: 'assist' as const, label: '提示', count: '', icon: Icons.messageSquare },
  ]

  return (
    <aside className={`dt-sidebar${chatMode ? ' is-chat-tools' : ''}${collapsed ? ' is-collapsed' : ''}`} aria-label="调查工具"
      onKeyDown={event => {
        if (chatMode && expanded && event.key === 'Escape' && !event.defaultPrevented) {
          event.stopPropagation(); setExpanded(false); toggleButton.current?.focus({ preventScroll: true })
        }
      }}>
      {chatMode && <div className="dt-sidebar-tools-heading">
        <span>{collapsed ? '工具' : '调查面板'}</span>
        <button ref={toggleButton} type="button" aria-label={collapsed ? '展开调查面板' : '收起调查面板'}
          title={collapsed ? '展开调查面板' : '收起调查面板'} aria-expanded={!collapsed} aria-controls="investigation-tools-content"
          onClick={() => setExpanded(!expanded)}><Icons.arrowLeft size={15} /></button>
      </div>}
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
                setExpanded(true)
                if (tab.key === 'timeline') useTutorialStore.getState().recordReading(useInvestigationStore.getState().investigationId, 'archiveRead')
              }}
              role="tab"
              aria-selected={activeSidebarTab === tab.key}
              aria-controls="investigation-tools-content"
              aria-expanded={chatMode ? !collapsed && activeSidebarTab === tab.key : undefined}
            >
              <Icon size={15} strokeWidth={1.9} />
              <span>{tab.label}</span>
              <span className="dt-sidebar-count">{tab.count}</span>
            </button>
          )
        })}
      </div>
      <div id="investigation-tools-content" className="dt-sidebar-content" hidden={collapsed}>
        {activeSidebarTab === 'clues' && <ClueList caseData={caseData} />}
        {activeSidebarTab === 'characters' && <CharacterList caseData={caseData} />}
        {activeSidebarTab === 'timeline' && <TimelineList caseData={caseData} />}
        {activeSidebarTab === 'theories' && <TheoryHistory />}
        {activeSidebarTab === 'assist' && <AIAssist />}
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

  const handleClick = (clue: typeof caseData.clues[number]) => {
    showClueDiscovery(clue, clue.analysis || '暂无分析')
    useTutorialStore.getState().recordReading(useInvestigationStore.getState().investigationId, 'detailRead', clue.id)
  }

  return (
    <div className="dt-sidebar-pane">
      {discovered.length === 0 && (
        <div className="dt-sidebar-empty">
          <Icons.search size={28} strokeWidth={1.5} />
          <strong>尚未发现线索</strong>
          <span>阅读各处资料，记录值得核对的事实。</span>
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

const timelineKindLabels = {
  actual: '实际时间',
  device_display: '设备读数',
  testimony: '人物说法',
  hypothesis: '待核实',
}

function TimelineList({ caseData }: { caseData: Case }) {
  const { discoveredClueIds, timelineUnlocked, phase } = useInvestigationStore()
  const { showClueDiscovery } = useUIStore()
  const discovered = new Set(discoveredClueIds)
  const archived = phase === 'case_closed' && timelineUnlocked
  const hasDeviceTime = caseData.timeline.some(event => event.time_kind === 'device_display')
  const heading = hasDeviceTime ? '有来源的时间记录' : '已证实时间'

  if (caseData.timeline.length === 0) {
    return (
      <div className="dt-sidebar-empty">
        <Icons.clock size={30} strokeWidth={1.5} />
        <strong>还没有已证实的时间</strong>
        <span>记录带有时间依据的线索后，这里会整理出有来源的事件。完整案情在结案后复盘。</span>
      </div>
    )
  }

  return (
    <div className="dt-sidebar-pane">
      <div className="dt-sidebar-section-head">
        <span className="dt-icon-label"><Icons.clock size={13} />{archived ? '完整案件时间线' : heading}</span>
        <span>{caseData.timeline.length} 条事件</span>
      </div>
      {caseData.timeline.map((event, i) => (
        <div key={event.id} className="dt-timeline-row">
          <div className="dt-timeline-rail">
            <div className={`dt-timeline-dot${event.confirmed ? ' dt-timeline-dot-confirmed' : ''}`} />
            {i < caseData.timeline.length - 1 && <div className="dt-timeline-line" />}
          </div>
          <div className="dt-timeline-body">
            <div className="dt-timeline-time">
              <span>{event.timestamp}</span>
              {event.time_kind && <span className="dt-timeline-kind">{timelineKindLabels[event.time_kind]}</span>}
            </div>
            <div className={`dt-timeline-text${event.confirmed ? ' dt-timeline-text-confirmed' : ''}`}>
              {event.description}
            </div>
            {event.source_clue_id && discovered.has(event.source_clue_id) && (() => {
              const source = caseData.clues.find(clue => clue.id === event.source_clue_id)
              return source ? <button type="button" className="wb-button" onClick={() => showClueDiscovery(source, source.analysis)}>
                查看来源：{source.title}
              </button> : null
            })()}
          </div>
        </div>
      ))}
    </div>
  )
}

function TheoryHistory() {
  const { theories, phase, caseData, discoveredClueIds, totalClues } = useInvestigationStore()
  const { showClueDiscovery } = useUIStore()
  const recorded = new Map(caseData?.clues.filter(clue => discoveredClueIds.includes(clue.id)).map(clue => [clue.id, clue]))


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
            {i === 0 && (t.case_solved ?? (t.score || 0) >= 7) && <span className="dt-sidebar-tag dt-tag-green">已结案</span>}
            {i === 0 && !(t.case_solved ?? (t.score || 0) >= 7) && <span className="dt-sidebar-tag">可重试</span>}
          </div>
          <div className="dt-theory-content">{t.content}</div>
          {t.ai_evaluation && <div className="dt-theory-eval">{t.ai_evaluation}</div>}
          {phase === 'case_closed' && t.case_solved && t.claim_evidence && (
            <section aria-label="结案依据">
              <p>结案时提交的举证 · 已记录 {discoveredClueIds.length}/{totalClues} 条线索</p>
              {Object.entries(t.claim_evidence).map(([claimId, ids]) => (
                <div key={claimId}>
                  <strong>{t.claim_feedback?.find(item => item.id === claimId)?.title
                    ?? caseData?.verdict?.claims.find(item => item.id === claimId)?.title ?? claimId}</strong>
                  {t.claim_feedback?.find(item => item.id === claimId)?.matched_sets?.map((group, index) =>
                    <p key={index}>满足主张的组合：{group.map(id => recorded.get(id)?.title ?? '缺失记录').join('、')}</p>
                  )}
                  <small>提交的证据</small>
                  {ids.map(id => {
                    const clue = recorded.get(id)
                    if (!clue) return <p key={id}>此证据的记录已缺失</p>
                    const chain = caseData?.deductions?.find(item => item.result_clue_id === id)
                    return <div key={id}>
                      <button type="button" className="wb-button" onClick={() => showClueDiscovery(clue, clue.analysis)}>{clue.title}</button>
                      {chain && <p>推理来源：{chain.requires.map(key => recorded.get(key)?.title ?? '缺失记录').join('、')}</p>}
                    </div>
                  })}
                </div>
              ))}
            </section>
          )}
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

function AIAssist() {
  const {
    investigationId,
    discoveredClueIds,
    addClueToBoard,
    boardClues,
    requestHint,
  } = useInvestigationStore()
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState('')
  const [loading, setLoading] = useState(false)
  const [analyzeLoading, setAnalyzeLoading] = useState(false)
  const [briefingLoading, setBriefingLoading] = useState(false)
  const [hint, setHint] = useState('')
  const [hintError, setHintError] = useState('')
  const [hintLoading, setHintLoading] = useState(false)
  const [informant, setInformant] = useState<Awaited<ReturnType<typeof api.getInformant>> | null>(null)
  const [profileError, setProfileError] = useState('')
  const [profileReload, setProfileReload] = useState(0)
  const profileVersion = useRef(0)
  const currentProfile = useRef('')
  const name = informant?.name || '线人'
  const profileReady = !!informant && !profileError

  useEffect(() => {
    let disposed = false
    let request = 0
    const refresh = async () => {
      const attempt = ++request
      try {
        const profile = await api.getInformant()
        if (disposed || attempt !== request) return
        const identity = JSON.stringify(profile)
        if (identity !== currentProfile.current) {
          profileVersion.current++
          currentProfile.current = identity
          setAnswer('')
        }
        setInformant(profile); setProfileError('')
      } catch {
        if (!disposed && attempt === request) setProfileError('线人配置暂时无法读取，请重试。')
      }
    }
    void refresh()
    window.addEventListener('focus', refresh)
    return () => { disposed = true; window.removeEventListener('focus', refresh) }
  }, [profileReload])
  const isCurrent = () => {
    const current = useInvestigationStore.getState()
    return current.investigationId === investigationId && current.phase !== 'case_closed'
  }
  const handleHint = async () => {
    if (hintLoading || !isCurrent()) return
    setHintLoading(true); setHintError('')
    const result = await requestHint()
    if (isCurrent()) {
      if (result) setHint(result)
      else setHintError('提示暂未取得，请检查连接后重试。')
    }
    setHintLoading(false)
  }

  const quickQuestions = [
    '这些线索有什么猫腻？',
    '你觉得谁最可疑？',
    '时间对得上吗？',
    '下一步我该查什么？',
    '有没有我漏掉的细节？',
  ]

  const handleAsk = async (q?: string) => {
    const qText = q || question
    if (!qText.trim() || !investigationId || !profileReady || loading) return
    const version = profileVersion.current
    setLoading(true)
    setAnswer('')
    try {
      const res = await api.assistPlayer(investigationId, qText.trim())
      if (!isCurrent() || version !== profileVersion.current) return
      setAnswer(res.answer)
    } catch {
      if (isCurrent() && version === profileVersion.current) setAnswer(`${name}暂时未能回复，请稍后重试。`)
    } finally { setLoading(false) }
  }

  const handleAnalyze = async () => {
    if (!investigationId || !profileReady) return
    const version = profileVersion.current
    setAnalyzeLoading(true)
    try {
      const result = await api.analyzeConnections(investigationId)
      if (!isCurrent() || version !== profileVersion.current) return
      setAnswer(
        `${name}整理了已有线索...\n\n` +
        result.summary +
        '\n\n' +
        result.groups.map((g: { theme: string; explanation: string; clue_ids: string[] }) =>
          `**▸ ${g.theme}**: ${g.explanation}`
        ).join('\n') +
        (result.contradictions.length > 0
          ? '\n\n**有矛盾**:\n' + result.contradictions.map((c: { description: string }) => `• ${c.description}`).join('\n')
          : '') +
        '\n\n以上是线人意见，请回到原始记录核对。'
      )
      if (result.suggested_connections?.length > 0) {
        result.suggested_connections.forEach((conn: { from: string; to: string; reason: string }, i: number) => {
          const known = useInvestigationStore.getState().discoveredClueIds
          if (!known.includes(conn.from) || !known.includes(conn.to)) return
          const existingFrom = boardClues.find(bc => bc.clueId === conn.from)
          const existingTo = boardClues.find(bc => bc.clueId === conn.to)
          const col = i % 3
          const row = Math.floor(i / 3)
          if (!existingFrom) addClueToBoard(conn.from, 80 + col * 140, 80 + row * 100)
          if (!existingTo) addClueToBoard(conn.to, 80 + col * 140, 80 + row * 100)
        })
      }
    } catch {
      if (isCurrent() && version === profileVersion.current) setAnswer(`${name}暂时未能整理线索，请稍后重试。`)
    } finally { setAnalyzeLoading(false) }
  }

  const handleParallelBriefing = async () => {
    if (!investigationId) return
    setBriefingLoading(true)
    setAnswer('')
    try {
      const result = await api.parallelAnalysis(investigationId)
      if (!isCurrent()) return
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
      <section aria-label="调查提示" className="dt-review-card">
        <strong>调查提示</strong>
        <p>无需模型，逐步给出可执行的调查方向。求助不会增加时限或扣分。</p>
        <button type="button" className="wb-button" onClick={handleHint} disabled={hintLoading || !isCurrent()}>
          {hintLoading ? '整理提示中…' : '下一步提示（离线）'}
        </button>
        {hint && <p role="status">{hint}</p>}
        {hintError && <p role="alert">{hintError}</p>}
      </section>
      <div className="dt-assist-contact">
        <div className="dt-assist-avatar" aria-hidden="true">{Array.from(name).slice(0, 2).join('')}</div>
        <div className="dt-person-main">
          <div className="dt-person-name">{informant ? `线人 · ${name}` : '正在读取线人配置...'}</div>
          <div className="dt-person-sub" title={informant?.personality}>{informant?.personality}</div>
        </div>
      </div>
      {profileError && <div role="alert" className="dt-sidebar-empty">{profileError}
        <button type="button" className="wb-button" onClick={() => { setProfileError(''); setProfileReload(value => value + 1) }}>重新读取线人配置</button>
      </div>}

      <div className="dt-quick-list">
        <div className="dt-sidebar-section-head">
          <span>找{name}打听</span>
        </div>
        {quickQuestions.map((q, i) => (
          <button key={i} type="button" className="dt-quick-question" disabled={!profileReady || loading} onClick={() => handleAsk(q)}>
            <Icons.message size={13} />
            <span>{q}</span>
          </button>
        ))}
      </div>

      <div className="dt-assist-input-row">
        <input
          className="dt-assist-input"
          placeholder={`想问${name}什么...`}
          value={question}
          onChange={e => setQuestion(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') handleAsk() }}
        />
        <button className="dt-assist-send" onClick={() => handleAsk()} disabled={loading || !profileReady}>
          {loading ? '...' : <><Icons.send size={13} />打听</>}
        </button>
      </div>

      <button className="dt-assist-analyze" onClick={handleParallelBriefing} disabled={briefingLoading}>
        {briefingLoading ? '并发分析中...' : <><Icons.sparkles size={14} />生成并发调查简报</>}
      </button>

      {discoveredClueIds.length >= 3 && (
        <button className="dt-assist-analyze" onClick={handleAnalyze} disabled={analyzeLoading || !profileReady}>
          {analyzeLoading ? `${name}在查...` : <><Icons.brain size={14} />让{name}理一理线索</>}
        </button>
      )}


      {answer ? (
        <div className="dt-assist-answer">{answer}</div>
      ) : (
        <div className="dt-sidebar-empty dt-assist-empty">
          <Icons.eye size={30} strokeWidth={1.5} />
          <strong>{name}的消息铺子</strong>
          <span>打听情报、理线索、找破绽。线人意见仍需回到原始记录核对。</span>
        </div>
      )}
    </div>
  )
}
