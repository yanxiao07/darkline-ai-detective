import { useEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Icons } from '../ui/icons'

interface ImagePreviewDialogProps {
  src: string
  description: string
  onClose: () => void
}

const ZOOM_STEP = 0.05

/** 图片资料查看器：保持调查页上下文，不跳出到新标签。 */
export default function ImagePreviewDialog({ src, description, onClose }: ImagePreviewDialogProps) {
  const closeRef = useRef<HTMLButtonElement>(null)
  const dialogRef = useRef<HTMLElement>(null)
  const figureRef = useRef<HTMLElement>(null)
  const descriptionId = useId()
  const [zoom, setZoom] = useState(1)
  const [offset, setOffset] = useState({ x: 0, y: 0 })
  const dragRef = useRef<{ pointerId: number; x: number; y: number; offsetX: number; offsetY: number } | null>(null)

  const resetView = () => {
    setZoom(1)
    setOffset({ x: 0, y: 0 })
  }

  const changeZoom = (delta: number) => {
    setZoom(current => {
      const next = Math.min(4, Math.max(0.5, Number((current + delta).toFixed(2))))
      if (next === 1) setOffset({ x: 0, y: 0 })
      return next
    })
  }

  useEffect(() => {
    const previousOverflow = document.body.style.overflow
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
      if (event.key === 'Tab') {
        const buttons = Array.from(dialogRef.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)') || [])
        const first = buttons[0]
        const last = buttons.at(-1)
        if (event.shiftKey && (document.activeElement === first || !dialogRef.current?.contains(document.activeElement))) {
          event.preventDefault(); last?.focus()
        } else if (!event.shiftKey && (document.activeElement === last || !dialogRef.current?.contains(document.activeElement))) {
          event.preventDefault(); first?.focus()
        }
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    document.body.style.overflow = 'hidden'
    closeRef.current?.focus()
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      document.body.style.overflow = previousOverflow
      if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true })
    }
  }, [onClose])

  const handleWheel = (event: React.WheelEvent<HTMLElement>) => {
    event.preventDefault()
    changeZoom(event.deltaY > 0 ? -ZOOM_STEP : ZOOM_STEP)
  }

  const handlePointerDown = (event: React.PointerEvent<HTMLElement>) => {
    if (event.button !== 0 || zoom <= 1) return
    event.currentTarget.setPointerCapture(event.pointerId)
    dragRef.current = {
      pointerId: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      offsetX: offset.x,
      offsetY: offset.y,
    }
  }

  const handlePointerMove = (event: React.PointerEvent<HTMLElement>) => {
    const drag = dragRef.current
    if (!drag || drag.pointerId !== event.pointerId) return
    setOffset({
      x: drag.offsetX + event.clientX - drag.x,
      y: drag.offsetY + event.clientY - drag.y,
    })
  }

  const stopDragging = (event: React.PointerEvent<HTMLElement>) => {
    if (dragRef.current?.pointerId === event.pointerId) dragRef.current = null
  }

  return createPortal(
    <div className="image-preview-layer" onMouseDown={event => { if (event.target === event.currentTarget) onClose() }}>
      <section ref={dialogRef} className="image-preview-dialog" role="dialog" aria-modal="true" aria-labelledby={descriptionId}>
        <header className="image-preview-header">
          <div>
            <span className="image-preview-kicker">CASE IMAGE / 资料查看</span>
            <h2 id={descriptionId}>{description || '案件图片资料'}</h2>
          </div>
          <button ref={closeRef} type="button" className="image-preview-close" onClick={onClose} aria-label="关闭图片查看器" title="关闭（Esc）">
            <Icons.x size={19} />
          </button>
        </header>
        <div className="image-preview-toolbar" aria-label="图片查看工具">
          <span>{Math.round(zoom * 100)}%</span>
          <button type="button" onClick={() => changeZoom(-ZOOM_STEP)} disabled={zoom <= 0.5} aria-label="缩小图片" title="缩小 5%">−</button>
          <button type="button" onClick={() => changeZoom(ZOOM_STEP)} disabled={zoom >= 4} aria-label="放大图片" title="放大 5%">＋</button>
          <button type="button" onClick={resetView} disabled={zoom === 1 && offset.x === 0 && offset.y === 0}>重置</button>
        </div>
        <figure
          ref={figureRef}
          className={`image-preview-figure${zoom > 1 ? ' is-zoomed' : ''}`}
          onWheel={handleWheel}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={stopDragging}
          onPointerCancel={stopDragging}
        >
          <img
            src={src}
            alt={description || '案件图片资料'}
            draggable={false}
            style={{ transform: `translate(${offset.x}px, ${offset.y}px) scale(${zoom})` }}
          />
        </figure>
        <p>滚轮或按钮每次缩放 5%，按住图片拖动查看细节；点击遮罩或按 Esc 返回调查。</p>
      </section>
    </div>,
    document.body,
  )
}
