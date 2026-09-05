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
    content: '这是一起简单的咖啡馆失窃案，我会一步步教你如何调查破案。\n\n首先阅读案件简报了解基本情况，然后点击下方"开始调查"按钮。',
    position: 'bottom',
    triggerAction: 'briefing_dismissed',
  },
  {
    id: 1,
    title: '探索虚拟网站',
    content: '做得好！现在点击下方网站图标打开虚拟网站。\n\n微信 = 聊天记录 + 朋友圈（好友可见的私人动态，含定位/配图）\n邮箱 = 私人邮件\n微博 = 公开社交平台（与朋友圈不同）\n公安系统 = 现场勘查报告\n\n点击微信图标开始调查吧！',
    position: 'top',
    triggerAction: 'site_opened',
  },
  {
    id: 2,
    title: '发现线索',
    content: '在网站内容中寻找高亮的线索标签，点击它打开线索详情，然后点击“记录线索”将其加入你的发现列表。\n\n试试在微信聊天记录中找到第一条线索！',
    position: 'bottom',
    triggerAction: 'clue_discovered',
  },
  {
    id: 3,
    title: '查看线索详情',
    content: '线索已记录！现在看右侧边栏的“线索”标签页，点击你刚发现的线索，可以重新查看详细内容和 AI 分析。\n\n每条线索都有标签分类（动机、证据、时间线等）帮你理清脉络。',
    position: 'left',
    triggerAction: 'sidebar_clue_clicked',
  },
  {
    id: 4,
    title: '深入调查',
    content: '好的！现在去其他网站继续搜集线索吧。提示：\n• 邮箱里有催款邮件和人物之间的通信\n• 微信朋友圈有案发当天的动态\n• 警方系统里有现场勘查报告\n\n再找至少2条线索（共3条以上）就可以开始推理了！',
    position: 'top',
    triggerAction: 'clues_enough',
    autoComplete: true,
  },
  {
    id: 5,
    title: '提交推理',
    content: '你现在有足够的线索了！点击顶部的"提交推理"按钮，写下你认为谁是凶手、动机是什么、用了什么手法。\n\nAI会评估你的推理并给出0-10的评分。得分≥7分将解锁完整时间线！',
    position: 'bottom',
    triggerAction: 'theory_submitted',
  },
  {
    id: 6,
    title: '解锁时间线',
    content: '你的推理得分不错！现在侧边栏的"时间线"标签已经解锁。去看看吧——时间线展示了案发前后的关键事件，有些事件需要发现特定线索才会揭示。',
    position: 'left',
    triggerAction: 'timeline_viewed',
  },
  {
    id: 7,
    title: '线索墙分析',
    content: '一个强大的分析工具！点击顶部“线索墙”按钮，将线索卡片拖到墙上，通过点击两张卡片来连线，直观展示线索之间的逻辑关系。\n\n试试把相关线索连起来看看。',
    position: 'bottom',
    triggerAction: 'board_visited',
  },
  {
    id: 8,
    title: '提交推理',
    content: '你已经掌握了所有调查技能！当你对案件有了清晰的推理，提交它并等待案件评估。\n\n祝你好运，侦探！',
    position: 'bottom',
    triggerAction: 'theory_submitted',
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
