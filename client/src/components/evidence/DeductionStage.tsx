import { useEffect, useRef } from 'react'
import type { CSSProperties } from 'react'
import type { DeductionScene } from '../../hooks/useDeduction'
import { Icons, SiteIcon } from '../ui/icons'
import { clueLevel, SITE_LABELS } from './evidencePresentation'
import '../../styles/deduction.css'

export function DeductionStage({ scene, onClose }: { scene: DeductionScene; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => { dialog?.close() }
  }, [])

  const linking = scene.status === 'linking'
  const success = scene.status === 'success'
  const status = linking ? '正在交叉核对证据' : success ? (scene.replay ? '回看已解锁推理' : '新的暗线浮现')
    : scene.status === 'error' ? '连接中断' : '关联尚未成立'

  return (
    <dialog ref={ref} className={`deduction-stage is-${scene.status}`} aria-label="联想推理"
      onCancel={event => { event.preventDefault(); onClose() }}>
      <div className="deduction-stage-inner">
        <header className="deduction-stage-header">
          <div>
            <span className="deduction-eyebrow">DARKLINE / {scene.replay ? 'CHAIN REPLAY' : 'EVIDENCE ASSOCIATION'}</span>
            <h2>将痕迹，连成判断。</h2>
          </div>
          <button type="button" className="deduction-close" onClick={onClose} aria-label="关闭推理"><Icons.x size={20} /></button>
        </header>
        <ol className="deduction-steps" aria-label="推理阶段">
          <li><span>01</span>收拢证据</li>
          <li className={linking ? 'is-current' : ''}><span>02</span>交叉关联</li>
          <li className={success ? 'is-current' : ''}><span>03</span>形成判断</li>
        </ol>
        <div className="deduction-diagram" style={{ '--source-count': Math.max(1, scene.sources.length) } as CSSProperties}>
          <div className="deduction-sources">
            {scene.sources.map(clue => (
              <article key={clue.id} className="deduction-source">
                <div className="deduction-source-meta"><span><SiteIcon siteType={clue.site_type} size={13} />{SITE_LABELS[clue.site_type]}</span><span>{clueLevel(clue)}</span></div>
                <h3 title={clue.title}>{clue.title}</h3>
                <p>{clue.description}</p>
                <details className="deduction-source-details">
                  <summary>阅读全文</summary>
                  <p>{clue.description}</p>
                </details>
              </article>
            ))}
          </div>
          <svg className="deduction-threads" viewBox="0 0 840 108" preserveAspectRatio="none" aria-hidden="true">
            {scene.sources.map((clue, index) => {
              const x = (index + .5) * 840 / scene.sources.length
              return <path key={clue.id} pathLength="1" d={`M${x} 0 C${x} 62 420 48 420 104`} />
            })}
            <circle cx="420" cy="103" r="4" />
          </svg>
          <div className="deduction-outcome" aria-live="polite" aria-atomic="true" aria-busy={linking}>
            <span className="deduction-outcome-kicker"><Icons.brain size={14} />{status}</span>
            {success && scene.clue ? (
              <article className="deduction-result">
                <span className="deduction-result-level">{clueLevel(scene.clue)} · {(scene.clue.tier || 2) >= 3 ? 'Ⅲ' : 'Ⅱ'}</span>
                <h3>{scene.clue.title}</h3>
                <p>{scene.clue.description}</p>
                {scene.insight && <div className="deduction-insight"><span>关联依据</span><p>{scene.insight}</p></div>}
                <span className="deduction-result-stamp">已解锁</span>
              </article>
            ) : (
              <div className="deduction-unresolved">
                <h3>{linking ? '等待证据交汇' : scene.status === 'error' ? '暂未取得结果' : '尚缺一环'}</h3>
                <p>{linking ? '核对这些记录是否能共同支持一个新的判断。' : scene.message}</p>
              </div>
            )}
          </div>
        </div>
        <footer className="deduction-stage-footer">
          <p>{success ? '结论已记录在推理板，可作为下一层联想的证据。' : linking ? '可以返回推理板，结果仍会保留。' : '保留这个组合，换一个来源再试。'}</p>
          <button type="button" className="deduction-continue" onClick={onClose}>
            {scene.replay || linking ? '返回推理板' : success ? '继续推理' : '调整组合'}<Icons.arrowLeft size={14} />
          </button>
        </footer>
      </div>
    </dialog>
  )
}
