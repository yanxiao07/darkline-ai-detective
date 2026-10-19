import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../services/api'
import { useInvestigationStore, useUIStore, useTimerStore, flushWorkspace } from '../stores/investigationStore'
import { getMuted, playInvestigationAmbient, toggleMute } from '../services/audioManager'
import BrowserFrame from '../components/browser/BrowserFrame'
import Sidebar from '../components/sidebar/Sidebar'
import TheoryDialog from '../components/investigation/TheoryDialog'
import ClueDiscoveryModal from '../components/browser/ClueDiscoveryModal'
import TutorialOverlay from '../components/tutorial/TutorialOverlay'
import { useTutorialStore } from '../stores/tutorialStore'
import { Icons } from '../components/ui/icons'
import type { Case } from '../types'

const CASE_IMAGE_REFRESH_INTERVAL_MS = 5_000
const CASE_IMAGE_REFRESH_WINDOW_MS = 4 * 60_000

function imageAssetCount(caseData: Case) {
  return (
    caseData.characters.filter(character => Boolean(character.portrait_url)).length
    + (caseData.scene_images?.length || 0)
    + caseData.sites.reduce(
      (total, site) => total + site.content_blocks.filter(block => Boolean(block.metadata.image_url)).length,
      0,
    )
  )
}

function wasRecentlyGenerated(caseData: Case) {
  const generatedAt = Date.parse(caseData.generated_at)
  return Number.isFinite(generatedAt) && Date.now() - generatedAt < CASE_IMAGE_REFRESH_WINDOW_MS
}

export default function InvestigationPage() {
  const { caseId } = useParams<{ caseId: string }>()
  const [searchParams] = useSearchParams()
  return <InvestigationSession key={`${caseId}:${searchParams.get('investigation') || ''}`} />
}

