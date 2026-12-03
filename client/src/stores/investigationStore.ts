import { create } from 'zustand'
import type { Case, Clue, ConversationResult, DeductionRelation, DeductionResult, QuestioningResult, InvestigationPhase, PlayerNote, SiteType, Theory, VerdictSubmission } from '../types'
import { api } from '../services/api'

const WORKSPACE_PERSIST_DELAY_MS = 250
export const bestScoreKey = (caseId: string) => `best_score_${caseId}`

type BoardClue = { clueId: string; x: number; y: number }
type BoardConnection = { id: string; from: string; to: string; label?: string }

function mergeTimeline(current: Case['timeline'], incoming: Case['timeline'] = []) {
  const events = new Map(incoming.map(event => [event.id, event]))
  current.forEach(event => { if (!events.has(event.id)) events.set(event.id, event) })
  return [...events.values()]
}

interface InvestigationStore {
  investigationId: string | null
  caseData: Case | null
  characters: Array<{ id: string; name: string; occupation: string; role_in_case: string; personality: string }>
  phase: InvestigationPhase
  discoveredClueIds: string[]
  totalClues: number
  openSiteTypes: SiteType[]
  activeSiteType: SiteType | null
  loading: boolean
  error: string | null
  timelineUnlocked: boolean
  theories: Theory[]
  reasoningDeadline: number | null
  boardClues: BoardClue[]
  boardConnections: BoardConnection[]
  startInvestigation: (caseId: string) => Promise<boolean>
  loadInvestigation: (invId: string, expectedCaseId?: string) => Promise<boolean>
  cancelPendingLoad: () => void
  discoverClue: (clueId: string) => Promise<{ clue: Clue; analysis: string } | null>
  deduceClues: (clueIds: string[], relation?: DeductionRelation) => Promise<DeductionResult | null>
  questionWitness: (questionId: string, clueIds: string[]) => Promise<QuestioningResult | null>
  sendCharacterMessage: (characterId: string, data: { request_id: string; message: string; clue_ids: string[] }) => Promise<ConversationResult | null>
  mergeCaseData: (caseData: Case) => void
  submitTheory: (content: string, verdict?: VerdictSubmission) => Promise<Theory | null>
  requestHint: (area?: string) => Promise<string | null>
  setActiveSite: (siteType: SiteType | null) => void
  addOpenSite: (siteType: SiteType) => void
  removeOpenSite: (siteType: SiteType) => void
  setPhase: (phase: InvestigationPhase) => void
  unlockTimeline: () => void
  setReasoningDeadline: (deadline: number | null) => void
  clearError: () => void
  addClueToBoard: (clueId: string, x: number, y: number) => void
  moveBoardClue: (clueId: string, x: number, y: number) => void
  addConnection: (from: string, to: string, label?: string) => void
  removeConnection: (id: string) => void
  reset: () => void
}

function workspacePayload(state: InvestigationStore) {
  return {
    open_site_types: state.openSiteTypes,
    active_site_type: state.activeSiteType,
    board_clues: state.boardClues,
    board_connections: state.boardConnections,
    reasoning_deadline: state.reasoningDeadline,
    elapsed_seconds: useTimerStore.getState().elapsed,
  }
}

let workspaceSaveTimer: number | null = null
let workspaceSaveQueue = Promise.resolve(true)
let investigationRequest = 0
function saveWorkspace(state: InvestigationStore) {
  const investigationId = state.investigationId
  if (!investigationId || state.phase === 'case_closed') return Promise.resolve(true)
  const payload = workspacePayload(state)
  // Keep older snapshots from arriving after newer ones and overwriting the board.
  workspaceSaveQueue = workspaceSaveQueue.then(async () => {
    await api.saveWorkspace(investigationId, payload)
    const current = useInvestigationStore.getState()
    if (current.investigationId === investigationId && current.error === '工作区同步失败，请稍后重试。') {
      useInvestigationStore.setState({ error: null })
    }
    return true
  }).catch(() => {
    if (useInvestigationStore.getState().investigationId === investigationId) {
      useInvestigationStore.setState({ error: '工作区同步失败，请稍后重试。' })
    }
    return false
  })
  return workspaceSaveQueue
}

