import { useEffect, useRef, useState } from 'react'
import { useInvestigationStore } from '../stores/investigationStore'
import { useTutorialStore } from '../stores/tutorialStore'
import { playUiSound } from '../services/audioManager'
import type { Clue, Deduction } from '../types'

export type DeductionScene = {
  sources: Clue[]
  status: 'linking' | 'success' | 'miss' | 'error'
  clue?: Clue
  insight?: string
  message?: string
  replay?: boolean
}

function playDeductionSound(kind: 'connect' | 'success') {
  try { playUiSound(kind) } catch { /* Audio availability must not interrupt evidence processing. */ }
}

export function useDeduction() {
  const [selection, setSelection] = useState<string[]>([])
  const [scene, setScene] = useState<DeductionScene | null>(null)
  const [busy, setBusy] = useState(false)
  const [feedback, setFeedback] = useState('')
  const inFlight = useRef(false)
  const mounted = useRef(true)
  const sceneVersion = useRef(0)

  useEffect(() => {
    mounted.current = true
    return () => { mounted.current = false }
  }, [])

  const toggle = (clueId: string) => {
    if (inFlight.current) return
    setFeedback('')
    setSelection(current => current.includes(clueId)
      ? current.filter(id => id !== clueId)
      : current.length < 3 ? [...current, clueId] : current)
  }

  const clear = () => {
    if (inFlight.current) return
    setSelection([])
    setFeedback('')
  }

  const closeScene = () => { sceneVersion.current++; setScene(null) }

  const run = async () => {
    const store = useInvestigationStore.getState()
    if (inFlight.current || !store.investigationId || store.phase === 'case_closed' || selection.length < 2) return
    const sources = selection.flatMap(id => {
      const clue = store.caseData?.clues.find(item => item.id === id && store.discoveredClueIds.includes(id))
      return clue ? [clue] : []
    })
    if (sources.length !== selection.length) return
    const version = ++sceneVersion.current
    inFlight.current = true
    setBusy(true)
    setFeedback('')
    setScene({ sources, status: 'linking' })
    playDeductionSound('connect')
    try {
      const result = await store.deduceClues(selection)
      if (!mounted.current || !result) return
      if (result.hit) {
        if (sceneVersion.current === version) setScene({ sources, status: 'success', clue: result.clue, insight: result.insight })
        setSelection([])
        setFeedback(`已解锁「${result.clue.title}」，可以参与下一层联想。`)
        playDeductionSound('success')
        const tutorial = useTutorialStore.getState()
        tutorial.checkAutoComplete('deduction_unlocked', () =>
          (tutorial.currentStep === 6 && result.deduction_id === 'tut_deduction_01')
          || (tutorial.currentStep === 7 && result.deduction_id === 'tut_deduction_02'))
      } else {
        const knownChain = result.already_discovered
          ? store.caseData?.deductions?.find(chain => chain.id === result.deduction_id) : undefined
        const knownClue = knownChain && store.caseData?.clues.find(clue => clue.id === knownChain.result_clue_id)
        if (sceneVersion.current === version) {
          setScene(knownChain && knownClue
            ? { sources, status: 'success', clue: knownClue, insight: knownChain.insight, replay: true }
            : { sources, status: 'miss', message: result.message })
        }
        setFeedback(result.message)
      }
    } catch {
      if (!mounted.current) return
      const message = '未能取得推理结果，所选线索已保留，请稍后重试。'
      if (sceneVersion.current === version) setScene({ sources, status: 'error', message })
      setFeedback(message)
    } finally {
      inFlight.current = false
      if (mounted.current) setBusy(false)
    }
  }

  const replay = (chain: Deduction) => {
    if (inFlight.current) return
    const store = useInvestigationStore.getState()
    const clue = store.caseData?.clues.find(item => item.id === chain.result_clue_id)
    if (!clue || !store.discoveredClueIds.includes(clue.id)) return
    sceneVersion.current++
    setScene({
      sources: chain.requires.flatMap(id => {
        const source = store.caseData?.clues.find(item => item.id === id && store.discoveredClueIds.includes(id))
        return source ? [source] : []
      }),
      status: 'success', clue, insight: chain.insight, replay: true,
    })
  }

  return { selection, scene, busy, feedback, toggle, clear, run, replay, closeScene }
}
