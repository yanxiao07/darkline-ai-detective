/**
 * 浏览器框架 — 仿真浏览器标签栏 + 地址栏 + 内容区
 * =================================================
 *
 * 模拟真实浏览器的外观和交互（壳层使用档案室纸页风格）：
 * - 顶部标签栏：显示已打开的网站标签（可切换、关闭）
 * - 地址栏：显示仿真 URL（如 https://mail.qq.com/）
 * - 内容区：渲染 SiteRenderer 展示当前激活的网站（保留各站点品牌样式）
 * - 空白状态下显示案件简报 + 网站入口按钮
 */
import { useEffect, useLayoutEffect, useMemo, useState } from 'react'
import { useInvestigationStore } from '../../stores/investigationStore'
import { api } from '../../services/api'
import SiteRenderer from '../sites/SiteRenderer'
import SiteImage from '../sites/SiteImage'
import { Icons, SiteIcon } from '../ui/icons'
import type { SiteContent, SiteType } from '../../types'

const SITE_LABELS: Record<string, string> = {
  email: 'QQ邮箱', chat: '微信', social: '新浪微博', news: '热点新闻',
  police_db: '公安系统', bank: '网上银行', map: '电子地图', generic: '网页',
}

const SITE_URLS: Record<string, string> = {
  email: 'https://mail.qq.com/',
  chat: 'https://wx.qq.com/',
  social: 'https://weibo.com/',
  news: 'https://www.toutiao.com/',
  police_db: 'https://gaj.internal/',
  bank: 'https://ib.cmbchina.com/',
  map: 'https://map.baidu.com/',
  generic: 'https://www.example.com/',
}

