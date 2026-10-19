import { test, expect } from '@playwright/test'
import { completedLessons, loadTutorial, saveTutorial, emptyReading, type TutorialProgress } from '../../src/stores/tutorialProgress'

const initial: TutorialProgress = { investigationId: 'one', isTutorial: true, discoveredClueIds: [], openSiteTypes: [], phase: 'briefing', boardClueCount: 0 }

function memoryStorage(): Storage {
  const values = new Map<string, string>()
  return { get length() { return values.size }, clear: () => values.clear(), key: i => [...values.keys()][i] ?? null,
    getItem: key => values.get(key) ?? null, removeItem: key => { values.delete(key) }, setItem: (key, value) => { values.set(key, value) } }
}

test('opening an unrelated source cannot finish the WeChat lesson', () => {
  expect(completedLessons({ ...initial, openSiteTypes: ['bank'] }, emptyReading())).toEqual([0])
  expect(completedLessons({ ...initial, openSiteTypes: ['chat'] }, emptyReading())).toEqual([0, 1])
})

test('unrelated records cannot satisfy a WeChat record or cross-source learning goal', () => {
  const progress = { ...initial, discoveredClueIds: ['tut_clue_02', 'tut_clue_07', 'tut_clue_08'] }
  expect(completedLessons(progress, emptyReading())).not.toContain(2)
  expect(completedLessons(progress, emptyReading())).not.toContain(4)
  expect(completedLessons({ ...initial, discoveredClueIds: ['tut_clue_01'] }, emptyReading())).toContain(2)
  expect(completedLessons({ ...initial, discoveredClueIds: ['tut_clue_04', 'tut_clue_05', 'tut_clue_06'] }, emptyReading())).toContain(4)
})

test('restored first and second deductions supersede earlier introductory lessons', () => {
  expect(completedLessons({ ...initial, discoveredClueIds: ['tut_clue_09'] }, emptyReading())).toEqual([0, 1, 2, 3, 4, 5, 6])
  expect(completedLessons({ ...initial, discoveredClueIds: ['tut_clue_10'] }, emptyReading())).toEqual([0, 1, 2, 3, 4, 5, 6, 7])
})

test('only the judgment-based questioning result satisfies its optional lesson', () => {
  expect(completedLessons({ ...initial, discoveredClueIds: ['tut_clue_11'] }, emptyReading())).not.toContain(8)
  expect(completedLessons({ ...initial, discoveredClueIds: ['tut_clue_12'] }, emptyReading())).toContain(8)
})

test('viewing a partial timeline cannot complete the archived review lesson', () => {
  const reading = { ...emptyReading(), archiveRead: true }
  expect(completedLessons(initial, reading)).not.toContain(10)
  expect(completedLessons({ ...initial, phase: 'case_closed' }, reading)).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 9, 10])
})

test('skip and reading metadata survive reload and remain isolated by investigation', () => {
  const storage = memoryStorage()
  saveTutorial(storage, 'one', { reading: { ...emptyReading(), boardVisited: true, questionSkipped: true }, dismissed: true })
  expect(loadTutorial(storage, 'one')).toMatchObject({ reading: { boardVisited: true, questionSkipped: true }, dismissed: true })
  expect(loadTutorial(storage, 'two')).toEqual({ reading: emptyReading(), dismissed: false })
})

test('corrupt and unsupported tutorial storage fall back without throwing', () => {
  const storage = memoryStorage()
  for (const raw of ['{', 'null', '[1,2]', '{"version":99,"dismissed":true}', '{"version":1,"reading":{"boardVisited":"yes"},"dismissed":"yes"}']) {
    storage.setItem('tutorial_v1_one', raw)
    expect(loadTutorial(storage, 'one')).toEqual({ reading: emptyReading(), dismissed: false })
  }
  const blocked = { getItem: () => { throw new Error('blocked') }, setItem: () => { throw new Error('full') } }
  expect(loadTutorial(blocked, 'one')).toEqual({ reading: emptyReading(), dismissed: false })
  expect(() => saveTutorial(blocked, 'one', { reading: emptyReading(), dismissed: false })).not.toThrow()
})
