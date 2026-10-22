import { test, expect } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { api } from '../../src/services/api'
import { flushWorkspace, useInvestigationStore, useTimerStore } from '../../src/stores/investigationStore'
import type { Case, DeductionResult, InvestigationProgress, QuestioningResult } from '../../src/types'

const fixture: Case = JSON.parse(readFileSync(new URL('../../../server/data/cases/tutorial_001.json', import.meta.url), 'utf8'))
const originalDiscovery = api.discoverClue
const originalDeduce = api.deduce
const originalSave = api.saveWorkspace
const originalQuestion = api.questionWitness
const originalCharacterMessage = api.sendCharacterMessage
const originalStart = api.startInvestigation
const originalGetCase = api.getCase
const originalGetInvestigation = api.getInvestigation
const originalSubmitTheory = api.submitTheory
const originalHint = api.requestHint

for (const revision of [2, undefined]) test(`late media polling at revision ${revision} cannot erase newer pictures or completed progress`, () => {
  const latest = structuredClone(fixture)
  latest.image_generation = { revision: 5, status: 'completed', total: 1, completed: 1, failed: 0, tasks: [] }
  latest.characters[0].portrait_url = '/media/new-portrait.png'
  latest.scene_images = [{ url: '/media/new-scene.png', caption: '现场' }]
  latest.sites[0].content_blocks[0].metadata.image_url = '/media/new-source.png'
  useInvestigationStore.setState({ caseData: latest })
  const old = structuredClone(fixture)
  old.image_generation = { revision, status: 'running', total: 1, completed: 0, failed: 0, tasks: [] }
  useInvestigationStore.getState().mergeCaseData(old)
  const merged = useInvestigationStore.getState().caseData!
  expect(merged.image_generation?.status).toBe('completed')
  expect(merged.characters[0].portrait_url).toBe('/media/new-portrait.png')
  expect(merged.scene_images?.[0].url).toBe('/media/new-scene.png')
  expect(merged.sites[0].content_blocks[0].metadata.image_url).toBe('/media/new-source.png')
})

test('a new image retry can advance revision even when its completed count is lower', () => {
  const latest = structuredClone(fixture)
  latest.image_generation = { revision: 5, status: 'completed', total: 1, completed: 1, failed: 0, tasks: [] }
  useInvestigationStore.setState({ caseData: latest })
  const next = structuredClone(fixture)
  next.image_generation = { revision: 6, status: 'running', total: 2, completed: 0, failed: 0, tasks: [] }
  useInvestigationStore.getState().mergeCaseData(next)
  expect(useInvestigationStore.getState().caseData?.image_generation).toEqual(next.image_generation)
})
const storageDescriptors = ['sessionStorage', 'localStorage'].map(name => [name, Object.getOwnPropertyDescriptor(globalThis, name)] as const)

function memoryStorage(): Storage {
  const values = new Map<string, string>()
  return {
    get length() { return values.size },
    clear: () => values.clear(),
    getItem: key => values.get(key) ?? null,
    key: index => [...values.keys()][index] ?? null,
    removeItem: key => { values.delete(key) },
    setItem: (key, value) => { values.set(key, String(value)) },
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: Error) => void
  const promise = new Promise<T>((pass, fail) => { resolve = pass; reject = fail })
  return { promise, resolve, reject }
}

function startResponse(caseId: string, investigationId: string): Awaited<ReturnType<typeof api.startInvestigation>> {
  return {
    investigation_id: investigationId, case_id: caseId, case_title: caseId, briefing: '',
    total_clues: fixture.clues.length, characters: [], time_period: '', location: '',
  }
}

function savedInvestigation(investigationId: string, caseId: string): InvestigationProgress {
  return {
    id: investigationId, case_id: caseId, phase: 'exploration', discovered_clue_ids: [],
    visited_sites: [], open_site_types: [], active_site_type: null, search_history: [], notes: [],
    theories: [], hint_count: 0, hints_used: [], board_clues: [], board_connections: [],
    reasoning_deadline: null, elapsed_seconds: 123, started_at: '', completed_at: null, outcome: null,
  }
}
const success: DeductionResult = {
  hit: true, clue: fixture.clues.find(clue => clue.id === 'tut_clue_09')!,
  requires: ['tut_clue_04', 'tut_clue_05'], insight: '在场与痕迹共同支持机会判断',
  deduction_id: 'tut_deduction_01', total_chains: 2, remaining: 1,
}

