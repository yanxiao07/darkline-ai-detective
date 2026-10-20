/**
 * 网上银行 — 仿真银行交易记录系统
 * ================================
 *
 * 模拟招商银行个人网银界面：
 * - 深蓝顶栏 (#1a3c6e) + 金色 logo
 * - 左侧功能菜单：账户查询/交易明细/转账汇款/投资理财等
 * - 右侧交易表格（7列）：交易日期、类型、对方账户、户名、金额、余额、摘要
 * - 金额颜色：红色=支出/转出，绿色=收入/转入
 * - 底部分页控件
 *
 * 线索隐藏在异常交易记录中（大额转账、可疑对手账户等）。
 */
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'
import type { SiteContent, SiteContentBlock } from '../../types'
import { Icons } from '../ui/icons'

const MENU_ITEMS = [
  { icon: Icons.fileText, label: '账户查询', active: true },
  { icon: Icons.banknote, label: '交易明细', active: false },
  { icon: Icons.send, label: '转账汇款', active: false },
  { icon: Icons.history, label: '投资理财', active: false },
  { icon: Icons.archive, label: '电子回单', active: false },
  { icon: Icons.settings, label: '账户管理', active: false },
]

export default function BankRecords({ content }: { content: SiteContent }) {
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
          <span style={s.bankLogo}><Icons.landmark size={19} />招商银行</span>
          <span style={s.topSep}>|</span>
          <span style={s.topSub}>个人网上银行</span>
        </div>
        <div style={s.topRight}>
          <span style={s.topLink}>安全退出</span>
          <span style={s.topLink}>帮助中心</span>
          <span style={{ ...s.userBadge, marginLeft: 12 }}>
            <Icons.user size={14} />
            <span>调查员</span>
          </span>
        </div>
      </div>

      {/* Sub header with account info */}
      <div style={s.subHeader}>
        <div style={s.subInner}>
          <div style={s.acctInfo}>
            <span style={{ color: '#888', fontSize: 12 }}>欢迎您，调查员</span>
            <span style={{ color: '#333', fontSize: 13, fontWeight: 600, marginLeft: 12 }}>
              本次调查：资料查阅模式
            </span>
            <span style={s.securityBadge}><Icons.lock size={12} />U盾已连接</span>
          </div>
          <div style={{ fontSize: 12, color: '#888' }}>
            客服热线: 95555
          </div>
        </div>
      </div>

      {/* Body: sidebar + main */}
      <div style={s.body}>
        {/* Sidebar */}
        <div style={s.sidebar}>
          {MENU_ITEMS.map(item => {
            const Icon = item.icon
            return (
            <div
              key={item.label}
              style={{
                ...s.menuItem,
                ...(item.active ? s.menuActive : {}),
              }}
            >
              <Icon size={15} style={{ marginRight: 10 }} />
              <span>{item.label}</span>
            </div>
          )})}
        </div>

        {/* Main content */}
        <div style={s.main}>
          <div style={s.contentHeader}>
            <div style={s.breadcrumb}><Icons.landmark size={13} />首页 &gt; 交易明细</div>
            <div style={s.queryBar}>
              <span style={{ fontSize: 12, color: '#888', marginRight: 8 }}>查询条件:</span>
              <input style={s.queryInput} placeholder="输入关键词..." />
              <button style={s.queryBtn}>查询</button>
            </div>
          </div>

          <div style={s.accountStrip}>
            <div>
              <div style={s.accountLabel}>当前查阅范围</div>
              <div style={s.accountNumber}>调阅记录副本</div>
            </div>
            <div style={s.accountMetric}><span>记录分组</span><strong>{content.content_blocks.length}</strong></div>
            <div style={s.accountMetric}><span>账户信息</span><strong>以原始记录为准</strong></div>
          </div>

          {content.content_blocks.map(block => (
            <div key={block.id} style={s.section}>
              <div style={s.sectionHeader}>
                <span style={{ fontWeight: 600, color: '#1a3c6e' }}>
                  {block.title}
                </span>
                {block.metadata?.account_name && (
                  <span style={s.acctLabel}>
                    账户: {block.metadata.account_name}
                  </span>
                )}
                {block.metadata?.account_number && (
                  <span style={s.acctLabel}>
                    账号: {block.metadata.account_number.replace(/(\d{4})(?=\d)/g, '$1 ')}
                  </span>
                )}
              </div>

              <div style={s.tableWrap}>
                <TransactionTable block={block} />
              </div>

              {block.metadata?.receipt_text && <fieldset className="bank-linked-receipt" aria-label="交易关联凭据">
                <legend>{block.metadata.receipt_title || '交易关联凭据'}</legend>
                <details><summary>查看电子回单与验机凭据</summary><p>{block.metadata.receipt_text}</p></details>
              </fieldset>}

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
                    onClick={() => handleClueClick(cid)}
                  >
                    {discovered ? <Icons.check size={14} /> : <Icons.search size={14} />} {clue.title}
                  </div>
                )
              })}
            </div>
          ))}

          {/* Pagination */}
          <div style={s.pagination}>
            <span style={s.pageBtn}>上一页</span>
            <span style={s.pageNumActive}>1</span>
            <span style={s.pageNum}>2</span>
            <span style={s.pageNum}>3</span>
            <span style={s.pageBtn}>下一页</span>
            <span style={{ fontSize: 12, color: '#888', marginLeft: 12 }}>
              共 {content.content_blocks.length} 页记录
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}