export default function BrowserFrame() {
  const {
    openSiteTypes,
    activeSiteType,
    addOpenSite,
    removeOpenSite,
    setActiveSite,
    investigationId,
    caseData,
    discoveredClueIds,
    phase,
  } = useInvestigationStore()
  const [siteCache, setSiteCache] = useState<Record<string, SiteContent>>({})
  const [loading, setLoading] = useState<Record<string, boolean>>({})
  const [sourceErrors, setSourceErrors] = useState<Record<string, string>>({})
  const [retryingImages, setRetryingImages] = useState(false)
  const [imageRetryError, setImageRetryError] = useState('')

  useLayoutEffect(() => {
    // The mobile landing page can be taller than chat. Do not carry its old
    // document scroll into a newly opened chat, where focusing input would jump.
    if (activeSiteType === 'chat') window.scrollTo({ top: 0, behavior: 'instant' })
  }, [activeSiteType])

  // Load site content when switching to a site
  useEffect(() => {
    if (!activeSiteType || !investigationId) return
    if (siteCache[activeSiteType]) return
    let active = true
    const load = async () => {
      setLoading(prev => ({ ...prev, [activeSiteType]: true }))
      setSourceErrors(prev => ({ ...prev, [activeSiteType]: '' }))
      try {
        const data = await api.getSiteContent(investigationId, activeSiteType)
        if (active) setSiteCache(prev => ({ ...prev, [activeSiteType]: data }))
      } catch {
        if (active) setSourceErrors(prev => ({ ...prev, [activeSiteType]: '信息源加载失败，请检查连接后重试。' }))
      }
      if (active) setLoading(prev => ({ ...prev, [activeSiteType]: false }))
    }
    void load()
    return () => { active = false }
  }, [activeSiteType, investigationId, siteCache])

  // Keep server content immutable; render player discovery state as a derived view.
  const visibleSiteCache = useMemo(() => Object.fromEntries(
    Object.entries(siteCache).map(([siteType, site]) => {
      const media = new Map(caseData?.sites.find(item => item.site_type === siteType)?.content_blocks
        .map(block => [block.id, block.metadata]))
      return [siteType, { ...site,
        content_blocks: site.content_blocks.map(block => {
          const latest = media.get(block.id) || {}
          const fields = Object.fromEntries(['image_url', 'image_source'].filter(key => key in latest).map(key => [key, latest[key]]))
          return { ...block, metadata: { ...block.metadata, ...fields } }
        }),
        discovered_clue_ids: [...new Set([...(site.discovered_clue_ids || []), ...discoveredClueIds])],
      }]
    }),
  ) as Record<string, SiteContent>, [discoveredClueIds, siteCache, caseData?.sites])

  // If no sites open yet, show the available sites for this case
  const availableSites = caseData?.sites.map(s => s.site_type) || []
  const sceneImage = caseData?.scene_images?.find(image => image.caption)
  const imageGeneration = caseData?.image_generation
  const currentCaseId = caseData?.id
  const imageStatus = imageGeneration?.status
  const archived = phase === 'case_closed'

  useEffect(() => {
    if (!currentCaseId || !imageStatus || !['queued', 'running'].includes(imageStatus)) return
    let cancelled = false
    const refreshCase = async () => {
      try {
        const latest = await api.getCase(currentCaseId, investigationId)
        if (!cancelled && useInvestigationStore.getState().investigationId === investigationId) {
          useInvestigationStore.getState().mergeCaseData(latest)
        }
      } catch {
        // Keep the last known task state if the optional image refresh fails.
      }
    }
    void refreshCase()
    const timer = window.setInterval(() => { void refreshCase() }, 2_500)
    return () => { cancelled = true; window.clearInterval(timer) }
  }, [currentCaseId, imageStatus, investigationId])

  const handleOpenSite = (siteType: SiteType) => {
    addOpenSite(siteType)
  }

  const handleBrowserBack = () => {
    setActiveSite(null)
  }

  const handleRefresh = () => {
    if (!activeSiteType) return
    setSiteCache(prev => {
      const next = { ...prev }
      delete next[activeSiteType]
      return next
    })
  }

  const handleRetryImages = async () => {
    if (!caseData || retryingImages) return
    setRetryingImages(true)
    setImageRetryError('')
    try {
      const result = await api.retryCaseImages(caseData.id)
      if (useInvestigationStore.getState().investigationId !== investigationId) return
      const queuedState = result.image_generation
      useInvestigationStore.setState(state => {
        if (state.caseData?.id !== caseData.id) return state
        const currentRevision = state.caseData.image_generation?.revision
        if (currentRevision !== undefined && (queuedState.revision === undefined || queuedState.revision < currentRevision)) return state
        return { caseData: {
          ...state.caseData,
          image_generation: {
            ...state.caseData.image_generation,
            ...queuedState,
            total: queuedState.total ?? imageGeneration?.total ?? 0,
            completed: queuedState.completed ?? imageGeneration?.completed ?? 0,
            failed: queuedState.failed ?? imageGeneration?.failed ?? 0,
            tasks: queuedState.tasks ?? imageGeneration?.tasks ?? [],
            status: queuedState.status ?? 'queued',
          },
        } }
      })
    } catch {
      setImageRetryError('图片重试未能启动，请检查生图服务配置。')
    } finally {
      setRetryingImages(false)
    }
  }

  return (
    <div className={`dt-browser-frame${activeSiteType === 'chat' ? ' is-chat' : ''}`} style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden', minWidth: 0 }}>
      {/* Tab bar */}
      <div className="dt-browser-tabs" style={{ display: 'flex', alignItems: 'stretch', overflowX: 'auto', flexShrink: 0 }}>
        <div className="bf-window-controls" aria-hidden="true">
          <span className="bf-window-dot" style={{ background: '#d98a80' }} />
          <span className="bf-window-dot" style={{ background: '#d9bc7a' }} />
          <span className="bf-window-dot" style={{ background: '#9dbb95' }} />
        </div>
        {openSiteTypes.length === 0 && (
          <div className="bf-tab-hint">
            {archived ? '案件已归档，可查看已保存的网站内容' : '选择下方网站开始调查'}
          </div>
        )}
        {openSiteTypes.map(st => (
          <div
            key={st}
            className={`bf-tab${activeSiteType === st ? ' is-active' : ''}`}
            onClick={() => setActiveSite(st)}
          >
            <SiteIcon siteType={st} size={15} />
            <span style={{ marginLeft: 7 }}>{SITE_LABELS[st]}</span>
            <button
              className="bf-tab-close"
              type="button"
              onClick={e => { e.stopPropagation(); removeOpenSite(st) }}
              aria-label={`关闭 ${SITE_LABELS[st]} 标签`}
              title={archived ? '关闭标签（内容保留只读）' : '关闭标签'}
            >×</button>
          </div>
        ))}
      </div>

      {/* Address bar */}
      {activeSiteType && (
        <div className="dt-address-bar" style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '0 10px', flexShrink: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <button type="button" className="bf-nav-btn" aria-label="后退" title="返回调查首页" onClick={handleBrowserBack}><Icons.arrowLeft size={13} /></button>
            <button type="button" className="bf-nav-btn" aria-label="刷新" title="重新加载当前网站" onClick={handleRefresh}><Icons.repeat size={13} /></button>
          </div>
          <div className="bf-address-pill">
            <Icons.lock size={13} strokeWidth={2} style={{ color: '#6f926f', marginRight: 7 }} />
            <span className="bf-secure-label">安全连接</span>
            <span className="bf-url">
              {SITE_URLS[activeSiteType] || `https://${activeSiteType}.example.com`}
            </span>
          </div>
          <button type="button" className="bf-nav-btn" aria-label="页面设置" title="页面设置"><Icons.settings size={13} /></button>
        </div>
      )}

      {/* Content area */}
      <div style={{ flex: 1, minHeight: 0, overflow: activeSiteType === 'chat' ? 'hidden' : 'auto', position: 'relative' }}>
        {activeSiteType ? (
          loading[activeSiteType] ? (
            <div className="bf-loading">加载中...</div>
          ) : visibleSiteCache[activeSiteType] ? (
            <><SiteRenderer
              siteType={activeSiteType}
              content={visibleSiteCache[activeSiteType]}
            /></>
          ) : sourceErrors[activeSiteType] ? (
            <div className="bf-loading">
              <p role="alert">{sourceErrors[activeSiteType]}</p>
              <button className="wb-button" type="button" onClick={handleRefresh}>重试信息源</button>
            </div>
          ) : (
            <div className="bf-loading">该网站在此案件中无可用内容</div>
          )
        ) : (
          <div className="dt-investigation-landing">
            <section className="dt-brief-card">
              <div className="dt-brief-label">{archived ? 'ARCHIVED CASE' : 'ACTIVE BRIEFING'}</div>
              <h2 className="dt-section-title" style={{ marginBottom: 12 }}>
                {caseData?.title || '开始你的调查'}
              </h2>
              <p className="dt-brief-text">
                {caseData?.briefing || '点击右侧信息源开始调查。'}
              </p>
              <p className="dt-section-note" style={{ marginTop: 14 }}>
                {archived
                  ? '该调查已归档。你仍可回看当时的网站内容、证据与结论。'
                  : '选择一个信息源进入伪网站。线索会藏在邮件、聊天、社交动态、新闻报道和系统记录中。'}
              </p>
            </section>

            {sceneImage && (
              <section className="dt-scene-evidence" aria-label="案发现场资料照片">
                <SiteImage
                  description={sceneImage.caption}
                  srcUrl={sceneImage.url || undefined}
                  variant={sceneImage.url ? 'news-hero' : 'evidence'}
                  height={220}
                />
                <div className="dt-scene-evidence-caption">
                  <Icons.image size={13} />
                  <span>{sceneImage.caption}</span>
                </div>
              </section>
            )}

            {imageGeneration && (['queued', 'running', 'completed_with_failures'].includes(imageGeneration.status) || imageGeneration.failed > 0) && (
              <section className="dt-image-generation-status" aria-live="polite">
                <div>
                  <span className="dt-image-generation-heading"><Icons.image size={14} />图片资料</span>
                  <span>{imageGeneration.status === 'completed_with_failures' ? '部分图片未完成' : '正在整理图片资料'}</span>
                </div>
                <strong>{imageGeneration.completed}/{imageGeneration.total}</strong>
                {imageGeneration.failed > 0 && (
                  <button type="button" onClick={() => { void handleRetryImages() }} disabled={retryingImages}>
                    <Icons.repeat size={13} />{retryingImages ? '正在重试' : `重试 ${imageGeneration.failed} 张`}
                  </button>
                )}
                {imageRetryError && <small role="alert">{imageRetryError}</small>}
              </section>
            )}

            <section className="dt-source-panel">
              <h3 className="dt-section-title" style={{ marginBottom: 8 }}>信息源入口</h3>
              <p className="dt-section-note" style={{ marginBottom: 14 }}>
                每个网站只显示此案自然相关的内容。无关噪音同样可能很重要，因为它会遮住真正的线。
              </p>
              <div className="dt-site-launcher">
                {availableSites.map(st => (
                  <button
                    key={st}
                    className="dt-site-tile"
                    type="button"
                    onClick={() => handleOpenSite(st)}
                  >
                    <span className="dt-site-icon"><SiteIcon siteType={st} /></span>
                    <span>
                      <span className="dt-site-name">{SITE_LABELS[st]}</span>
                      <span className="dt-site-url">{SITE_URLS[st]}</span>
                    </span>
                  </button>
                ))}
              </div>
            </section>
          </div>
        )}
      </div>
    </div>
  )
}
