/**
 * 微信桌面版 — 仿真聊天应用
 * ==========================
 *
 * 模拟微信桌面客户端界面：
 * - 左侧面板 (280px)：搜索栏 + 聊天列表（圆形头像、名称、消息预览、未读红点）
 * - 右侧面板：消息气泡 + 输入工具栏
 *   · 绿色气泡 #95ec69 = 自己发送
 *   · 白色气泡 = 对方发送
 * - 底部输入栏：表情/文件/图片图标 + 输入框 + 发送按钮
 *
 * 特殊内容渲染：
 * - [贴纸: xxx] 标记 → 彩色贴纸气泡（大号 emoji + 描述）
 * - [转账: xxx元] 标记 → 微信支付转账卡片（金额、方向、备注、时间）
 * - 自动过滤时间戳行（避免 AI 生成的独立时间行显示为消息气泡）
 *
 * 线索嵌入在日常对话中，点击线索标签触发 ClueDiscoveryModal。
 */
import React, { useState, useRef, useEffect } from 'react'
import { SiWechat } from 'react-icons/si'
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'
import { Icons } from '../ui/icons'
import type { SiteContent, SiteContentBlock } from '../../types'
import SiteImage from './SiteImage'

const AVATAR_COLORS = ['#07c160','#576b95','#1485ee','#e85d75','#f0ad4e','#8b5cf6','#3ec9a7','#6c7a89']

function avatarColor(name: string) {
  let h = 0
  for (let i = 0; i < name.length; i++) h = ((h << 5) - h + name.charCodeAt(i)) | 0
  return AVATAR_COLORS[Math.abs(h) % AVATAR_COLORS.length]
}

// 会话列表预览：取首条消息并剥离说话人前缀
function chatPreviewText(block: SiteContentBlock): string {
  const first = block.raw_content.split('\n').find(l => l.trim() && !l.trim().startsWith('[')) || ''
  return first.replace(/^[^：:]{1,12}[:：]\s*/, '').slice(0, 50)
}

// 真实微信的会话列表显示联系人/群聊名称，而不是"微信聊天记录："式通用标题。
// 显示名优先取 metadata.participants，再退回到剥离前缀后的标题。
function chatDisplayName(block: SiteContentBlock): string {
  if (block.metadata?.has_moments === 'true') {
    const author = block.metadata?.participants || block.metadata?.sender_0
    return author ? `${author}的朋友圈` : '朋友圈'
  }
  return (
    block.metadata?.participants ||
    block.title.replace(/^(?:微信聊天记录|微信朋友圈)[:：]\s*/, '')
  )
}

// Parse sticker markers [贴纸: xxx] and [转账: xxx] in messages
type ParsedPart = { type: 'text' | 'sticker' | 'transaction'; content: string }

function WeChatRail({ tab, onTab }: { tab: 'chats' | 'discover'; onTab: (t: 'chats' | 'discover') => void }) {
  return (
    <nav style={s.navRail} aria-label="微信功能栏">
      <div style={s.railAvatar}><SiWechat size={21} color="#07c160" /></div>
      <button type="button" aria-label="聊天" title="聊天" onClick={() => onTab('chats')}
        style={{ ...s.railButton, ...(tab === 'chats' ? s.railButtonActive : {}) }}><Icons.messageSquare size={20} /></button>
      <button type="button" aria-label="通讯录" title="通讯录" style={s.railButton}><Icons.users size={20} /></button>
      <button type="button" aria-label="发现" title="发现" onClick={() => onTab('discover')}
        style={{ ...s.railButton, ...(tab === 'discover' ? s.railButtonActive : {}) }}><Icons.globe size={20} /></button>
      <div style={{ flex: 1 }} />
      <button type="button" aria-label="设置" title="设置" style={s.railButton}><Icons.settings size={19} /></button>
    </nav>
  )
}

function parseMessage(text: string): ParsedPart[] {
  const parts: ParsedPart[] = []
  const regex = /\[(贴纸|转账):\s*([^\]]+)\]/g
  let lastIndex = 0
  let match
  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push({ type: 'text', content: text.slice(lastIndex, match.index) })
    }
    const markerType = match[1] === '转账' ? 'transaction' : 'sticker'
    parts.push({ type: markerType, content: match[2].trim() })
    lastIndex = match.index + match[0].length
  }
  if (lastIndex < text.length) {
    parts.push({ type: 'text', content: text.slice(lastIndex) })
  }
  return parts.length > 0 ? parts : [{ type: 'text', content: text }]
}

