import { test, expect } from '@playwright/test'
import { completedLessons, loadTutorial, saveTutorial, emptyReading, type TutorialProgress } from '../../src/stores/tutorialProgress'
import { useTutorialStore } from '../../src/stores/tutorialStore'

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

test('store ignores stale or undiscovered reading actions and consumes legacy skip only for the bound investigation', () => {
  const descriptors = ['localStorage', 'sessionStorage'].map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)] as const)
  const local = memoryStorage(), session = memoryStorage()
  Object.defineProperty(globalThis, 'localStorage', { value: local, configurable: true })
  Object.defineProperty(globalThis, 'sessionStorage', { value: session, configurable: true })
  try {
    const guide = useTutorialStore.getState()
    guide.syncProgress(null)
    session.setItem('tutorial_dismissed', '1')
    session.setItem('tutorial_completed', '[0,1,2,3,4,5,6,7,8,9,10]')
    guide.syncProgress(initial)
    expect(useTutorialStore.getState()).toMatchObject({ dismissed: true, currentStep: 0, completed: [] })
    guide.recordReading('other', 'briefingRead')
    guide.recordReading('one', 'detailRead', 'unknown')
    guide.recordReading('one', 'archiveRead')
    expect(useTutorialStore.getState().completed).toEqual([])
    guide.recordReading('one', 'briefingRead')
    guide.syncProgress({ ...initial, openSiteTypes: ['chat'] })
    guide.syncProgress({ ...initial, investigationId: 'two' })
    expect(useTutorialStore.getState()).toMatchObject({ dismissed: false, currentStep: 0, completed: [] })
    guide.syncProgress(initial)
    expect(useTutorialStore.getState()).toMatchObject({ dismissed: true, currentStep: 2 })
    guide.reopen()
    guide.review(10)
    expect(useTutorialStore.getState()).toMatchObject({ currentStep: 2, reviewStep: 10, completed: [0, 1] })
    guide.syncProgress(null)
    guide.syncProgress(initial)
    expect(useTutorialStore.getState()).toMatchObject({ dismissed: false, currentStep: 2 })
  } finally {
    useTutorialStore.getState().syncProgress(null)
    for (const [key, descriptor] of descriptors) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor)
      else Reflect.deleteProperty(globalThis, key)
    }
  }
})

test('even a throwing storage property does not interrupt teaching or skip', () => {
  const descriptors = ['localStorage', 'sessionStorage'].map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)] as const)
  for (const [key] of descriptors) Object.defineProperty(globalThis, key, { configurable: true, get: () => { throw new Error('blocked') } })
  try {
    const guide = useTutorialStore.getState()
    guide.syncProgress(null)
    expect(() => guide.syncProgress(initial)).not.toThrow()
    expect(() => guide.recordReading('one', 'briefingRead')).not.toThrow()
    expect(() => guide.dismissTutorial()).not.toThrow()
    expect(() => guide.reopen()).not.toThrow()
    expect(useTutorialStore.getState().currentStep).toBe(1)
  } finally {
    useTutorialStore.getState().syncProgress(null)
    for (const [key, descriptor] of descriptors) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor)
      else Reflect.deleteProperty(globalThis, key)
    }
  }
})
