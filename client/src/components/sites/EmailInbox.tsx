/**
 * QQ邮箱 — 仿真邮件客户端
 * =========================
 *
 * 模拟 QQ 邮箱 (mail.qq.com) 界面：
 * - 蓝色顶栏（#1296db）+ 搜索框
 * - 左侧文件夹列表（收件箱/星标/已发送/草稿箱/垃圾箱）
 * - 右侧邮件列表（星标、复选框、头像圆圈、发件人、标题、时间、附件图标）
 * - 点击邮件进入详情视图（发件人头像、元信息、正文 + 线索标记）
 *
 * 线索发现：邮件正文中包含可点击的线索标签，点击触发 ClueDiscoveryModal。
 * 约 30-40% 的邮件为"噪音"内容（垃圾邮件、工作通知等），无关联线索。
 */
import React from 'react'
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'
import { Icons } from '../ui/icons'
import type { SiteContent, SiteContentBlock } from '../../types'

const AVATAR_COLORS = ['#4a90d9','#e8744b','#5cb85c','#f0ad4e','#8b5cf6','#e85d75','#3ec9a7','#6c7a89']
function avatarColor(name: string) {
  let h = 0
  for (let i = 0; i < name.length; i++) h = ((h << 5) - h + name.charCodeAt(i)) | 0
  return AVATAR_COLORS[Math.abs(h) % AVATAR_COLORS.length]
}

// 真实 QQ 邮箱的主题不包含"QQ邮箱："来源前缀——来源由站点本身表达。
const mailSubject = (title: string) => title.replace(/^QQ邮箱[:：]\s*/, '')


