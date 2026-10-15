import { useRef, useState } from 'react'
import { useInvestigationStore } from '../../stores/investigationStore'
import type { QuestioningView, SiteType } from '../../types'
import { clueLevel } from '../evidence/evidencePresentation'
import '../../styles/questioning.css'

function QuestioningCard({ question }: { question: QuestioningView }) {
  const { caseData, discoveredClueIds, questionWitness, phase } = useInvestigationStore()
  const [selection, setSelection] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const pending = useRef(false)
  const clues = caseData?.clues.filter(clue => discoveredClueIds.includes(clue.id)) || []
  const submit = async () => {
    if (pending.current) return
    pending.current = true; setBusy(true); setMessage('')
    try {
      const result = await questionWitness(question.id, selection)
      if (result && !result.hit) setMessage(result.message)
    } catch { setMessage('追问未能提交，证据已保留，请重试。') }
    finally { pending.current = false; setBusy(false) }
  }
  return <section className="questioning-card" aria-label={`${question.speaker}的举证追问 · ${question.title}`}>
    <span className="questioning-kicker">证词核对 · {question.speaker}</span>
    <h3>{question.title}</h3><blockquote>{question.statement}</blockquote>
    {question.completed ? <div className="questioning-response" role="status"><strong>补充证词 · 已记录</strong><p>{question.response}</p><small>证词已加入线索与推理板。</small></div>
      : phase === 'case_closed' ? <p>该调查已归档，未获得补充证词。</p>
      : <details><summary>向{question.speaker}举证追问</summary>
        <p className="questioning-hint">哪些已发现的记录值得当面核对？选择两到三条证据。</p>
        <fieldset disabled={busy}><legend>用于追问的证据</legend>
          {clues.length === 0 && <p>先在信息源里记录线索，再来核对这段说法。</p>}
          {clues.map(clue => <label key={clue.id}><input type="checkbox" aria-label={`举证 ${clue.title}`} checked={selection.includes(clue.id)}
            disabled={!selection.includes(clue.id) && selection.length >= 3}
            onChange={() => { setMessage(''); setSelection(current => current.includes(clue.id) ? current.filter(id => id !== clue.id) : [...current, clue.id]) }} />
            <span><strong>{clue.title}</strong><small className="questioning-clue-level">{clueLevel(clue)}</small><small>{clue.description}</small></span></label>)}
        </fieldset>
        {message && <p role="alert">{message}</p>}
        <button type="button" disabled={busy || selection.length < 2} onClick={() => { void submit() }}>{busy ? '正在核对…' : '提交证据追问'}</button>
      </details>}
  </section>
}

export function QuestioningPanel({ siteType }: { siteType: SiteType }) {
  const questions = useInvestigationStore(state => state.caseData?.questionings)
  const investigationId = useInvestigationStore(state => state.investigationId)
  return <>{questions?.filter(item => item.site_type === siteType).map(item => <QuestioningCard key={`${investigationId}-${item.id}`} question={item} />)}</>
}
