/**
 * 今日头条 — 仿真新闻门户
 * =========================
 *
 * 模拟今日头条/新浪新闻界面：
 * - 顶部白色导航：红色 logo "今日头条" + 搜索框 + 分类导航
 * - 分类：要闻/社会/法治/财经/科技/娱乐/体育
 * - 左侧文章列表：头条文章（大标题 + hero 大图 + 摘文）+ 普通文章
 * - 右侧侧栏 (300px)：24小时热榜（前3名红色编号）+ 热门标签云
 *
 * 图片：头条文章显示 hero 大图（16:9 渐变卡），普通文章右侧缩略图。
 * 线索以新闻事实报道的形式嵌入正文中。
 * 约 30-40% 的文章为"噪音"内容（天气、体育、科技等），无关联线索。
 */
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'
import type { SiteContent, SiteContentBlock } from '../../types'
import { Icons } from '../ui/icons'
import SiteImage from './SiteImage'

const CATEGORIES = ['要闻', '社会', '法治', '财经', '科技', '娱乐', '体育']
const HOT_RANK = [
  { rank: 1, title: '市公安局发布最新案件通报', hot: true },
  { rank: 2, title: '失踪人员家属呼吁社会关注', hot: true },
  { rank: 3, title: '多部门联合开展治安整治行动', hot: true },
  { rank: 4, title: '专家分析近期案件特点及趋势', hot: false },
  { rank: 5, title: '市民提供线索协助警方破案', hot: false },
  { rank: 6, title: '社区安防升级：新增监控设备', hot: false },
  { rank: 7, title: '法治日报：关注城市治安管理', hot: false },
  { rank: 8, title: '警方提醒市民注意人身安全', hot: false },
  { rank: 9, title: '本市开展普法宣传教育活动', hot: false },
  { rank: 10, title: '专家呼吁完善社区联防机制', hot: false },
]

