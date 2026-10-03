import { useEffect, useRef, useState } from 'react'
import type { DeductionScene } from '../../hooks/useDeduction'
import type { DeductionRelation } from '../../types'
import { Icons } from '../ui/icons'
import { clueLevel, SITE_LABELS } from './evidencePresentation'
import { EvidenceConstellation } from './EvidenceConstellation'
import '../../styles/deduction.css'

const RELATIONS: { id: DeductionRelation; label: string; hint: string; mark: string }[] = [
  { id: 'supports', label: '相互印证', hint: '不同记录指向同一事实', mark: '∥' },
  { id: 'contradicts', label: '存在矛盾', hint: '两种说法无法同时成立', mark: '≠' },
  { id: 'explains', label: '解释原因', hint: '一条记录解释另一条的缘由', mark: '→' },
]

export function DeductionStage({ scene, onClose, onVerify }: {
  scene: DeductionScene; onClose: () => void; onVerify: (relation: DeductionRelation) => Promise<void>
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const continueRef = useRef<HTMLButtonElement>(null)
  const [connected, setConnected] = useState<string[]>(scene.replay ? scene.sources.map(clue => clue.id) : [])
  const [focused, setFocused] = useState<string | null>(null)
  const [relation, setRelation] = useState<DeductionRelation | null>(scene.relation || null)
  const [paused, setPaused] = useState(false)
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => { dialog?.close() }
  }, [])

  const linking = scene.status === 'linking'
  const success = scene.status === 'success'
  useEffect(() => {
    if (success && ref.current?.open) continueRef.current?.focus({ preventScroll: true })
  }, [success])
  const ready = connected.length === scene.sources.length && relation !== null
  const source = scene.sources.find(clue => clue.id === focused)
  const relationLabel = RELATIONS.find(item => item.id === scene.relation)?.label

  return <dialog ref={ref} className={`deduction-stage association-stage is-${scene.status} ${paused ? 'motion-paused' : ''}`}
    aria-label="联想推理" onCancel={event => { event.preventDefault(); onClose() }} onKeyDown={event => {
      if (event.key !== 'Tab') return
      const controls = [...event.currentTarget.querySelectorAll<HTMLElement>('button:enabled, input:enabled')]
        .filter(element => element.tabIndex >= 0 && element.getClientRects().length > 0)
      const first = controls[0], last = controls[controls.length - 1]
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus() }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus() }
    }}>
    <div className="association-shell">
      <header className="association-header">
        <div><span className="deduction-eyebrow">DARKLINE / {scene.replay ? 'CHAIN REPLAY' : 'THE ASSOCIATION DESK'}</span>
          <h2>{scene.replay ? '沿着暗线，重新看见。' : '真相，藏在联系之间。'}</h2></div>
        <div className="association-header-actions">
          <button type="button" className="association-motion" aria-pressed={paused} onClick={() => setPaused(value => !value)}>{paused ? '恢复动态' : '暂停动态'}</button>
          <button type="button" className="deduction-close" onClick={onClose} aria-label="关闭推理"><Icons.x size={20} /></button>
        </div>
      </header>
      <div className="association-progress" aria-label="推理阶段">
        <span className={!ready && !success ? 'is-current' : ''}>01 / 牵引证据 <b>{connected.length}/{scene.sources.length}</b></span>
        <span className={ready && !success ? 'is-current' : ''}>02 / 判断关系</span>
        <span className={success ? 'is-current' : ''}>03 / 暗线浮现</span>
      </div>
      <div className="association-workspace">
        <EvidenceConstellation sources={scene.sources} connected={connected} focused={focused} locked={linking || success}
          onFocus={id => setFocused(current => current === id ? null : id)}
          onConnect={id => setConnected(current => current.includes(id) ? current.filter(item => item !== id) : [...current, id])}>
          <span className="association-core-mark" aria-hidden="true">{success ? '合' : linking ? '查' : '联'}</span>
          <span className="association-core-title">{success ? scene.clue?.title : linking ? '交叉核对中' : ready ? '假设已就绪' : '关联点'}</span>
          <small>{success ? '暗线已记录' : linking ? '等待实际验证结果' : `${connected.length} 条证据已接入`}</small>
        </EvidenceConstellation>
        <aside className="association-inspector" aria-label={source ? '证据全文' : '推理记录'}>
          {source ? <article className="association-reading">
            <span className="deduction-eyebrow">SOURCE / {SITE_LABELS[source.site_type] || '记录'}</span>
            <h3>{source.title}</h3><p>{source.description}</p>
            <button type="button" className="association-text-button" onClick={() => setFocused(null)}>收起证据 · 查看推理记录</button>
          </article> : <div aria-live="polite" aria-atomic="true" aria-busy={linking}>
            {success && scene.clue ? <article className="deduction-result association-result">
              <span className="deduction-result-level">{clueLevel(scene.clue)} / 已解锁</span>
              <h3>{scene.clue.title}</h3><p>{scene.clue.description}</p>
              {scene.insight && <div className="deduction-insight"><span>关联依据{relationLabel ? ` · ${relationLabel}` : ''}</span><p>{scene.insight}</p></div>}
              {!scene.relation && <p className="association-legacy-note">此案卷仅验证证据组合，未对关系类型作出判定。</p>}
            </article> : <article className="association-reading">
              <span className="deduction-eyebrow">{linking ? 'VERIFYING' : scene.status === 'preparing' ? 'YOUR HYPOTHESIS' : 'RECONSIDER'}</span>
              <h3>{linking ? '等待证据交汇' : scene.status === 'preparing' ? '它们为什么有关？' : scene.status === 'error' ? '暂未取得结果' : '尚缺一环'}</h3>
              <p>{scene.message || (linking ? '正在核对这一组合和你提出的关系。' : '先看记录，再作判断。相同的人名未必指向同一件事，冲突的说法也可能留下真正的联系。')}</p>
              {scene.status === 'preparing' && <div className="association-reading-tip">查阅纸页 → 牵线接入 → 选择关系<br />每个判断都可能成为下一层的证据。</div>}
            </article>}
          </div>}
          {source && success && <button type="button" className="association-text-button" onClick={() => setFocused(null)}>新的判断已记录，查看结论 →</button>}
        </aside>
      </div>
      {!success && <fieldset className="association-relations" disabled={linking}>
        <legend>提出你的关系判断</legend>
        {RELATIONS.map(item => <label key={item.id} className={relation === item.id ? 'is-selected' : ''}>
          <input type="radio" name="deduction-relation" value={item.id} aria-label={item.label} checked={relation === item.id}
            onChange={() => { setRelation(item.id); setFocused(null) }} />
          <span className="association-relation-mark" aria-hidden="true">{item.mark}</span>
          <span><strong>{item.label}</strong><small>{item.hint}</small></span>
        </label>)}
      </fieldset>}
      <footer className="association-footer">
        <p>{success ? '判断已保存到推理板，可以继续参与下一层联想。' : linking ? '返回推理板后，验证结果仍会保留。' : !ready ? '把所选证据接入中央，再选择它们的关系。' : '验证你的判断；未成立时可保留证据，重新思考。'}</p>
        <div>
          {!success && <button type="button" className="association-text-button" onClick={onClose}>{linking ? '返回推理板' : '调整组合'}</button>}
          {success ? <button ref={continueRef} type="button" className="deduction-continue" onClick={onClose}>{scene.replay ? '返回推理板' : '继续推理'}<Icons.arrowLeft size={14} /></button>
            : <button type="button" className="deduction-continue" disabled={!ready || linking} onClick={() => { if (relation) { setFocused(null); void onVerify(relation) } }}>{linking ? '正在验证…' : '验证关联'}<Icons.link size={14} /></button>}
        </div>
      </footer>
    </div>
  </dialog>
}
