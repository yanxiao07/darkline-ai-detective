import type { Clue } from '../../types'

export const CARD_WIDTH = 210
export const CARD_HEIGHT = 154

export const SITE_LABELS: Record<string, string> = {
  email: '邮箱', chat: '微信', social: '社交', news: '新闻',
  police_db: '公安档案', bank: '银行', map: '地图', generic: '记录',
}

export function clueLevel(clue: Clue) {
  return (clue.tier || 1) >= 3 ? '核心线索' : clue.tier === 2 ? '推理线索' : '基础线索'
}
