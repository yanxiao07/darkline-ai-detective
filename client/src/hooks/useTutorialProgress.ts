import { useEffect } from 'react'
import { useInvestigationStore } from '../stores/investigationStore'
import { useTutorialStore } from '../stores/tutorialStore'

/** Both routes bind only after the requested investigation has finished loading. */
export function useTutorialProgress(ready: boolean, onBoard = false) {
  const { investigationId, caseData, discoveredClueIds, openSiteTypes, phase, boardClues } = useInvestigationStore()
  useEffect(() => {
    if (!ready) return
    const tutorial = useTutorialStore.getState()
    tutorial.syncProgress(investigationId && caseData ? {
      investigationId, isTutorial: caseData.is_tutorial === true, discoveredClueIds, openSiteTypes, phase, boardClueCount: boardClues.length,
      supportsJudgmentQuestion: caseData.has_chat_testimony ?? caseData.questionings?.some(question => question.id === 'tut_question_02') === true,
    } : null)
    if (onBoard) tutorial.recordReading(investigationId, 'boardVisited')
  }, [ready, onBoard, investigationId, caseData, discoveredClueIds, openSiteTypes, phase, boardClues])
}