// WeChat Pay transaction card
/** 微信朋友圈卡片 — 模拟微信朋友圈真实布局，含点赞和好友评论 */
function MomentsCard({ block }: { block: SiteContentBlock }) {
  // Parse raw_content: body before ---, comments after ---
  const parts = block.raw_content.split('---')
  const bodyLines = (parts[0] || '').split('\n').filter(Boolean)
  const author = bodyLines[0] || block.metadata?.sender_0 || ''
  const contentText = bodyLines.slice(1).filter(l => !l.startsWith('📍')).join('\n')
  const location = bodyLines.find(l => l.startsWith('📍'))?.replace('📍', '').trim()

  // Parse friend comments from the second part (after ---)
  const commentLines = parts.length > 1
    ? parts[1].split('\n').map(l => l.trim()).filter(l => l.startsWith('['))
    : []
  const comments = commentLines.map(line => {
    const m = line.match(/^\[(.+?)\]:\s*(.+)$/)
    return m ? { name: m[1], text: m[2] } : null
  }).filter(Boolean) as { name: string; text: string }[]

  // Parse likers from metadata
  const likers = block.metadata?.likers
    ? block.metadata.likers.split(',').map(s => s.trim()).filter(Boolean)
    : []

  return (
    <div style={{
      background: '#fff', borderBottom: '1px solid #e8e8e8',
      padding: '14px 16px',
    }}>
      {/* 头像 + 名字 */}
      <div style={{ display: 'flex', gap: 10 }}>
        <div style={{
          width: 42, height: 42, borderRadius: 6,
          background: avatarColor(author),
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          color: '#fff', fontSize: 18, fontWeight: 600, flexShrink: 0,
        }}>{author[0]}</div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 15, fontWeight: 500, color: '#576b95', marginBottom: 2 }}>{author}</div>
          {/* 正文 */}
          <div style={{ fontSize: 15, color: '#1a1a1a', lineHeight: 1.6, marginBottom: 8, whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
            {contentText || block.raw_content}
          </div>
          {/* 配图 */}
          {block.metadata?.has_image === 'true' && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 8 }}>
              {block.metadata?.image_url ? (
                <SiteImage
                  srcUrl={block.metadata.image_url}
                  description={block.metadata?.image_description || '朋友圈配图'}
                  variant="social-grid"
                  width={160}
                  height={160}
                />
              ) : (
              <div style={{
                width: 160, height: 160, borderRadius: 4,
                background: 'linear-gradient(135deg, #667eea22, #764ba222)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                border: '1px solid #f0f0f0',
              }}>
                <div style={{ textAlign: 'center' }}>
                  <Icons.image size={28} strokeWidth={1.5} style={{ opacity: 0.45, marginBottom: 4 }} />
                  <div style={{ fontSize: 9, color: '#999', padding: '0 8px' }}>
                    {block.metadata?.image_description?.slice(0, 30) || '查看图片'}
                  </div>
                </div>
              </div>
              )}
            </div>
          )}
          {/* 定位 + 时间 */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
            {location && (
              <span style={{ fontSize: 12, color: '#576b95', background: '#f0f5ff', padding: '1px 6px', borderRadius: 3 }} className="dt-icon-label"><Icons.mapPin size={12} />{location}</span>
            )}
            <span style={{ fontSize: 12, color: '#b0b0b0' }}>{block.metadata?.last_time || ''}</span>
          </div>
          {/* 点赞 + 评论互动区 */}
          {(likers.length > 0 || comments.length > 0) && (
            <div style={{
              background: '#f7f7f7', borderRadius: 4, padding: '6px 10px',
              marginBottom: 4,
            }}>
              {/* 点赞行 */}
              {likers.length > 0 && (
                <div style={{
                  fontSize: 13, color: '#576b95', paddingBottom: comments.length > 0 ? 4 : 0,
                  marginBottom: comments.length > 0 ? 4 : 0,
                  borderBottom: comments.length > 0 ? '1px solid #e8e8e8' : 'none',
                }}>
                  <span className="dt-icon-label"><Icons.badgeCheck size={13} />{likers.join(', ')}</span>
                  {block.metadata?.likes && (
                    <span style={{ color: '#999', marginLeft: 4 }}>
                      等{block.metadata.likes}人
                    </span>
                  )}
                </div>
              )}
              {/* 好友评论 */}
              {comments.map((c, i) => (
                <div key={i} style={{ fontSize: 13, lineHeight: 1.5, marginTop: i === 0 && likers.length > 0 ? 2 : 0 }}>
                  <span style={{ color: '#576b95', fontWeight: 500 }}>{c.name}</span>
                  <span style={{ color: '#666', margin: '0 4px' }}>：</span>
                  <span style={{ color: '#333' }}>{c.text}</span>
                </div>
              ))}
            </div>
          )}
          {/* 点赞评论按钮 */}
          <div style={{
            display: 'flex', gap: 6, padding: '6px 0 0', marginTop: 2,
            borderTop: '1px solid #f5f5f5',
            fontSize: 13, color: '#888',
          }}>
            <span style={{ color: '#576b95', marginRight: 16, cursor: 'default' }} className="dt-icon-label"><Icons.badgeCheck size={13} />赞</span>
            <span style={{ color: '#576b95', cursor: 'default' }} className="dt-icon-label"><Icons.messageSquare size={13} />评论</span>
          </div>
        </div>
      </div>
    </div>
  )
}

