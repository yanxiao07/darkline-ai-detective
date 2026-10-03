import { test, expect } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { api } from '../../src/services/api'
import { flushWorkspace, useInvestigationStore } from '../../src/stores/investigationStore'
import type { Case, DeductionResult, QuestioningResult } from '../../src/types'

const fixture: Case = JSON.parse(readFileSync(new URL('../../../server/data/cases/tutorial_001.json', import.meta.url), 'utf8'))
const originalDiscovery = api.discoverClue
const originalDeduce = api.deduce
const originalSave = api.saveWorkspace
const originalQuestion = api.questionWitness
const success: DeductionResult = {
  hit: true, clue: fixture.clues.find(clue => clue.id === 'tut_clue_09')!,
  requires: ['tut_clue_04', 'tut_clue_05'], insight: '在场与痕迹共同支持机会判断',
  deduction_id: 'tut_deduction_01', total_chains: 2, remaining: 1,
}

test.beforeEach(() => {
  Object.defineProperty(globalThis, 'window', { value: globalThis, configurable: true })
  useInvestigationStore.setState({
    investigationId: 'inv-1', phase: 'exploration', error: null, discoveredClueIds: ['tut_clue_04', 'tut_clue_05'],
    caseData: { ...fixture, clues: fixture.clues.filter(clue => (clue.tier || 1) < 2), deductions: [] },
  })
  api.deduce = async () => success
  api.saveWorkspace = async () => ({ success: true })
})

test.afterEach(() => {
  api.discoverClue = originalDiscovery
  api.deduce = originalDeduce
  api.saveWorkspace = originalSave
  api.questionWitness = originalQuestion
  useInvestigationStore.getState().reset()
})

test('failed workspace flush reports a recoverable error', async () => {
  api.saveWorkspace = async () => { throw new Error('offline') }
  flushWorkspace()
  await expect.poll(() => useInvestigationStore.getState().error).toBe('工作区同步失败，请稍后重试。')
})

test('a late workspace failure cannot set an error on another investigation', async () => {
  let reject!: (reason: Error) => void
  api.saveWorkspace = () => new Promise((_, fail) => { reject = fail })
  const saving = flushWorkspace()
  await new Promise(resolve => setTimeout(resolve, 0))
  useInvestigationStore.setState({ investigationId: 'inv-2', error: null })
  reject(new Error('offline'))
  await saving
  expect(useInvestigationStore.getState().error).toBeNull()
})

test('deduction completion waits until its board is saved', async () => {
  let complete!: () => void
  let savedClues: string[] = []
  api.saveWorkspace = (_, data) => new Promise(resolve => {
    savedClues = data.board_clues.map(card => card.clueId)
    complete = () => resolve({ success: true })
  })
  let done = false
  const deduction = useInvestigationStore.getState().deduceClues(success.requires).then(() => { done = true })
  await expect.poll(() => savedClues.includes(success.clue.id)).toBe(true)
  expect(done).toBe(false)
  complete()
  await deduction
  expect(done).toBe(true)
})

test('workspace snapshots are saved in order when an earlier request is slow', async () => {
  let finishFirst!: () => void
  const saved: string[][] = []
  api.saveWorkspace = (_, data) => {
    saved.push(data.board_clues.map(card => card.clueId))
    return saved.length === 1 ? new Promise(resolve => { finishFirst = () => resolve({ success: true }) })
      : Promise.resolve({ success: true })
  }
  useInvestigationStore.setState({ boardClues: [{ clueId: 'tut_clue_04', x: 48, y: 112 }] })
  const first = flushWorkspace()
  await expect.poll(() => saved.length).toBe(1)
  useInvestigationStore.setState({ boardClues: [{ clueId: 'tut_clue_05', x: 48, y: 112 }] })
  const second = flushWorkspace()
  expect(saved).toEqual([['tut_clue_04']])
  finishFirst()
  await Promise.all([first, second])
  expect(saved).toEqual([['tut_clue_04'], ['tut_clue_05']])
})

