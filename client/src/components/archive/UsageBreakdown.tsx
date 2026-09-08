import type { GenerationUsageStage, ImageGenerationUsage } from '../../types'

type UsageBreakdownProps = {
  stages: GenerationUsageStage[]
  imageUsage?: ImageGenerationUsage
  stageLabel: (stage: GenerationUsageStage) => string
}

const COLORS = ['#536b8f', '#a47534', '#a95755', '#73569a', '#3f7d69', '#b37a38', '#b18b2d']

function formatTokens(count: number) {
  return count >= 1000 ? `${(count / 1000).toFixed(1)}k` : String(count)
}

export function UsageBreakdown({ stages, imageUsage, stageLabel }: UsageBreakdownProps) {
  const items = [
    ...stages.map((stage, index) => ({
      label: stageLabel(stage),
      tokens: stage.total_tokens,
      color: COLORS[index % COLORS.length],
      kind: 'text' as const,
    })),
    ...(imageUsage?.total_tokens ? [{
      label: '生图模型',
      tokens: imageUsage.total_tokens,
      color: '#bf8836',
      kind: 'image' as const,
    }] : []),
  ].filter(item => item.tokens > 0)
  const total = items.reduce((sum, item) => sum + item.tokens, 0)
  const background = total
    ? `conic-gradient(${items.map((item, index) => {
      const start = items.slice(0, index).reduce((sum, previous) => sum + previous.tokens, 0) / total * 100
      const end = (start + item.tokens / total * 100).toFixed(3)
      return `${item.color} ${start.toFixed(3)}% ${end}%`
    }).join(', ')})`
    : ''

  return (
    <section className="archive-usage-breakdown" aria-label="模型用量构成">
      <div className="archive-usage-donut" style={{ background }} aria-label={`已记录总用量 ${total} tokens`}>
        <div>
          <strong>{total ? formatTokens(total) : '—'}</strong>
          <span>总 Token</span>
        </div>
      </div>
      <div className="archive-usage-legend" role="list" aria-label="Token 构成图例">
        {items.length ? items.map(item => (
          <div className="archive-usage-legend-row" key={`${item.kind}-${item.label}`} role="listitem">
            <i style={{ backgroundColor: item.color }} aria-hidden="true" />
            <span>{item.label}</span>
            <b>{formatTokens(item.tokens)}</b>
          </div>
        )) : <p className="archive-inspector-empty">服务商尚未返回可统计的 Token 记录。</p>}
      </div>
    </section>
  )
}
