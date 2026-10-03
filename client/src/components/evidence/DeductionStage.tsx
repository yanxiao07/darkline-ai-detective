import { useEffect, useRef, useState } from 'react'
import type { DeductionScene } from '../../hooks/useDeduction'
import { Icons } from '../ui/icons'
import { clueLevel } from './evidencePresentation'
import '../../styles/deduction.css'

function DeductionFilm() {
  const ref = useRef<HTMLVideoElement>(null)
  const [playing, setPlaying] = useState(() => !window.matchMedia('(prefers-reduced-motion: reduce)').matches)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    if (playing) void ref.current?.play().catch(() => setPlaying(false))
    else ref.current?.pause()
  }, [playing])
  return <div className="deduction-film">
    <video ref={ref} aria-label="暗线推理短片" muted playsInline controls={playing} preload="metadata"
      poster="/video/deduction-frame-8.png" onEnded={() => setPlaying(false)} onError={() => { setFailed(true); setPlaying(false) }}>
      <source src="/video/deduction-reveal-v1.mp4" type="video/mp4" />
      <source src="/video/deduction-reveal-v1.webm" type="video/webm" />
    </video>
    {failed ? <p role="status">短片暂时无法播放，推理结论已保存。</p> : <button type="button" onClick={() => {
      if (!playing && ref.current) ref.current.currentTime = 0
      setPlaying(value => !value)
    }}>{playing ? '跳过动画' : '播放短片'}</button>}
  </div>
}

export function DeductionStage({ scene, onClose }: { scene: DeductionScene; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => { dialog?.close() }
  }, [])
  const linking = scene.status === 'linking', success = scene.status === 'success'
  return <dialog ref={ref} className={`deduction-stage is-${scene.status}`} aria-label="联想推理"
    onCancel={event => { event.preventDefault(); onClose() }}>
    <header className="deduction-stage-header">
      <div><span className="deduction-eyebrow">DARKLINE / {scene.replay ? 'CHAIN REPLAY' : 'EVIDENCE ASSOCIATION'}</span>
        <h2>{success ? '新的暗线浮现' : '将痕迹，连成判断。'}</h2></div>
      <button type="button" className="deduction-close" onClick={onClose} aria-label="关闭推理"><Icons.x size={20} /></button>
    </header>
    {success && <DeductionFilm />}
    <div className="deduction-outcome" aria-live="polite" aria-atomic="true" aria-busy={linking}>
      {success && scene.clue ? <article className="deduction-result">
        <span className="deduction-result-level">{clueLevel(scene.clue)} · 已解锁</span>
        <h3>{scene.clue.title}</h3><p>{scene.clue.description}</p>
        {scene.insight && <div className="deduction-insight"><span>关联依据</span><p>{scene.insight}</p></div>}
      </article> : <div className="deduction-unresolved">
        <h3>{linking ? '等待证据交汇' : scene.status === 'error' ? '暂未取得结果' : '尚缺一环'}</h3>
        <p>{linking ? '正在核对所选记录。' : scene.message}</p>
      </div>}
    </div>
    <details className="deduction-source-list"><summary>查看所选证据 · {scene.sources.length} 条</summary>
      {scene.sources.map(clue => <article key={clue.id}><strong>{clue.title}</strong><p>{clue.description}</p></article>)}
    </details>
    <footer className="deduction-stage-footer">
      <p>{success ? '结论已保存，可参与下一层联想。' : linking ? '可以返回推理板，结果仍会保留。' : '所选证据已保留。'}</p>
      <button type="button" className="deduction-continue" onClick={onClose}>{scene.replay || linking ? '返回推理板' : success ? '继续推理' : '调整组合'}</button>
    </footer>
  </dialog>
}