function TransactionCard({ active }: { active: { metadata?: Record<string, string> } }) {
  const amount = active.metadata?.transaction_amount || '0.00'
  const direction = active.metadata?.transaction_direction || 'received'
  const note = active.metadata?.transaction_note || ''
  const time = active.metadata?.transaction_time || ''

  return (
    <div style={{
      background: '#fff', borderRadius: 10, border: '1px solid #e8e8e8',
      padding: '16px 20px', margin: '8px 16px', maxWidth: 280,
    }}>
      <div style={{
        textAlign: 'center', fontSize: 12, color: '#f5a623', fontWeight: 600,
        marginBottom: 12,
      }}>
        <span className="dt-icon-label"><Icons.banknote size={15} />微信转账</span>
      </div>
      <div style={{
        textAlign: 'center', fontSize: 28, fontWeight: 700, marginBottom: 8,
        color: direction === 'received' ? '#f5a623' : '#333',
      }}>
        {direction === 'received' ? '+' : '-'}¥{amount}
      </div>
      <div style={{ fontSize: 12, color: '#999', textAlign: 'center', marginBottom: 10 }}>
        {direction === 'received' ? '已到账' : '已转出'}
      </div>
      {note && (
        <div style={{
          fontSize: 12, color: '#666', textAlign: 'center',
          padding: '6px 10px', background: '#f8f8f8', borderRadius: 4,
        }}>
          备注: {note}
        </div>
      )}
      {time && (
        <div style={{ fontSize: 11, color: '#bbb', textAlign: 'center', marginTop: 8 }}>
          {time}
        </div>
      )}
      <div style={{
        textAlign: 'center', marginTop: 10, fontSize: 10, color: '#ccc',
      }}>
        微信支付 · 安全交易
      </div>
    </div>
  )
}