export default function NewsSite({ content }: { content: SiteContent }) {
  const { caseData, investigationId } = useInvestigationStore()
  const { showClueDiscovery } = useUIStore()

  const handleClueClick = (clueId: string) => {
    if (!caseData || !investigationId) return
    const clue = caseData.clues.find(c => c.id === clueId)
    if (clue) showClueDiscovery(clue, clue.analysis || '暂无AI分析')
  }

  return (
    <div className="site-light" style={s.page}>
      {/* Top header */}
      <div style={s.topBar}>
        <div style={s.topInner}>
          <div style={s.logoArea}>
            <span style={s.logo}><Icons.news size={20} />今日头条</span>
            <span style={s.logoSub}>Toutiao</span>
          </div>
          <div style={s.headerMeta}>
            <span><Icons.mapPin size={13} />本地频道</span>
            <span><Icons.shield size={13} />法治观察</span>
          </div>
          <div style={s.searchWrap}>
            <input style={s.searchInput} placeholder="搜索新闻..." />
            <button style={s.searchBtn}>搜索</button>
          </div>
        </div>
        {/* Category nav */}
        <div style={s.catNav}>
          {CATEGORIES.map((cat, i) => (
            <span key={cat} style={i === 0 ? s.catActive : s.catItem}>
              {cat}
            </span>
          ))}
        </div>
      </div>

      {/* Body: content + sidebar */}
      <div style={s.body}>
        {/* Main content */}
        <div style={s.main}>
          <div style={s.breakingStrip}>
            <span style={s.breakingLabel}>快讯</span>
            <span>警方正在核验多条市民线索，相关报道持续更新。</span>
            <span style={{ marginLeft: 'auto' }}>来源: 本地综合</span>
          </div>
          {content.content_blocks.map((block, i) => (
            <NewsArticle
              key={block.id}
              block={block}
              isHero={i === 0}
              content={content}
              onClueClick={handleClueClick}
            />
          ))}
        </div>

        {/* Right sidebar */}
        <div style={s.sidebar}>
          {/* Hot ranking */}
          <div style={s.sideCard}>
            <div style={s.sideTitle}>
              <Icons.badgeCheck size={16} style={{ color: '#2f80ed' }} />
              报道核验
            </div>
            <div style={s.verifyRow}><span>已核实来源</span><strong>{content.content_blocks.filter(b => b.linked_clue_ids.length > 0).length}</strong></div>
            <div style={s.verifyRow}><span>滚动更新</span><strong>{content.content_blocks.length}</strong></div>
            <div style={s.verifyNote}>涉及案情的信息以警方通报和现场记录为准，社交平台说法需交叉验证。</div>
          </div>

          <div style={s.sideCard}>
            <div style={s.sideTitle}>
              <Icons.flame size={16} style={{ color: '#d43c3c' }} />
              24小时热榜
            </div>
            {HOT_RANK.map(item => (
              <div key={item.rank} style={s.rankRow}>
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
                <span style={{ flex: 1, fontSize: 13, color: '#333' }}>{item.title}</span>
                {item.hot && <span style={{ fontSize: 10, color: '#f04141', fontWeight: 600 }}>热</span>}
              </div>
            ))}
          </div>

          {/* Hot tags */}
          <div style={s.sideCard}>
            <div style={s.sideTitle}>热门标签</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {['案件调查', '治安管理', '失踪人口', '警方通报', '社区安全', '法律常识', '市民举报', '扫黑除恶'].map(tag => (
                <span key={tag} style={s.tagChip}>{tag}</span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

// ── News article card ──
function NewsArticle({ block, isHero, content, onClueClick }: {
  block: SiteContentBlock; isHero: boolean; content: SiteContent; onClueClick: (id: string) => void
}) {
  const reporter = block.metadata?.reporter || '本报记者'
  const timestamp = block.metadata?.timestamp || ''
  const source = block.metadata?.source || '今日头条'
  const commentCount = block.metadata?.comments || '0'

  return (
    <div style={{
      ...s.article,
      borderBottom: isHero ? '2px solid #eee' : '1px solid #f0f0f0',
    }}>
      {/* Hero tag */}
      {isHero && (
        <div style={s.heroTag}>头条</div>
      )}

      <h2 style={isHero ? s.heroTitle : s.articleTitle}>
        {block.title}
      </h2>

      <div style={s.byline}>
        <span style={{ color: '#666' }}>{source}</span>
        <span style={{ margin: '0 8px', color: '#ddd' }}>·</span>
        <span>{reporter}</span>
        <span style={{ margin: '0 8px', color: '#ddd' }}>·</span>
        <span>{timestamp}</span>
        <span style={s.factBadge}><Icons.shield size={12} />已标注来源</span>
        <span style={{ marginLeft: 12, color: '#999', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
          <Icons.message size={13} />{commentCount}
        </span>
      </div>

      {/* Hero image */}
      {isHero && (
        <SiteImage
          srcUrl={block.metadata?.image_url}
          description={block.metadata?.image_description || block.title + ' 新闻配图'}
          variant="news-hero"
          credit={block.metadata?.image_credit || reporter}
        />
      )}

      {/* Article body with optional thumbnail for non-hero */}
      <div style={{ display: 'flex', gap: 14 }}>
        {!isHero && (block.metadata?.image_description || block.metadata?.has_image === 'true') && (
          <SiteImage
          srcUrl={block.metadata?.image_url}
            description={block.metadata?.image_description || block.title}
            variant="news-thumb"
            width={130}
            height={88}
          />
        )}
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={s.articleBody}>
            <div style={{
              color: isHero ? '#222' : '#444',
              lineHeight: 1.9, fontSize: isHero ? 16 : 14,
              whiteSpace: 'pre-wrap',
            }}>
              {isHero ? block.raw_content.slice(0, 200) + (block.raw_content.length > 200 ? '...' : '') : block.raw_content}
            </div>
          </div>
        </div>
      </div>

      {/* Read more for hero */}
      {isHero && block.raw_content.length > 200 && (
        <div style={s.readMore}>阅读全文 →</div>
      )}

      {/* Clue indicators */}
      {block.linked_clue_ids.map(cid => {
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
            {discovered ? <Icons.check size={14} /> : <Icons.pin size={14} />} {clue.title}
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
    background: '#f7f7f7', fontFamily: '"Microsoft YaHei","PingFang SC","SimSun",sans-serif',
  },
  // Top bar
  topBar: {
    background: '#fff', borderBottom: '1px solid #eee', flexShrink: 0,
  },
  topInner: {
    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
    padding: '12px 24px', maxWidth: 1200, margin: '0 auto', width: '100%',
  },
  logoArea: { display: 'flex', alignItems: 'baseline', gap: 6 },
  logo: { display: 'inline-flex', alignItems: 'center', gap: 6, color: '#d43c3c', fontSize: 20, fontWeight: 700 },
  logoSub: { color: '#bbb', fontSize: 11 },
  headerMeta: {
    display: 'flex',
    alignItems: 'center',
    gap: 12,
    color: '#777',
    fontSize: 12,
  },
  searchWrap: { display: 'flex', gap: 0 },
  searchInput: {
    width: 220, padding: '6px 14px', border: '1px solid #e6e6e6', borderRadius: '4px 0 0 4px',
    fontSize: 13, color: '#333', outline: 'none',
  },
  searchBtn: {
    background: '#d43c3c', color: '#fff', border: 'none',
    borderRadius: '0 4px 4px 0', padding: '6px 14px', fontSize: 13, cursor: 'pointer',
  },
  catNav: {
    display: 'flex', gap: 28, padding: '8px 24px 10px',
    maxWidth: 1200, margin: '0 auto', width: '100%',
    borderTop: '1px solid #f5f5f5',
  },
  catActive: { fontSize: 14, color: '#d43c3c', fontWeight: 600, cursor: 'pointer' },
  catItem: { fontSize: 14, color: '#666', cursor: 'pointer' },

  // Body
  body: {
    display: 'flex', flex: 1, overflow: 'hidden',
    maxWidth: 1200, margin: '0 auto', width: '100%', padding: '16px 24px', gap: 20,
  },
  main: { flex: 1, overflow: 'auto' },
  breakingStrip: {
    display: 'flex',
    alignItems: 'center',
    gap: 9,
    padding: '9px 12px',
    background: '#fff',
    border: '1px solid #eee',
    borderLeft: '4px solid #d43c3c',
    borderRadius: 4,
    color: '#555',
    fontSize: 13,
    marginBottom: 8,
  },
  breakingLabel: {
    background: '#d43c3c',
    color: '#fff',
    borderRadius: 3,
    padding: '1px 6px',
    fontSize: 11,
    fontWeight: 700,
  },

  // Article
  article: { marginBottom: 2, padding: '20px 0' },
  heroTag: {
    display: 'inline-block', background: '#d43c3c', color: '#fff',
    padding: '3px 10px', borderRadius: 3, fontSize: 12, fontWeight: 600,
    marginBottom: 10, letterSpacing: 1,
  },
  heroTitle: {
    fontSize: 22, fontWeight: 700, color: '#1a1a1a',
    lineHeight: 1.4, marginBottom: 12,
  },
  heroImage: {
    display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
    height: 200, background: '#f9f9f9', borderRadius: 6, marginBottom: 14,
    border: '1px solid #eee',
  },
  articleTitle: {
    fontSize: 17, fontWeight: 600, color: '#222', lineHeight: 1.5, marginBottom: 8,
  },
  byline: { fontSize: 12, color: '#999', marginBottom: 14 },
  factBadge: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 3,
    marginLeft: 12,
    color: '#2f80ed',
    background: '#eef6ff',
    border: '1px solid #d7e9ff',
    borderRadius: 999,
    padding: '1px 7px',
    fontSize: 11,
  },
  articleBody: { marginBottom: 10 },
  readMore: {
    fontSize: 13, color: '#d43c3c', cursor: 'pointer', fontWeight: 500,
    marginBottom: 10,
  },

  // Sidebar
  sidebar: {
    width: 300, flexShrink: 0, overflow: 'auto',
  },
  sideCard: {
    background: '#fff', borderRadius: 6, padding: '14px 16px', marginBottom: 12,
    border: '1px solid #eee',
  },
  sideTitle: {
    display: 'flex', alignItems: 'center', gap: 5,
    fontSize: 14, fontWeight: 600, color: '#333', marginBottom: 12,
    paddingBottom: 8, borderBottom: '1px solid #f0f0f0',
  },
  verifyRow: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '7px 0',
    borderBottom: '1px solid #f3f3f3',
    color: '#666',
    fontSize: 13,
  },
  verifyNote: {
    marginTop: 10,
    color: '#999',
    fontSize: 12,
    lineHeight: 1.6,
  },
  rankRow: {
    display: 'flex', alignItems: 'center', padding: '6px 0',
    cursor: 'pointer', borderBottom: '1px solid #f8f8f8',
  },
  tagChip: {
    padding: '4px 12px', background: '#f5f5f5', borderRadius: 12,
    fontSize: 12, color: '#666', cursor: 'pointer', border: '1px solid #eee',
  },

  clueTag: {
    display: 'inline-flex', alignItems: 'center', gap: 5, marginTop: 8, marginRight: 8,
    padding: '4px 14px', fontSize: 12, cursor: 'pointer',
    background: '#fff5f5', borderRadius: 4, color: '#d43c3c',
    border: '1px solid #fcd5d5',
  },
}