function InvestigationSession() {
  const { caseId } = useParams<{ caseId: string }>()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const store = useInvestigationStore()
  const activeCaseId = useInvestigationStore(state => state.caseData?.id)
  const activeInvestigationId = useInvestigationStore(state => state.investigationId)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [loadAttempt, setLoadAttempt] = useState(0)
  const [isReturning, setIsReturning] = useState(false)
  const [leaving, setLeaving] = useState(false)
  const [leaveError, setLeaveError] = useState('')
  const activePage = useRef(true)

  const requestedInvestigationId = searchParams.get('investigation')

  // 回大厅时清理所有状态
  const goToLobby = async () => {
    if (leaving) return
    setLeaving(true)
    setLeaveError('')
    const wasRunning = useTimerStore.getState().isRunning
    useTimerStore.getState().stop()
    const saved = await flushWorkspace()
    if (!activePage.current) return
    if (!saved) {
      setLeaving(false)
      setLeaveError('保存失败，原调查和画板仍保留。请检查连接后重试。')
      if (wasRunning) useTimerStore.getState().start(useTimerStore.getState().elapsed)
      return
    }
    useTimerStore.getState().reset()
    useInvestigationStore.getState().reset()
    useTutorialStore.getState().dismissTutorial()
    if (caseId) {
      sessionStorage.removeItem(`inv_${caseId}`)
      sessionStorage.removeItem('tutorial_step')
      sessionStorage.removeItem('tutorial_completed')
      sessionStorage.removeItem('tutorial_dismissed')
      // 清理简报已读标记：下次进入新调查时简报应重新显示
      Object.keys(sessionStorage)
        .filter(k => k.startsWith('briefing_dismissed_'))
        .forEach(k => sessionStorage.removeItem(k))
    }
    navigate('/')
  }

  // 离开页面时：停止计时 + 关闭弹窗 + 保存工作区
  useEffect(() => {
    activePage.current = true
    return () => {
      activePage.current = false
      useTimerStore.getState().stop()
      useUIStore.getState().closeClueDiscovery()
      flushWorkspace()
    }
  }, [])

  // 背景氛围音效
  useEffect(() => { playInvestigationAmbient(); return () => {} }, [])

  useEffect(() => {
    if (!caseId) return
    let cancelled = false
    const { loadInvestigation, startInvestigation } = useInvestigationStore.getState()

    ;(async () => {
      try {
        const savedInvId = sessionStorage.getItem(`inv_${caseId}`)
        const invIdToLoad = requestedInvestigationId || savedInvId

        if (invIdToLoad) {
          const current = useInvestigationStore.getState()
          // The active store includes edits whose workspace save may still be in flight.
          if (current.investigationId !== invIdToLoad || current.caseData?.id !== caseId) {
            if (!await loadInvestigation(invIdToLoad, caseId)) throw new Error('未能恢复调查，请重试。')
          }
          if (cancelled) return
          setIsReturning(true)
        } else {
          if (!await startInvestigation(caseId)) throw new Error('未能启动调查，请重试。')
          if (cancelled) return
          setIsReturning(false)
        }

        if (cancelled) return

      } catch {
        if (!cancelled) setLoadError('调查加载失败，请检查连接后重试。你的已保存进度仍在。')
      } finally {
        if (!cancelled) {
          setLoading(false)
          // 教程案件：清除旧进度并重新开始教程
          const caseData = useInvestigationStore.getState().caseData
          if (caseData?.id === caseId && caseData.is_tutorial && !sessionStorage.getItem('tutorial_dismissed')) {
            sessionStorage.removeItem('tutorial_step')
            sessionStorage.removeItem('tutorial_completed')
            useTutorialStore.getState().startTutorial()
          }
        }
      }
    })()

    return () => {
      cancelled = true
      useInvestigationStore.getState().cancelPendingLoad()
    }
  }, [caseId, requestedInvestigationId, loadAttempt])

  // 定期保存活跃调查时长，防止窗口意外关闭时丢失整段记录。
  useEffect(() => {
    if (!activeCaseId) return
    const timer = window.setInterval(() => flushWorkspace(), 10_000)
    return () => window.clearInterval(timer)
  }, [activeCaseId])

  useEffect(() => {
    const initialCase = useInvestigationStore.getState().caseData
    if (!initialCase || initialCase.is_tutorial || !wasRecentlyGenerated(initialCase)) return

    let active = true
    const refreshImages = async () => {
      try {
        const latestCase = await api.getCase(initialCase.id, activeInvestigationId)
        const displayedCase = useInvestigationStore.getState().caseData
        if (!active || useInvestigationStore.getState().investigationId !== activeInvestigationId || !displayedCase || displayedCase.id !== latestCase.id) return
        if (imageAssetCount(latestCase) > imageAssetCount(displayedCase)) {
          useInvestigationStore.getState().mergeCaseData(latestCase)
        }
      } catch {
        // Image delivery is optional; preserve the active investigation on refresh failures.
      }
    }

    const intervalId = window.setInterval(() => { void refreshImages() }, CASE_IMAGE_REFRESH_INTERVAL_MS)
    const timeoutId = window.setTimeout(() => window.clearInterval(intervalId), CASE_IMAGE_REFRESH_WINDOW_MS)
    return () => {
      active = false
      window.clearInterval(intervalId)
      window.clearTimeout(timeoutId)
    }
  }, [activeCaseId, activeInvestigationId])

  if (loading || leaving) {
    return (
      <div className="inv-loading" role="status" aria-busy="true">
        <Icons.briefcase size={34} strokeWidth={1.4} />
        <strong>暗 线</strong>
        <span>{leaving ? '正在保存调查进度...' : '正在加载案件档案...'}</span>
        <i />
      </div>
    )
  }

  if (loadError || !store.caseData || store.caseData.id !== caseId) {
    return (
      <div className="inv-error-screen">
        <strong>案件加载失败</strong>
        <p role="alert">{leaveError || loadError || '这份调查不属于当前案卷。'}</p>
        <button className="wb-primary" type="button" onClick={() => {
          setLoading(true); setLoadError(''); setLoadAttempt(attempt => attempt + 1)
        }}>重试加载</button>
        <button className="wb-button" type="button" onClick={goToLobby}>返回首页</button>
      </div>
    )
  }

  return (
    <div className="dt-investigation-page">
      <TopBar caseData={store.caseData} goToLobby={goToLobby} />
      {leaveError && <div className="inv-briefing-hint" role="alert">
        <p>{leaveError}</p>
        <button className="wb-button" type="button" onClick={() => { void goToLobby() }}>重试保存并返回</button>
      </div>}
      <div className="inv-workspace" style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
        <BrowserFrame key={`${store.caseData.id}:${store.investigationId}`} />
        <Sidebar caseData={store.caseData} />
      </div>
      <ClueDiscoveryModal />
      <BriefingOverlay caseData={store.caseData} goToLobby={goToLobby} isReturning={isReturning} />
      <TutorialOverlay />
    </div>
  )
}

