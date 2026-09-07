/**
 * 公安内网 — 仿真案件管理系统
 * ============================
 *
 * 模拟市公安局内部案件管理系统：
 * - 深蓝渐变顶栏 + 盾牌图标 + 系统名称 + 密级标识 + 警号徽章
 * - 左侧导航菜单（8项）：案件概览/证据管理/法医报告/审讯记录/现场勘查/线索追踪/数据分析/档案管理
 * - 右侧卡片式记录列表：编号（CS-xxxx）、状态徽章、标题、正文区、底部署名
 * - 底部状态栏：系统版本 + 操作日志提醒 + 法律责任声明
 *
 * 记录类型（按 block_type 显示不同图标和标签）：
 * - forensic_report → 法医报告
 * - interview_transcript → 审讯笔录（一问一答格式）
 * - scene_report → 现场勘查报告
 * - search_result → 系统查询结果
 * - evidence_log → 物证登记
 *
 * 证物照片通过 SiteImage 组件渲染（网格背景 + 编号水印）。
 */
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'
import type { SiteContent, SiteContentBlock } from '../../types'
import { Icons } from '../ui/icons'
import SiteImage from './SiteImage'

const SIDEBAR_ITEMS = [
  { icon: Icons.fileText, label: '案件概览', active: false },
  { icon: Icons.search, label: '证据管理', active: true },
  { icon: Icons.shield, label: '法医报告', active: false },
  { icon: Icons.pen, label: '审讯记录', active: false },
  { icon: Icons.mapPin, label: '现场勘查', active: false },
  { icon: Icons.clue, label: '线索追踪', active: false },
  { icon: Icons.database, label: '数据分析', active: false },
  { icon: Icons.archive, label: '档案管理', active: false },
]

function getBlockLabel(blockType: string) {
  switch (blockType) {
    case 'forensic_report': return '法医报告'
    case 'interview_transcript': return '审讯笔录'
    case 'scene_report': return '现场勘查报告'
    case 'search_result': return '系统查询结果'
    case 'evidence_log': return '物证登记'
    default: return '案件档案'
  }
}

function BlockTypeIcon({ blockType, size = 15 }: { blockType: string; size?: number }) {
  switch (blockType) {
    case 'forensic_report': return <Icons.shield size={size} />
    case 'interview_transcript': return <Icons.pen size={size} />
    case 'scene_report': return <Icons.mapPin size={size} />
    case 'search_result': return <Icons.search size={size} />
    case 'evidence_log': return <Icons.clue size={size} />
    default: return <Icons.fileText size={size} />
  }
}

export default function PoliceDatabase({ content }: { content: SiteContent }) {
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
        <div style={s.topLeft}>
          <span style={s.shieldIcon}><Icons.shield size={26} /></span>
          <div>
            <div style={s.systemName}>市公安局案件管理系统</div>
            <div style={s.systemSub}>Public Security Bureau — Case Management System</div>
          </div>
        </div>
        <div style={s.topRight}>
          <span style={s.classMark}>密级: 内部</span>
          <span style={s.userBadge}>
            <Icons.user size={14} />
            <span>调查员 · 警号 028471</span>
          </span>
        </div>
      </div>

      {/* Body: sidebar + main */}
      <div style={s.body}>
        {/* Sidebar */}
        <div style={s.sidebar}>
          <div style={s.sideSection}>案件管理</div>
          {SIDEBAR_ITEMS.slice(0, 3).map(item => {
            const Icon = item.icon
            return (
            <div
              key={item.label}
              style={{ ...s.sideItem, ...(item.active ? s.sideActive : {}) }}
            >
              <Icon size={15} style={{ marginRight: 10 }} />
              <span>{item.label}</span>
            </div>
          )})}
          <div style={{ ...s.sideSection, marginTop: 16 }}>调查工具</div>
          {SIDEBAR_ITEMS.slice(3).map(item => {
            const Icon = item.icon
            return (
            <div
              key={item.label}
              style={{ ...s.sideItem, ...(item.active ? s.sideActive : {}) }}
            >
              <Icon size={15} style={{ marginRight: 10 }} />
              <span>{item.label}</span>
            </div>
          )})}
        </div>

        {/* Main content */}
        <div style={s.main}>
          <div style={s.mainHeader}>
            <div style={s.breadcrumb}>案件管理 &gt; 证据管理 &gt; 证据列表</div>
            <div style={s.headerActions}>
              <span style={s.actionLink}>导出</span>
              <span style={s.actionLink}>打印</span>
              <span style={s.actionLink}>新增</span>
            </div>
          </div>

          <div style={s.caseStrip}>
            <div>
              <div style={s.caseStripLabel}>当前案卷</div>
              <div style={s.caseStripTitle}>{caseData?.title || '未命名案件'}</div>
            </div>
            <div style={s.caseMetric}><span>记录数</span><strong>{content.content_blocks.length}</strong></div>
            <div style={s.caseMetric}><span>证据线索</span><strong>{content.content_blocks.reduce((sum, b) => sum + b.linked_clue_ids.length, 0)}</strong></div>
            <div style={s.caseMetric}><span>访问级别</span><strong>内部</strong></div>
          </div>

          <div style={s.filterBar}>
            <span><Icons.search size={13} />按编号、人员、物证检索</span>
            <span>状态: 全部</span>
            <span>类型: 证据管理</span>
            <span style={{ marginLeft: 'auto' }}>操作日志: 已开启</span>
          </div>

          <div style={s.content}>
            {content.content_blocks.map(block => (
              <RecordCard
                key={block.id}
                block={block}
                content={content}
                onClueClick={handleClueClick}
              />
            ))}
          </div>
        </div>
      </div>

      {/* Footer bar */}
      <div style={s.footer}>
        <span>© 市公安局案件管理系统 v3.2.1 | 操作日志已记录 | 非授权访问将追究法律责任</span>
      </div>
    </div>
  )
}

