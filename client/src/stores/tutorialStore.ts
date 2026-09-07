/**
 * 新手教程状态管理
 * ================
 * 跟踪教程步骤进度，持久化到 sessionStorage。
 */
import { create } from 'zustand'

export interface TutorialStep {
  id: number
  title: string
  content: string
  highlight?: string        // CSS selector for element to highlight
  position?: 'top' | 'bottom' | 'left' | 'right'
  triggerAction?: string    // Action that triggers completion
  autoComplete?: boolean    // Auto-complete when conditions met
}

const TUTORIAL_STEPS: TutorialStep[] = [
  {
    id: 0,
    title: '欢迎来到暗线',
    content: '这是一起咖啡馆失窃案。先别急着猜谁是凶手：动机只是一种假设，真正的判断要靠时间、现场和事后记录互相验证。\n\n先读完案件简报，然后点击下方"开始调查"。',
    position: 'bottom',
    triggerAction: 'briefing_dismissed',
  },
  {
    id: 1,
    title: '探索虚拟网站',
    content: '信息被分散在不同来源里。微信能看到聊天和朋友圈，邮箱记录人物关系，公安系统记录现场，银行流水记录事后行为。\n\n从微信开始，先找一条能形成“动机”假设的记录。',
    position: 'top',
    triggerAction: 'site_opened',
  },
  {
    id: 2,
    title: '发现线索',
    content: '发现高亮内容后，打开线索详情并点击“记录线索”。记录时先问自己：这条内容是事实，还是对事实的解释？\n\n先从微信里找到一条线索。',
    position: 'bottom',
    triggerAction: 'clue_discovered',
  },
  {
    id: 3,
    title: '查看线索详情',
    content: '线索已记录。打开右侧“线索”标签页重新查看它，注意分析文字里的边界：一条记录可能支持动机，却还不能证明机会和实施行为。\n\n调查时把“已观察到的事实”和“暂时的推断”分开。',
    position: 'left',
    triggerAction: 'sidebar_clue_clicked',
  },
  {
    id: 4,
    title: '跨来源验证',
    content: '现在开始交叉验证。去微信朋友圈确认人在什么位置，再去公安系统查看现场痕迹；如果还缺少结果记录，再查银行流水。\n\n不要寻找“最像凶手的人”，而要寻找能同时解释多个事实的假设。至少记录三条线索后，前往线索墙。',
    position: 'top',
    triggerAction: 'clues_enough',
    autoComplete: true,
  },
  {
    id: 5,
    title: '把证据放上墙',
    content: '线索墙不是答案列表，而是你的工作台。把刚发现的线索贴上墙，先用普通连线表示你认为有关联，再进入“联想推理”模式尝试组合线索。',
    position: 'bottom',
    triggerAction: 'board_visited',
  },
  {
    id: 6,
    title: '第一段联想：机会',
    content: '现在挑选两条来自不同来源的线索，优先组合“人在现场”的记录和“现场留下的痕迹”。\n\n联想不是猜答案：你要找的是一个能被两条独立记录共同支持的新判断。成功后会生成一条新的推理线索。',
    position: 'bottom',
    triggerAction: 'deduction_unlocked',
  },
  {
    id: 7,
    title: '第二段联想：闭环',
    content: '第一段结论已经把时间和现场接起来了。继续把它与银行流水放在一起，检查“动机—机会—结果”是否能连成闭环。\n\n如果组合失败，说明还缺少一环；回到网站继续调查，不要靠反复试答案。',
    position: 'bottom',
    triggerAction: 'deduction_unlocked',
  },
  {
    id: 8,
    title: '写出可检验的推理',
    content: '现在点击顶部“提交推理”。用三段式写下你的判断：\n1. 谁可能实施了行为，以及依据是什么\n2. 他如何利用作案窗口\n3. 哪条事后记录支持结果\n\n把事实写清楚，评分达到 7 分后才能解锁完整时间线。',
    position: 'bottom',
    triggerAction: 'theory_submitted',
  },
  {
    id: 9,
    title: '解锁时间线',
    content: '推理通过，时间线已解锁。去侧边栏查看完整事件顺序，并对照你刚才的三段式判断：哪些是已确认事实，哪些仍然是待验证的推断？',
    position: 'left',
    triggerAction: 'timeline_viewed',
  },
]

interface TutorialStore {
  currentStep: number
  completed: number[]
  dismissed: boolean
  isActive: boolean          // Whether tutorial mode is active (only for tutorial case)

  startTutorial: () => void
  completeStep: (stepId: number) => void
  nextStep: () => void
  dismissTutorial: () => void
  checkAutoComplete: (action: string, extraCheck?: () => boolean) => void
}

export const useTutorialStore = create<TutorialStore>((set, get) => ({
  currentStep: 0,
  completed: [],
  dismissed: false,
  isActive: false,

  startTutorial: () => {
    const saved = sessionStorage.getItem('tutorial_step')
    const savedCompleted = sessionStorage.getItem('tutorial_completed')
    set({
      isActive: true,
      dismissed: false,
      currentStep: saved ? parseInt(saved) : 0,
      completed: savedCompleted ? JSON.parse(savedCompleted) : [],
    })
  },

  completeStep: (stepId: number) => {
    const { completed } = get()
    if (completed.includes(stepId)) return
    const newCompleted = [...completed, stepId]
    const nextStep = TUTORIAL_STEPS.find(s => s.id > stepId && !newCompleted.includes(s.id))
    sessionStorage.setItem('tutorial_completed', JSON.stringify(newCompleted))
    sessionStorage.setItem('tutorial_step', String(nextStep?.id ?? stepId))
    set({ completed: newCompleted, currentStep: nextStep?.id ?? stepId })
  },

  nextStep: () => {
    const { currentStep, completed } = get()
    const newCompleted = [...completed, currentStep]
    const next = TUTORIAL_STEPS.find(s => s.id > currentStep && !newCompleted.includes(s.id))
    sessionStorage.setItem('tutorial_completed', JSON.stringify(newCompleted))
    if (next) {
      sessionStorage.setItem('tutorial_step', String(next.id))
      set({ completed: newCompleted, currentStep: next.id })
    } else {
      set({ completed: newCompleted, isActive: false })
    }
  },

  dismissTutorial: () => {
    set({ dismissed: true, isActive: false })
    sessionStorage.setItem('tutorial_dismissed', '1')
  },

  checkAutoComplete: (action: string, extraCheck?: () => boolean) => {
    const { currentStep, isActive, dismissed } = get()
    if (!isActive || dismissed) return

    const step = TUTORIAL_STEPS[currentStep]
    if (!step) return

    if (step.triggerAction === action) {
      if (extraCheck && !extraCheck()) return
      get().nextStep()
    }
  },
}))

export { TUTORIAL_STEPS }
