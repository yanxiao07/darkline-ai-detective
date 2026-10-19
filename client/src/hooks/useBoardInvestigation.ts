import { useEffect, useState } from 'react'
import { flushWorkspace, useInvestigationStore, useTimerStore } from '../stores/investigationStore'

export function useBoardInvestigation(caseId: string | undefined, requestedId: string | null) {
  const activeCaseId = useInvestigationStore(state => state.caseData?.id)
  const investigationId = useInvestigationStore(state => state.investigationId)
  const phase = useInvestigationStore(state => state.phase)
  const [error, setError] = useState('')
  const ready = Boolean(caseId && activeCaseId === caseId && investigationId && (!requestedId || investigationId === requestedId))
  const savedId = requestedId || (caseId ? sessionStorage.getItem(`inv_${caseId}`) : null)

  useEffect(() => {
    if (ready || !savedId) return
    let active = true
    void useInvestigationStore.getState().loadInvestigation(savedId, caseId).then(success => {
      if (active && !success) setError('未能恢复推理板，请返回调查后重试。')
    }).catch(() => { if (active) setError('未能恢复推理板，请返回调查后重试。') })
    return () => { active = false; useInvestigationStore.getState().cancelPendingLoad() }
  }, [ready, savedId, caseId])

  useEffect(() => {
    if (!ready || phase === 'case_closed') return
    useTimerStore.getState().start(useTimerStore.getState().elapsed)
    const timer = window.setInterval(flushWorkspace, 10_000)
    return () => { window.clearInterval(timer); useTimerStore.getState().stop(); flushWorkspace() }
  }, [ready, phase])

  return { ready, error, hasInvestigation: Boolean(ready || savedId) }
}