// ── Record card ──
function RecordCard({ block, content, onClueClick }: {
  block: SiteContentBlock; content: SiteContent; onClueClick: (id: string) => void
}) {
  return (
    <div style={s.record}>
      <div style={s.recordHeader}>
        <div style={s.recordType}>
          <BlockTypeIcon blockType={block.block_type} /> {getBlockLabel(block.block_type)}
        </div>
        <div style={s.recordMeta}>
          <span style={s.recordId}>
            编号: {block.metadata?.case_number || 'CS-' + block.id.slice(0, 8).toUpperCase()}
          </span>
          <span style={s.statusBadge}>
            {block.metadata?.status || '已归档'}
          </span>
        </div>
      </div>

      <div style={s.recordTitle}>{block.title}</div>

      {/* Evidence photo */}
      {(block.metadata?.image_description || block.metadata?.has_photo === 'true') && (
        <SiteImage
          description={block.metadata?.image_description || block.title + ' 证物照片'}
          srcUrl={block.metadata?.image_url}
          variant="evidence"
          credit={block.metadata?.case_number || undefined}
          height={180}
        />
      )}

      <div style={s.recordBody}>
        <div style={{
          color: '#1a1a2e', lineHeight: 1.9, fontSize: 14,
          whiteSpace: 'pre-wrap',
          fontFamily: '"SimSun","Microsoft YaHei",serif',
        }}>
          {block.raw_content}
        </div>
      </div>

      <div style={s.recordFooter}>
        <div style={s.recordFooterLeft}>
          <span style={s.footerItem}>
            <Icons.user size={13} /> {block.metadata?.officer || '办案民警'}
          </span>
          <span style={s.footerItem}>
            <Icons.clock size={13} /> {block.metadata?.timestamp || ''}
          </span>
          {block.metadata?.department && (
            <span style={s.footerItem}>
              <Icons.landmark size={13} /> {block.metadata.department}
            </span>
          )}
        </div>
        <span style={{ fontSize: 11, color: '#999' }}>
          {block.metadata?.classification || '内部资料'}
        </span>
      </div>

      {/* Clue / evidence tags */}
      {block.linked_clue_ids.map(cid => {
        const clue = content.clue_metadata?.[cid]
        const discovered = content.discovered_clue_ids?.includes(cid)
        if (!clue) return null
        return (
          <div
            key={cid}
            className={`clue-glow${discovered ? ' discovered' : ''}`}
            style={s.evidenceTag}
            onClick={() => onClueClick(cid)}
          >
            {discovered ? <Icons.check size={14} /> : <Icons.search size={14} />} 证据: {clue.title}
          </div>
        )
      })}
    </div>
  )
}