// ── Transaction table ──
function TransactionTable({ block }: { block: SiteContentBlock }) {
  const lines = block.raw_content.split('\n').filter(Boolean)

  return (
    <table style={s.table}>
      <thead>
        <tr>
          <th style={s.th}>交易日期</th>
          <th style={s.th}>交易类型</th>
          <th style={s.th}>对方账户</th>
          <th style={s.th}>对方户名</th>
          <th style={s.th}>金额 (元)</th>
          <th style={s.th}>余额 (元)</th>
          <th style={s.th}>摘要</th>
        </tr>
      </thead>
      <tbody>
        {lines.map((line, i) => {
          // 制表符分隔的行可能包含空字段（如消费记录没有对方账户），
          // 混用 \s{2,} 会把连续两个 \t 当作一个分隔符吞掉空字段，导致整行左移。
          const parts = line.includes('\t') ? line.split('\t') : line.split(/\s{2,}/)
          if (parts.length < 7) return (
            <tr key={i} style={s.tr}>
              <td colSpan={7} style={{ ...s.td, whiteSpace: 'pre-wrap', lineHeight: 1.8 }}>{line}</td>
            </tr>
          )
          const amount = parts[4] || '-'
          const isDebit = amount.includes('-') || parts[1]?.includes('支出') || parts[1]?.includes('转出')
          return (
            <tr key={i} style={{
              ...s.tr,
              background: i % 2 === 0 ? '#fff' : '#fafbfc',
            }}>
              <td style={s.td}>{parts[0] || '-'}</td>
              <td style={s.td}>{parts[1] || '-'}</td>
              <td style={{ ...s.td, fontFamily: '"Courier New",monospace', fontSize: 12 }}>
                {parts[2] || '-'}
              </td>
              <td style={s.td}>{parts[3] || '-'}</td>
              <td style={{
                ...s.td,
                fontFamily: '"Courier New",monospace',
                fontWeight: 600,
                color: isDebit ? '#d9534f' : '#5cb85c',
                textAlign: 'right',
              }}>
                {amount}
              </td>
              <td style={{ ...s.td, fontFamily: '"Courier New",monospace', textAlign: 'right' }}>
                {parts[5] || '-'}
              </td>
              <td style={s.td}>{parts[6] || '-'}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

// ── Styles ──
const s: Record<string, React.CSSProperties> = {
  page: {
    height: '100%', display: 'flex', flexDirection: 'column',
    background: '#f5f6fa', fontFamily: '"Microsoft YaHei","PingFang SC",sans-serif',
  },
  // Top bar
  topBar: {
    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
    height: 50, padding: '0 24px',
    background: 'linear-gradient(180deg, #1a3c6e 0%, #15325a 100%)',
    flexShrink: 0,
  },
  topLeft: { display: 'flex', alignItems: 'center', gap: 12 },
  bankLogo: { display: 'inline-flex', alignItems: 'center', gap: 6, color: '#c9a84c', fontSize: 17, fontWeight: 700, letterSpacing: 1 },
  topSep: { color: 'rgba(255,255,255,0.3)', fontSize: 16 },
  topSub: { color: 'rgba(255,255,255,0.7)', fontSize: 12 },
  topRight: { display: 'flex', alignItems: 'center', gap: 16 },
  topLink: { color: 'rgba(255,255,255,0.7)', fontSize: 12, cursor: 'pointer' },
  userBadge: {
    display: 'flex', alignItems: 'center', gap: 6,
    background: 'rgba(255,255,255,0.1)', color: '#fff',
    padding: '4px 12px', borderRadius: 14, fontSize: 12,
  },
  // Sub header
  subHeader: {
    background: '#f0f3f8', borderBottom: '1px solid #dee2e8',
    flexShrink: 0,
  },
  subInner: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    padding: '8px 24px',
  },
  acctInfo: { display: 'flex', alignItems: 'center' },
  securityBadge: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 4,
    marginLeft: 12,
    color: '#2d7b47',
    background: '#eaf7ee',
    border: '1px solid #cdebd5',
    borderRadius: 999,
    padding: '2px 8px',
    fontSize: 11,
    fontWeight: 600,
  },
  // Body
  body: { display: 'flex', flex: 1, overflow: 'hidden' },
  // Sidebar
  sidebar: {
    width: 200, background: '#fff', borderRight: '1px solid #dee2e8',
    padding: '12px 0', flexShrink: 0,
  },
  menuItem: {
    display: 'flex', alignItems: 'center', padding: '12px 20px',
    fontSize: 13, color: '#555', cursor: 'pointer', transition: 'all 0.15s',
    borderLeft: '3px solid transparent',
  },
  menuActive: {
    background: '#f0f5fc', color: '#1a3c6e', fontWeight: 600,
    borderLeftColor: '#1a3c6e',
  },
  // Main
  main: { flex: 1, overflow: 'auto', display: 'flex', flexDirection: 'column' },
  contentHeader: {
    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    padding: '14px 24px', background: '#fff', borderBottom: '1px solid #eee',
  },
  accountStrip: {
    display: 'grid',
    gridTemplateColumns: 'minmax(180px, 1fr) repeat(3, minmax(120px, 0.5fr))',
    gap: 12,
    alignItems: 'center',
    margin: '16px 24px 0',
    padding: '14px 16px',
    background: '#fff',
    border: '1px solid #dee2e8',
    borderRadius: 6,
  },
  accountLabel: { color: '#1a3c6e', fontSize: 14, fontWeight: 700 },
  accountNumber: { color: '#888', fontSize: 12, fontFamily: '"Courier New", monospace', marginTop: 2 },
  accountMetric: {
    display: 'flex',
    flexDirection: 'column',
    gap: 2,
    paddingLeft: 12,
    borderLeft: '1px solid #edf0f4',
  },
  breadcrumb: { display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: '#888' },
  queryBar: { display: 'flex', alignItems: 'center', gap: 8 },
  queryInput: {
    width: 180, padding: '5px 12px', border: '1px solid #ddd', borderRadius: 4,
    fontSize: 12, color: '#333', outline: 'none',
  },
  queryBtn: {
    padding: '5px 16px', background: '#1a3c6e', color: '#fff',
    border: 'none', borderRadius: 4, fontSize: 12, cursor: 'pointer',
  },
  // Section
  section: { padding: '20px 24px' },
  sectionHeader: {
    display: 'flex', alignItems: 'center', gap: 16,
    marginBottom: 14, fontSize: 14,
  },
  acctLabel: {
    fontSize: 12, color: '#888', background: '#f5f6fa',
    padding: '3px 10px', borderRadius: 4,
  },
  // Table
  tableWrap: {
    overflowX: 'auto', borderRadius: 6,
    border: '1px solid #dee2e8', background: '#fff',
  },
  table: { width: '100%', borderCollapse: 'collapse', fontSize: 13 },
  th: {
    padding: '10px 12px', textAlign: 'left', color: '#555',
    fontSize: 12, background: '#f8f9fb', borderBottom: '2px solid #dee2e8',
    fontWeight: 600, whiteSpace: 'nowrap',
  },
  tr: { borderBottom: '1px solid #f0f0f0' },
  td: {
    padding: '9px 12px', color: '#444', fontSize: 12,
    whiteSpace: 'nowrap',
  },
  // Pagination
  pagination: {
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    padding: '16px 24px', gap: 6,
  },
  pageBtn: {
    padding: '4px 12px', border: '1px solid #ddd', borderRadius: 4,
    fontSize: 12, color: '#666', cursor: 'pointer', background: '#fff',
  },
  pageNum: {
    padding: '4px 10px', border: '1px solid #ddd', borderRadius: 4,
    fontSize: 12, color: '#666', cursor: 'pointer', background: '#fff', minWidth: 32, textAlign: 'center',
  },
  pageNumActive: {
    padding: '4px 10px', border: '1px solid #1a3c6e', borderRadius: 4,
    fontSize: 12, color: '#fff', cursor: 'pointer', background: '#1a3c6e', minWidth: 32, textAlign: 'center',
    fontWeight: 600,
  },

  clueTag: {
    display: 'inline-flex', alignItems: 'center', gap: 5, marginTop: 12, marginRight: 8,
    padding: '4px 14px', fontSize: 12, cursor: 'pointer',
    background: '#f0f5fc', borderRadius: 4, color: '#1a3c6e',
    border: '1px solid #c8d8f0',
  },
}
