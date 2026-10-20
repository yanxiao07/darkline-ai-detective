import { useEffect, useRef, useState } from 'react'
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'
import type { QuestioningView } from '../../types'
import { clueLevel } from '../evidence/evidencePresentation'
import { Icons } from '../ui/icons'

export function WeChatConversation({ speaker, questions, onBack }: {
  speaker: string; questions: QuestioningView[]; onBack: () => void
}) {
  const [topicId, setTopicId] = useState(questions[0]?.id)
  const topic = questions.find(question => question.id === topicId) || questions[0]
  return <section className="wc-conversation" aria-label={`${speaker}的调查对话`}>
    <header className="wc-conversation-header">
      <button type="button" className="wc-icon-button" aria-label="返回会话列表" onClick={onBack}><Icons.arrowLeft size={18} /></button>
      <span className="wc-avatar">{speaker[0]}</span>
      <div><strong>{speaker}</strong><small>调查对话 · 用记录核对说法</small></div>
    </header>
    <label className="wc-topic-select">核对话题
      <select aria-label="核对话题" value={topic.id} onChange={event => setTopicId(event.target.value)}>
        {questions.map(question => <option key={question.id} value={question.id}>{question.title}</option>)}
      </select>
      <span>{questions.filter(question => question.completed).length}/{questions.length} 已核对</span>
    </label>
    <QuestionThread key={topic.id} question={topic} />
  </section>
}

