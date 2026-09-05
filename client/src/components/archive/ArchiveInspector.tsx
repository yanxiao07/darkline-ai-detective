import { useEffect, useState } from 'react'
import { api } from '../../services/api'
import { Icons } from '../ui/icons'
import type { CaseListItem } from '../../types'

type InspectorTab = 'overview' | 'archive' | 'system'

type ArchiveInspectorProps = {
  open: boolean
  cases: CaseListItem[]
  selectedCase: CaseListItem | undefined
  clueCount: number
  solvedCount: number
  onClose: () => void
  onOpenCase: () => void
}

function formatTokens(count?: number) {
  if (!count || count <= 0) return '—'
  return count >= 1000 ? `${(count / 1000).toFixed(1)}k` : String(count)
}

const DIFFICULTY_LABELS: Record<string, string> = { easy: '简单', medium: '中等', hard: '困难' }

export function ArchiveInspector({ open, cases, selectedCase, clueCount, solvedCount, onClose, onOpenCase }: ArchiveInspectorProps) {
  const [tab, setTab] = useState<InspectorTab>('overview')
  const [system, setSystem] = useState<{
    model: string
    base_url: string
    temperature: number | null
    image_model: string | null
    image_enabled: boolean
    total_tokens: number
  } | null>(null)

  useEffect(() => {
    if (!open) return
    let cancelled = false
    ;(async () => {
      try {
        const [settings, items] = await Promise.all([api.getSettings(), api.listCases()])
        if (cancelled) return
        const total_tokens = items.cases.reduce((sum, c) => sum + (c.generation_tokens || 0), 0)
        setSystem({
          model: settings.llm.model,
          base_url: settings.llm.base_url,
          temperature: settings.llm.temperature,
          image_model: settings.image_llm?.model || null,
          image_enabled: Boolean(settings.image_llm?.api_key && settings.image_llm?.model),
          total_tokens,
        })
      } catch {
        if (!cancelled) setSystem(null)
      }
    })()
    return () => { cancelled = true }
  }, [open])

  if (!open) return null

  const totalTokens = cases.reduce((sum, c) => sum + (c.generation_tokens || 0), 0)

  return (
    <div className="archive-inspector-layer" onMouseDown={event => { if (event.target === event.currentTarget) onClose() }}>
      <aside className="archive-inspector" role="dialog" aria-modal="true" aria-labelledby="archive-inspector-title">
        <header className="archive-inspector-header">
          <div>
            <span className="archive-eyebrow">档案管理</span>
            <h2 id="archive-inspector-title">控制台</h2>
          </div>
          <button className="archive-round-button" type="button" onClick={onClose} aria-label="关闭控制台" title="关闭控制台"><Icons.x size={18} /></button>
        </header>
        <div className="archive-inspector-tabs" role="tablist" aria-label="控制台栏目">
          {(['overview', 'archive', 'system'] as const).map(key => (
            <button
              key={key}
              type="button"
              className={tab === key ? 'is-active' : ''}
              role="tab"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
            >
              {key === 'overview' ? '概览' : key === 'archive' ? '档案' : '系统'}
            </button>
          ))}
        </div>
        <div className="archive-inspector-body">
          {tab === 'overview' && (
            <>
              <section className="archive-inspector-feature">
                <span className="archive-eyebrow">当前选中案卷</span>
                <h3>{selectedCase?.title || '尚未选择案卷'}</h3>
                <p>{selectedCase ? '案卷已经准备好。进入调查后，虚拟网站和可发现线索会按调查进度逐步开放。' : '从左侧档案列表选择一个案件开始。'}</p>
                {selectedCase && <button type="button" onClick={onOpenCase}><Icons.eye size={15} />打开案卷</button>}
              </section>
              <section className="archive-inspector-stats" aria-label="档案统计">
                <div><span>总案卷</span><strong>{cases.length}</strong><small>已建档</small></div>
                <div><span>潜在线索</span><strong>{clueCount}</strong><small>等待发现</small></div>
                <div><span>已调查</span><strong>{solvedCount}</strong><small>有评分记录</small></div>
                <div><span>生成消耗</span><strong>{formatTokens(totalTokens)}</strong><small>tokens 累计</small></div>
              </section>
              <section className="archive-inspector-note">
                <div className="archive-note-icon"><Icons.lightbulb size={16} /></div>
                <div><strong>调查提示</strong><p>案件不是一张谜题卡。先看时间，再核对人物说法，最后用线索之间的矛盾锁定暗线。</p></div>
              </section>
            </>
          )}

          {tab === 'archive' && (
            <section className="archive-inspector-file-list" aria-label="全部案卷">
              {cases.length === 0 && <p className="archive-inspector-empty">档案柜是空的。先在大厅新建一份调查。</p>}
              {cases.map(item => (
                <button
                  key={item.id}
                  type="button"
                  className={`archive-inspector-file${selectedCase?.id === item.id ? ' is-active' : ''}`}
                  onClick={() => { onOpenCase(); onClose() }}
                >
                  <span className="archive-inspector-file-main">
                    <strong>{item.title}</strong>
                    <small>{DIFFICULTY_LABELS[item.difficulty] || item.difficulty} · {item.clue_count} 条线索 · {item.character_count} 人</small>
                  </span>
                  <span className="archive-inspector-file-meta">
                    <b>{formatTokens(item.generation_tokens)}</b>
                    <small>tokens</small>
                  </span>
                  <Icons.arrowLeft size={15} />
                </button>
              ))}
              {cases.length > 0 && <p className="archive-inspector-empty">点击案卷直接打开调查。</p>}
            </section>
          )}

          {tab === 'system' && (
            <section className="archive-inspector-system" aria-label="系统状态">
              <div className="archive-inspector-sys-row">
                <span>推理模型</span>
                <strong>{system?.model || '未配置'}</strong>
              </div>
              <div className="archive-inspector-sys-row">
                <span>接入地址</span>
                <strong className="is-mono">{system?.base_url ? system.base_url.replace(/^https?:\/\//, '').slice(0, 32) : '—'}</strong>
              </div>
              <div className="archive-inspector-sys-row">
                <span>生成温度</span>
                <strong>{system?.temperature ?? '模型默认'}</strong>
              </div>
              <div className="archive-inspector-sys-row">
                <span>生图模型</span>
                <strong className={system?.image_enabled ? 'is-ready' : ''}>
                  {system?.image_enabled ? (system.image_model || '已启用') : '未配置'}
                </strong>
              </div>
              <div className="archive-inspector-sys-row">
                <span>生成 token 累计</span>
                <strong>{formatTokens(system?.total_tokens ?? totalTokens)}</strong>
              </div>
              <div className="archive-inspector-sys-row">
                <span>工作状态</span>
                <strong className="is-ready">在线</strong>
              </div>
              <section className="archive-inspector-note">
                <div className="archive-note-icon"><Icons.settings size={15} /></div>
                <div><strong>模型配置</strong><p>在系统设置中可以更换推理模型，或配置图片生成模型为案卷生成人物与现场插图。</p></div>
              </section>
            </section>
          )}
        </div>
      </aside>
    </div>
  )
}
