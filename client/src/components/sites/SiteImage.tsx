/**
 * 网站图片组件 — 真实照片 + 渐变兜底
 * ===================================
 *
 * 使用 picsum.photos 加载真实照片（基于 seed 稳定映射），加载失败时回退到渐变占位图。
 *
 * 图片来源：
 * - 新闻/社交媒体图片：picsum.photos（免费图库，seed 固定 → 同一张图）
 * - 证物照片：深色网格背景占位图（不适合用随机美景图）
 * - 聊天贴纸：大号 emoji 渲染（无网络图片）
 * - 头像：ui-avatars.com（基于姓名生成首字母头像）
 *
 * 技术点：
 * - picsum seed API: /seed/{seed}/{w}/{h} — 同一 seed 总是返回同一张图
 * - img onError → 切换回渐变占位图
 * - loading="lazy" 延迟加载
 */
import { useState, useEffect } from 'react'
import type { CSSProperties } from 'react'
import ImagePreviewDialog from './ImagePreviewDialog'

interface SiteImageProps {
  description: string
  variant?: 'news-hero' | 'news-thumb' | 'social-single' | 'social-grid' | 'evidence' | 'sticker' | 'avatar' | 'moments-cover'
  gridIndex?: number
  credit?: string
  width?: number | string
  height?: number | string
  /** 稳定种子 — 用于生成固定的 picsum 图片 URL */
  seed?: string
  /** 头像专用：用户名 */
  name?: string
  /** 生图模型绘制的真实配图 URL — 提供时优先于 picsum/渐变 */
  srcUrl?: string
}

const PALETTES = [
  ['#667eea','#764ba2'],['#f093fb','#f5576c'],['#4facfe','#00f2fe'],
  ['#43e97b','#38f9d7'],['#fa709a','#fee140'],['#a18cd1','#fbc2eb'],
  ['#fccb90','#d57eeb'],['#e0c3fc','#8ec5fc'],['#f5576c','#ff6f61'],
  ['#5ee7df','#b490ca'],['#c3cfe2','#f5f7fa'],['#f5a623','#f76b1c'],
]

function hashToPalette(s: string): string[] {
  let h = 0
  for (let i = 0; i < s.length; i++) h = ((h << 5) - h + s.charCodeAt(i)) | 0
  return PALETTES[Math.abs(h) % PALETTES.length]
}

function shortTitle(desc: string, maxLen = 30): string {
  if (desc.length <= maxLen) return desc
  return desc.slice(0, maxLen - 3) + '...'
}

/** picsum: 基于 seed 生成稳定的随机图片 URL */
function picsumUrl(seed: string, w: number, h: number): string {
  return `https://picsum.photos/seed/${encodeURIComponent(seed)}/${w}/${h}`
}

/** 图片加载超时（秒）— 超时后直接显示渐变占位图 */
const IMAGE_TIMEOUT_MS = 4000

/** 根据姓名生成头像 URL (ui-avatars.com) */
function avatarUrl(name: string, size = 128): string {
  return `https://ui-avatars.com/api/?name=${encodeURIComponent(name)}&background=random&size=${size}&bold=true&format=svg`
}

export default function SiteImage(props: SiteImageProps) {
  const sourceKey = props.srcUrl || [
    props.description,
    props.variant,
    props.gridIndex,
    props.width,
    props.height,
    props.seed,
    props.name,
  ].join('|')
  return <SiteImageContent key={sourceKey} {...props} />
}