export function flushWorkspace() {
  if (workspaceSaveTimer) window.clearTimeout(workspaceSaveTimer)
  workspaceSaveTimer = null
  return saveWorkspace(useInvestigationStore.getState())
}

function persistWorkspaceSnapshot(snapshot: InvestigationStore) {
  if (!snapshot.investigationId || snapshot.phase === 'case_closed') return
  if (workspaceSaveTimer) window.clearTimeout(workspaceSaveTimer)
  workspaceSaveTimer = window.setTimeout(() => {
    saveWorkspace(useInvestigationStore.getState())
  }, WORKSPACE_PERSIST_DELAY_MS)
}

const initialState = {
  investigationId: null,
  caseData: null,
  characters: [],
  phase: 'briefing' as InvestigationPhase,
  discoveredClueIds: [],
  totalClues: 0,
  openSiteTypes: [],
  activeSiteType: null,
  loading: false,
  error: null,
  timelineUnlocked: false,
  theories: [],
  reasoningDeadline: null,
  boardClues: [],
  boardConnections: [],
}

async function prepareInvestigation(request: number) {
  const saved = await flushWorkspace()
  if (request !== investigationRequest) return false
  if (!saved) throw new Error('切换前保存失败，原调查仍保留，请重试。')
  useTimerStore.getState().reset()
  useUIStore.getState().closeClueDiscovery()
  useInvestigationStore.setState({ ...initialState, loading: true })
  return true
}

