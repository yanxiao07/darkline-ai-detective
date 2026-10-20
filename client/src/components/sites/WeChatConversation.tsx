import { useEffect, useRef, useState } from 'react'
import { api } from '../../services/api'
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'
import type { Character, ConversationTurn, ConversationSummary } from '../../types'
import { clueLevel } from '../evidence/evidencePresentation'
import { Icons } from '../ui/icons'

export function WeChatConversation({ person, onBack, onActivity }: { person: Character; onBack: () => void; onActivity?: (summary: ConversationSummary) => void }) {
  const { caseData, investigationId, discoveredClueIds, phase, sendCharacterMessage } = useInvestigationStore()
  const [turns, setTurns] = useState<ConversationTurn[]>([])
  const [outgoing, setOutgoing] = useState<Omit<ConversationTurn, 'reply' | 'clue_ids'> | null>(null)
  const [before, setBefore] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [historyError, setHistoryError] = useState(false)
  const [historyAttempt, setHistoryAttempt] = useState(0)
  const [selection, setSelection] = useState<string[]>([])
  const [evidenceOpen, setEvidenceOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [busy, setBusy] = useState(false)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const pending = useRef(false)
  const alive = useRef(true)
  const retry = useRef<{ fingerprint: string; id: string } | null>(null)
  const list = useRef<HTMLDivElement>(null)
  const shouldScroll = useRef(true)
  const attachmentButton = useRef<HTMLButtonElement>(null)
  const evidenceSearch = useRef<HTMLInputElement>(null)
  const clues = caseData?.clues.filter(clue => discoveredClueIds.includes(clue.id)) || []
  const readOnly = phase === 'case_closed' || person.can_chat === false
  const displayedTurns = outgoing ? [...turns, { ...outgoing, reply: null, clue_ids: [] }] : turns
  useEffect(() => {
    alive.current = true
    let cancelled = false
    if (investigationId) api.conversation(investigationId, person.id).then(history => {
      if (cancelled) return
      shouldScroll.current = true
      setTurns(history.turns); setBefore(history.before); setHistoryError(false)
    }).catch(() => { if (!cancelled) setHistoryError(true) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true; alive.current = false }
  }, [investigationId, person.id, historyAttempt])
  useEffect(() => {
    if (shouldScroll.current && list.current) {
      list.current.scrollTop = list.current.scrollHeight
      shouldScroll.current = false
    }
  }, [turns, outgoing, busy])
  useEffect(() => { if (evidenceOpen) evidenceSearch.current?.focus({ preventScroll: true }) }, [evidenceOpen])
  const closeEvidence = () => { setEvidenceOpen(false); attachmentButton.current?.focus({ preventScroll: true }) }
  const older = async () => {
    if (!before || !investigationId || pending.current) return
    pending.current = true
    const height = list.current?.scrollHeight || 0
    try {
      const history = await api.conversation(investigationId, person.id, before)
      if (!alive.current) return
      setTurns(current => [...history.turns, ...current]); setBefore(history.before)
      requestAnimationFrame(() => { if (list.current) list.current.scrollTop += list.current.scrollHeight - height })
    } catch { if (alive.current) setError('更早的记录未能加载，请重试。') }
    finally { pending.current = false }
  }
  const send = async () => {
    if (pending.current || !draft.trim() || readOnly || loading || historyError) return
    pending.current = true; setBusy(true); setError('')
    const fingerprint = JSON.stringify([draft.trim(), [...selection].sort()])
    if (retry.current?.fingerprint !== fingerprint) retry.current = { fingerprint, id: crypto.randomUUID() }
    const payload = { request_id: retry.current.id, message: draft.trim(), clue_ids: [...selection] }
    shouldScroll.current = true
    setOutgoing(current => ({ request_id: payload.request_id, message: payload.message, character_id: person.id,
      attachments: clues.filter(clue => selection.includes(clue.id)).map(clue => ({ id: clue.id, title: clue.title })),
      created_at: current?.request_id === payload.request_id ? current.created_at : new Date().toISOString() }))
    setDraft(''); setSelection([]); setEvidenceOpen(false)
    onActivity?.({ character_id: person.id, last_message: payload.message, updated_at: new Date().toISOString() })
    try {
      const result = await sendCharacterMessage(person.id, payload)
      if (!alive.current) return
      setOutgoing(null)
      if (!result) return
      shouldScroll.current = true
      setTurns(current => current.some(turn => turn.request_id === result.turn.request_id) ? current : [...current, result.turn])
      onActivity?.({ character_id: person.id, last_message: result.turn.reply, updated_at: result.turn.created_at })
      retry.current = null
    } catch {
      if (alive.current) {
        setDraft(payload.message); setSelection(payload.clue_ids); setEvidenceOpen(evidenceOpen)
        setError('暂未收到回复，内容和证据已保留，请重试。')
        onActivity?.({ character_id: person.id, last_message: `未收到回复 · ${payload.message}`, updated_at: new Date().toISOString() })
      }
    }
    finally { pending.current = false; if (alive.current) setBusy(false) }
  }
  const avatar = <span className="wc-avatar">{person.portrait_url ? <img src={person.portrait_url} alt="" /> : person.name[0]}</span>
  return <section className="wc-conversation" aria-label={`${person.name}的调查对话`}>
    <header className="wc-conversation-header">
      <button type="button" className="wc-icon-button" aria-label="返回会话列表" onClick={onBack}><Icons.arrowLeft size={18} /></button>
      {avatar}<div><strong>{person.name}</strong><small>{busy ? '对方正在输入…' : person.occupation}</small></div>
    </header>
    <div className="wc-message-list" ref={list} aria-label="聊天消息">
      {loading ? <p className="wc-chat-notice" role="status">正在加载聊天记录…</p>
        : historyError ? <p className="wc-chat-notice" role="alert">聊天记录未能加载。<button type="button" onClick={() => { setLoading(true); setHistoryAttempt(value => value + 1) }}>重试加载</button></p>
        : <>
          {before && <button type="button" className="wc-history-button" onClick={() => { void older() }}>查看更早的消息</button>}
          {!displayedTurns.length && <p className="wc-chat-notice">{readOnly ? '暂无调查对话记录' : '你们可以开始聊天了'}</p>}
          {displayedTurns.map(turn => <div key={turn.request_id} className="wc-turn">
            <p className="wc-chat-time">{new Date(turn.created_at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}</p>
            <div className="wc-message wc-message-out"><div className="wc-bubble"><p>{turn.message}</p>
              {turn.attachments.map(item => <span className="wc-sent-evidence" key={item.id}><Icons.fileText size={14} />{item.title}</span>)}
              {turn.reply === null && !busy && <small className="wc-delivery-note" role="status">未收到回复，请重试</small>}
            </div><span className="wc-avatar wc-avatar-player">你</span></div>
            {turn.reply !== null && <div className="wc-message wc-message-in">{avatar}<div className="wc-bubble wc-reply"><p>{turn.reply}</p>
              {turn.clue_ids.length > 0 && <div className="wc-recorded" role="status"><Icons.badgeCheck size={14} /><strong>补充证词 · 已记录</strong></div>}
              {turn.clue_ids.map(id => {
                const clue = clues.find(item => item.id === id)
                return clue && <button key={id} type="button" className="wc-result-link" aria-label={`查看线索 ${clue.title}`}
                  onClick={() => useUIStore.getState().showClueDiscovery(clue, clue.analysis || '')}>{clue.title}<span aria-hidden="true">›</span></button>
              })}
            </div></div>}
          </div>)}
          {busy && <div className="wc-message wc-message-in">{avatar}<div className="wc-bubble wc-typing" role="status" aria-label="对方正在输入">对方正在输入…</div></div>}
        </>}
    </div>
    <footer className="wc-composer" aria-busy={busy}>
      {readOnly ? <p className="wc-composer-note">{person.can_chat === false ? person.chat_unavailable_reason || '目前无法联系此人。' : '调查已归档，可以回看聊天记录。'}</p> : <>
        {evidenceOpen && <section className="wc-evidence-picker" aria-label="选择举证材料" onKeyDown={event => { if (event.key === 'Escape') { event.stopPropagation(); closeEvidence() } }}>
          <header><strong>选择已记录的证据</strong><span>{selection.length}/3</span><button type="button" className="wc-icon-button" aria-label="关闭证据选择" onClick={closeEvidence}><Icons.x size={17} /></button></header>
          <label className="wc-search"><Icons.search size={14} /><input ref={evidenceSearch} aria-label="搜索举证材料" placeholder="搜索标题或原文" value={search} onChange={event => setSearch(event.target.value)} /></label>
          <fieldset disabled={busy}><legend className="sr-only">附带的证据</legend>
            {clues.filter(clue => `${clue.title} ${clue.description}`.includes(search)).map(clue => <label className="wc-evidence-option" key={clue.id}>
              <input type="checkbox" aria-label={`举证 ${clue.title}`} checked={selection.includes(clue.id)} disabled={!selection.includes(clue.id) && selection.length >= 3}
                onChange={() => setSelection(current => current.includes(clue.id) ? current.filter(id => id !== clue.id) : [...current, clue.id])} />
              <span><strong>{clue.title}</strong><small>{clueLevel(clue)}</small><p>{clue.description}</p></span>
            </label>)}
            {!clues.length && <p className="wc-empty-note">先阅读信息源并记录线索，再回来附带证据。</p>}
            {clues.length > 0 && !clues.some(clue => `${clue.title} ${clue.description}`.includes(search)) && <p className="wc-empty-note">没有匹配的证据，清空搜索可查看全部。</p>}
          </fieldset>
        </section>}
        {error && <p className="wc-feedback" role="alert">{error}</p>}
        <div className="wc-composer-toolbar"><button ref={attachmentButton} type="button" className="wc-icon-button" aria-label="选择证据" title="附带证据" disabled={busy} aria-expanded={evidenceOpen} onClick={() => setEvidenceOpen(!evidenceOpen)}><Icons.paperclip size={18} /></button><small>附带证据</small></div>
        {selection.length > 0 && <div className="wc-attachments">{clues.filter(clue => selection.includes(clue.id)).map(clue => <span key={clue.id}>{clue.title}<button type="button" disabled={busy} aria-label={`移除举证 ${clue.title}`} onClick={() => setSelection(current => current.filter(id => id !== clue.id))}>×</button></span>)}</div>}
        <textarea aria-label={`给${person.name}发消息`} placeholder="输入消息…" maxLength={2000} value={draft} disabled={busy || loading || historyError}
          onChange={event => setDraft(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void send() } }} />
        <div className="wc-composer-actions"><small>Enter 发送 · Shift+Enter 换行</small><button type="button" className="wc-send-button" disabled={busy || loading || historyError || !draft.trim()} onClick={() => { void send() }}>{busy ? '等待回复' : '发送'}</button></div>
      </>}
    </footer>
  </section>
}
