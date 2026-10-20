/** Source images use archive assets only; authoring prompts never serve as labels. */
import { useState } from 'react'
import type { CSSProperties } from 'react'
import ImagePreviewDialog from './ImagePreviewDialog'

interface SiteImageProps {
  /** Public record label, never an image-generation prompt. */
  description: string
  variant?: 'news-hero' | 'news-thumb' | 'social-single' | 'social-grid' | 'evidence' | 'sticker' | 'avatar' | 'moments-cover'
  gridIndex?: number
  credit?: string
  width?: number | string
  height?: number | string
  name?: string
  srcUrl?: string
}

export default function SiteImage(props: SiteImageProps) {
  return <SiteImageContent key={`${props.srcUrl || ''}|${props.description}`} {...props} />
}

function SiteImageContent({ description, variant = 'news-thumb', gridIndex, credit, width, height, name, srcUrl }: SiteImageProps) {
  const [failed, setFailed] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const label = description || name || '案件图片资料'

  if (variant === 'avatar') return <span role="img" aria-label={name || label} style={{
    width: width || 40, height: height || 40, borderRadius: '50%', background: '#627a75', color: '#fff',
    display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
  }}>{(name || label)[0]}</span>

  if (variant === 'sticker') return <span style={{ display: 'inline-block', padding: '12px 16px', fontSize: 30 }}>
    {description}<small style={{ display: 'block', fontSize: 11, color: '#777' }}>贴纸</small>
  </span>

  const frame: CSSProperties = {
    width: width || '100%',
    height: height || (variant === 'news-hero' ? 240 : variant === 'news-thumb' ? 88 : 180),
    borderRadius: variant === 'moments-cover' ? 0 : 6,
    border: '1px solid #ddd',
  }

  if (!srcUrl || failed) return <div role="img" aria-label={label} style={{
    ...frame, display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center',
    background: '#f0f1ef', color: '#666', padding: 12, boxSizing: 'border-box', gap: 8,
  }}>
    <span aria-hidden="true" style={{ fontSize: 28, opacity: 0.5 }}>▧</span>
    <span style={{ fontSize: 12 }}>图片暂未就绪</span>
    <span style={{ fontSize: 11, textAlign: 'center', overflowWrap: 'anywhere' }}>{label}</span>
  </div>

  return <div style={{ position: 'relative', width: frame.width, marginBottom: variant === 'news-hero' ? 14 : 0 }}>
    <button type="button" className="site-image-trigger" style={frame}
      aria-label={`放大查看图片：${label}`} title="点击放大查看" onClick={() => setPreviewOpen(true)}>
      <img src={srcUrl} alt={label} loading="lazy" onError={() => setFailed(true)}
        style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block', borderRadius: frame.borderRadius }} />
    </button>
    {credit && <span style={{ position: 'absolute', bottom: 8, right: 12, padding: '2px 5px', fontSize: 10,
      background: 'rgba(0,0,0,0.55)', color: '#fff', pointerEvents: 'none' }}>{credit}</span>}
    {gridIndex !== undefined && <span style={{ position: 'absolute', top: 4, left: 6, fontSize: 11,
      color: '#fff', pointerEvents: 'none' }}>{gridIndex + 1}</span>}
    {previewOpen && <ImagePreviewDialog src={srcUrl} description={label} onClose={() => setPreviewOpen(false)} />}
  </div>
}