// ── Immersive Briefing Overlay ──
function BriefingOverlay({ caseData, goToLobby, isReturning }: { caseData: Case; goToLobby: () => void; isReturning: boolean }) {
  const { phase, openSiteTypes, discoveredClueIds, totalClues, theories } = useInvestigationStore()
  // 已读状态持久化：从线索墙等页面路由返回时组件会重新挂载，
  // 不持久化会导致简报遮罩再次弹出并挡住已打开网站的标签操作
  const dismissedKey = `briefing_dismissed_${useInvestigationStore.getState().investigationId || caseData.id}`
  const [dismissed, setDismissed] = useState(() => sessionStorage.getItem(dismissedKey) === '1')

  const shouldShow = !dismissed && (
    isReturning || (phase === 'briefing' && openSiteTypes.length === 0)
  )

  if (!shouldShow) return null

  const handleDismiss = () => {
    sessionStorage.setItem(dismissedKey, '1')
    setDismissed(true)
    useTutorialStore.getState().checkAutoComplete('briefing_dismissed')
    if (phase !== 'case_closed') {
      const timer = useTimerStore.getState()
      timer.start(timer.elapsed)
    }
  }

  const lastTheory = theories.length > 0 ? theories[theories.length - 1] : null
  const lastScore = lastTheory?.score ?? 0

  return (
    <div className="wb-layer inv-briefing">
      <button className="wb-button inv-briefing-back" type="button" onClick={goToLobby}>
        <span className="dt-icon-label"><Icons.x size={14} />返回大厅</span>
      </button>
      <section className="wb-sheet" role="dialog" aria-modal="true" aria-labelledby="briefing-title">
        <div className="wb-sheet-head inv-briefing-head">
          <div className="inv-briefing-heading">
            <span className="inv-briefing-icon" aria-hidden="true">
              {isReturning ? <Icons.fileClock size={30} strokeWidth={1.4} /> : <Icons.fileText size={30} strokeWidth={1.4} />}
            </span>
            <div>
              <span className="wb-eyebrow">{isReturning ? 'RESUME INVESTIGATION' : 'CASE BRIEFING'}</span>
              <h1 className="inv-briefing-title" id="briefing-title">{caseData.title}</h1>
            </div>
          </div>
          <div className="inv-briefing-meta">
            <span className="wb-tag">{caseData.location}</span>
            <span className="wb-tag">{caseData.time_period}</span>
            <span className="wb-tag">
              {{murder:'谋杀',theft:'盗窃',kidnapping:'绑架',fraud:'欺诈',conspiracy:'阴谋',missing_person:'失踪',arson:'纵火',accident:'事故',blackmail:'勒索'}[caseData.crime_type] || caseData.crime_type}
            </span>
          </div>
        </div>

        {isReturning && (discoveredClueIds.length > 0 || theories.length > 0 || phase !== 'briefing') ? (
          // ── 有进度的继续调查视图 ──
          <div className="wb-sheet-body inv-briefing-body">
            <div className="inv-briefing-section">
              <div className="inv-briefing-section-title"><Icons.clock size={14} />调查进度</div>
              <div className="inv-progress-row">
                <div className="inv-progress-badge"><small>已发现线索</small><b>{discoveredClueIds.length}/{totalClues}</b></div>
                <div className="inv-progress-badge is-brass"><small>已提交推理</small><b>{theories.length} 次</b></div>
                <div className="inv-progress-badge is-green"><small>调查阶段</small><b>
                  {({briefing:'简报',exploration:'调查中',analysis:'分析中',theory_building:'推理中',case_closed:'已关闭'} as Record<string, string>)[phase] || phase}
                </b></div>
              </div>
            </div>

            {lastTheory && lastTheory.score != null && (
              <div className="inv-briefing-section">
                <div className="inv-briefing-section-title"><Icons.trophy size={14} />最近推理评分</div>
                <div className={`inv-briefing-score ${lastScore >= 7 ? 'is-pass' : lastScore >= 4 ? 'is-mid' : 'is-low'}`}>
                  {lastScore}/10
                  {phase === 'case_closed' && <small style={{ marginLeft: 8 }}>已结案，完整时间线可复盘</small>}
                </div>
              </div>
            )}

            <div className="inv-briefing-section">
              <div className="inv-briefing-section-title"><Icons.lightbulb size={14} />提示</div>
              <div className="inv-briefing-hint">
                你已离开调查现场。所有进度已自动保存。点击下方继续探索虚拟网站，搜集更多线索。
              </div>
            </div>
          </div>
        ) : (
          // ── 全新案件视图 ──
          <div className="wb-sheet-body inv-briefing-body">
            <div className="inv-briefing-section">
              <div className="inv-briefing-section-title"><Icons.fileText size={14} />案件简报</div>
              <div className="inv-briefing-text">{caseData.briefing}</div>
            </div>
            <div className="inv-briefing-section">
              <div className="inv-briefing-section-title"><Icons.users size={14} />相关人物</div>
              <div className="inv-briefing-chars">
                {caseData.characters.slice(0, 5).map(ch => (
                  <div key={ch.id} className="inv-briefing-char">
                    <div className="inv-briefing-char-avatar">{ch.name[0]}</div>
                    <div>
                      <div className="inv-briefing-char-name">{ch.name}</div>
                      <div className="inv-briefing-char-role">{ch.occupation}</div>
                    </div>
                  </div>
                ))}
                {caseData.characters.length > 5 && (
                  <div className="inv-briefing-chars-more">+{caseData.characters.length - 5} 更多</div>
                )}
              </div>
            </div>
            <div className="inv-briefing-section">
              <div className="inv-briefing-section-title"><Icons.lightbulb size={14} />调查提示</div>
              <div className="inv-briefing-hint">
                打开下方网站开始调查。每个网站都模拟了真实的互联网平台，线索隐藏在邮件、聊天、社交媒体和新闻报道中。
                找到线索后可以提交推理——正确推理将解锁完整时间线。
              </div>
            </div>
          </div>
        )}

        <div className="wb-sheet-body" style={{ paddingTop: 0 }}>
          <button className="wb-primary" type="button" style={{ width: '100%' }} onClick={handleDismiss}>
            {isReturning ? '继续调查' : '开始调查'}
          </button>
        </div>
      </section>
    </div>
  )
}

