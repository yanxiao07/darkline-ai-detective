import { useState } from 'react'
import { Icons } from '../ui/icons'
import { getBgmPreference, setBgmPreference, fetchCustomTracks, getEnvEnabled, setEnvEnabled, type BgmPreference, type CustomTrack } from '../../services/audioManager'
import { ShadowDiagram } from './ShadowDiagram'
import type { CaseListItem } from '../../types'

const BGM_LABELS: Record<Exclude<BgmPreference, `custom:${string}`>, string> = {
  scene: '暗线 · 缓慢悬疑',
  horror: '阴森谜案',
  dark: '深夜惊悚',
  investigations: '悬疑调查',
  thinking: '沉思推演',
  off: '关闭音乐',
}

type ArchiveSidebarProps = {
  cases: CaseListItem[]
  selectedId: string | null
  onSelect: (id: string) => void
  onCreate: () => void
  onNavigate: (path: string) => void
  muted: boolean
  onToggleMute: () => void
}

function formatDate(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '--/--'
  return date.toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit' })
}

function shortCaseId(id: string, index: number) {
  return id === 'tutorial_001' ? 'T-01' : `A-${String(index + 1).padStart(2, '0')}`
}

export function ArchiveSidebar({
  cases,
  selectedId,
  onSelect,
  onCreate,
  onNavigate,
  muted,
  onToggleMute,
}: ArchiveSidebarProps) {
  const [bgmOpen, setBgmOpen] = useState(false)
  const [bgm, setBgm] = useState<BgmPreference>(() => getBgmPreference())
  const [customTracks, setCustomTracks] = useState<CustomTrack[]>([])
  const [envOn, setEnvOn] = useState(() => getEnvEnabled())

  const pickBgm = (pref: BgmPreference) => {
    setBgm(pref)
    setBgmPreference(pref)
    setBgmOpen(false)
  }

  const loadCustomTracks = () => {
    setBgmOpen(open => !open)
    fetchCustomTracks().then(setCustomTracks)
  }

  const bgmDisplayLabel = (pref: BgmPreference): string => {
    if (typeof pref === 'string' && pref.startsWith('custom:')) {
      return customTracks.find(t => `custom:${t.file}` === pref)?.label
        || pref.slice('custom:'.length).split('/').pop()?.replace(/\.(mp3|m4a|ogg|wav|flac)$/i, '').replace(/[-_]/g, ' ')
        || '自定义曲目'
    }
    return BGM_LABELS[pref as Exclude<BgmPreference, `custom:${string}`>]
  }

  return (
    <aside className="archive-sidebar" aria-label="暗线档案导航">
      <ShadowDiagram />
      <div className="archive-sidebar-inner">
        <div className="archive-brand">
          <div className="archive-brand-mark"><img src="/favicon.svg" alt="暗线" /></div>
          <div>
            <strong>暗线</strong>
            <span>SHADOW THREAD</span>
          </div>
        </div>

        <button className="archive-create-link" type="button" onClick={onCreate}>
          <Icons.plus size={17} strokeWidth={1.8} />
          <span>新建调查</span>
          <kbd>⌘ N</kbd>
        </button>

        <div className="archive-nav-label">
          <span>调查档案</span>
          <b>{String(cases.length).padStart(2, '0')}</b>
        </div>
        <nav className="archive-case-list" aria-label="案件列表">
          {cases.length === 0 ? (
            <div className="archive-sidebar-empty">尚无已建档案件</div>
          ) : cases.map((item, index) => (
            <button
              key={item.id}
              type="button"
              className={`archive-case-link${selectedId === item.id ? ' is-active' : ''}`}
              onClick={() => onSelect(item.id)}
            >
              <span className="archive-case-index">
                <small>卷</small>
                <b>{shortCaseId(item.id, index)}</b>
              </span>
              <span className="archive-case-link-copy">
                <strong>{item.title}</strong>
                <small>{item.is_tutorial ? '入门档案' : `${item.clue_count} 条线索`} · {formatDate(item.generated_at)}</small>
              </span>
              <span
                className={`archive-case-state${item.solved ? ' is-solved' : ''}`}
                aria-hidden="true"
                title={item.solved ? '此案已侦破' : undefined}
              />
            </button>
          ))}
        </nav>

        <div className="archive-sidebar-footer">
          <button type="button" onClick={() => onNavigate('/atmosphere')}>
            <Icons.image size={15} />
            <span>雪线旅馆 · 氛围试玩</span>
          </button>
          <button type="button" onClick={() => onNavigate('/history')}>
            <Icons.history size={15} />
            <span>调查记录</span>
          </button>
          <button type="button" onClick={() => onNavigate('/settings')}>
            <Icons.settings size={15} />
            <span>系统设置</span>
          </button>
          <div className="archive-bgm-wrap">
            <button
              type="button"
              onClick={loadCustomTracks}
              aria-expanded={bgmOpen}
              aria-haspopup="menu"
            >
              <Icons.volume size={15} />
              <span>背景音乐 · {bgmDisplayLabel(bgm)}</span>
            </button>
            {bgmOpen && (
              <div className="archive-bgm-menu" role="menu" aria-label="切换背景音乐">
                {(Object.keys(BGM_LABELS) as Exclude<BgmPreference, `custom:${string}`>[]).map(key => (
                  <button
                    key={key}
                    type="button"
                    role="menuitemradio"
                    aria-checked={bgm === key}
                    className={bgm === key ? 'is-active' : ''}
                    onClick={() => pickBgm(key)}
                  >
                    {BGM_LABELS[key]}
                    {bgm === key && <Icons.check size={13} />}
                  </button>
                ))}
                {customTracks.length > 0 && (
                  <>
                    <div className="archive-bgm-divider">电影配乐（自定义）</div>
                    {customTracks.map(t => {
                      const pref = `custom:${t.file}` as BgmPreference
                      return (
                        <button
                          key={t.file}
                          type="button"
                          role="menuitemradio"
                          aria-checked={bgm === pref}
                          className={bgm === pref ? 'is-active' : ''}
                          onClick={() => pickBgm(pref)}
                        >
                          {t.label}
                          {bgm === pref && <Icons.check size={13} />}
                        </button>
                      )
                    })}
                  </>
                )}
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => { setEnvOn(!envOn); setEnvEnabled(!envOn) }}
            aria-label={envOn ? '关闭环境音效' : '开启环境音效'}
            title="环境音效：雨声与场景氛围（独立于背景音乐）"
          >
            <Icons.audioLines size={15} />
            <span>{envOn ? '环境音效 · 开' : '环境音效 · 关'}</span>
          </button>
          <button type="button" onClick={onToggleMute} aria-label={muted ? '开启全部声音' : '静音全部声音'} title={muted ? '开启全部声音' : '静音全部声音'}>
            {muted ? <Icons.volumeOff size={15} /> : <Icons.volume size={15} />}
            <span>{muted ? '全部静音' : '全部声音'}</span>
          </button>
        </div>
      </div>
    </aside>
  )
}
