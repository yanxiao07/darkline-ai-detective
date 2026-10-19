/** Tutorial reading preferences are local; investigation facts remain authoritative. */
export interface TutorialProgress {
  investigationId: string
  isTutorial: boolean
  discoveredClueIds: string[]
  openSiteTypes: string[]
  phase: string
  boardClueCount: number
  supportsJudgmentQuestion?: boolean
}

export const emptyReading = () => ({ briefingRead: false, chatOpened: false, detailRead: false, boardVisited: false, archiveRead: false, questionSkipped: false })
export type TutorialReading = ReturnType<typeof emptyReading>
type TutorialMemory = { reading: TutorialReading; dismissed: boolean }

export function completedLessons(progress: TutorialProgress, reading: TutorialReading): number[] {
  const found = new Set(progress.discoveredClueIds)
  const closed = progress.phase === 'case_closed'
  // Durable advanced work supersedes introductory lessons, without inventing questioning success.
  const first = closed || found.has('tut_clue_09') || found.has('tut_clue_10')
  const second = closed || found.has('tut_clue_10')
  const goals = [
    first || reading.briefingRead || progress.openSiteTypes.length > 0 || found.size > 0,
    first || reading.chatOpened || progress.openSiteTypes.includes('chat'),
    first || ['tut_clue_01', 'tut_clue_03', 'tut_clue_04'].some(id => found.has(id)),
    first || reading.detailRead,
    first || ['tut_clue_04', 'tut_clue_05', 'tut_clue_06'].every(id => found.has(id)),
    first || reading.boardVisited || progress.boardClueCount > 0,
    first,
    second,
    found.has('tut_clue_12'),
    closed,
    closed && reading.archiveRead,
  ]
  return goals.flatMap((done, index) => done ? [index] : [])
}

export function loadTutorial(storage: Pick<Storage, 'getItem'>, id: string): TutorialMemory {
  try {
    const value = JSON.parse(storage.getItem(`tutorial_v1_${id}`) || 'null')
    if (value?.version === 1 && typeof value.dismissed === 'boolean' && value.reading
      && Object.keys(emptyReading()).every(key => typeof value.reading[key] === 'boolean')) {
      const reading = emptyReading()
      for (const key of Object.keys(reading) as (keyof TutorialReading)[]) reading[key] = value.reading[key]
      return { reading, dismissed: value.dismissed }
    }
  } catch { /* Missing or corrupt preferences cannot block an investigation. */ }
  return { reading: emptyReading(), dismissed: false }
}

export function saveTutorial(storage: Pick<Storage, 'setItem'>, id: string, value: TutorialMemory): void {
  try { storage.setItem(`tutorial_v1_${id}`, JSON.stringify({ version: 1, ...value })) }
  catch { /* Server investigation facts still recover progress if storage is unavailable. */ }
}