function SiteImageContent({
  description, variant = 'news-thumb', gridIndex,
  credit, width, height, seed, name, srcUrl,
}: SiteImageProps) {
  const [imgError, setImgError] = useState(false)
  const [loadingTimedOut, setLoadingTimedOut] = useState(false)
  const [imgLoaded, setImgLoaded] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const imgSeed = seed || description.slice(0, 20)
  const w = typeof width === 'number' ? width : variant === 'news-hero' ? 800 : variant === 'news-thumb' ? 260 : variant === 'social-grid' ? 300 : variant === 'moments-cover' ? 900 : 600
  const h = typeof height === 'number' ? height : variant === 'news-hero' ? 400 : variant === 'news-thumb' ? 180 : variant === 'social-grid' ? 300 : variant === 'moments-cover' ? 500 : 400
  const [g1, g2] = hashToPalette(description)
  const imgSrc = picsumUrl(imgSeed, w, h)
  const tracksExternalImage = !srcUrl && Boolean(description || name) && !['avatar', 'evidence', 'sticker'].includes(variant)

  useEffect(() => {
    if (!tracksExternalImage || imgLoaded) return undefined
    const timer = setTimeout(() => {
      setLoadingTimedOut(true)
    }, IMAGE_TIMEOUT_MS)
    return () => clearTimeout(timer)
  }, [imgLoaded, imgSrc, tracksExternalImage])

  if (!description && !name) return null

  // ── 头像变体 ──
  if (variant === 'avatar') {
    const avatarName = name || description || '?'
    return (
      <img
        src={avatarUrl(avatarName)}
        alt={avatarName}
        style={{
          width: width || 40, height: height || 40,
          borderRadius: '50%', objectFit: 'cover',
        }}
        onError={e => {
          // 头像加载失败：显示首字母圆圈
          const target = e.currentTarget
          target.style.display = 'none'
          const parent = target.parentElement
          if (parent) {
            parent.innerHTML = `<div style="width:${width||40}px;height:${height||40}px;border-radius:50%;background:${
              hashToPalette(avatarName)[0]
            };display:flex;align-items:center;justify-content:center;color:#fff;font-size:${Number(width||40)*0.4}px;font-weight:600">${avatarName[0]}</div>`
          }
        }}
      />
    )
  }

  // ── 证物照片：没有生图资源时才显示占位 ──
  if (variant === 'evidence' && !srcUrl) {
    return (
      <div style={{
        width: width || '100%', height: height || 200, borderRadius: 4,
        background: `linear-gradient(135deg, #f5f5f5 0%, #e8e8e8 100%)`,
        display: 'flex', flexDirection: 'column', alignItems: 'center',
        justifyContent: 'center', border: '1px dashed #ccc', position: 'relative', marginBottom: 12,
      }}>
        <div style={{
          position: 'absolute', inset: 0,
          backgroundImage: 'linear-gradient(rgba(0,0,0,0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(0,0,0,0.03) 1px, transparent 1px)',
          backgroundSize: '20px 20px',
        }} />
        <div style={{ fontSize: 40, opacity: 0.3, marginBottom: 8, position: 'relative' }}>📸</div>
        <div style={{ fontSize: 13, color: '#666', fontWeight: 500, textAlign: 'center', padding: '0 16px', position: 'relative' }}>
          {shortTitle(description, 50)}
        </div>
        <div style={{ position: 'absolute', top: 10, right: 12, fontSize: 10, color: '#999', fontFamily: '"Courier New",monospace' }}>
          证物编号
        </div>
        {credit && <div style={{ position: 'absolute', bottom: 8, right: 12, fontSize: 10, color: '#bbb' }}>{credit}</div>}
      </div>
    )
  }

  // ── 贴纸（纯 emoji） ──
  if (variant === 'sticker') {
    return (
      <div style={{
        display: 'inline-block', padding: '12px 16px', borderRadius: 16,
        background: `rgba(0,0,0,0.02)`, border: '1px solid rgba(0,0,0,0.06)',
        margin: '4px 6px', maxWidth: 180, textAlign: 'center',
      }}>
        <div style={{ fontSize: 32, marginBottom: 4 }}>{description.slice(0, 8)}</div>
        <div style={{ fontSize: 10, color: '#999' }}>贴纸</div>
      </div>
    )
  }

  // ── 新闻 / 社交媒体图片（picsum → 渐变 两级回退，4s 超时） ──
  // 渐变占位图（加载中或加载失败时显示）
  const GradientFallback = (
    <div style={{
      width: width || '100%', height: height || (variant === 'news-hero' ? 200 : variant === 'news-thumb' ? 88 : 180),
      borderRadius: variant === 'moments-cover' || variant === 'social-grid' || variant === 'news-thumb' ? (variant === 'moments-cover' ? 0 : 4) : 8,
      background: `linear-gradient(135deg, ${g1} 0%, ${g2} 100%)`,
      display: 'flex', flexDirection: 'column', alignItems: 'center',
      justifyContent: 'center', position: 'relative', overflow: 'hidden',
      border: variant === 'social-grid' ? '1px solid #eee' : '1px solid rgba(0,0,0,0.06)',
      marginBottom: variant === 'news-hero' ? 14 : 0,
    }}>
      <div style={{ fontSize: variant === 'news-hero' ? 36 : 20, opacity: 0.5, marginBottom: variant === 'news-hero' ? 8 : 2 }}>📷</div>
      <div style={{
        fontSize: variant === 'news-hero' ? 13 : 10, color: '#fff', fontWeight: 600,
        textAlign: 'center', padding: '0 12px', textShadow: '0 1px 3px rgba(0,0,0,0.3)',
      }}>
        {shortTitle(description, variant === 'news-hero' ? 50 : 20)}
      </div>
      {credit && <div style={{ position: 'absolute', bottom: 6, right: 10, fontSize: 10, color: 'rgba(255,255,255,0.7)' }}>📸 {credit}</div>}
      {gridIndex !== undefined && <div style={{ position: 'absolute', top: 2, left: 4, fontSize: 9, color: 'rgba(255,255,255,0.7)' }}>{gridIndex + 1}</div>}
    </div>
  )

  const handleImgError = () => {
    // 直接回退到渐变占位图（不再尝试其他外部图片源）
    setImgError(true)
  }

  const previewableImage = (src: string, alt: string, style: CSSProperties) => (
    <>
      <button
        type="button"
        className="site-image-trigger"
        style={{ width: style.width, height: style.height, borderRadius: style.borderRadius, border: style.border }}
        onClick={() => setPreviewOpen(true)}
        aria-label={`放大查看图片：${alt}`}
        title="点击放大查看"
      >
        <img
          src={src}
          alt={alt}
          loading="lazy"
          onLoad={() => setImgLoaded(true)}
          onError={handleImgError}
          style={{ ...style, width: '100%', height: '100%', border: 'none' }}
        />
      </button>
      {previewOpen && <ImagePreviewDialog src={src} description={description} onClose={() => setPreviewOpen(false)} />}
    </>
  )

  // 超时或加载失败 → 直接显示渐变占位图
  if ((loadingTimedOut && !srcUrl) || imgError) return GradientFallback

  // 生图模型绘制的真实配图：优先于 picsum 随机图
  if (srcUrl) {
    const imageStyle: CSSProperties = {
      width: width || '100%',
      height: height || (variant === 'news-hero' ? 200 : variant === 'news-thumb' ? 88 : variant === 'moments-cover' ? '100%' : 180),
      objectFit: 'cover',
      borderRadius: variant === 'moments-cover' ? 0 : variant === 'social-grid' || variant === 'news-thumb' ? 4 : 8,
      border: variant === 'moments-cover' || variant === 'social-grid' ? (variant === 'moments-cover' ? 'none' : '1px solid #eee') : '1px solid rgba(0,0,0,0.06)',
      display: 'block',
    }
    return (
      <div style={{
        position: 'relative',
        marginBottom: variant === 'news-hero' ? 14 : 0,
      }}>
        {previewableImage(srcUrl, shortTitle(description, 40), imageStyle)}
        {credit && variant === 'news-hero' && (
          <div style={{ position: 'absolute', bottom: 8, right: 12, fontSize: 10, color: 'rgba(255,255,255,0.8)' }}>
            {credit}
          </div>
        )}
      </div>
    )
  }

  const imageStyle: CSSProperties = {
    width: width || '100%',
    height: height || (variant === 'moments-cover' ? '100%' : variant === 'news-hero' ? 200 : variant === 'news-thumb' ? 88 : 180),
    objectFit: 'cover',
    borderRadius: variant === 'moments-cover' ? 0 : variant === 'social-grid' || variant === 'news-thumb' ? 4 : 8,
    border: variant === 'moments-cover' ? 'none' : variant === 'social-grid' ? '1px solid #eee' : '1px solid rgba(0,0,0,0.06)',
    display: 'block',
  }

  return (
    <div style={{
      position: 'relative',
      marginBottom: variant === 'news-hero' ? 14 : variant === 'social-single' ? 0 : 0,
    }}>
      {previewableImage(imgSrc, shortTitle(description, 40), imageStyle)}
      {/* 图片底部叠层：显示描述文字 */}
      {variant === 'news-thumb' && (
        <div style={{
          position: 'absolute', bottom: 0, left: 0, right: 0,
          background: 'linear-gradient(transparent, rgba(0,0,0,0.6))',
          padding: '4px 6px', borderRadius: '0 0 4px 4px',
        }}>
          <div style={{ fontSize: 9, color: '#fff', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {shortTitle(description, 18)}
          </div>
        </div>
      )}
      {credit && variant === 'news-hero' && (
        <div style={{ position: 'absolute', bottom: 8, right: 12, fontSize: 10, color: 'rgba(255,255,255,0.8)' }}>
          📸 {credit}
        </div>
      )}
      {gridIndex !== undefined && (
        <div style={{ position: 'absolute', top: 3, left: 6, fontSize: 10, color: 'rgba(255,255,255,0.8)', fontWeight: 600 }}>
          {gridIndex + 1}
        </div>
      )}
    </div>
  )
}
