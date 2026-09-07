/**
 * 新浪微博 — 仿真社交媒体
 * =========================
 *
 * 模拟新浪微博 (weibo.com) 界面：
 * - 顶部白色导航栏：红色 logo "微博" + 搜索框 + 通知图标
 * - 三栏布局：
 *   · 左侧 (200px)：用户卡片（头像、粉丝/关注数）+ 热门话题列表
 *   · 中间 (flex-1)：微博动态流（推荐/关注/同城 tabs）
 *   · 右侧 (260px)：微博热搜榜（前3名红色编号）+ 热门标签云
 * - 每条微博：圆形头像、昵称（可带 V 认证标识）、时间、正文、
 *   图片区（1张 → 大图 / 2-9张 → 网格）、转发/评论/赞数
 *
 * 图片渲染：元数据中的 image_descriptions 由 AI 生成，
 * SiteImage 组件根据描述生成渐变图片卡片。
 */
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'
import type { SiteContent, SiteContentBlock } from '../../types'
import { Icons } from '../ui/icons'
import SiteImage from './SiteImage'

const AVATAR_COLORS = ['#ff6b6b','#ffa502','#ff6348','#e84393','#fd79a8','#e17055','#d63031','#fdcb6e','#e74c3c','#c0392b']

function avatarColor(name: string) {
  let h = 0
  for (let i = 0; i < name.length; i++) h = ((h << 5) - h + name.charCodeAt(i)) | 0
  return AVATAR_COLORS[Math.abs(h) % AVATAR_COLORS.length]
}

// Static hot search demos to simulate real Weibo trending
const HOT_SEARCH = [
  { rank: 1, label: '市局发布最新案情通报', hot: true },
  { rank: 2, label: '失踪案件引发社会关注', hot: true },
  { rank: 3, label: '目击者提供关键线索', hot: true },
  { rank: 4, label: '警方悬赏征集破案线索', hot: false },
  { rank: 5, label: '社区安全话题引热议', hot: false },
  { rank: 6, label: '市民自发组织搜寻行动', hot: false },
  { rank: 7, label: '法律专家分析案件走向', hot: false },
  { rank: 8, label: '警方提醒注意人身安全', hot: false },
]

const TOPICS = ['社会热点', '本地资讯', '法治在线', '民生关注', '警方发布', '同城互助']

