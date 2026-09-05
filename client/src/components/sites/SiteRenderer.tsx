/**
 * 网站渲染器 — 根据 siteType 分发到对应的仿真网站组件
 * =====================================================
 *
 * 相当于一个路由表，将后端返回的 SiteContent 数据渲染为对应的仿真网站 UI。
 * 支持的网站类型：
 * - email     → EmailInbox  (QQ邮箱)
 * - chat      → ChatApp     (微信)
 * - social    → SocialFeed  (新浪微博)
 * - news      → NewsSite    (今日头条)
 * - police_db → PoliceDatabase (公安内网)
 * - bank      → BankRecords (网上银行)
 * - 其他       → GenericSite (通用深色页面)
 */
import type { SiteContent, SiteType } from '../../types'
import EmailInbox from './EmailInbox'
import ChatApp from './ChatApp'
import SocialFeed from './SocialFeed'
import NewsSite from './NewsSite'
import PoliceDatabase from './PoliceDatabase'
import BankRecords from './BankRecords'

interface Props {
  siteType: SiteType
  content: SiteContent
}

export default function SiteRenderer({ siteType, content }: Props) {
  switch (siteType) {
    case 'email':     return <EmailInbox content={content} />
    case 'chat':      return <ChatApp content={content} />
    case 'social':    return <SocialFeed content={content} />
    case 'news':      return <NewsSite content={content} />
    case 'police_db': return <PoliceDatabase content={content} />
    case 'bank':      return <BankRecords content={content} />
    default:          return <GenericSite content={content} />
  }
}

/** 未知类型的通用渲染（暗色主题，无特殊样式） */
function GenericSite({ content }: { content: SiteContent }) {
  return (
    <div style={{ padding: 24 }}>
      <h2 style={{ color: '#c4a86c', fontSize: 18, marginBottom: 16 }}>
        {content.site_name}
      </h2>
      {content.content_blocks.map(block => (
        <div
          key={block.id}
          style={{
            marginBottom: 20, padding: 16,
            background: 'rgba(255,255,255,0.03)', borderRadius: 8,
          }}
        >
          <div style={{ color: '#b8b0a8', fontSize: 13, marginBottom: 8 }}>
            {block.title}
          </div>
          <div style={{
            color: '#c4b8a0', lineHeight: 1.7, fontSize: 14, whiteSpace: 'pre-wrap',
          }}>
            {block.raw_content}
          </div>
        </div>
      ))}
    </div>
  )
}
