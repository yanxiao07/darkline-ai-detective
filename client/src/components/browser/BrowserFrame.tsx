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
import { useEffect, useMemo, useState } from 'react'
import { useInvestigationStore } from '../../stores/investigationStore'
import { useTutorialStore } from '../../stores/tutorialStore'
import { api } from '../../services/api'
import SiteRenderer from '../sites/SiteRenderer'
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

  // Load site content when switching to a site
  useEffect(() => {
    if (!activeSiteType || !investigationId) return
    if (siteCache[activeSiteType]) return
    const load = async () => {
      setLoading(prev => ({ ...prev, [activeSiteType]: true }))
      try {
        const data = await api.getSiteContent(investigationId, activeSiteType)
        setSiteCache(prev => ({ ...prev, [activeSiteType]: data }))
      } catch {
        // site type might not exist for this case
      }
      setLoading(prev => ({ ...prev, [activeSiteType]: false }))
    }
    void load()
  }, [activeSiteType, investigationId, siteCache])

  // Keep server content immutable; render player discovery state as a derived view.
  const visibleSiteCache = useMemo(() => Object.fromEntries(
    Object.entries(siteCache).map(([siteType, site]) => [siteType, {
      ...site,
      discovered_clue_ids: [...new Set([
        ...(site.discovered_clue_ids || []),
        ...discoveredClueIds,
      ])],
    }]),
  ) as Record<string, SiteContent>, [discoveredClueIds, siteCache])

  // If no sites open yet, show the available sites for this case
  const availableSites = caseData?.sites.map(s => s.site_type) || []
  const archived = phase === 'case_closed'

  const handleOpenSite = (siteType: SiteType) => {
    addOpenSite(siteType)
    useTutorialStore.getState().checkAutoComplete('site_opened')
  }

  return (
    <div className="dt-browser-frame" style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden', minWidth: 0 }}>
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
            <button type="button" className="bf-nav-btn" aria-label="后退" title="后退"><Icons.arrowLeft size={13} /></button>
            <button type="button" className="bf-nav-btn" aria-label="刷新" title="刷新"><Icons.repeat size={13} /></button>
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
      <div style={{ flex: 1, overflow: 'auto', position: 'relative' }}>
        {activeSiteType ? (
          loading[activeSiteType] ? (
            <div className="bf-loading">加载中...</div>
          ) : visibleSiteCache[activeSiteType] ? (
            <SiteRenderer
              siteType={activeSiteType}
              content={visibleSiteCache[activeSiteType]}
            />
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

            <section>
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