export default function ChatApp({ content }: { content: SiteContent }) {
  const { caseData, investigationId } = useInvestigationStore()
  const { showClueDiscovery } = useUIStore()
  const [railTab, setRailTab] = useState<'chats' | 'discover'>('chats')
  const [activeChat, setActiveChat] = useState<string | null>(null)
  const [momentsAuthor, setMomentsAuthor] = useState<string | null>(null)
  const [momentsScroll, setMomentsScroll] = useState(0)
  const [searchQuery, setSearchQuery] = useState('')

  const blocks = content.content_blocks
  // 聊天与会话分离：会话列表只含聊天，朋友圈从"发现"进入（与真实微信一致）
  const chatBlocks = blocks.filter(b => b.metadata?.has_moments !== 'true')
  const momentsBlocks = blocks.filter(b => b.metadata?.has_moments === 'true')
  const active = chatBlocks.find(b => b.id === activeChat)

  const handleClueClick = (clueId: string) => {
    if (!caseData || !investigationId) return
    const clue = caseData.clues.find(c => c.id === clueId)
    if (clue) showClueDiscovery(clue, clue.analysis || '暂无AI分析')
  }

  const handleBackToLobby = () => {
    setActiveChat(null)
    setMomentsAuthor(null)
    setRailTab('chats')
  }

  // ── 聊天视图 ──
  if (railTab === 'chats') {
    // 会话视图
    if (active) {
      // Filter out timestamp lines, date lines, and empty/separator lines
      const timePattern = /^(?:下午|上午|晚上|凌晨|早上|中午)?\s*(?:\d{1,2}:\d{2}(:\d{2})?|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}\s*\d{1,2}:\d{2}|\d{1,2}月\d{1,2}日\s*\d{1,2}:\d{2}|\d{1,2}:\d{2}\s*(?:下午|上午)?)$/
      const isTimeLine = (l: string) => timePattern.test(l.trim())
      const isSeparator = (l: string) => /^[-—=_]{3,}$/.test(l.trim()) || l.trim() === '...' || /^\d{1,2}:\d{2}$/.test(l.trim())

      // ── 说话人解析 ──
      // 手机主人：新数据取 metadata.account_owner；旧数据取第一个非 participants 的 sender_N
      const senderNames = Array.from({ length: 16 }, (_, k) => active.metadata?.[`sender_${k}`]).filter(Boolean) as string[]
      const accountOwner = active.metadata?.account_owner
        || senderNames.find(s => s !== active.metadata?.participants)
        || active.metadata?.participants
        || '账号主人'
      const knownSpeakers = new Set<string>([accountOwner, active.metadata?.participants, ...senderNames].filter(Boolean) as string[])
      // 行格式：新数据 "说话人：内容"；旧数据无前缀（回退 sender_N，再回退账号主人）
      const parseLine = (l: string, idx: number): { speaker: string; text: string } => {
        const m = l.match(/^([^：:]{1,12})[:：]\s*(.+)$/)
        if (m && knownSpeakers.has(m[1])) return { speaker: m[1], text: m[2] }
        return { speaker: senderNames[idx] || accountOwner, text: l }
      }
      const messages = active.raw_content
        .replace(/\n{2,}$/, '\n')
        .split('\n')
        .map(l => l.trim())
        .filter(l => l.length > 0 && !isTimeLine(l) && !isSeparator(l))
        .map(parseLine)
        .filter(m => m.text.length > 0 && !isTimeLine(m.text) && !isSeparator(m.text))

      return (
        <div className="site-light" style={s.page}>
          <WeChatRail tab="chats" onTab={tab => { handleBackToLobby(); setRailTab(tab) }} />
          {/* Left panel */}
          <div style={s.leftPanel}>
            <div style={s.panelHeader}>
              <span style={s.panelTitle}><SiWechat size={19} color="#07c160" />微信</span>
              <div style={s.headerIcons}>
                <button type="button" aria-label="新建聊天" title="新建聊天" style={s.headerIcon}><Icons.plus size={18} /></button>
                <button type="button" aria-label="更多" title="更多" style={s.headerIcon}><Icons.settings size={17} /></button>
              </div>
            </div>
            <div style={s.searchWrap}>
              <Icons.search size={13} style={{ color: '#999', marginRight: 6 }} />
              <input
                style={s.chatSearch}
                placeholder="搜索聊天记录"
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
              />
            </div>
            <div style={s.chatList}>
              {chatBlocks.map(block => {
                const name = chatDisplayName(block)
                return (
                <div
                  key={block.id}
                  style={{
                    ...s.chatRow,
                    background: activeChat === block.id ? '#dcdcdc' : 'transparent',
                  }}
                  onClick={() => setActiveChat(block.id)}
                >
                  <div style={{ ...s.chatAvatar, background: avatarColor(name) }}>
                    {name[0]}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={s.chatNameRow}>
                      <span style={s.chatName}>{name}</span>
                      {block.linked_clue_ids.length > 0 && <span style={s.threadMark}>取证</span>}
                    </div>
                    <div style={s.chatPreview}>{chatPreviewText(block)}...</div>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <div style={s.chatTime}>{block.metadata?.last_time || ''}</div>
                  </div>
                </div>
                )
              })}
            </div>
          </div>

          {/* Right conversation panel */}
          <div style={s.rightPanel}>
            {/* Top bar */}
            <div style={s.convHeader}>
              <button type="button" aria-label="返回会话列表" style={s.backBtn} onClick={() => setActiveChat(null)}><Icons.arrowLeft size={18} /></button>
              <div style={s.convTitleBlock}>
                <div style={s.convName}>{chatDisplayName(active)}</div>
                <div style={s.convSub}>{messages.length} 条记录 · {active.linked_clue_ids.length} 条线索 · 本地聊天备份</div>
              </div>
              <button type="button" aria-label="会话设置" title="会话设置" style={s.convMenu}><Icons.settings size={16} /></button>
            </div>

            <MessagesArea
              messages={messages}
              owner={accountOwner}
              active={active}
              content={content}
              onClueClick={handleClueClick}
            />
          </div>
        </div>
      )
    }

    // 会话列表视图
    const filteredBlocks = searchQuery
      ? chatBlocks.filter(b =>
          b.title.includes(searchQuery) ||
          b.raw_content.includes(searchQuery)
        )
      : chatBlocks
    const clueThreadCount = chatBlocks.filter(b => b.linked_clue_ids.length > 0).length

    return (
      <div className="site-light" style={s.page}>
        <WeChatRail tab="chats" onTab={setRailTab} />
        {/* Left panel */}
        <div style={s.leftPanel}>
          <div style={s.panelHeader}>
            <span style={s.panelTitle}><SiWechat size={19} color="#07c160" />微信</span>
            <div style={s.headerIcons}>
              <button type="button" aria-label="新建聊天" title="新建聊天" style={s.headerIcon}><Icons.plus size={18} /></button>
              <button type="button" aria-label="更多" title="更多" style={s.headerIcon}><Icons.settings size={17} /></button>
            </div>
          </div>
          <div style={s.searchWrap}>
            <Icons.search size={13} style={{ color: '#999', marginRight: 6 }} />
            <input
              style={s.chatSearch}
              placeholder="搜索聊天记录"
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
            />
          </div>
          <div style={s.threadSummary}>
            <span><Icons.messageSquare size={13} />{chatBlocks.length} 个会话</span>
            <span><Icons.link size={13} />{clueThreadCount} 个含线索</span>
          </div>
          <div style={s.chatList}>
            {filteredBlocks.map(block => {
              const name = chatDisplayName(block)
              const time = block.metadata?.last_time || ''
              const unread = block.metadata?.unread || '0'
              return (
                <div
                  key={block.id}
                  style={{
                    ...s.chatRow,
                    background: activeChat === block.id ? '#dcdcdc' : 'transparent',
                  }}
                  onClick={() => setActiveChat(block.id)}
                >
                  <div style={{ ...s.chatAvatar, background: avatarColor(name) }}>
                    {name[0]}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={s.chatNameRow}>
                      <span style={s.chatName}>{name}</span>
                      {block.linked_clue_ids.length > 0 && <span style={s.threadMark}>取证</span>}
                    </div>
                    <div style={s.chatPreview}>{chatPreviewText(block)}...</div>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <div style={s.chatTime}>{time}</div>
                    {unread !== '0' && (
                      <div style={s.unreadBadge}>{unread}</div>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {/* Right empty state */}
        <div style={s.rightEmpty}>
          <div style={s.emptyIcon}><SiWechat size={30} color="#07c160" /></div>
          <div style={{ fontSize: 14, color: '#777', fontWeight: 600 }}>选择一个聊天开始调查</div>
          <div style={{ fontSize: 12, color: '#aaa', marginTop: 6 }}>聊天记录会保留原始时间线</div>
        </div>
      </div>
    )
  }

  // ── 发现视图 ──
  // 微信只有一个账号主人：朋友圈是他看到的单一信息流，
  // 里面混着主人自己的动态、好友联系人的动态、广告与无关内容
  const momentsOwner = (() => {
    if (momentsBlocks.length === 0) return null
    const authors = new Set(momentsBlocks.map(b => b.metadata?.participants || b.metadata?.sender_0).filter(Boolean))
    // victim 字段可能带描述（"林婉（42岁，……）"），取姓名部分匹配账号主人
    const victimName = caseData?.victim?.split(/[（(]/)[0]?.trim()
    if (victimName && authors.has(victimName)) return victimName
    const counts = new Map<string, number>()
    for (const b of momentsBlocks) {
      const author = b.metadata?.participants || b.metadata?.sender_0
      if (author) counts.set(author, (counts.get(author) || 0) + 1)
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] || null
  })()
  if (momentsAuthor && momentsBlocks.length > 0) {
    return (
      <div className="site-light" style={s.page}>
        <WeChatRail tab="discover" onTab={handleBackToLobby} />
        <div style={s.momentsPage} onScroll={e => setMomentsScroll((e.target as HTMLDivElement).scrollTop)}>
          {/* 封面区：微信默认深灰渐变背景；滚动时上移收缩。
              右下角是当前主人公的头像与名字，与真实微信一致 */}
          <div style={{ ...s.momentsCover, height: Math.max(96, 240 - momentsScroll * 0.5) }}>
            <div style={{ ...s.momentsCoverBg, transform: `translateY(${Math.min(momentsScroll * 0.3, 60)}px)` }} aria-hidden="true" />
            <button type="button" style={s.momentsBack} onClick={() => setMomentsAuthor(null)}>
              <Icons.arrowLeft size={14} />
              <span>返回发现</span>
            </button>
            <div style={{ ...s.momentsCoverTitle, opacity: Math.max(0, 1 - momentsScroll / 130) }}>朋友圈</div>
            <div style={s.momentsProfile}>
              <span style={s.momentsProfileName}>{momentsOwner || '朋友圈'}</span>
              <span style={{ ...s.momentsProfileAvatar, background: avatarColor(momentsOwner || '朋友圈') }}>
                {(momentsOwner || '朋')[0]}
              </span>
            </div>
          </div>
          {/* 收缩后出现的迷你标题栏 */}
          <div style={{ ...s.momentsSticky, opacity: momentsScroll > 150 ? 1 : 0, pointerEvents: 'none' }}>朋友圈</div>
          <div style={s.momentsFeed}>
            {momentsBlocks.map(block => (
              <MomentsCard key={block.id} block={block} />
            ))}
            {/* 线索标签 */}
            <div style={{ padding: '8px 16px 20px' }}>
              {momentsBlocks.flatMap(block => block.linked_clue_ids).map(cid => {
                const clue = content.clue_metadata?.[cid]
                const discovered = content.discovered_clue_ids?.includes(cid)
                if (!clue) return null
                return (
                  <div key={cid} className={`clue-glow${discovered ? ' discovered' : ''}`} style={s.clueTag}
                    onClick={() => handleClueClick(cid)}>
                    <span style={discovered ? s.clueStatusDone : s.clueStatusNew}>
                      {discovered ? '已取证' : '待取证'}
                    </span>
                    {clue.title}
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      </div>
    )
  }

  // 发现面板：朋友圈是单一入口（一个账号一个信息流，含主人与好友的全部动态）
  const momentsAuthors = [...new Set(momentsBlocks.map(b => b.metadata?.participants || b.metadata?.sender_0).filter(Boolean))]
  const latestMoment = momentsBlocks[0]

  return (
    <div className="site-light" style={s.page}>
      <WeChatRail tab="discover" onTab={setRailTab} />
      <div style={s.leftPanel}>
        <div style={s.panelHeader}>
          <span style={s.panelTitle}>发现</span>
        </div>
        <div style={s.chatList}>
          <div
            style={{ ...s.discoverRow, ...s.discoverRowActive }}
            onClick={() => { setMomentsAuthor(momentsOwner); setMomentsScroll(0) }}
            role={momentsBlocks.length > 0 ? 'button' : undefined}
            tabIndex={momentsBlocks.length > 0 ? 0 : undefined}
            onKeyDown={e => { if ((e.key === 'Enter' || e.key === ' ') && momentsBlocks.length > 0) { e.preventDefault(); setMomentsAuthor(momentsOwner); setMomentsScroll(0) } }}
          >
            <span style={{ ...s.discoverIcon, color: '#f5a623' }}><Icons.image size={22} /></span>
            <span style={{ flex: 1, minWidth: 0 }}>
              <span style={{ ...s.chatName, display: 'block' }}>朋友圈</span>
              <span style={{ ...s.chatPreview, display: 'block' }}>
                {momentsBlocks.length > 0
                  ? `${momentsAuthors.slice(0, 2).join('、')}${momentsAuthors.length > 2 ? '等' : ''} 发布了 ${momentsBlocks.length} 条动态`
                  : '暂无相关动态'}
              </span>
            </span>
            {momentsBlocks.length > 0 && latestMoment?.metadata?.last_time && (
              <span style={s.chatTime}>{latestMoment.metadata.last_time}</span>
            )}
          </div>
          {[
            { label: '视频号', icon: Icons.eye, color: '#f0883a' },
            { label: '搜一搜', icon: Icons.search, color: '#576b95' },
            { label: '小程序', icon: Icons.globe, color: '#3e7ef5' },
          ].map(item => (
            <div key={item.label} style={s.discoverRow} aria-label={`${item.label}（不可用）`}>
              <span style={{ ...s.discoverIcon, color: item.color }}><item.icon size={22} /></span>
              <span style={{ ...s.chatName, display: 'block', color: '#b2b2b2' }}>{item.label}</span>
            </div>
          ))}
        </div>
      </div>

      {/* Right placeholder */}
      <div style={s.rightEmpty}>
        <div style={s.emptyIcon}><SiWechat size={30} color="#07c160" /></div>
        <div style={{ fontSize: 14, color: '#777', fontWeight: 600 }}>朋友圈</div>
        <div style={{ fontSize: 12, color: '#aaa', marginTop: 6 }}>
          {momentsBlocks.length > 0
            ? '从左侧进入朋友圈，查看相关人物发布的动态。'
            : '本案的聊天中没有保留朋友圈动态。'}
        </div>
      </div>
    </div>
  )
}

// ── Messages area (auto-scrolls to bottom) ──
function MessagesArea({ messages, owner, active, content, onClueClick }: {
  messages: { speaker: string; text: string }[]
  owner: string
  active: SiteContentBlock
  content: SiteContent
  onClueClick: (id: string) => void
}) {
  const messageListRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const list = messageListRef.current
    if (list) list.scrollTop = list.scrollHeight
  }, [active.id])

  return (
    <div style={s.messagesArea}>
      <div style={s.msgList} ref={messageListRef}>
        {/* System time banner */}
        <div style={s.timeBanner}>
          <span style={s.timeBannerText}>
            {active.metadata?.start_date || '聊天记录始于近期'}
          </span>
        </div>

        {messages.map((msg, i) => {
          // 右侧绿泡 = 手机主人发出的消息；左侧白泡 = 对方/群成员
          const isSelf = msg.speaker === owner
          const senderName = msg.speaker

          return (
            <div
              key={i}
              style={{
                display: 'flex',
                justifyContent: isSelf ? 'flex-end' : 'flex-start',
                marginBottom: 16,
                padding: isSelf ? '0 16px 0 60px' : '0 60px 0 16px',
              }}
            >
              {!isSelf && (
                <div style={{
                  ...s.msgAvatar,
                  background: avatarColor(senderName),
                  marginRight: 10,
                }}>
                  {senderName[0]}
                </div>
              )}
              <div style={{ maxWidth: '75%' }}>
                <div style={{
                  fontSize: 11, color: '#999',
                  textAlign: isSelf ? 'right' : 'left',
                  marginBottom: 4,
                }}>
                  {senderName}
                </div>
                {parseMessage(msg.text).map((part, pi) =>
                  part.type === 'transaction' ? (
                    <TransactionCard key={pi} active={active} />
                  ) : part.type === 'sticker' ? (
                    <div key={pi} style={{ marginBottom: 4 }}>
                      <SiteImage
                        description={part.content}
                        variant="sticker"
                        width={160}
                        height={100}
                      />
                    </div>
                  ) : (
                    <div key={pi} style={{
                      display: 'inline-block',
                      padding: '10px 14px',
                      borderRadius: 8,
                      fontSize: 14,
                      lineHeight: 1.6,
                      color: '#333',
                      background: isSelf ? '#95ec69' : '#fff',
                      wordBreak: 'break-word',
                      position: 'relative',
                      marginBottom: 4,
                    }}>
                      {part.content}
                      {!isSelf && pi === 0 && (
                        <div style={{
                          position: 'absolute', left: -6, top: 10,
                          width: 0, height: 0,
                          borderTop: '6px solid transparent',
                          borderBottom: '6px solid transparent',
                          borderRight: '6px solid #fff',
                        }} />
                      )}
                    </div>
                  )
                )}
              </div>
              {isSelf && (
                <div style={{
                  ...s.msgAvatar,
                  background: avatarColor(senderName),
                  marginLeft: 10,
                }}>
                  {senderName[0]}
                </div>
              )}
            </div>
          )
        })}

        {/* Clue indicators within conversation */}
        {active.linked_clue_ids.length > 0 && (
          <div style={{ padding: '8px 16px' }}>
            {active.linked_clue_ids.map(cid => {
              const clue = content.clue_metadata?.[cid]
              const discovered = content.discovered_clue_ids?.includes(cid)
              if (!clue) return null
              return (
                <div
                  key={cid}
                  className={`clue-glow${discovered ? ' discovered' : ''}`}
                  style={s.clueTag}
                  onClick={() => onClueClick(cid)}
                >
                  <span style={discovered ? s.clueStatusDone : s.clueStatusNew}>
                    {discovered ? '已取证' : '待取证'}
                  </span>
                  {clue.title}
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Bottom input bar */}
      <div style={s.inputBar}>
        <div style={s.inputTools}>
          <button type="button" aria-label="表情" title="表情" style={s.toolIcon}><Icons.messageSquare size={15} /></button>
          <button type="button" aria-label="文件" title="文件" style={s.toolIcon}><Icons.paperclip size={15} /></button>
          <button type="button" aria-label="图片" title="图片" style={s.toolIcon}><Icons.image size={15} /></button>
        </div>
        <div style={{ display: 'flex', padding: '0 16px 12px' }}>
          <textarea
            style={s.textInput}
            placeholder="输入消息..."
            rows={2}
            readOnly
          />
          <button style={s.sendBtn}><span className="dt-icon-label"><Icons.send size={14} />发送</span></button>
        </div>
      </div>
    </div>
  )
}

// ── Styles ──
const s: Record<string, React.CSSProperties> = {
  page: {
    height: '100%', minHeight: 0, display: 'flex', background: '#f5f5f5',
    fontFamily: '"Microsoft YaHei","PingFang SC",sans-serif',
  },

  navRail: {
    width: 52,
    flexShrink: 0,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: 10,
    padding: '12px 0',
    background: '#272a2d',
    borderRight: '1px solid #202326',
  },
  railAvatar: {
    width: 34,
    height: 34,
    borderRadius: 6,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    background: '#1f2225',
    marginBottom: 4,
  },
  railButton: {
    width: 36,
    height: 36,
    border: 'none',
    borderRadius: 5,
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    background: 'transparent',
    color: '#9da3a8',
    cursor: 'pointer',
  },
  railButtonActive: {
    background: '#34383c',
    color: '#07c160',
  },

  // 发现页（仿真实微信：朋友圈等入口列表）
  discoverRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 13,
    padding: '13px 16px',
    borderBottom: '1px solid #efefef',
    cursor: 'default',
    transition: 'background 0.15s',
  },
  discoverRowActive: {
    cursor: 'pointer',
  },
  discoverIcon: {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    width: 34,
    flexShrink: 0,
  },

  // 朋友圈信息流页（仿真实微信：单滚动容器，封面视差上移收缩）
  momentsPage: {
    flex: 1,
    minWidth: 0,
    overflowY: 'auto',
    background: '#f7f7f7',
  },
  momentsCover: {
    position: 'relative',
    height: 240,
    overflow: 'hidden',
    background: 'linear-gradient(180deg, #3a4148 0%, #23282d 58%, #1b1f23 100%)',
    willChange: 'transform',
  },
  momentsCoverBg: {
    // 微信朋友圈默认封面：暗灰蓝渐变（不使用真实图片）
    position: 'absolute',
    inset: 0,
    background: 'linear-gradient(165deg, #56636e 0%, #39434c 45%, #232a30 100%)',
  },
  momentsProfile: {
    position: 'absolute',
    zIndex: 2,
    right: 20,
    bottom: 14,
    display: 'flex',
    alignItems: 'center',
    gap: 12,
  },
  momentsProfileName: {
    color: '#fff',
    fontSize: 15,
    fontWeight: 600,
    textShadow: '0 1px 5px rgba(0,0,0,0.55)',
  },
  momentsProfileAvatar: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    width: 58,
    height: 58,
    flexShrink: 0,
    border: '2px solid rgba(255,255,255,0.85)',
    borderRadius: 8,
    color: '#fff',
    fontSize: 24,
    fontWeight: 600,
    boxShadow: '0 3px 10px rgba(0,0,0,0.25)',
  },
  momentsSticky: {
    position: 'sticky',
    top: 0,
    zIndex: 5,
    padding: '10px 18px',
    background: 'rgba(247,247,247,0.96)',
    borderBottom: '1px solid #e8e8e8',
    color: '#1a1a1a',
    fontSize: 15,
    fontWeight: 600,
    transition: 'opacity 0.2s ease',
  },
  momentsCoverTitle: {
    position: 'absolute',
    left: 20,
    bottom: 16,
    color: '#fff',
    fontSize: 19,
    fontWeight: 600,
    letterSpacing: 1,
    textShadow: '0 1px 6px rgba(0,0,0,0.4)',
  },
  momentsCoverMeta: {
    position: 'absolute',
    right: 20,
    bottom: 18,
    display: 'flex',
    alignItems: 'center',
    gap: 12,
    color: 'rgba(255,255,255,0.75)',
    fontSize: 11,
    maxWidth: '60%',
    justifyContent: 'flex-end',
  },
  momentsBack: {
    position: 'absolute',
    top: 14,
    left: 16,
    display: 'inline-flex',
    alignItems: 'center',
    gap: 6,
    border: '1px solid rgba(255,255,255,0.3)',
    borderRadius: 4,
    background: 'rgba(0,0,0,0.25)',
    color: '#fff',
    fontSize: 12,
    cursor: 'pointer',
    padding: '5px 11px',
  },
  momentsFeed: {
    flex: 1,
    overflow: 'auto',
  },

  // Left panel
  leftPanel: {
    width: 296, flexShrink: 0, display: 'flex', flexDirection: 'column',
    background: '#f8f8f8', borderRight: '1px solid #e6e6e6',
  },
  panelHeader: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    padding: '14px 16px', height: 50,
  },
  panelTitle: { fontSize: 17, fontWeight: 700, color: '#2e2e2e', display: 'flex', alignItems: 'center', gap: 8 },
  headerIcons: { display: 'flex', gap: 6 },
  headerIcon: {
    width: 26,
    height: 26,
    border: 'none',
    borderRadius: 4,
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    background: '#ececec',
    color: '#2e2e2e',
    cursor: 'pointer',
  },
  searchWrap: {
    display: 'flex', alignItems: 'center',
    margin: '0 12px 8px', padding: '6px 10px',
    background: '#e8e8e8', borderRadius: 4,
  },
  searchIconSmall: { fontSize: 12, color: '#999', marginRight: 6 },
  chatSearch: {
    border: 'none', background: 'none', outline: 'none',
    fontSize: 12, color: '#333', flex: 1,
  },
  threadSummary: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    margin: '0 12px 8px',
    padding: '7px 9px',
    background: '#fff',
    border: '1px solid #ececec',
    borderRadius: 4,
    color: '#7a7f84',
    fontSize: 11,
    whiteSpace: 'nowrap',
  },
  chatList: { flex: 1, overflow: 'auto' },
  chatRow: {
    display: 'flex', alignItems: 'flex-start', gap: 10, padding: '12px 16px',
    cursor: 'pointer', transition: 'background 0.15s',
  },
  chatAvatar: {
    width: 42, height: 42, borderRadius: '50%',
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    color: '#fff', fontSize: 16, fontWeight: 600, flexShrink: 0,
  },
  chatNameRow: { display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 },
  chatName: { fontSize: 14, color: '#2e2e2e', fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  threadMark: {
    flexShrink: 0,
    padding: '1px 4px',
    borderRadius: 3,
    background: '#e8f6ee',
    color: '#07a252',
    fontSize: 10,
    border: '1px solid #c8ebd6',
  },
  chatPreview: {
    fontSize: 12, color: '#999', marginTop: 3,
    overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
  },
  chatTime: { fontSize: 11, color: '#bbb', whiteSpace: 'nowrap' },
  unreadBadge: {
    display: 'inline-block', background: '#f43530', color: '#fff',
    fontSize: 10, padding: '2px 6px', borderRadius: 10, marginTop: 4,
    minWidth: 18, textAlign: 'center',
  },

  // Right empty
  rightEmpty: {
    flex: 1, display: 'flex', flexDirection: 'column',
    alignItems: 'center', justifyContent: 'center',
    background: '#f0f0f0',
  },
  emptyIcon: {
    marginBottom: 12,
    opacity: 0.55,
    border: '1px solid #d8d8d8',
    borderRadius: 4,
    padding: '14px',
    color: '#777',
  },

  // Right conversation panel
  rightPanel: {
    flex: 1, display: 'flex', flexDirection: 'column',
    background: '#f5f5f5', minWidth: 0, minHeight: 0,
  },
  convHeader: {
    display: 'flex', alignItems: 'center', height: 50,
    padding: '0 16px', background: '#f8f8f8',
    borderBottom: '1px solid #e6e6e6', gap: 12,
  },
  backBtn: {
    background: 'none', border: 'none', fontSize: 18, color: '#2e2e2e',
    cursor: 'pointer', padding: 0,
  },
  convTitleBlock: { flex: 1, minWidth: 0 },
  convName: { fontSize: 15, fontWeight: 600, color: '#2e2e2e', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  convSub: { marginTop: 2, fontSize: 11, color: '#9b9b9b', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  convMenu: {
    border: 'none',
    background: 'transparent',
    color: '#2e2e2e',
    cursor: 'pointer',
    display: 'inline-flex',
    alignItems: 'center',
    gap: 4,
    padding: '4px 6px',
    borderRadius: 4,
  },

  // Messages
  messagesArea: {
    flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column',
    overflow: 'hidden',
  },
  msgList: { flex: 1, minHeight: 0, overflow: 'auto', overscrollBehavior: 'contain', paddingTop: 12 },
  timeBanner: { textAlign: 'center', marginBottom: 16 },
  timeBannerText: {
    display: 'inline-block', background: '#cecece', color: '#666',
    fontSize: 11, padding: '3px 10px', borderRadius: 3,
  },
  msgAvatar: {
    width: 36, height: 36, borderRadius: '50%', flexShrink: 0,
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    color: '#fff', fontSize: 14, fontWeight: 600,
  },

  // Input bar
  inputBar: {
    borderTop: '1px solid #e6e6e6', background: '#f8f8f8', flexShrink: 0,
  },
  inputTools: {
    display: 'flex', gap: 8, padding: '8px 20px 4px',
  },
  toolIcon: {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
    width: 28,
    height: 28,
    fontSize: 12,
    color: '#666',
    cursor: 'pointer',
    padding: 0,
    borderRadius: 3,
    border: 'none',
    background: '#eeeeee',
  },
  textInput: {
    flex: 1, border: 'none', background: '#fff', borderRadius: 4,
    padding: '8px 12px', fontSize: 13, color: '#333', outline: 'none',
    resize: 'none' as const, fontFamily: 'inherit',
  },
  sendBtn: {
    marginLeft: 10, padding: '6px 20px', background: '#07c160', color: '#fff',
    border: 'none', borderRadius: 4, fontSize: 13, cursor: 'pointer', fontWeight: 500,
    alignSelf: 'flex-end',
  },

  clueTag: {
    display: 'inline-flex', alignItems: 'center', gap: 6, margin: '4px 6px', padding: '4px 12px',
    fontSize: 11, cursor: 'pointer',
    background: '#f0fdf5', borderRadius: 4, color: '#07c160',
    border: '1px solid #b7ebce',
  },
  clueStatusNew: {
    fontSize: 10,
    color: '#fff',
    background: '#07c160',
    borderRadius: 2,
    padding: '1px 4px',
  },
  clueStatusDone: {
    fontSize: 10,
    color: '#fff',
    background: '#576b95',
    borderRadius: 2,
    padding: '1px 4px',
  },
}