export default function EmailInbox({ content }: { content: SiteContent }) {
  const { caseData, investigationId } = useInvestigationStore()
  const { showClueDiscovery } = useUIStore()

  const blocks = content.content_blocks
  const [selectedBlock, setSelectedBlock] = React.useState<string | null>(null)
  const [activeFolder, setActiveFolder] = React.useState('inbox')
  const selected = blocks.find(b => b.id === selectedBlock)

  const handleClueClick = (clueId: string) => {
    if (!caseData || !investigationId) return
    const clue = caseData.clues.find(c => c.id === clueId)
    if (clue) showClueDiscovery(clue, clue.analysis || '暂无AI分析')
  }

  const folders = [
    { key: 'inbox', label: '收件箱', icon: Icons.inbox, count: blocks.length },
    { key: 'starred', label: '星标邮件', icon: Icons.star, count: 0 },
    { key: 'sent', label: '已发送', icon: Icons.send, count: 0 },
    { key: 'drafts', label: '草稿箱', icon: Icons.fileText, count: 0 },
    { key: 'trash', label: '垃圾箱', icon: Icons.trash, count: 0 },
    { key: 'other', label: '其他文件夹', icon: Icons.folder, count: 0 },
  ]

  // ── Inbox list view ──
  if (!selected) {
    return (
      <div className="site-light" style={s.page}>
        {/* Top blue header */}
        <div style={s.topBar}>
          <div style={s.topLeft}>
            <span style={s.qqLogo}>QQ邮箱</span>
            <span style={s.topSep}>|</span>
            <span style={s.topSub}>mail.qq.com</span>
          </div>
          <div style={s.topRight}>
            <Icons.search size={14} style={{ color: 'rgba(255,255,255,0.7)' }} />
            <input style={s.searchInput} placeholder="搜索邮件..." />
            <span style={s.userAvatar}><Icons.user size={16} /></span>
          </div>
        </div>

        {/* Body: sidebar + content */}
        <div style={s.body}>
          {/* Left sidebar */}
          <div style={s.sidebar}>
            <button style={s.composeBtn}><span className="dt-icon-label"><Icons.pen size={14} />写信</span></button>
            {folders.map(f => (
              <div
                key={f.key}
                style={{
                  ...s.folderItem,
                  ...(activeFolder === f.key ? s.folderActive : {}),
                }}
                onClick={() => setActiveFolder(f.key)}
              >
                <span style={s.folderIcon}>{React.createElement(f.icon, { size: 15 })}</span>
                <span style={{ flex: 1 }}>{f.label}</span>
                {f.count > 0 && <span style={s.folderBadge}>{f.count}</span>}
              </div>
            ))}
          </div>

          {/* Main email list */}
          <div style={s.main}>
            <div style={s.listToolbar}>
              <label style={s.checkAll}>
                <input type="checkbox" style={{ marginRight: 6 }} />
                全选
              </label>
              <button type="button" style={s.toolbarButton}><Icons.trash size={13} />删除</button>
              <button type="button" style={s.toolbarButton}><Icons.check size={13} />标记为已读</button>
              <button type="button" style={s.toolbarButton}><Icons.folder size={13} />移动</button>
              <span style={{ marginLeft: 'auto', fontSize: 12, color: '#999' }}>
                共 {blocks.length} 封
              </span>
            </div>
            <div style={s.mailSummary}>
              <span><Icons.inbox size={14} />收件箱</span>
              <span>{Math.min(2, blocks.length)} 封未读</span>
              <span>{blocks.filter(b => b.metadata?.has_attachment === 'true').length} 个附件</span>
              <span style={{ marginLeft: 'auto' }}>容量 2.1G / 16G</span>
            </div>
            <div style={s.list}>
              {blocks.map((block, i) => (
                <EmailRow
                  key={block.id}
                  block={block}
                  index={i}
                  isActive={selectedBlock === block.id}
                  onClick={() => setSelectedBlock(block.id)}
                />
              ))}
            </div>
          </div>
        </div>
      </div>
    )
  }

  // ── Email detail view ──
  return (
    <div className="site-light" style={s.page}>
      <div style={s.topBar}>
        <div style={s.topLeft}>
          <button style={s.backBtn} onClick={() => setSelectedBlock(null)}><span className="dt-icon-label"><Icons.arrowLeft size={14} />返回收件箱</span></button>
        </div>
        <div style={s.topRight}>
          <span style={s.userAvatar}><Icons.user size={16} /></span>
        </div>
      </div>

      <div style={s.body}>
        <div style={s.sidebar}>
          <button style={s.composeBtn}><span className="dt-icon-label"><Icons.pen size={14} />写信</span></button>
          {folders.map(f => (
            <div
              key={f.key}
              style={{ ...s.folderItem, ...(f.key === 'inbox' ? s.folderActive : {}) }}
            >
              <span style={s.folderIcon}>{React.createElement(f.icon, { size: 15 })}</span>
              <span style={{ flex: 1 }}>{f.label}</span>
              {f.count > 0 && <span style={s.folderBadge}>{f.count}</span>}
            </div>
          ))}
        </div>

        <div style={s.main}>
          <div style={s.detailHeader}>
            <div style={s.subjectLine}>{mailSubject(selected.title)}</div>
            <div style={s.detailMeta}>
              <div style={s.senderRow}>
                <div style={{ ...s.senderAvatar, background: avatarColor(selected.metadata?.sender || '?') }}>
                  {(selected.metadata?.sender || '?')[0]}
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 14, fontWeight: 600, color: '#333' }}>
                    {selected.metadata?.sender || '未知'}
                    <span style={{ fontSize: 12, color: '#999', fontWeight: 400, marginLeft: 12 }}>
                      发件人
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: '#999', marginTop: 2 }}>
                    收件人: {selected.metadata?.recipient || '未知'}
                  </div>
                </div>
                <div style={{ fontSize: 12, color: '#999' }}>
                  {selected.metadata?.timestamp || ''}
                </div>
              </div>
            </div>
          </div>

      <div style={s.detailBody}>
            <div style={s.securityStrip}>
              <Icons.lock size={13} />
              <span>邮件已通过发件域校验。附件和链接仍需结合案情判断。</span>
            </div>
            <div style={{ color: '#333', lineHeight: 1.9, fontSize: 14, whiteSpace: 'pre-wrap' }}>
              {selected.raw_content}
            </div>
          </div>

          {/* Clue indicators */}
          {selected.linked_clue_ids.length > 0 && (
            <div style={s.clueArea}>
              <div style={{ fontSize: 12, color: '#999', marginBottom: 8 }} className="dt-icon-label"><Icons.link size={13} />关联线索</div>
              {selected.linked_clue_ids.map(cid => {
                const clue = content.clue_metadata?.[cid]
                const discovered = content.discovered_clue_ids?.includes(cid)
                if (!clue) return null
                return (
                  <div
                    key={cid}
                    className={`clue-glow${discovered ? ' discovered' : ''}`}
                    style={s.clueTag}
                    onClick={() => handleClueClick(cid)}
                  >
                    <span style={discovered ? s.clueStatusDone : s.clueStatusNew}>
                      {discovered ? <Icons.check size={11} /> : <Icons.search size={11} />}
                      {discovered ? '已取证' : '待取证'}
                    </span>
                    {clue.title}
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

// ── Email row sub-component ──
function EmailRow({ block, index, isActive, onClick }: {
  block: SiteContentBlock; index: number; isActive: boolean; onClick: () => void
}) {
  const sender = block.metadata?.sender || '未知'
  const time = block.metadata?.timestamp || ''
  return (
    <div
      style={{
        ...s.emailRow,
        background: isActive ? '#f0f8ff' : index % 2 === 0 ? '#fff' : '#fafbfc',
        fontWeight: (index < 2 ? 600 : 400),
      }}
      onClick={onClick}
    >
      <input
        type="checkbox"
        style={{ marginRight: 10 }}
        onClick={e => e.stopPropagation()}
      />
      <span style={{ marginRight: 10, fontSize: 16, color: '#ffc107', width: 18, textAlign: 'center' }}>
        <Icons.star size={14} fill={index < 2 ? '#ffc107' : 'none'} />
      </span>
      {index < 2 && <span style={s.unreadDot} />}
      <div style={{ ...s.senderAvatarSmall, background: avatarColor(sender) }}>
        {sender[0]}
      </div>
      <div style={{ flex: 1, marginLeft: 10, minWidth: 0 }}>
        <span style={{ fontSize: 13, color: index < 2 ? '#1a1a1a' : '#666' }}>
          {sender}
        </span>
      </div>
      <div style={{ flex: 3, minWidth: 0, paddingRight: 20 }}>
        <span style={{ fontSize: 13, color: '#333' }}>{mailSubject(block.title)}</span>
        <span style={{ fontSize: 12, color: '#999', marginLeft: 8 }}>
          — {block.raw_content.slice(0, 50)}...
        </span>
      </div>
      {block.metadata?.has_attachment === 'true' && (
        <span style={{ marginRight: 12, fontSize: 12, color: '#999' }}><Icons.paperclip size={13} /></span>
      )}
      <span style={s.emailTime}>{time}</span>
    </div>
  )
}

// ── Styles ──
const s: Record<string, React.CSSProperties> = {
  page: {
    height: '100%', display: 'flex', flexDirection: 'column',
    background: '#f5f6f9', fontFamily: '"Microsoft YaHei","PingFang SC",sans-serif',
  },
  // Top bar
  topBar: {
    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
    height: 48, padding: '0 20px', background: '#1296db', flexShrink: 0,
  },
  topLeft: { display: 'flex', alignItems: 'center', gap: 10 },
  qqLogo: { color: '#fff', fontSize: 17, fontWeight: 700, letterSpacing: 1 },
  topSep: { color: 'rgba(255,255,255,0.4)', fontSize: 14 },
  topSub: { color: 'rgba(255,255,255,0.7)', fontSize: 12 },
  topRight: { display: 'flex', alignItems: 'center', gap: 12 },
  searchInput: {
    background: 'rgba(255,255,255,0.2)', border: 'none', borderRadius: 4,
    padding: '5px 14px', color: '#fff', fontSize: 12, outline: 'none', width: 200,
  },
  userAvatar: { color: '#fff', fontSize: 18, cursor: 'pointer', display: 'inline-flex', alignItems: 'center' },
  // Body
  body: { display: 'flex', flex: 1, overflow: 'hidden' },
  // Sidebar
  sidebar: {
    width: 180, background: '#fff', borderRight: '1px solid #e2e4e8',
    padding: '12px 0', flexShrink: 0, overflow: 'auto',
  },
  composeBtn: {
    display: 'flex', alignItems: 'center', justifyContent: 'center', width: 'calc(100% - 24px)', margin: '4px 12px 16px',
    padding: '8px 0', background: '#1296db', color: '#fff', border: 'none',
    borderRadius: 4, fontSize: 13, cursor: 'pointer', fontWeight: 600,
  },
  folderItem: {
    display: 'flex', alignItems: 'center', padding: '9px 16px', fontSize: 13,
    color: '#555', cursor: 'pointer', transition: 'background 0.15s',
  },
  folderIcon: {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    width: 22,
    height: 18,
    marginRight: 8,
    borderRadius: 3,
    background: '#edf4fb',
    color: '#4d84b0',
    fontSize: 9,
    fontWeight: 700,
  },
  folderActive: {
    background: '#e8f4fd', color: '#1296db', fontWeight: 600,
  },
  folderBadge: {
    background: '#bbb', color: '#fff', fontSize: 11, padding: '1px 7px',
    borderRadius: 10, minWidth: 20, textAlign: 'center',
  },
  // Main area
  main: { flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' },
  listToolbar: {
    display: 'flex', alignItems: 'center', padding: '8px 20px',
    background: '#fafbfc', borderBottom: '1px solid #e2e4e8',
    fontSize: 12, color: '#666', gap: 16,
  },
  checkAll: { display: 'flex', alignItems: 'center', fontSize: 12, color: '#666' },
  toolbarActions: { color: '#999' },
  toolbarButton: {
    display: 'inline-flex', alignItems: 'center', gap: 4,
    border: '1px solid #dce8f2', background: '#fff', color: '#60758a',
    borderRadius: 4, padding: '4px 9px', fontSize: 12, cursor: 'pointer',
  },
  mailSummary: {
    display: 'flex', alignItems: 'center', gap: 14,
    padding: '7px 20px', background: '#f4f9fd', borderBottom: '1px solid #e2e4e8',
    color: '#6b7f92', fontSize: 12,
  },
  list: { flex: 1, overflow: 'auto', background: '#fff' },
  emailRow: {
    display: 'flex', alignItems: 'center', padding: '10px 20px',
    cursor: 'pointer', borderBottom: '1px solid #f0f0f0',
    transition: 'background 0.15s', minWidth: 0,
  },
  senderAvatarSmall: {
    width: 28, height: 28, borderRadius: '50%',
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    color: '#fff', fontSize: 12, fontWeight: 600, flexShrink: 0,
  },
  unreadDot: {
    width: 7, height: 7, borderRadius: '50%', background: '#1296db',
    marginRight: 8, flexShrink: 0,
  },
  emailTime: { fontSize: 12, color: '#999', whiteSpace: 'nowrap', flexShrink: 0, marginLeft: 12 },

  // Detail view
  backBtn: {
    background: 'none', border: 'none', color: '#fff', cursor: 'pointer', fontSize: 13,
    padding: '4px 8px', borderRadius: 4,
  },
  detailHeader: {
    padding: '20px 24px 16px', background: '#fff',
    borderBottom: '1px solid #e2e4e8',
  },
  subjectLine: { fontSize: 18, color: '#1a1a1a', fontWeight: 600, marginBottom: 16 },
  detailMeta: {},
  senderRow: {
    display: 'flex', alignItems: 'flex-start', gap: 12,
  },
  senderAvatar: {
    width: 44, height: 44, borderRadius: '50%',
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    color: '#fff', fontSize: 16, fontWeight: 600, flexShrink: 0,
  },
  detailBody: {
    flex: 1, padding: '24px', background: '#fff', overflow: 'auto',
  },
  securityStrip: {
    display: 'flex', alignItems: 'center', gap: 6,
    padding: '8px 10px', marginBottom: 18,
    background: '#f4f9fd', border: '1px solid #dce8f2', borderRadius: 4,
    color: '#5e7890', fontSize: 12,
  },
  clueArea: {
    padding: '16px 24px', background: '#fafbfc',
    borderTop: '1px solid #e2e4e8',
  },
  clueTag: {
    display: 'inline-flex', alignItems: 'center', gap: 6, marginRight: 10, marginBottom: 6,
    padding: '5px 14px', fontSize: 12, cursor: 'pointer',
    background: '#e8f4fd', borderRadius: 4, color: '#1296db',
    border: '1px solid #b8ddf5',
  },
  clueStatusNew: {
    fontSize: 10,
    color: '#fff',
    background: '#1296db',
    borderRadius: 2,
    padding: '1px 4px',
    display: 'inline-flex',
    alignItems: 'center',
    gap: 3,
  },
  clueStatusDone: {
    fontSize: 10,
    color: '#fff',
    background: '#4f9f67',
    borderRadius: 2,
    padding: '1px 4px',
    display: 'inline-flex',
    alignItems: 'center',
    gap: 3,
  },
}