function QuestionThread({ question }: { question: QuestioningView }) {
  const { caseData, discoveredClueIds, phase, questionWitness } = useInvestigationStore()
  const [selection, setSelection] = useState<string[]>([])
  const [evidenceOpen, setEvidenceOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [sentTitles, setSentTitles] = useState<string[]>([])
  const pending = useRef(false)
  const list = useRef<HTMLDivElement>(null)
  const attachmentButton = useRef<HTMLButtonElement>(null)
  const evidenceSearch = useRef<HTMLInputElement>(null)
  const clues = caseData?.clues.filter(clue => discoveredClueIds.includes(clue.id)) || []
  const resultClue = clues.find(clue => clue.id === question.result_clue_id)
  const readOnly = phase === 'case_closed'
  useEffect(() => {
    if (list.current) list.current.scrollTop = list.current.scrollHeight
  }, [question.completed, sentTitles])
  useEffect(() => {
    if (evidenceOpen) evidenceSearch.current?.focus({ preventScroll: true })
  }, [evidenceOpen])
  const closeEvidence = () => {
    setEvidenceOpen(false)
    attachmentButton.current?.focus({ preventScroll: true })
  }
  const send = async () => {
    if (pending.current || selection.length < 2 || readOnly || question.completed) return
    pending.current = true; setBusy(true); setMessage('')
    setSentTitles(clues.filter(clue => selection.includes(clue.id)).map(clue => clue.title))
    try {
      const result = await questionWitness(question.id, selection)
      if (result?.hit) setEvidenceOpen(false)
      else if (result) setMessage(result.message)
    } catch { setMessage('追问未能提交，证据已保留，请重试。') }
    finally { pending.current = false; setBusy(false) }
  }
  return <section className="wc-topic" aria-label={`${question.speaker}的举证追问 · ${question.title}`}>
    <div className="wc-message-list" ref={list}>
      <p className="wc-chat-notice">核对「{question.title}」</p>
      <div className="wc-message wc-message-in"><span className="wc-avatar">{question.speaker[0]}</span>
        <div className="wc-bubble"><small>{question.speaker}</small><p>{question.statement}</p></div>
      </div>
      {(sentTitles.length > 0 || question.completed) && <div className="wc-message wc-message-out">
        <div className="wc-bubble"><small>你 · 举证核对</small><p>关于「{question.title}」，请结合这些记录再说明一下。</p>
          {sentTitles.map(title => <span className="wc-sent-evidence" key={title}><Icons.fileText size={14} />{title}</span>)}
          {!sentTitles.length && <span className="wc-sent-evidence"><Icons.paperclip size={14} />已完成举证核对</span>}
        </div><span className="wc-avatar wc-avatar-player">你</span>
      </div>}
      {question.completed && <div className="wc-message wc-message-in">
        <span className="wc-avatar">{question.speaker[0]}</span>
        <div className="wc-bubble wc-reply" role="status"><small>{question.speaker}</small><p>{question.response}</p>
          <div className="wc-recorded"><Icons.badgeCheck size={14} /><strong>补充证词 · 已记录</strong></div>
          {resultClue && <button type="button" className="wc-result-link" aria-label={`查看线索 ${resultClue.title}`}
            onClick={() => useUIStore.getState().showClueDiscovery(resultClue, resultClue.analysis || '')}>
            {resultClue.title}<span aria-hidden="true">›</span>
          </button>}
        </div>
      </div>}
    </div>
    <footer className="wc-composer" aria-busy={busy}>
      {question.completed ? <p className="wc-composer-note"><Icons.badgeCheck size={15} />这段补充已加入线索和推理板，可切换话题继续核对。</p>
        : readOnly ? <p className="wc-composer-note">调查已归档，这段说法未获得补充回应。</p>
        : <>
          {evidenceOpen && <section className="wc-evidence-picker" aria-label="选择举证材料" onKeyDown={event => { if (event.key === 'Escape') { event.stopPropagation(); closeEvidence() } }}>
            <header><strong>选择已记录的证据</strong><span>{selection.length}/3</span>
              <button type="button" className="wc-icon-button" aria-label="关闭证据选择" onClick={closeEvidence}><Icons.x size={17} /></button></header>
            <label className="wc-search"><Icons.search size={14} /><input ref={evidenceSearch} aria-label="搜索举证材料" placeholder="搜索标题或原文" value={search} onChange={event => setSearch(event.target.value)} /></label>
            <fieldset disabled={busy}><legend className="sr-only">用于追问的证据</legend>
              {clues.filter(clue => `${clue.title} ${clue.description}`.includes(search)).map(clue => <label className="wc-evidence-option" key={clue.id}>
                <input type="checkbox" aria-label={`举证 ${clue.title}`} checked={selection.includes(clue.id)} disabled={!selection.includes(clue.id) && selection.length >= 3}
                  onChange={() => { setMessage(''); setSelection(current => current.includes(clue.id) ? current.filter(id => id !== clue.id) : [...current, clue.id]) }} />
                <span><strong>{clue.title}</strong><small>{clueLevel(clue)}</small><p>{clue.description}</p></span>
              </label>)}
              {!clues.length && <p className="wc-empty-note">先阅读信息源并记录线索，再回来举证。</p>}
              {clues.length > 0 && !clues.some(clue => `${clue.title} ${clue.description}`.includes(search)) && <p className="wc-empty-note">没有匹配的证据，清空搜索可查看全部。</p>}
            </fieldset>
          </section>}
          {message && <p className="wc-feedback" role="alert">{message}</p>}
          <div className="wc-composer-intro"><Icons.messageSquare size={16} /><span>用两到三条证据，核对这段说法</span></div>
          {selection.length > 0 && <div className="wc-attachments">{clues.filter(clue => selection.includes(clue.id)).map(clue => <span key={clue.id}>{clue.title}
            <button type="button" disabled={busy} aria-label={`移除举证 ${clue.title}`} onClick={() => setSelection(current => current.filter(id => id !== clue.id))}>×</button></span>)}</div>}
          <div className="wc-composer-actions"><button ref={attachmentButton} type="button" className="wc-attach-button" aria-label="选择证据" aria-expanded={evidenceOpen} onClick={() => setEvidenceOpen(!evidenceOpen)}><Icons.paperclip size={16} />选择证据<span>{selection.length}/3</span></button>
            <button type="button" className="wc-send-button" disabled={busy || selection.length < 2} onClick={() => { void send() }}><Icons.send size={15} />{busy ? '正在核对…' : '发送举证'}</button></div>
        </>}
    </footer>
  </section>
}