function TopBar({ caseData, goToLobby }: { caseData: Case; goToLobby: () => void }) {
  const navigate = useNavigate()
  const { discoveredClueIds, totalClues, phase, timelineUnlocked } = useInvestigationStore()
  const { elapsed } = useTimerStore()
  const [showTheoryModal, setShowTheoryModal] = useState(false)
  const [muted, setMuted] = useState(getMuted())
  const archived = phase === 'case_closed'
  const mins = Math.floor(elapsed / 60)
  const secs = elapsed % 60


  const PHASE_LABELS: Record<string, string> = {
    briefing: '案件简报', exploration: '调查中', analysis: '分析中',
    theory_building: '推理中', case_closed: '已关闭',
  }

  return (
    <>
      <div className="dt-case-topbar">
        <div className="dt-case-titlebar">
          <button className="wb-round" type="button" onClick={goToLobby} aria-label="返回大厅" title="返回大厅"><Icons.arrowLeft size={15} /></button>
          <span className="dt-case-name">{caseData.title}</span>
          <span className="dt-phase-badge">{PHASE_LABELS[phase] || phase}</span>
          {timelineUnlocked && (
            <span className="inv-unlock-badge">
              <span className="dt-icon-label"><Icons.unlock size={12} />时间线已解锁</span>
            </span>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 14 }}>
          <span className="inv-cluecount">线索 {discoveredClueIds.length}/{totalClues}</span>
          <div className="dt-progress-meter" aria-label="线索发现进度">
            <span style={{ width: `${totalClues > 0 ? Math.round((discoveredClueIds.length / totalClues) * 100) : 0}%` }} />
          </div>
          <button className="inv-sound-btn" type="button" onClick={() => { toggleMute(); setMuted(getMuted()) }}
            aria-label={muted ? '开启音效' : '静音音效'} title={muted ? '开启音效' : '静音音效'}>
            {muted ? <Icons.volumeOff size={14} /> : <Icons.volume size={14} />}
          </button>
          <span className="inv-clock">{String(mins).padStart(2, '0')}:{String(secs).padStart(2, '0')}</span>
          <button className="wb-button" type="button" onClick={() => navigate(`/case/${caseData.id}/board`)}>
            <span className="dt-icon-label"><Icons.pin size={14} />线索墙</span>
          </button>
          <button className="inv-theory-btn" type="button" disabled={archived} onClick={() => setShowTheoryModal(true)}>
            <span className="dt-icon-label"><Icons.brain size={14} />提交推理</span>
          </button>
        </div>
      </div>

      {showTheoryModal && <TheoryDialog caseData={caseData} onClose={() => setShowTheoryModal(false)} />}
    </>
  )
}
