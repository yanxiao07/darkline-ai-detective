/**
 * API 客户端 — 封装所有后端请求
 * ===============================
 *
 * 基于浏览器原生 fetch API 的轻量 HTTP 客户端。
 * 集中管理所有后端端点，返回类型安全的 TypeScript 对象。
 *
 * 约定：
 * - 所有端点以 /api 为前缀（Vite 开发服务器代理到 localhost:8000）
 * - 请求和响应均为 JSON 格式
 * - 非 2xx 响应抛出 Error
 *
 * 技术选择：使用原生 fetch 而非 axios — 减少依赖，现代浏览器完全支持。
 */
import type { Case, CaseListItem, ConversationHistory, ConversationResult, DeductionRelation, DeductionResult, QuestioningResult, SiteContent, InvestigationProgress, InvestigationListItem, Theory, VerdictSubmission } from '../types';

type ImageGenerationState = NonNullable<Case['image_generation']>;

const BASE = '/api';  // Vite 代理到后端

function apiErrorText(raw: string, status: number): string {
  const fallback = `请求失败（${status}）`;
  try {
    const payload: unknown = JSON.parse(raw);
    const detail = payload && typeof payload === 'object' && 'detail' in payload ? payload.detail : payload;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail.map((item: unknown) => item && typeof item === 'object' && 'msg' in item && typeof item.msg === 'string' ? item.msg : '')
        .filter(Boolean).join('；') || fallback;
    }
    if (detail && typeof detail === 'object' && 'message' in detail && typeof detail.message === 'string') {
      if ('run_id' in detail && typeof detail.run_id === 'string') {
        const sourceFailure = 'failed_step' in detail && detail.failed_step === 'timeline_sources';
        const validationFailure = 'stage' in detail && detail.stage === 'validating';
        const code = 'failure_code' in detail ? detail.failure_code : null;
        const transportReason = code === 'model_request_timeout' ? '等待模型响应超时，本次未发布案件。'
          : code === 'skeleton_output_incomplete' ? '模型返回的案件骨架被截断，本次未发布案件。' : null;
        const formatReason = code === 'clue_output_incomplete' ? '线索草稿的 JSON 不完整'
          : code === 'clue_output_format' ? '线索草稿格式不符合约定' : null;
        const reason = transportReason ?? (validationFailure
          ? `${formatReason || (sourceFailure ? '时间来源校验未通过' : '案件资料未通过完整性校验')}，本次未发布案件。`
          : '案件生成暂未完成，请检查服务后重试。');
        return `${reason} 诊断编号：${detail.run_id.slice(0, 64)}`;
      }
      return detail.message;
    }
    return fallback;
  } catch { return raw.slice(0, 500) || fallback; }
}

/**
 * 通用请求封装
 * @param url    API 路径（不含 /api 前缀）
 * @param options fetch 选项
 * @returns 解析后的 JSON 响应
 */
export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options?.headers },
  });
  if (!res.ok) {
    const err = await res.text();
    throw new ApiError(res.status, apiErrorText(err, res.status));
  }
  return res.json();
}

export interface GenerationStatus {
  status: 'running' | 'completed' | 'failed' | 'cancelled'
  writer_active: boolean
  resumable: boolean
  completed_stages: string[]
  step: string | null
  case_id: string | null
  usage: { known_total_tokens: number; unknown_usage_calls: number }
}

