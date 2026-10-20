import { create } from 'zustand'
import { completedLessons, emptyReading, loadTutorial, saveTutorial, type TutorialProgress, type TutorialReading } from './tutorialProgress'

export const TUTORIAL_STEPS = [
  { title: '欢迎来到暗线', content: '先读案件简报，再开始调查。动机是一种假设，判断要靠时间、现场和事后记录互相验证。' },
  { title: '探索虚拟网站', content: '从微信开始。聊天与朋友圈呈现人物说法；其他信息源提供可以交叉核对的记录。打开微信继续。' },
  { title: '发现线索', content: '在微信里打开一条聊天或朋友圈记录，阅读后点击“记录线索”。先分清内容写了什么，再判断它能说明什么。' },
  { title: '查看线索详情', content: '点击调查工具栏的“线索”展开面板，再打开一条已记录线索。阅读后可以收起面板，继续聊天。一条记录可以支持动机，却还不能独自证明作案机会。' },
  { title: '跨来源验证', content: '去微信朋友圈核对在场情况，到公安系统阅读现场勘查，再查银行流水。记录这三类事实，而不是只凑够三条线索。' },
  { title: '把证据放上墙', content: '进入顶部“线索墙”。可以整理卡片，也可以点击“联想推理”，从目录中选择两到三条已记录的证据。' },
  { title: '第一段联想：机会', content: '尝试把在场记录和现场痕迹联系起来。新的判断需要独立记录共同支持；成功后得到的推理线索也能用于后续调查。' },
  { title: '第二段联想：闭环', content: '把第一段判断与资金记录交叉核对，检查作案窗口与事后行为是否一致。失败时保留问题，回到记录里查缺少的依据。' },
  { title: '用判断追问（可选）', content: '回到微信，从“通讯录”选择与你手中记录有关、目前可联系的人，自由输入想核实的问题。需要质疑某个说法时，点击“选择证据”附上依据，再发送消息。相关的问题和证据可能让对方补充原先没说的细节；发送后会话会进入聊天列表。\n\n这是一项可选练习，可以稍后再学。' },
  { title: '提交有依据的判断', content: '点击“提交推理”，选择责任人物，为每项主张勾选已记录的证据。可以补充叙述；教程按本地举证规则裁定。未通过时按反馈继续核对，草稿会保留。' },
  { title: '查看完整时间线', content: '案件已归档。在侧栏打开“时间线”，对照完整事件顺序和自己的证据链。调查中的局部时间事实也可以随时回看。' },
]

interface TutorialStore {
  progress: TutorialProgress | null
  reading: TutorialReading
  completed: number[]
  currentStep: number
  dismissed: boolean
  expanded: boolean
  reviewStep: number | null
  syncProgress: (progress: TutorialProgress | null) => void
  recordReading: (investigationId: string | null, action: keyof TutorialReading, clueId?: string) => void
  dismissTutorial: () => void
  reopen: () => void
  setExpanded: (expanded: boolean) => void
  review: (step: number | null) => void
}

// Access inside guarded helpers: some browsers throw even when reading the property.
const storage = { getItem: (key: string) => localStorage.getItem(key), setItem: (key: string, value: string) => localStorage.setItem(key, value) }
function lessonState(progress: TutorialProgress, reading: TutorialReading) {
  const completed = completedLessons(progress, reading)
  const currentStep = TUTORIAL_STEPS.findIndex((_, id) => !completed.includes(id)
    && !(id === 8 && (reading.questionSkipped || progress.phase === 'case_closed' || progress.supportsJudgmentQuestion === false)))
  return { completed, currentStep: currentStep < 0 ? TUTORIAL_STEPS.length : currentStep }
}

export const useTutorialStore = create<TutorialStore>((set, get) => ({
  progress: null, reading: emptyReading(), completed: [], currentStep: 0, dismissed: false, expanded: false, reviewStep: null,
  syncProgress: progress => {
    if (!progress?.isTutorial) { set({ progress: null, expanded: false, reviewStep: null }); return }
    const current = get()
    const same = current.progress?.investigationId === progress.investigationId
    const memory = same ? { reading: current.reading, dismissed: current.dismissed } : loadTutorial(storage, progress.investigationId)
    if (progress.openSiteTypes.includes('chat')) memory.reading = { ...memory.reading, chatOpened: true }
    if (!same) {
      try {
        if (sessionStorage.getItem('tutorial_dismissed') === '1') memory.dismissed = true
        // Old global step numbers lack investigation identity and are not evidence.
        for (const key of ['tutorial_step', 'tutorial_completed', 'tutorial_dismissed']) sessionStorage.removeItem(key)
      } catch { /* Optional legacy preferences. */ }
    }
    set({ progress, ...memory, ...lessonState(progress, memory.reading),
      ...(!same ? { expanded: false, reviewStep: null } : {}) })
    saveTutorial(storage, progress.investigationId, memory)
  },
  recordReading: (investigationId, action, clueId) => {
    const current = get()
    const { progress } = current
    if (!progress || progress.investigationId !== investigationId) return
    if (action === 'detailRead' && (!clueId || !progress.discoveredClueIds.includes(clueId))) return
    if (action === 'archiveRead' && progress.phase !== 'case_closed') return
    const reading = { ...current.reading, [action]: true }
    set({ reading, ...lessonState(progress, reading) })
    saveTutorial(storage, progress.investigationId, { reading, dismissed: current.dismissed })
  },
  dismissTutorial: () => {
    const { progress, reading } = get()
    set({ dismissed: true, expanded: false, reviewStep: null })
    if (progress) saveTutorial(storage, progress.investigationId, { reading, dismissed: true })
  },
  reopen: () => {
    const { progress, reading } = get()
    set({ dismissed: false, expanded: true, reviewStep: null })
    if (progress) saveTutorial(storage, progress.investigationId, { reading, dismissed: false })
  },
  setExpanded: expanded => set({ expanded }),
  review: step => set({ reviewStep: step === null ? null : Math.max(0, Math.min(TUTORIAL_STEPS.length - 1, step)) }),
}))