test('a late ordinary discovery preserves concurrently unlocked inference', async () => {
  let complete!: (value: Awaited<ReturnType<typeof api.discoverClue>>) => void
  api.discoverClue = () => new Promise(resolve => { complete = resolve })
  const discovery = useInvestigationStore.getState().discoverClue('tut_clue_06')
  await useInvestigationStore.getState().deduceClues(success.requires)
  complete({ clue: fixture.clues.find(clue => clue.id === 'tut_clue_06')!, analysis: '', discovered_count: 4, total_clues: 10 })
  await discovery
  expect(useInvestigationStore.getState().discoveredClueIds).toEqual(expect.arrayContaining(['tut_clue_06', 'tut_clue_09']))
})

test('a late discovery cannot add evidence to another investigation', async () => {
  let complete!: (value: Awaited<ReturnType<typeof api.discoverClue>>) => void
  api.discoverClue = () => new Promise(resolve => { complete = resolve })
  const discovery = useInvestigationStore.getState().discoverClue('tut_clue_06')
  useInvestigationStore.setState({ investigationId: 'inv-2', discoveredClueIds: [] })
  complete({ clue: fixture.clues[0], analysis: '', discovered_count: 1, total_clues: 10 })
  expect(await discovery).toBeNull()
  expect(useInvestigationStore.getState().discoveredClueIds).toEqual([])
})

test('an older case refresh cannot erase a new chain', async () => {
  const older = useInvestigationStore.getState().caseData!
  await useInvestigationStore.getState().deduceClues(success.requires)
  useInvestigationStore.getState().mergeCaseData(older)
  expect(useInvestigationStore.getState().caseData?.clues.some(clue => clue.id === success.clue.id)).toBe(true)
  expect(useInvestigationStore.getState().caseData?.deductions?.[0].id).toBe(success.deduction_id)
})

test('a late deduction cannot update another investigation', async () => {
  let complete!: (value: DeductionResult) => void
  api.deduce = () => new Promise(resolve => { complete = resolve })
  const deduction = useInvestigationStore.getState().deduceClues(success.requires)
  useInvestigationStore.setState({ investigationId: 'inv-2', discoveredClueIds: [] })
  complete(success)
  expect(await deduction).toBeNull()
  expect(useInvestigationStore.getState().boardClues).toEqual([])
  expect(useInvestigationStore.getState().discoveredClueIds).toEqual([])
})

const testimony: QuestioningResult = {
  hit: true, questioning_id: 'tut_question_01', response: '补充证词',
  clue: fixture.clues.find(clue => clue.id === 'tut_clue_11')!,
}

test('an older image refresh cannot erase a completed questioning or its evidence', async () => {
  const older = useInvestigationStore.getState().caseData!
  api.questionWitness = async () => testimony
  await useInvestigationStore.getState().questionWitness('tut_question_01', success.requires)
  useInvestigationStore.getState().mergeCaseData(older)
  const state = useInvestigationStore.getState()
  expect(state.caseData?.questionings?.[0].completed).toBe(true)
  expect(state.discoveredClueIds).toContain('tut_clue_11')
  expect(state.caseData?.clues.some(clue => clue.id === 'tut_clue_11')).toBe(true)
  expect(state.boardClues.filter(card => card.clueId === 'tut_clue_11')).toHaveLength(1)
})

test('a late questioning cannot contaminate a different investigation', async () => {
  let complete!: (value: QuestioningResult) => void
  api.questionWitness = () => new Promise(resolve => { complete = resolve })
  const pending = useInvestigationStore.getState().questionWitness('tut_question_01', success.requires)
  useInvestigationStore.setState({ investigationId: 'inv-2', discoveredClueIds: [] })
  complete(testimony)
  expect(await pending).toBeNull()
  expect(useInvestigationStore.getState().discoveredClueIds).toEqual([])
  expect(useInvestigationStore.getState().boardClues).toEqual([])
})