export const api = {
  conversations: (invId: string) => request<{ conversations: import('../types').ConversationSummary[] }>(
    `/investigations/${invId}/conversations`),
  conversation: (invId: string, characterId: string, before?: number) => request<ConversationHistory>(
    `/investigations/${invId}/conversations/${characterId}${before ? `?before=${before}` : ''}`),
  sendCharacterMessage: (invId: string, characterId: string, data: { request_id: string; message: string; clue_ids: string[] }) =>
    request<ConversationResult>(`/investigations/${invId}/conversations/${characterId}`, { method: 'POST', body: JSON.stringify(data) }),
  // ══════════════════════════════
  // 案件管理 (Case CRUD)
  // ══════════════════════════════

  /** 大厅：列出所有案件 */
  listCases: () => request<{ cases: CaseListItem[] }>('/cases'),

  /** 大厅：生成新案件（调用 AI 流水线） */
  generationStatus: (id: string) => request<GenerationStatus>(`/cases/generation-runs/${id}`),
  resumeGeneration: (id: string) => request<{ case_id: string }>(`/cases/generation-runs/${id}/resume`, { method: "POST" }),
  generateCase: (difficulty: string, crimeType?: string, runId?: string) =>
    request<{
      case_id: string; title: string; difficulty: string;
      crime_type: string; clue_count: number; briefing: string;
    }>('/cases', {
      method: 'POST',
      body: JSON.stringify({ difficulty, crime_type: crimeType || null, run_id: runId }),
    }),

  /** 获取当前调查可见的数据；未知分析和作者事实不会下发。 */
  getCase: (id: string, investigationId?: string | null) => request<Case>(
    `/cases/${id}${investigationId ? `?investigation_id=${encodeURIComponent(investigationId)}` : ''}`,
  ),

  retryCaseImages: (id: string) => request<{ queued: boolean; image_generation: ImageGenerationState }>(
    `/cases/${id}/images/retry`, { method: 'POST' },
  ),

  /** 删除案件 */
  deleteCase: (id: string) => request<{ success: boolean }>(`/cases/${id}`, { method: 'DELETE' }),

  /** 开始调查案件 — 创建调查记录 */
  startInvestigation: (caseId: string) =>
    request<{
      investigation_id: string; case_id: string; case_title: string;
      briefing: string; total_clues: number;
      characters: Array<{
        id: string; name: string; occupation: string;
        role_in_case: string; personality: string;
      }>;
      time_period: string; location: string;
    }>(`/cases/${caseId}/investigate`, { method: 'POST' }),

  // ══════════════════════════════
  // 调查生命周期
  // ══════════════════════════════

  getInvestigation: (id: string) => request<InvestigationProgress>(`/investigations/${id}`),
  listInvestigations: () => request<InvestigationListItem[]>('/investigations'),
  saveWorkspace: (invId: string, data: {
    open_site_types: string[];
    active_site_type: string | null;
    board_clues: Array<{ clueId: string; x: number; y: number }>;
    board_connections: Array<{ id: string; from: string; to: string; label?: string }>;
    reasoning_deadline: number | null;
    elapsed_seconds: number;
  }) => request<{ success: boolean }>(`/investigations/${invId}/workspace`, {
    method: 'PUT', body: JSON.stringify(data),
  }),

  // ══════════════════════════════
  // 线索发现
  // ══════════════════════════════

  /** 记录线索立即返回；使用案卷已有解读，不等待额外模型分析。 */
  discoverClue: (invId: string, clueId: string) =>
    request<{ clue: object; analysis: string; discovered_count: number; total_clues: number; timeline?: Case['timeline'] }>(
      `/investigations/${invId}/clues?clue_id=${encodeURIComponent(clueId)}&analyze=false`, { method: 'POST' }
    ),

  // ══════════════════════════════
  // 推理
  // ══════════════════════════════

  /** 以服务端 case_solved 裁定结案；显式规则案件不调用模型。 */
  submitTheory: (invId: string, content: string, elapsedSeconds = 0, verdict?: VerdictSubmission) =>
    request<Theory & Pick<Partial<Case>, 'timeline' | 'review'>>(
      `/investigations/${invId}/theory`,
      { method: 'POST', body: JSON.stringify({ content, elapsed_seconds: elapsedSeconds, ...verdict }) }
    ),

  // ══════════════════════════════
  // 提示系统
  // ══════════════════════════════

  /** 请求调查提示（不剧透真相） */
  requestHint: (invId: string, area?: string) =>
    request<{ hint: string; hints_used: number }>(
      `/investigations/${invId}/hint`,
      { method: 'POST', body: JSON.stringify({ area: area || null }) }
    ),

  // ══════════════════════════════
  // 虚拟网站内容
  // ══════════════════════════════

  /** 获取指定网站类型的内容（含线索状态） */
  getSiteContent: (invId: string, siteType: string) =>
    request<SiteContent>(`/sites/${invId}/${siteType}`),

  /** 在网站内搜索关键词 */
  searchSite: (invId: string, siteType: string, query: string) =>
    request<{
      results: Array<{ block: object; matching_clues: Array<{ id: string; title: string; difficulty: string }> }>;
      query: string;
    }>(`/sites/${invId}/${siteType}/search?query=${encodeURIComponent(query)}`, { method: 'POST' }),

  // ══════════════════════════════
  // AI 角色对话 & 证据分析
  // ══════════════════════════════

  /** 当前配置的线人 — 回答玩家问题 */
  assistPlayer: (invId: string, question: string) =>
    request<{ answer: string }>(
      `/investigations/${invId}/assist?question=${encodeURIComponent(question)}`,
      { method: 'POST' }
    ),

  /** 智能证据关联分析 — 分组、矛盾、连线建议 */
  analyzeConnections: (invId: string) =>
    request<{
      groups: Array<{ theme: string; clue_ids: string[]; explanation: string }>;
      contradictions: Array<{ clue_a: string; clue_b: string; description: string }>;
      suggested_connections: Array<{ from: string; to: string; reason: string }>;
      summary: string;
    }>(`/investigations/${invId}/analyze-connections`, { method: 'POST' }),

  /** 并发调查简报 — 同时运行线索解读、提示、关联分析 */
  parallelAnalysis: (invId: string) =>
    request<{
      agents: Array<{ name: string; status: string; output: unknown }>;
      summary: string;
      next_actions: string[];
      discovered_count: number;
      total_clues: number;
    }>(`/investigations/${invId}/parallel-analysis`, { method: 'POST' }),

  // ══════════════════════════════
  // 玩家笔记
  // ══════════════════════════════
  // 用户设置
  // ══════════════════════════════

  getSettings: () => request<{
    llm: {
      api_key: string;
      base_url: string;
      model: string;
      temperature: number | null;
      max_tokens: number;
      compatibility_mode: 'auto' | 'modern' | 'legacy';
      extra_body: Record<string, unknown>;
    };
    informant: { name: string; personality: string; reliability: number };
    image_llm: {
      enabled: boolean;
      api_key: string;
      base_url: string;
      model: string;
      size: string;
    };
    pexels: {
      enabled: boolean;
      api_key: string;
    };
  }>('/settings'),

  getInformant: () => request<{ name: string; personality: string; reliability: number }>('/settings/informant'),

  updateSettings: (data: object) => request<{ success: boolean }>('/settings', {
    method: 'PUT', body: JSON.stringify(data),
  }),

  testConnection: (data: object) => request<{ ok: boolean; reply?: string; error?: string }>('/settings/test', {
    method: 'POST', body: JSON.stringify(data),
  }),

  discoverModels: (connection: { base_url: string; api_key: string }) =>
    request<{ models: string[]; truncated: boolean }>('/settings/models', {
      method: 'POST', body: JSON.stringify(connection),
    }),

  listCustomTracks: () => request<{ tracks: Array<{ file: string; label: string }> }>('/audio/custom'),

  testImageConnection: (data: object) => request<{ ok: boolean; error?: string | null }>('/settings/test-image', {
    method: 'POST', body: JSON.stringify(data),
  }),

  testPexelsConnection: (data: object) => request<{ ok: boolean; error?: string | null }>('/settings/test-pexels', {
    method: 'POST', body: JSON.stringify(data),
  }),

  deduce: (invId: string, clueIds: string[], relation?: DeductionRelation) =>
    request<DeductionResult>(`/investigations/${invId}/deduce`, {
      method: 'POST', body: JSON.stringify({ clue_ids: clueIds, relation }),
    }),

  questionWitness: (invId: string, questionId: string, clueIds: string[]) =>
    request<QuestioningResult>(`/investigations/${invId}/questionings/${questionId}`, {
      method: 'POST', body: JSON.stringify({ clue_ids: clueIds }),
    }),

  // ══════════════════════════════

  getNotes: (invId: string) =>
    request<Array<{
      id: string; title: string; content: string;
      linked_clue_ids: string[]; linked_character_ids: string[];
      created_at: string; updated_at: string;
    }>>(`/investigations/${invId}/notes`),

  createNote: (invId: string, data: {
    title?: string; content?: string;
    linked_clue_ids?: string[]; linked_character_ids?: string[];
  }) => request<object>(`/investigations/${invId}/notes`, {
    method: 'POST', body: JSON.stringify(data),
  }),

  updateNote: (invId: string, noteId: string, data: object) =>
    request<object>(`/investigations/${invId}/notes/${noteId}`, {
      method: 'PUT', body: JSON.stringify(data),
    }),

  deleteNote: (invId: string, noteId: string) =>
    request<{ success: boolean }>(`/investigations/${invId}/notes/${noteId}`, {
      method: 'DELETE',
    }),
};