export const useInvestigationStore = create<InvestigationStore>((set, get) => ({
  ...initialState,

  startInvestigation: async (caseId) => {
    const request = ++investigationRequest
    useTimerStore.getState().stop()
    set({ loading: true, error: null })
    try {
      if (!await prepareInvestigation(request)) return false
      const data = await api.startInvestigation(caseId)
      if (request !== investigationRequest) return false
      const caseData = await api.getCase(caseId, data.investigation_id)
      if (request !== investigationRequest) return false
      if (data.case_id !== caseId || caseData.id !== caseId) throw new Error('案卷与调查不匹配，请重试。')
      sessionStorage.setItem(`inv_${caseId}`, data.investigation_id)
      set({
        investigationId: data.investigation_id,
        caseData,
        characters: data.characters,
        phase: 'briefing',
        totalClues: data.total_clues,
        loading: false,
      })
      return true
    } catch (e: unknown) {
      if (request === investigationRequest) set({ error: (e as Error).message, loading: false })
      return false
    }
  },

  loadInvestigation: async (invId, expectedCaseId) => {
    const request = ++investigationRequest
    useTimerStore.getState().stop()
    set({ loading: true, error: null })
    try {
      if (!await prepareInvestigation(request)) return false
      const inv = await api.getInvestigation(invId)
      if (request !== investigationRequest) return false
      if (inv.id !== invId || (expectedCaseId && inv.case_id !== expectedCaseId)) throw new Error('这份调查不属于当前案卷。')
      const caseData = await api.getCase(inv.case_id, invId)
      if (request !== investigationRequest) return false
      if (caseData.id !== inv.case_id) throw new Error('案卷与调查不匹配，请重试。')
      const validSiteTypes = new Set(caseData.sites.map(site => site.site_type))
      const openSiteTypes = (inv.open_site_types || []).filter(siteType => validSiteTypes.has(siteType))
      const activeSiteType = inv.active_site_type && openSiteTypes.includes(inv.active_site_type)
        ? inv.active_site_type
        : null
      sessionStorage.setItem(`inv_${inv.case_id}`, inv.id)
      useTimerStore.getState().setElapsed(inv.elapsed_seconds || 0)
      set({
        investigationId: inv.id,
        caseData,
        characters: caseData.characters.map(character => ({
          id: character.id,
          name: character.name,
          occupation: character.occupation,
          role_in_case: character.role_in_case,
          personality: character.personality,
        })),
        phase: inv.phase,
        discoveredClueIds: inv.discovered_clue_ids,
        totalClues: caseData.total_clues ?? caseData.clues.length,
        openSiteTypes,
        activeSiteType,
        theories: inv.theories || [],
        timelineUnlocked: inv.phase === 'case_closed' && (inv.outcome?.solved
          ?? inv.theories?.some(theory => theory.case_solved ?? (theory.score || 0) >= 7) ?? false),
        boardClues: inv.board_clues || [],
        boardConnections: inv.board_connections || [],
        reasoningDeadline: inv.reasoning_deadline,
        loading: false,
      })
      return true
    } catch (e: unknown) {
      if (request === investigationRequest) set({ error: (e as Error).message, loading: false })
      return false
    }
  },

  cancelPendingLoad: () => {
    if (!get().loading) return
    investigationRequest += 1
    set({ loading: false })
  },

  discoverClue: async (clueId) => {
    const { investigationId, discoveredClueIds, phase } = get()
    if (!investigationId || discoveredClueIds.includes(clueId) || phase === 'case_closed') return null
    try {
      const data = await api.discoverClue(investigationId, clueId)
      if (get().investigationId !== investigationId || get().phase === 'case_closed') return null
      const clue = data.clue as Clue
      set(state => ({
        phase: state.phase === 'briefing' ? 'exploration' : state.phase,
        discoveredClueIds: [...new Set([...state.discoveredClueIds, clue.id])],
        caseData: state.caseData ? {
          ...state.caseData,
          clues: [...state.caseData.clues.filter(item => item.id !== clue.id), { ...clue, discovered: true }],
          total_clues: data.total_clues,
          timeline: mergeTimeline(state.caseData.timeline, data.timeline),
        } : null,
        totalClues: data.total_clues,
        error: null,
      }))
      return { clue: data.clue as Clue, analysis: data.analysis }
    } catch (e: unknown) {
      if (get().investigationId === investigationId) set({ error: (e as Error).message })
      return null
    }
  },

  deduceClues: async (clueIds, relation) => {
    const { investigationId, phase } = get()
    if (!investigationId || phase === 'case_closed') return null
    const response = await api.deduce(investigationId, clueIds, relation)
    // A response from an investigation left by the player cannot update the new one.
    if (get().investigationId !== investigationId || get().phase === 'case_closed') return null
    const result = response.hit ? response : response.already_discovered ? response.deduction : undefined
    if (!result) return response
    set(state => {
      if (!state.caseData) return state
      const clue = result.clue
      const boardClues = [...state.boardClues]
      for (const clueId of [...result.requires, clue.id]) {
        if (boardClues.some(item => item.clueId === clueId)) continue
        const count = boardClues.length
        boardClues.push({ clueId, x: 48 + (count % 3) * 236, y: 112 + Math.floor(count / 3) * 196 })
      }
      const boardConnections = [...state.boardConnections]
      for (const from of result.requires) {
        if (!boardConnections.some(edge => edge.from === from && edge.to === clue.id)) {
          boardConnections.push({ id: `${from}-${clue.id}`, from, to: clue.id, label: '推导' })
        }
      }
      const deduction = { id: result.deduction_id, requires: result.requires, result_clue_id: clue.id, insight: result.insight, relation: result.relation }
      return {
        caseData: {
          ...state.caseData,
          clues: [...state.caseData.clues.filter(item => item.id !== clue.id), clue],
          deductions: [...(state.caseData.deductions || []).filter(item => item.id !== deduction.id), deduction],
          deduction_count: result.total_chains,
          timeline: mergeTimeline(state.caseData.timeline, result.timeline),
        },
        discoveredClueIds: [...new Set([...state.discoveredClueIds, clue.id])],
        boardClues,
        boardConnections,
      }
    })
    await flushWorkspace()
    if (get().investigationId !== investigationId || get().phase === 'case_closed') return null
    return response
  },

  sendCharacterMessage: async (characterId, data) => {
    const { investigationId, phase } = get()
    if (!investigationId || phase === 'case_closed') return null
    const result = await api.sendCharacterMessage(investigationId, characterId, data)
    if (get().investigationId !== investigationId || get().phase === 'case_closed') return null
    set(state => {
      if (!state.caseData) return state
      const clues = new Map(state.caseData.clues.map(clue => [clue.id, clue]))
      result.unlocked_clues.forEach(clue => clues.set(clue.id, clue))
      const boardClues = [...state.boardClues]
      result.unlocked_clues.forEach(clue => {
        if (!boardClues.some(item => item.clueId === clue.id)) {
          const count = boardClues.length
          boardClues.push({ clueId: clue.id, x: 48 + (count % 3) * 236, y: 112 + Math.floor(count / 3) * 196 })
        }
      })
      return { caseData: { ...state.caseData, clues: [...clues.values()], timeline: mergeTimeline(state.caseData.timeline, result.timeline) },
        discoveredClueIds: [...new Set([...state.discoveredClueIds, ...result.unlocked_clues.map(clue => clue.id)])], boardClues }
    })
    if (result.unlocked_clues.length) await flushWorkspace()
    return get().investigationId === investigationId && get().phase !== 'case_closed' ? result : null
  },

  questionWitness: async (questionId, clueIds) => {
    const { investigationId, phase } = get()
    if (!investigationId || phase === 'case_closed') return null
    const result = await api.questionWitness(investigationId, questionId, clueIds)
    if (get().investigationId !== investigationId || get().phase === 'case_closed') return null
    if (!result.hit) return result
    set(state => {
      if (!state.caseData) return state
      const clue = result.clue
      const count = state.boardClues.length
      return {
        caseData: {
          ...state.caseData,
          clues: [...state.caseData.clues.filter(item => item.id !== clue.id), clue],
          questionings: state.caseData.questionings?.map(item => item.id === questionId
            ? { ...item, completed: true, response: result.response, result_clue_id: clue.id } : item),
          timeline: mergeTimeline(state.caseData.timeline, result.timeline),
        },
        discoveredClueIds: [...new Set([...state.discoveredClueIds, clue.id])],
        boardClues: state.boardClues.some(item => item.clueId === clue.id) ? state.boardClues
          : [...state.boardClues, { clueId: clue.id, x: 48 + (count % 3) * 236, y: 112 + Math.floor(count / 3) * 196 }],
      }
    })
    await flushWorkspace()
    if (get().investigationId !== investigationId || get().phase === 'case_closed') return null
    return result
  },

  mergeCaseData: (caseData) => set(state => {
    if (state.caseData?.id !== caseData.id) return state
    const currentRevision = state.caseData.image_generation?.revision
    const incomingRevision = caseData.image_generation?.revision
    if (currentRevision !== undefined && (incomingRevision === undefined || incomingRevision < currentRevision)) {
      caseData = { ...caseData, image_generation: state.caseData.image_generation,
        characters: state.caseData.characters, sites: state.caseData.sites, scene_images: state.caseData.scene_images }
    }
    // Optional image refreshes may have started before a deduction completed.
    const currentClues = state.caseData.clues.filter(clue => state.discoveredClueIds.includes(clue.id))
    const clues = new Map(caseData.clues.map(clue => [clue.id, clue]))
    currentClues.forEach(clue => clues.set(clue.id, clue))
    const deductions = new Map((caseData.deductions || []).map(chain => [chain.id, chain]))
    state.caseData.deductions?.forEach(chain => deductions.set(chain.id, chain))
    const questionings = new Map((caseData.questionings || []).map(item => [item.id, item]))
    state.caseData.questionings?.filter(item => item.completed).forEach(item => questionings.set(item.id, item))
    const timeline = state.timelineUnlocked ? state.caseData.timeline : mergeTimeline(state.caseData.timeline, caseData.timeline)
    return { caseData: { ...caseData, timeline, clues: [...clues.values()], deductions: [...deductions.values()], questionings: [...questionings.values()] } }
  }),

  submitTheory: async (content, verdict) => {
    const { investigationId, phase } = get()
    const request = investigationRequest
    if (!investigationId || phase === 'case_closed' || get().loading) return null
    try {
      const result = await api.submitTheory(investigationId, content, useTimerStore.getState().elapsed, verdict)
      if (request !== investigationRequest || get().investigationId !== investigationId || get().phase === 'case_closed') return null
      const theory = result as Theory & { case_solved?: boolean; autoSolved?: boolean }
      const solved = theory.case_solved === true
      const caseData = get().caseData
      set({
        phase: solved ? 'case_closed' : 'theory_building',
        caseData: solved && result.timeline && caseData
          ? { ...caseData, timeline: result.timeline, review: result.review } : caseData,
        theories: [...get().theories, theory],
        timelineUnlocked: solved || get().timelineUnlocked,
        reasoningDeadline: null,
        error: null,
      })
      if (solved) {
        useTimerStore.getState().stop()
        const score = Math.round((theory.score || 0) * 10)
        try {
          const key = bestScoreKey(get().caseData?.id || '')
          if (score > Number(localStorage.getItem(key) || 0)) localStorage.setItem(key, String(score))
        } catch { /* The server outcome is authoritative; local score caching is optional. */ }
      }
      return theory
    } catch (e: unknown) {
      if (request === investigationRequest && get().investigationId === investigationId) set({ error: (e as Error).message })
      return null
    }
  },

  requestHint: async (area) => {
    const { investigationId, phase } = get()
    const request = investigationRequest
    if (!investigationId || phase === 'case_closed') return null
    try {
      const data = await api.requestHint(investigationId, area)
      if (request !== investigationRequest || get().investigationId !== investigationId || get().phase === 'case_closed') return null
      set({ error: null })
      return data.hint
    } catch (e: unknown) {
      if (request === investigationRequest && get().investigationId === investigationId) set({ error: (e as Error).message })
      return null
    }
  },

  setActiveSite: (activeSiteType) => {
    const nextActiveSite = activeSiteType && get().openSiteTypes.includes(activeSiteType)
      ? activeSiteType
      : null
    set({ activeSiteType: nextActiveSite })
    persistWorkspaceSnapshot(get())
  },
  addOpenSite: (siteType) => {
    if (get().phase === 'case_closed') return
    const sites = get().openSiteTypes.includes(siteType) ? get().openSiteTypes : [...get().openSiteTypes, siteType]
    set({ openSiteTypes: sites, activeSiteType: siteType })
    persistWorkspaceSnapshot(get())
  },
  removeOpenSite: (siteType) => {
    const { openSiteTypes, activeSiteType } = get()
    const closedIndex = openSiteTypes.indexOf(siteType)
    const sites = openSiteTypes.filter(item => item !== siteType)
    const nextActiveSite = activeSiteType !== siteType
      ? (activeSiteType && sites.includes(activeSiteType) ? activeSiteType : null)
      : sites[Math.min(Math.max(closedIndex, 0), sites.length - 1)] || null
    set({ openSiteTypes: sites, activeSiteType: nextActiveSite })
    persistWorkspaceSnapshot(get())
  },
  setPhase: (phase) => set({ phase }),
  unlockTimeline: () => set({ timelineUnlocked: true }),
  setReasoningDeadline: (reasoningDeadline) => { set({ reasoningDeadline }); persistWorkspaceSnapshot(get()) },
  clearError: () => set({ error: null }),
  addClueToBoard: (clueId, x, y) => {
    if (get().boardClues.some(clue => clue.clueId === clueId)) return
    set({ boardClues: [...get().boardClues, { clueId, x, y }] })
    persistWorkspaceSnapshot(get())
  },
  moveBoardClue: (clueId, x, y) => { set({ boardClues: get().boardClues.map(clue => clue.clueId === clueId ? { ...clue, x, y } : clue) }); persistWorkspaceSnapshot(get()) },
  addConnection: (from, to, label) => { set({ boardConnections: [...get().boardConnections, { id: `${from}-${to}`, from, to, label }] }); persistWorkspaceSnapshot(get()) },
  removeConnection: (id) => { set({ boardConnections: get().boardConnections.filter(connection => connection.id !== id) }); persistWorkspaceSnapshot(get()) },
  reset: () => {
    investigationRequest += 1
    if (workspaceSaveTimer) window.clearTimeout(workspaceSaveTimer)
    workspaceSaveTimer = null
    set(initialState)
  },
}))

