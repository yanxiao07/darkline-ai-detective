import { useEffect, useId, useRef } from 'react'
import { createPortal } from 'react-dom'
import { Icons } from '../ui/icons'

interface ImagePreviewDialogProps {
  src: string
  description: string
  onClose: () => void
}

/** 图片资料查看器：保持调查页上下文，不跳出到新标签。 */
export default function ImagePreviewDialog({ src, description, onClose }: ImagePreviewDialogProps) {
  const closeRef = useRef<HTMLButtonElement>(null)
  const descriptionId = useId()

  useEffect(() => {
    const previousOverflow = document.body.style.overflow
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
      if (event.key === 'Tab') {
        event.preventDefault()
        closeRef.current?.focus()
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    document.body.style.overflow = 'hidden'
    closeRef.current?.focus()
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      document.body.style.overflow = previousOverflow
    }
  }, [onClose])

  return createPortal(
    <div className="image-preview-layer" onMouseDown={event => { if (event.target === event.currentTarget) onClose() }}>
      <section className="image-preview-dialog" role="dialog" aria-modal="true" aria-labelledby={descriptionId}>
        <header className="image-preview-header">
          <div>
            <span className="image-preview-kicker">CASE IMAGE / 资料查看</span>
            <h2 id={descriptionId}>{description || '案件图片资料'}</h2>
          </div>
          <button ref={closeRef} type="button" className="image-preview-close" onClick={onClose} aria-label="关闭图片查看器" title="关闭（Esc）">
            <Icons.x size={19} />
          </button>
        </header>
        <figure className="image-preview-figure">
          <img src={src} alt={description || '案件图片资料'} />
        </figure>
        <p>点击遮罩或按 Esc 返回调查。</p>
      </section>
    </div>,
    document.body,
  )
}