// ── Styles ──
const s: Record<string, React.CSSProperties> = {
  page: {
    minHeight: '100%', display: 'flex', flexDirection: 'column',
    background: '#f0f2f5', fontFamily: '"Microsoft YaHei","PingFang SC",sans-serif',
  },
  // Top bar
  topBar: {
    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
    height: 54, padding: '0 24px',
    background: 'linear-gradient(135deg, #1b2a4a 0%, #1e3460 100%)',
    flexShrink: 0,
  },
  topLeft: { display: 'flex', alignItems: 'center', gap: 12 },
  shieldIcon: { display: 'inline-flex', color: '#d7e7ff' },
  systemName: { color: '#fff', fontSize: 15, fontWeight: 700, letterSpacing: 1 },
  systemSub: { color: 'rgba(255,255,255,0.5)', fontSize: 10, letterSpacing: 0.5 },
  topRight: { display: 'flex', alignItems: 'center', gap: 16 },
  classMark: {
    background: 'rgba(255,193,7,0.2)', color: '#ffc107', fontSize: 11,
    padding: '3px 10px', borderRadius: 3, border: '1px solid rgba(255,193,7,0.3)',
    letterSpacing: 1,
  },
  userBadge: {
    display: 'flex', alignItems: 'center', gap: 6,
    color: 'rgba(255,255,255,0.8)', fontSize: 12,
  },

  // Body
  body: { display: 'flex', flex: 1, alignItems: 'stretch' },

  // Sidebar
  sidebar: {
    width: 210, background: '#fff', borderRight: '1px solid #e0e0e0',
    padding: '16px 0', flexShrink: 0,
  },
  sideSection: {
    fontSize: 11, color: '#999', padding: '8px 20px 4px',
    textTransform: 'uppercase', letterSpacing: 1, fontWeight: 600,
  },
  sideItem: {
    display: 'flex', alignItems: 'center', padding: '10px 20px',
    fontSize: 13, color: '#555', cursor: 'pointer', transition: 'all 0.15s',
    borderLeft: '3px solid transparent',
  },
  sideActive: {
    background: '#eef3fc', color: '#1e3460', fontWeight: 600,
    borderLeftColor: '#3b7ddd',
  },

  // Main
  main: { flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 },
  mainHeader: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    padding: '12px 24px', background: '#fff', borderBottom: '1px solid #e0e0e0',
  },
  caseStrip: {
    display: 'grid',
    gridTemplateColumns: 'minmax(220px, 1fr) repeat(3, minmax(100px, 0.35fr))',
    gap: 12,
    alignItems: 'center',
    margin: '16px 24px 0',
    padding: '14px 16px',
    background: '#fff',
    border: '1px solid #d9e0ea',
    borderRadius: 6,
  },
  caseStripLabel: { color: '#6b7280', fontSize: 11, fontWeight: 700 },
  caseStripTitle: { color: '#1b2a4a', fontSize: 15, fontWeight: 800, marginTop: 2 },
  caseMetric: {
    display: 'flex',
    flexDirection: 'column',
    gap: 2,
    paddingLeft: 12,
    borderLeft: '1px solid #edf0f4',
    color: '#6b7280',
    fontSize: 12,
  },
  filterBar: {
    display: 'flex',
    alignItems: 'center',
    gap: 12,
    margin: '10px 24px 0',
    padding: '8px 12px',
    color: '#607089',
    background: '#f8fafc',
    border: '1px solid #d9e0ea',
    borderRadius: 6,
    fontSize: 12,
  },
  breadcrumb: { fontSize: 12, color: '#888' },
  headerActions: { display: 'flex', gap: 16 },
  actionLink: {
    fontSize: 12, color: '#3b7ddd', cursor: 'pointer',
    padding: '4px 10px', border: '1px solid #c8d8f0', borderRadius: 4,
  },

  content: { flex: 1, padding: '20px 24px' },

  // Record card
  record: {
    background: '#fff', borderRadius: 8, border: '1px solid #e0e0e0',
    padding: '20px 24px', marginBottom: 16,
    boxShadow: '0 1px 3px rgba(0,0,0,0.04)',
  },
  recordHeader: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    marginBottom: 10, paddingBottom: 10, borderBottom: '1px solid #f0f0f0',
  },
  recordType: {
    fontSize: 13, color: '#3b7ddd', fontWeight: 600,
    display: 'flex', alignItems: 'center', gap: 6,
  },
  recordMeta: { display: 'flex', alignItems: 'center', gap: 12 },
  recordId: {
    fontSize: 12, color: '#888', fontFamily: '"Courier New",monospace',
  },
  statusBadge: {
    fontSize: 11, background: '#e8f5e9', color: '#2e7d32',
    padding: '2px 10px', borderRadius: 3, fontWeight: 500,
  },
  recordTitle: {
    fontSize: 16, fontWeight: 600, color: '#1a1a2e', marginBottom: 14,
  },
  recordBody: {
    background: '#fafbfc', borderRadius: 6, padding: '16px 20px',
    marginBottom: 14, border: '1px solid #f0f0f0',
  },
  recordFooter: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    paddingTop: 10, borderTop: '1px solid #f0f0f0',
  },
  recordFooterLeft: { display: 'flex', gap: 20 },
  footerItem: { fontSize: 12, color: '#888', display: 'flex', alignItems: 'center', gap: 4 },

  evidenceTag: {
    display: 'inline-flex', alignItems: 'center', gap: 5, marginTop: 12, marginRight: 8,
    padding: '4px 14px', fontSize: 12, cursor: 'pointer',
    background: '#eef3fc', borderRadius: 4, color: '#1e3460',
    border: '1px solid #c8d8f0',
  },

  // Footer
  footer: {
    height: 28, display: 'flex', alignItems: 'center', justifyContent: 'center',
    background: '#1b2a4a', flexShrink: 0,
    fontSize: 10, color: 'rgba(255,255,255,0.4)',
  },
}