interface NotebookStore {
  notes: PlayerNote[]
  activeNoteId: string | null
  setNotes: (notes: PlayerNote[]) => void
  setActiveNote: (id: string | null) => void
  addNote: (note: PlayerNote) => void
  updateNote: (id: string, updates: Partial<PlayerNote>) => void
  removeNote: (id: string) => void
}

export const useNotebookStore = create<NotebookStore>((set) => ({
  notes: [],
  activeNoteId: null,
  setNotes: notes => set({ notes }),
  setActiveNote: activeNoteId => set({ activeNoteId }),
  addNote: note => set(state => ({ notes: [...state.notes, note] })),
  updateNote: (id, updates) => set(state => ({ notes: state.notes.map(note => note.id === id ? { ...note, ...updates } : note) })),
  removeNote: id => set(state => ({ notes: state.notes.filter(note => note.id !== id), activeNoteId: state.activeNoteId === id ? null : state.activeNoteId })),
}))

interface UIStore {
  sidebarOpen: boolean
  activeSidebarTab: 'clues' | 'characters' | 'timeline' | 'theories' | 'assist'
  clueDiscoveryModal: { open: boolean; clue: Clue | null; analysis: string }
  toggleSidebar: () => void
  setActiveTab: (tab: UIStore['activeSidebarTab']) => void
  showClueDiscovery: (clue: Clue, analysis: string) => void
  closeClueDiscovery: () => void
}