test.beforeEach(() => {
  Object.defineProperty(globalThis, 'window', { value: globalThis, configurable: true })
  Object.defineProperty(globalThis, 'sessionStorage', { value: memoryStorage(), configurable: true })
  Object.defineProperty(globalThis, 'localStorage', { value: memoryStorage(), configurable: true })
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
  api.sendCharacterMessage = originalCharacterMessage
  api.startInvestigation = originalStart
  api.getCase = originalGetCase
  api.getInvestigation = originalGetInvestigation
  api.submitTheory = originalSubmitTheory
  api.requestHint = originalHint
  useInvestigationStore.getState().reset()
  useTimerStore.getState().reset()
  for (const [name, descriptor] of storageDescriptors) {
    if (descriptor) Object.defineProperty(globalThis, name, descriptor)
    else Reflect.deleteProperty(globalThis, name)
  }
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

test('a known deduction response restores evidence and board after an earlier response was lost', async () => {
  api.deduce = async () => ({ hit: false, already_discovered: true, deduction_id: success.deduction_id,
    message: '这个组合已有结论', deduction: success })
  for (let attempt = 0; attempt < 2; attempt++) await useInvestigationStore.getState().deduceClues(success.requires)
  const state = useInvestigationStore.getState()
  expect(state.discoveredClueIds.filter(id => id === success.clue.id)).toHaveLength(1)
  expect(state.boardClues.filter(clue => clue.clueId === success.clue.id)).toHaveLength(1)
  expect(state.caseData?.deductions?.map(chain => chain.id)).toEqual([success.deduction_id])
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

test('a late character reply cannot add evidence to another investigation', async () => {
  const delayed = deferred<Awaited<ReturnType<typeof api.sendCharacterMessage>>>()
  api.sendCharacterMessage = () => delayed.promise
  const pending = useInvestigationStore.getState().sendCharacterMessage('tut_char_03', { request_id: 'one', message: '请解释', clue_ids: success.requires })
  useInvestigationStore.setState({ investigationId: 'inv-2', discoveredClueIds: [] })
  delayed.resolve({ turn: { request_id: 'one', character_id: 'tut_char_03', message: '请解释', reply: '补充', attachments: [], created_at: '', clue_ids: ['tut_clue_11'] },
    unlocked_clues: [fixture.clues.find(clue => clue.id === 'tut_clue_11')!], timeline: [] })
  expect(await pending).toBeNull()
  expect(useInvestigationStore.getState().discoveredClueIds).toEqual([])
  expect(useInvestigationStore.getState().boardClues).toEqual([])
})

test('a slower start cannot replace the latest case or its session entry', async () => {
  const olderCase = deferred<Case>()
  api.startInvestigation = async caseId => startResponse(caseId, `inv-${caseId}`)
  api.getCase = caseId => caseId === 'case-a' ? olderCase.promise : Promise.resolve({ ...fixture, id: caseId })

  const older = useInvestigationStore.getState().startInvestigation('case-a')
  await Promise.resolve()
  const latest = useInvestigationStore.getState().startInvestigation('case-b')
  await latest
  olderCase.resolve({ ...fixture, id: 'case-a' })
  await older

  expect(useInvestigationStore.getState().investigationId).toBe('inv-case-b')
  expect(useInvestigationStore.getState().caseData?.id).toBe('case-b')
  expect(sessionStorage.getItem('inv_case-a')).toBeNull()
  expect(sessionStorage.getItem('inv_case-b')).toBe('inv-case-b')
})

test('a slower restore cannot replace the latest restored board or timer', async () => {
  const olderProgress = deferred<InvestigationProgress>()
  api.getInvestigation = id => id === 'inv-a' ? olderProgress.promise : Promise.resolve({
    ...savedInvestigation(id, 'case-b'), elapsed_seconds: 456,
    board_clues: [{ clueId: 'case-b-clue', x: 10, y: 20 }],
  })
  api.getCase = async caseId => ({ ...fixture, id: caseId })

  const older = useInvestigationStore.getState().loadInvestigation('inv-a')
  await useInvestigationStore.getState().loadInvestigation('inv-b')
  olderProgress.resolve(savedInvestigation('inv-a', 'case-a'))
  await older

  expect(useInvestigationStore.getState().investigationId).toBe('inv-b')
  expect(useInvestigationStore.getState().caseData?.id).toBe('case-b')
  expect(useInvestigationStore.getState().boardClues).toEqual([{ clueId: 'case-b-clue', x: 10, y: 20 }])
  expect(useTimerStore.getState().elapsed).toBe(456)
  expect(sessionStorage.getItem('inv_case-a')).toBeNull()
})

test('a delayed start cannot overwrite a newer restored investigation', async () => {
  const olderStart = deferred<Awaited<ReturnType<typeof api.startInvestigation>>>()
  api.startInvestigation = () => olderStart.promise
  api.getInvestigation = async id => savedInvestigation(id, 'case-b')
  api.getCase = async caseId => ({ ...fixture, id: caseId })

  const older = useInvestigationStore.getState().startInvestigation('case-a')
  await useInvestigationStore.getState().loadInvestigation('inv-b')
  olderStart.resolve(startResponse('case-a', 'inv-a'))
  await older

  expect(useInvestigationStore.getState().investigationId).toBe('inv-b')
  expect(useInvestigationStore.getState().phase).toBe('exploration')
  expect(useInvestigationStore.getState().caseData?.id).toBe('case-b')
})

test('a delayed restore cannot overwrite a newly started investigation', async () => {
  const olderProgress = deferred<InvestigationProgress>()
  api.getInvestigation = () => olderProgress.promise
  api.startInvestigation = async caseId => startResponse(caseId, 'inv-b')
  api.getCase = async caseId => ({ ...fixture, id: caseId })

  const older = useInvestigationStore.getState().loadInvestigation('inv-a')
  await useInvestigationStore.getState().startInvestigation('case-b')
  olderProgress.resolve(savedInvestigation('inv-a', 'case-a'))
  await older

  expect(useInvestigationStore.getState().investigationId).toBe('inv-b')
  expect(useInvestigationStore.getState().phase).toBe('briefing')
  expect(useInvestigationStore.getState().caseData?.id).toBe('case-b')
})

test('a theory result from the previous case cannot close or score the current case', async () => {
  const pendingTheory = deferred<Awaited<ReturnType<typeof api.submitTheory>>>()
  api.submitTheory = () => pendingTheory.promise
  const pending = useInvestigationStore.getState().submitTheory('上一案的推理')
  const currentTheory = { id: 'current-theory', content: '当前案的假设', ai_evaluation: '', score: 2 }
  useInvestigationStore.setState({
    investigationId: 'inv-b', caseData: { ...fixture, id: 'case-b' },
    phase: 'exploration', theories: [currentTheory], timelineUnlocked: false, reasoningDeadline: 12345,
  })
  pendingTheory.resolve({ id: 'old-theory', content: '上一案的推理', ai_evaluation: '结案', score: 10, case_solved: true })

  expect(await pending).toBeNull()
  expect(useInvestigationStore.getState()).toMatchObject({
    investigationId: 'inv-b', phase: 'exploration', theories: [currentTheory],
    timelineUnlocked: false, reasoningDeadline: 12345,
  })
  expect(localStorage.getItem('best_score_case-b')).toBeNull()
})

test('a failed theory from the previous case cannot replace the current error', async () => {
  const pendingTheory = deferred<Awaited<ReturnType<typeof api.submitTheory>>>()
  api.submitTheory = () => pendingTheory.promise
  const pending = useInvestigationStore.getState().submitTheory('上一案的推理')
  useInvestigationStore.setState({ investigationId: 'inv-b', error: '当前调查需要重试' })
  pendingTheory.reject(new Error('上一案的请求失败'))

  expect(await pending).toBeNull()
  expect(useInvestigationStore.getState().error).toBe('当前调查需要重试')
})

test('a failed start leaves no previous workspace attached and can be retried cleanly', async () => {
  useInvestigationStore.setState({
    boardClues: [{ clueId: 'tut_clue_04', x: 10, y: 20 }],
    boardConnections: [{ id: 'old-edge', from: 'tut_clue_04', to: 'tut_clue_05' }],
    theories: [{ content: '旧推理', ai_evaluation: '', score: 8 }],
    openSiteTypes: [fixture.sites[0].site_type], activeSiteType: fixture.sites[0].site_type,
    timelineUnlocked: true, reasoningDeadline: 12345,
  })
  useTimerStore.getState().setElapsed(789)
  api.startInvestigation = async caseId => startResponse(caseId, 'inv-b')
  api.getCase = async () => { throw new Error('新案卷加载失败') }

  await useInvestigationStore.getState().startInvestigation('case-b')
  const { caseData, ...failedState } = useInvestigationStore.getState()
  expect(failedState).toMatchObject({
    investigationId: null, loading: false, error: '新案卷加载失败',
    boardClues: [], boardConnections: [], discoveredClueIds: [], theories: [],
    openSiteTypes: [], activeSiteType: null, timelineUnlocked: false, reasoningDeadline: null,
  })
  expect(caseData?.id ?? null).toBeNull()
  expect(useTimerStore.getState().elapsed).toBe(0)
  expect(sessionStorage.getItem('inv_case-b')).toBeNull()

  api.getCase = async caseId => ({ ...fixture, id: caseId })
  await useInvestigationStore.getState().startInvestigation('case-b')
  expect(useInvestigationStore.getState()).toMatchObject({
    investigationId: 'inv-b', caseData: { id: 'case-b' }, phase: 'briefing',
    loading: false, error: null, boardClues: [], theories: [], discoveredClueIds: [],
  })
})

test('a successful theory receives the newly visible timeline without a page refresh', async () => {
  const timeline = [{ id: 'event-1', timestamp: '12:00', description: '结案后确认的事件', confirmed: true, source_clue_id: null }]
  useInvestigationStore.setState({ caseData: { ...fixture, timeline: [] } })
  api.submitTheory = async () => ({ id: 'theory-1', content: '有证据的推理', ai_evaluation: '成立', score: 8, case_solved: true, timeline })
  await useInvestigationStore.getState().submitTheory('有证据的推理')
  expect(useInvestigationStore.getState().caseData?.timeline).toEqual(timeline)
  expect(useInvestigationStore.getState().phase).toBe('case_closed')
})

test('an older image snapshot cannot erase discovered analysis or an unlocked timeline', () => {
  const older = useInvestigationStore.getState().caseData!
  const timeline = [{ id: 'closed-event', timestamp: '12:00', description: '已确认事件', confirmed: true, source_clue_id: null }]
  const known = { ...older.clues[0], analysis: '记录后得到的解读' }
  useInvestigationStore.setState({
    phase: 'case_closed', timelineUnlocked: true, discoveredClueIds: [known.id],
    caseData: { ...older, clues: [known, ...older.clues.slice(1)], timeline },
  })
  useInvestigationStore.getState().mergeCaseData({ ...older, timeline: [] })
  expect(useInvestigationStore.getState().caseData?.timeline).toEqual(timeline)
  expect(useInvestigationStore.getState().caseData?.clues.find(clue => clue.id === known.id)?.analysis).toBe(known.analysis)
})

test('leaving a loading page invalidates its response even without another investigation', async () => {
  const response = deferred<Case>()
  const reachedCaseRequest = deferred<boolean>()
  api.startInvestigation = async () => startResponse('case-a', 'inv-a')
  api.getCase = () => { reachedCaseRequest.resolve(true); return response.promise }
  const loading = useInvestigationStore.getState().startInvestigation('case-a')
  await reachedCaseRequest.promise
  useInvestigationStore.getState().cancelPendingLoad()
  response.resolve({ ...fixture, id: 'case-a' })
  expect(await loading).toBe(false)
  expect(useInvestigationStore.getState().investigationId).toBeNull()
  expect(sessionStorage.getItem('inv_case-a')).toBeNull()
})

test('recording a clue reveals its confirmed timeline event without a case refresh', async () => {
  const clue = fixture.clues.find(item => item.id === 'tut_clue_06')!
  const event: Case['timeline'][number] = {
    id: 'bank-event', timestamp: '3月13日 09:00', description: '记录中显示一笔现金存入',
    confirmed: true, source_clue_id: clue.id,
  }
  useInvestigationStore.setState({
    caseData: { ...fixture, timeline: [] }, discoveredClueIds: [], timelineUnlocked: false,
  })
  api.discoverClue = async () => ({
    clue, analysis: clue.analysis, discovered_count: 1, total_clues: fixture.clues.length, timeline: [event],
  })

  expect(await useInvestigationStore.getState().discoverClue(clue.id)).not.toBeNull()

  expect(useInvestigationStore.getState().caseData?.timeline).toEqual([event])
  expect(useInvestigationStore.getState().phase).toBe('exploration')
  expect(useInvestigationStore.getState().timelineUnlocked).toBe(false)
})

test('recording the first source moves the briefing into exploration', async () => {
  useInvestigationStore.setState({ phase: 'briefing' })
  api.discoverClue = async () => ({ clue: fixture.clues[0], analysis: '', discovered_count: 1, total_clues: 12 })
  await useInvestigationStore.getState().discoverClue(fixture.clues[0].id)
  expect(useInvestigationStore.getState().phase).toBe('exploration')
})

test('reversed ordinary discovery responses preserve both confirmed timeline events', async () => {
  const firstClue = fixture.clues.find(item => item.id === 'tut_clue_06')!
  const secondClue = fixture.clues.find(item => item.id === 'tut_clue_07')!
  const firstEvent: Case['timeline'][number] = {
    id: 'bank-event', timestamp: '3月13日 09:00', description: '银行记录中的现金存入',
    confirmed: true, source_clue_id: firstClue.id,
  }
  const secondEvent: Case['timeline'][number] = {
    id: 'news-event', timestamp: '3月13日 08:30', description: '新闻记录中的报案时间',
    confirmed: true, source_clue_id: secondClue.id,
  }
  const firstResponse = deferred<Awaited<ReturnType<typeof api.discoverClue>>>()
  const secondResponse = deferred<Awaited<ReturnType<typeof api.discoverClue>>>()
  api.discoverClue = (_, clueId) => clueId === firstClue.id ? firstResponse.promise : secondResponse.promise
  useInvestigationStore.setState({
    caseData: { ...fixture, timeline: [] }, discoveredClueIds: [], timelineUnlocked: false,
  })

  const first = useInvestigationStore.getState().discoverClue(firstClue.id)
  const second = useInvestigationStore.getState().discoverClue(secondClue.id)
  secondResponse.resolve({
    clue: secondClue, analysis: '', discovered_count: 1, total_clues: fixture.clues.length, timeline: [secondEvent],
  })
  await second
  firstResponse.resolve({
    clue: firstClue, analysis: '', discovered_count: 1, total_clues: fixture.clues.length, timeline: [firstEvent],
  })
  await first

  expect(useInvestigationStore.getState().caseData?.timeline).toEqual(expect.arrayContaining([firstEvent, secondEvent]))
  expect(useInvestigationStore.getState().caseData?.timeline).toHaveLength(2)
  expect(useInvestigationStore.getState().discoveredClueIds).toEqual(expect.arrayContaining([firstClue.id, secondClue.id]))
})

test('an older image snapshot cannot erase confirmed timeline events before the case is solved', () => {
  const older = { ...useInvestigationStore.getState().caseData!, timeline: [] }
  const event: Case['timeline'][number] = {
    id: 'bank-event', timestamp: '3月13日 09:00', description: '已经由银行记录证实的事件',
    confirmed: true, source_clue_id: 'tut_clue_06',
  }
  useInvestigationStore.setState({
    phase: 'exploration', timelineUnlocked: false, discoveredClueIds: ['tut_clue_06'],
    caseData: { ...older, timeline: [event] },
  })

  useInvestigationStore.getState().mergeCaseData(older)

  expect(useInvestigationStore.getState().caseData?.timeline).toEqual([event])
  expect(useInvestigationStore.getState().phase).toBe('exploration')
  expect(useInvestigationStore.getState().timelineUnlocked).toBe(false)
})

test('a high advisory score cannot unlock an explicitly unsuccessful verdict', async () => {
  api.submitTheory = async () => ({ id: 'unclosed', content: '判断', score: 9, ai_evaluation: '缺少依据', case_solved: false })
  await useInvestigationStore.getState().submitTheory('判断')
  expect(useInvestigationStore.getState().timelineUnlocked).toBe(false)
  expect(useInvestigationStore.getState().phase).toBe('theory_building')
})

test('an expired legacy assistance deadline never blocks a theory submission', async () => {
  useInvestigationStore.setState({ reasoningDeadline: Date.now() - 1000 })
  api.submitTheory = async () => ({ id: 'allowed', content: '判断', score: 2, ai_evaluation: '继续调查', case_solved: false })
  expect((await useInvestigationStore.getState().submitTheory('判断'))?.id).toBe('allowed')
})

test('a late hint cannot clear the error of another investigation', async () => {
  const pending = deferred<Awaited<ReturnType<typeof api.requestHint>>>()
  api.requestHint = () => pending.promise
  const response = useInvestigationStore.getState().requestHint()
  useInvestigationStore.setState({ investigationId: 'inv-2', error: '保留新调查错误' })
  pending.resolve({ hint: '旧调查建议', hints_used: 1 })
  expect(await response).toBeNull()
  expect(useInvestigationStore.getState().error).toBe('保留新调查错误')
})

test('an unavailable best-score cache cannot turn a successful verdict into a failure', async () => {
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, get: () => { throw new Error('storage blocked') } })
  api.submitTheory = async () => ({ id: 'closed', content: '判断', score: 10, ai_evaluation: '依据成立', case_solved: true })
  expect((await useInvestigationStore.getState().submitTheory('判断'))?.case_solved).toBe(true)
  expect(useInvestigationStore.getState().phase).toBe('case_closed')
})

test('a late partial timeline cannot reorder the complete archived chronology', () => {
  useInvestigationStore.setState({ phase: 'case_closed', timelineUnlocked: true, caseData: fixture })
  useInvestigationStore.getState().mergeCaseData({ ...fixture, timeline: [fixture.timeline[5]] })
  expect(useInvestigationStore.getState().caseData?.timeline).toEqual(fixture.timeline)
})
