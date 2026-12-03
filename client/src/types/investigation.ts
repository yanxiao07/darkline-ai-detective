/**
 * 调查进度相关 TypeScript 类型定义
 * =================================
 *
 * 管理玩家调查的完整生命周期：
 * - 调查阶段切换 (briefing → exploration → theory → case_closed)
 * - 线索发现追踪
 * - 推理历史
 * - 笔记系统
 * - 推理评分与自动结案
 */

import type { SiteType } from './case'

/** 调查阶段 */
export type InvestigationPhase =
  | 'briefing'         // 查看案件简报
  | 'exploration'      // 浏览虚拟网站收集线索
  | 'analysis'         // 分析线索关联
  | 'theory_building'  // 构建推理假设
  | 'case_closed';     // 案件已关闭（不可再调查）

// ── 笔记 ──

/** 玩家笔记 */
export interface PlayerNote {
  id: string;
  title: string;
  content: string;
  linked_clue_ids: string[];       // 关联的线索
  linked_character_ids: string[];  // 关联的人物
  created_at: string;
  updated_at: string;
}

// ── 推理 ──

/** 推理假设 */
export interface Theory {
  id?: string;
  content: string;           // 玩家推理文本
  ai_evaluation: string | null; // AI 评估反馈
  score: number | null;      // AI 评分 0-10
  case_solved?: boolean;
  autoSolved?: boolean;
  submitted_at?: string;
  verdict_mode?: 'local' | 'model' | null;
  suspect_id?: string | null;
  claim_evidence?: Record<string, string[]> | null;
  claim_feedback?: Array<{ id: string; title: string; satisfied: boolean; matched_sets?: string[][] | null }>;
}

export interface VerdictSubmission {
  suspect_id: string;
  claim_evidence: Record<string, string[]>;
}

// ── 调查进度 ──

/** 完整调查进度 */
export interface InvestigationProgress {
  id: string;
  case_id: string;
  phase: InvestigationPhase;
  discovered_clue_ids: string[];
  visited_sites: string[];      // 已访问的网站类型列表
  open_site_types: SiteType[];
  active_site_type: SiteType | null;
  search_history: string[];
  notes: PlayerNote[];
  theories: Theory[];
  hint_count: number;
  hints_used: string[];
  board_clues: Array<{ clueId: string; x: number; y: number }>;
  board_connections: Array<{ id: string; from: string; to: string; label?: string }>;
  reasoning_deadline: number | null;
  elapsed_seconds: number;
  started_at: string;
  completed_at: string | null;
  outcome: { solved: boolean; score: number; auto_solved?: boolean } | null;
}

/** 历史列表项（轻量版） */
export interface InvestigationListItem {
  id: string;
  case_id: string;
  case_title: string;
  phase: InvestigationPhase;
  discovered_count: number;
  total_clues: number;
  started_at: string;
  completed_at: string | null;
  elapsed_seconds: number;
  solved: boolean | null;
  score: number | null;
}