export default function SocialFeed({ content }: { content: SiteContent }) {
  const { caseData, investigationId } = useInvestigationStore()
  const { showClueDiscovery } = useUIStore()

  const handleClueClick = (clueId: string) => {
    if (!caseData || !investigationId) return
    const clue = caseData.clues.find(c => c.id === clueId)
    if (clue) showClueDiscovery(clue, clue.analysis || '暂无AI分析')
  }

  return (
    <div className="site-light" style={s.page}>
      {/* Top navigation bar */}
      <div style={s.topNav}>
        <div style={s.navInner}>
          <div style={s.logoArea}>
            <span style={s.weiboLogo}>微博</span>
            <span style={s.beta}>Beta</span>
          </div>
          <div style={s.navSearchWrap}>
            <Icons.search size={14} style={s.searchIcon} />
            <input style={s.navSearch} placeholder="大家都在搜：案件最新进展" />
          </div>
          <div style={s.navIcons}>
            <button type="button" style={s.navIcon} aria-label="通知"><Icons.bell size={17} /></button>
            <button type="button" style={s.navIcon} aria-label="私信"><Icons.message size={17} /></button>
            <button type="button" style={s.navIcon} aria-label="账号"><Icons.user size={17} /></button>
          </div>
        </div>
      </div>

      {/* Three-column body */}
      <div style={s.body}>
        {/* Left sidebar — user card */}
        <div style={s.leftSide}>
          <div style={s.userCard}>
            <div style={{ ...s.userAvatar, background: '#ff6348' }}>探</div>
            <div style={s.userName}>
              侦探
              <span className="verified-badge" style={{ marginLeft: 4 }}>V</span>
            </div>
            <div style={s.userStats}>
              <div style={s.statItem}>
                <span style={s.statNum}>128</span>
                <span style={s.statLabel}>关注</span>
              </div>
              <div style={s.statItem}>
                <span style={s.statNum}>56</span>
                <span style={s.statLabel}>粉丝</span>
              </div>
              <div style={s.statItem}>
                <span style={s.statNum}>23</span>
                <span style={s.statLabel}>微博</span>
              </div>
            </div>
          </div>
          <div style={s.topicCard}>
            <div style={s.topicTitle}>热门话题</div>
            {TOPICS.map((t, i) => (
              <div key={i} style={s.topicItem}>
                <span style={{ marginRight: 8, color: i < 3 ? '#ff8200' : '#999', fontWeight: i < 3 ? 700 : 400 }}>
                  {i + 1}
                </span>
                {t}
                {i < 3 && <Icons.flame size={12} style={{ marginLeft: 4, color: '#ff8200' }} />}
              </div>
            ))}
          </div>
        </div>

        {/* Center feed */}
        <div style={s.center}>
          <div style={s.feedTabs}>
            <span style={s.feedTabActive}>推荐</span>
            <span style={s.feedTab}>关注</span>
            <span style={s.feedTab}>同城</span>
            <span style={s.feedTab}>热门</span>
          </div>
          <div style={s.feed}>
            {content.content_blocks.map(block => (
              <PostCard
                key={block.id}
                block={block}
                content={content}
                onClueClick={handleClueClick}
              />
            ))}
          </div>
        </div>

        {/* Right sidebar — hot search */}
        <div style={s.rightSide}>
          <div style={s.hotCard}>
            <div style={s.hotHeader}>
              <span style={s.hotTitle}><Icons.flame size={16} />微博热搜</span>
              <span style={s.hotMore}>实时</span>
            </div>
            {HOT_SEARCH.map(item => (
              <div key={item.rank} style={s.hotItem}>
                <span
                  className="hot-rank-num"
                  style={{
                    background: item.rank <= 3
                      ? ['#f04141', '#ff8200', '#ffa502'][item.rank - 1]
                      : '#bbb',
                  }}
                >
                  {item.rank}
                </span>
                <span style={{ flex: 1, fontSize: 13, color: '#333' }}>{item.label}</span>
                {item.hot && <span style={{ fontSize: 10, color: '#ff8200' }}>热</span>}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

// ── Post images grid ──
function PostImages({ imageDescriptions }: { imageDescriptions: string }) {
  // Image descriptions separated by "||" or newlines
  const images = imageDescriptions
    .split(/\|\||\n/)
    .map(s => s.trim())
    .filter(Boolean)
    .slice(0, 9)

  if (images.length === 1) {
    return (
      <div style={{ marginBottom: 10 }}>
        <SiteImage description={images[0]} variant="social-single" />
      </div>
    )
  }

  return (
    <div style={{
      display: 'flex', flexWrap: 'wrap', gap: '1.5%',
      marginBottom: 10,
    }}>
      {images.map((img, i) => (
        <SiteImage
          key={i}
          description={img}
          variant="social-grid"
          gridIndex={i}
          width={images.length === 4 ? '48.5%' : '32%'}
        />
      ))}
    </div>
  )
}

// ── Post card ──
function PostCard({ block, content, onClueClick }: {
  block: SiteContentBlock; content: SiteContent; onClueClick: (id: string) => void
}) {
  const author = block.metadata?.author || '匿名用户'
  const time = block.metadata?.timestamp || ''
  const likes = block.metadata?.likes || '0'
  const comments = block.metadata?.comments || '0'
  const reposts = block.metadata?.reposts || '0'
  const isVerified = block.metadata?.verified === 'true'

  return (
    <div style={s.post}>
      <div style={s.postHeader}>
        <div style={{ ...s.postAvatar, background: avatarColor(author) }}>{author[0]}</div>
        <div style={{ flex: 1 }}>
          <div style={s.authorRow}>
            <span style={s.authorName}>{author}</span>
            {isVerified && <span className="verified-badge" style={{ marginLeft: 3 }}>V</span>}
            <span style={s.authorMeta}>
              {block.metadata?.author_bio || ''}
            </span>
          </div>
          <div style={s.postTime}>
            {time}
            <span style={{ marginLeft: 8, color: '#eb7340', cursor: 'pointer' }}>关注</span>
          </div>
        </div>
      </div>

      {block.metadata?.image_url && (
        <div style={{ marginBottom: 10 }}>
          <SiteImage
            description={block.metadata?.image_description || '微博配图'}
            variant="social-single"
            srcUrl={block.metadata.image_url}
          />
        </div>
      )}
      <div style={s.postContent}>
        <div style={{ color: '#333', lineHeight: 1.75, fontSize: 15, whiteSpace: 'pre-wrap' }}>
          {block.raw_content}
        </div>
      </div>

      {block.metadata?.has_image === 'true' && !block.metadata?.image_url && block.metadata?.image_descriptions && (
        <PostImages imageDescriptions={block.metadata.image_descriptions} />
      )}
      {block.metadata?.has_image === 'true' && !block.metadata?.image_url && !block.metadata?.image_descriptions && (
        <SiteImage
          description={block.metadata?.image_description || block.raw_content.slice(0, 60)}
          variant="social-single"
        />
      )}

      <div style={s.postActions}>
        <span style={s.actionBtn}><Icons.repeat size={15} />{reposts}</span>
        <span style={s.actionBtn}><Icons.message size={15} />{comments}</span>
        <span style={s.actionBtn}><Icons.heart size={15} />{likes}</span>
      </div>

      {block.linked_clue_ids.map(cid => {
        const clue = content.clue_metadata?.[cid]
        const discovered = content.discovered_clue_ids?.includes(cid)
        if (!clue) return null
        return (
          <div
            key={cid}
            className={`clue-glow${discovered ? ' discovered' : ''}`}
            style={s.clueHint}
            onClick={() => onClueClick(cid)}
          >
            {discovered ? <Icons.check size={14} /> : <Icons.lightbulb size={14} />} {clue.title}
          </div>
        )
      })}
    </div>
  )
}

// ── Styles ──
const s: Record<string, React.CSSProperties> = {
  page: {
    height: '100%', display: 'flex', flexDirection: 'column',
    background: '#f2f2f5', fontFamily: '"Microsoft YaHei","PingFang SC",sans-serif',
  },
  // Top nav
  topNav: {
    height: 46, background: '#fff', borderBottom: '1px solid #e6e6e6',
    display: 'flex', alignItems: 'center', flexShrink: 0,
  },
  navInner: {
    display: 'flex', alignItems: 'center', width: '100%',
    padding: '0 20px', gap: 16,
  },
  logoArea: { display: 'flex', alignItems: 'baseline', gap: 4, flexShrink: 0 },
  weiboLogo: { color: '#e6162d', fontSize: 20, fontWeight: 700 },
  beta: { color: '#999', fontSize: 10 },
  navSearchWrap: {
    display: 'flex', alignItems: 'center', flex: 1, maxWidth: 400,
    background: '#f5f5f5', borderRadius: 16, padding: '0 12px', height: 30,
  },
  searchIcon: { color: '#999', marginRight: 6, flexShrink: 0 },
  navSearch: {
    border: 'none', background: 'none', outline: 'none',
    fontSize: 12, color: '#333', flex: 1,
  },
  navIcons: { display: 'flex', gap: 16, marginLeft: 'auto', flexShrink: 0 },
  navIcon: {
    border: 'none', background: 'transparent', padding: 2, color: '#666', cursor: 'pointer',
    display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
  },

  // Body
  body: { display: 'flex', flex: 1, overflow: 'hidden' },

  // Left sidebar
  leftSide: {
    width: 200, flexShrink: 0, padding: '14px 12px',
    overflow: 'auto', borderRight: '1px solid #eee',
  },
  userCard: {
    background: '#fff', borderRadius: 8, padding: '16px 12px',
    marginBottom: 12,
  },
  userAvatar: {
    width: 56, height: 56, borderRadius: '50%', margin: '0 auto 10px',
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    color: '#fff', fontSize: 20, fontWeight: 600,
  },
  userName: { textAlign: 'center', fontSize: 14, fontWeight: 600, color: '#333', marginBottom: 12 },
  userStats: { display: 'flex', justifyContent: 'space-around' },
  statItem: { textAlign: 'center' },
  statNum: { display: 'block', fontSize: 13, fontWeight: 600, color: '#333' },
  statLabel: { display: 'block', fontSize: 11, color: '#999', marginTop: 2 },
  topicCard: {
    background: '#fff', borderRadius: 8, padding: '12px 14px',
  },
  topicTitle: {
    fontSize: 13, color: '#333', fontWeight: 600, marginBottom: 10,
    paddingBottom: 8, borderBottom: '1px solid #f0f0f0',
  },
  topicItem: {
    fontSize: 12, color: '#666', padding: '6px 0', cursor: 'pointer',
    display: 'flex', alignItems: 'center',
  },

  // Center feed
  center: { flex: 1, overflow: 'auto', padding: '14px 16px' },
  feedTabs: {
    display: 'flex', gap: 24, marginBottom: 12,
    fontSize: 14, color: '#666', paddingBottom: 8,
  },
  feedTab: { color: '#666', cursor: 'pointer' },
  feedTabActive: { color: '#e6162d', fontWeight: 600, cursor: 'pointer' },
  feed: {},

  // Post
  post: {
    background: '#fff', borderRadius: 8, padding: '16px 18px',
    marginBottom: 10, border: '1px solid #eee',
  },
  postHeader: { display: 'flex', gap: 10, marginBottom: 10 },
  postAvatar: {
    width: 40, height: 40, borderRadius: '50%',
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    color: '#fff', fontSize: 15, fontWeight: 600, flexShrink: 0,
  },
  authorRow: { display: 'flex', alignItems: 'center', gap: 4 },
  authorName: { fontSize: 14, fontWeight: 600, color: '#eb7340' },
  authorMeta: { fontSize: 11, color: '#bbb', marginLeft: 6 },
  postTime: { fontSize: 12, color: '#999', marginTop: 2 },
  postContent: { marginBottom: 12, lineHeight: 1.7 },
  postImagePlaceholder: {
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    height: 120, background: '#f9f9f9', borderRadius: 6, marginBottom: 10,
    border: '1px solid #eee',
  },
  postActions: {
    display: 'flex', gap: 28, marginBottom: 8,
    fontSize: 13, color: '#999', paddingTop: 8,
    borderTop: '1px solid #f5f5f5',
  },
  actionBtn: { cursor: 'pointer', transition: 'color 0.15s', display: 'inline-flex', alignItems: 'center', gap: 5 },
  clueHint: {
    display: 'inline-flex', alignItems: 'center', gap: 5, marginTop: 8, marginRight: 8,
    padding: '4px 14px', fontSize: 12, cursor: 'pointer',
    background: '#fff5f0', borderRadius: 4, color: '#eb7340',
    border: '1px solid #fed7c3',
  },

  // Right sidebar
  rightSide: {
    width: 260, flexShrink: 0, padding: '14px 12px',
    overflow: 'auto',
  },
  hotCard: {
    background: '#fff', borderRadius: 8, padding: '14px 16px',
  },
  hotHeader: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    marginBottom: 12, paddingBottom: 10, borderBottom: '1px solid #f0f0f0',
  },
  hotTitle: { display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 14, fontWeight: 600, color: '#333' },
  hotMore: { fontSize: 11, color: '#999' },
  hotItem: {
    display: 'flex', alignItems: 'center', padding: '7px 0',
    cursor: 'pointer', borderBottom: '1px solid #f8f8f8',
  },
}
