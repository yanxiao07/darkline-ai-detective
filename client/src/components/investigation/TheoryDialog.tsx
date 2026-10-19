import { useEffect, useRef, useState } from 'react'
import type { Case, Theory, VerdictSubmission } from '../../types'
import { useInvestigationStore } from '../../stores/investigationStore'
import { useTutorialStore } from '../../stores/tutorialStore'
import { Icons } from '../ui/icons'
import VictoryCelebration from './VictoryCelebration'

type Draft = VerdictSubmission & { content: string }
const emptyDraft: Draft = { content: '', suspect_id: '', claim_evidence: {} }
const draftKey = (id: string) => `theory_draft_${id}`

function readDraft(id: string): Draft {
  try {
    const value = JSON.parse(localStorage.getItem(draftKey(id)) || 'null')
    if (!value || typeof value.content !== 'string' || typeof value.suspect_id !== 'string') return emptyDraft
    const evidence = Object.fromEntries(Object.entries(value.claim_evidence || {}).filter(([, ids]) =>
      Array.isArray(ids) && ids.every(id => typeof id === 'string')))
    return { ...value, claim_evidence: evidence }
  } catch { return emptyDraft }
}

export default function TheoryDialog({ caseData, onClose }: { caseData: Case; onClose: () => void }) {
  const { investigationId, discoveredClueIds, submitTheory } = useInvestigationStore()
  const [draft, setDraft] = useState(() => readDraft(investigationId || ''))
  const [result, setResult] = useState<Theory | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [storageError, setStorageError] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const pending = useRef(false)
  const local = caseData.verdict?.mode === 'local'
  const clues = caseData.clues.filter(clue => discoveredClueIds.includes(clue.id))

  useEffect(() => {
    const node = dialog.current
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
    node?.showModal()
    return () => {
      node?.close()
      if (opener?.isConnected) opener.focus()
    }
  }, [])

  const updateDraft = (next: Draft) => {
    setDraft(next)
    try {
      localStorage.setItem(draftKey(investigationId || ''), JSON.stringify(next))
      setStorageError('')
    } catch { setStorageError('本机草稿保存不可用，请保留此窗口中的文字。') }
  }
  const toggleEvidence = (claimId: string, clueId: string) => {
    const selected = draft.claim_evidence[claimId] || []
    const next = selected.includes(clueId) ? selected.filter(id => id !== clueId) : [...selected, clueId]
    updateDraft({ ...draft, claim_evidence: { ...draft.claim_evidence, [claimId]: next } })
  }
  const submit = async () => {
    if (pending.current || !investigationId) return
    pending.current = true
    setSubmitting(true); setError('')
    try {
      const response = await submitTheory(draft.content, local
        ? { suspect_id: draft.suspect_id, claim_evidence: draft.claim_evidence } : undefined)
      if (!response) { setError('提交未完成，草稿已保留。请检查连接后重试。'); return }
      setResult(response)
      useTutorialStore.getState().checkAutoComplete('theory_submitted', () => response.case_solved === true)
      if (response.case_solved) {
        try { localStorage.removeItem(draftKey(investigationId)) } catch { /* Completion is already saved by the server. */ }
      }
    } finally { pending.current = false; setSubmitting(false) }
  }

  return (
    <dialog ref={dialog} className="wb-sheet inv-verdict-dialog" aria-labelledby="theory-title"
      onCancel={event => { event.preventDefault(); if (!pending.current) onClose() }}>
      <div className="wb-sheet-head">
        <div><span className="wb-eyebrow">SUBMIT THEORY</span><h2 className="wb-sheet-title" id="theory-title">提交推理</h2></div>
        <button className="wb-round" type="button" onClick={onClose} disabled={submitting} aria-label="关闭"><Icons.x size={17} /></button>
      </div>
      <div className="wb-sheet-body">
        {result?.case_solved ? (
          <VictoryCelebration score={Math.round((result.score || 0) * 10)} evaluation={result.ai_evaluation || ''} onClose={onClose} />
        ) : result ? (
          <div className="inv-verdict-result" role="status">
            <h3>推理尚未闭合</h3>
            <p>{result.ai_evaluation}</p>
            {result.claim_feedback?.map(claim => <p key={claim.id}>{claim.satisfied ? '依据成立' : '待补充依据'} · {claim.title}</p>)}
            <button type="button" className="wb-primary" onClick={() => setResult(null)}>继续补充</button>
          </div>
        ) : (
          <form onSubmit={event => { event.preventDefault(); void submit() }}>
            <p className="inv-theory-intro">{local
              ? '选择责任人物，为每项主张提供一至三条已记录的依据。同一主张可以有不同的证据路径；不必收集全部线索。本案可离线裁定。'
              : '这份案卷使用模型评估，需要配置模型连接。请结合已记录的证据写下你的推理。'}</p>
            <fieldset className="inv-verdict-fields" disabled={submitting}>
              {local && <>
                <label className="inv-verdict-label" htmlFor="theory-suspect">责任人物</label>
                <select id="theory-suspect" required value={draft.suspect_id} onChange={event => updateDraft({ ...draft, suspect_id: event.target.value })}>
                  <option value="">请选择人物</option>
                  {caseData.characters.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}
                </select>
                {caseData.verdict?.claims.map(claim => {
                  const selected = draft.claim_evidence[claim.id] || []
                  return <fieldset key={claim.id} className="inv-verdict-claim">
                    <legend>{claim.title}</legend>
                    <small>已选 {selected.length}/3</small>
                    {clues.length === 0 && <p>尚无已记录证据。返回来源页面取证后再来举证。</p>}
                    <div className="inv-verdict-evidence">
                      {clues.map(clue => <label key={clue.id}>
                        <input type="checkbox" checked={selected.includes(clue.id)}
                          disabled={!selected.includes(clue.id) && selected.length >= 3}
                          onChange={() => toggleEvidence(claim.id, clue.id)} />
                        <span>{clue.title}</span>
                      </label>)}
                    </div>
                  </fieldset>
                })}
              </>}
              <label className="inv-verdict-label" htmlFor="theory-content">推理叙述{local ? '（可选）' : ''}</label>
              <textarea id="theory-content" className="dt-theory-input" aria-label="推理叙述" rows={4}
                value={draft.content} onChange={event => updateDraft({ ...draft, content: event.target.value })}
                placeholder="说明人物、机会和结果如何由证据联系起来。" required={!local} />
            </fieldset>
            {error && <p role="alert" className="inv-verdict-error">{error}</p>}
            {storageError && <p role="alert">{storageError}</p>}
            <p className="inv-verdict-save">草稿保存在本机，可关闭后继续。提交期间请稍候。</p>
            <button className="wb-primary inv-verdict-submit" type="submit" disabled={submitting || (local ? !draft.suspect_id : !draft.content.trim())}>
              {submitting ? (local ? '正在核对依据…' : '正在评估…') : '提交推理'}
            </button>
          </form>
        )}
      </div>
    </dialog>
  )
}