export const useUIStore = create<UIStore>((set) => ({
  sidebarOpen: true,
  activeSidebarTab: 'clues',
  clueDiscoveryModal: { open: false, clue: null, analysis: '' },
  toggleSidebar: () => set(state => ({ sidebarOpen: !state.sidebarOpen })),
  setActiveTab: activeSidebarTab => set({ activeSidebarTab }),
  showClueDiscovery: (clue, analysis) => set({ clueDiscoveryModal: { open: true, clue, analysis } }),
  closeClueDiscovery: () => set({ clueDiscoveryModal: { open: false, clue: null, analysis: '' } }),
}))

interface TimerStore {
  elapsed: number
  isRunning: boolean
  intervalId: number | null
  start: (initialElapsed?: number) => void
  setElapsed: (elapsed: number) => void
  stop: () => number
  reset: () => void
}

export const useTimerStore = create<TimerStore>((set, get) => ({
  elapsed: 0,
  isRunning: false,
  intervalId: null,
  start: (initialElapsed = 0) => {
    if (get().intervalId) window.clearInterval(get().intervalId as number)
    set({ elapsed: initialElapsed, isRunning: true, intervalId: window.setInterval(() => set(state => ({ elapsed: state.elapsed + 1 })), 1000) })
  },
  setElapsed: (elapsed) => {
    if (get().intervalId) window.clearInterval(get().intervalId as number)
    set({ elapsed: Math.max(0, elapsed), isRunning: false, intervalId: null })
  },
  stop: () => {
    const { intervalId, elapsed } = get()
    if (intervalId) window.clearInterval(intervalId)
    set({ isRunning: false, intervalId: null })
    return elapsed
  },
  reset: () => { get().stop(); set({ elapsed: 0 }) },
}))
