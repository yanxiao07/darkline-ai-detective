/**
 * 案件相关 TypeScript 类型定义
 * ============================
 *
 * 定义案件的核心数据结构，与后端 Pydantic 模型对应。
 *
 * 关键类型层级：
 * Case → 包含 characters[], clues[], sites[], timeline[]
 * Clue → 各线索分布在不同的 SimulatedSite 中
 * SiteContent → 前端的网站内容视图（含线索发现标记）
 *
 * 注意：这些类型与 server/src/models/case.py 保持同步，
 * 但 TypeScript 版本增加了前端专用字段（如 discovered, clue_metadata）
 */

/** 犯罪类型枚举 */
export type CrimeType = 'murder' | 'theft' | 'kidnapping' | 'fraud' | 'conspiracy' | 'missing_person' | 'arson' | 'accident' | 'blackmail';

/** 案件难度等级 */
export type Difficulty = 'easy' | 'medium' | 'hard';

/** 虚拟网站类型 */
export type SiteType = 'email' | 'chat' | 'social' | 'news' | 'police_db' | 'bank' | 'map' | 'generic';

/** 角色在案件中的身份 */
export type CharacterRole = 'victim' | 'suspect' | 'witness' | 'perpetrator' | 'bystander';

// ── 人物相关 ──

/** 人物之间的关系边 */
export interface CharacterRelationship {
  target_character_id: string;
  relationship_type: string;    // 如 "同事"、"夫妻"、"债务关系"
  description: string;
  known_to_player: boolean;     // 是否一开始就公开
}

/** 案件人物 */
export interface Character {
  id: string;
  name: string;
  age: number;
  occupation: string;
  role_in_case: CharacterRole;  // 注意：真凶在前端显示为 "suspect"
  personality: string;
  // Author backgrounds, secrets, alibis and image prompts stay on the server.
  portrait_url?: string;
  can_chat?: boolean;
  chat_unavailable_reason?: string;
}

export interface ConversationSummary {
  character_id: string;
  last_message: string;
  updated_at: string;
}

// ── 时间线 ──

/** 时间线事件 */
export interface TimelineEvent {
  id: string;
  timestamp: string;
  description: string;
  confirmed: boolean;            // 已确认的事件或设备原始读数
  source_clue_id: string | null; // 需要先发现该线索才能看到此事件
  time_kind?: 'actual' | 'device_display' | 'testimony' | 'hypothesis';
}

// ── 线索 ──

/** 线索 */
export interface Clue {
  id: string;
  site_type: SiteType;          // 线索所在的网站类型
  site_url_path: string;
  content_type: string;
  title: string;
  description: string;          // 线索文本内容
  analysis: string;             // AI 分析（发现后显示）
  tags: string[];               // 标签如 "alibi", "motive", "financial"
  connects_to_clue_ids: string[]; // 关联的其他线索 ID
  difficulty_to_find: string;   // easy/medium/hard/hidden
  prerequisite_clue_ids: string[];
  discovered: boolean;          // 前端状态：是否已被玩家发现
  /** 线索等级：1=基础线索（站点中发现），2=推理线索，3=核心线索（联想获得） */
  tier?: number;
}

const INTERNAL_CLUE_TAGS = new Set(['red_herring', 'red-herring', 'red herring', 'redherring', '红鲱鱼', '误导'])

export function playerVisibleClueTags(tags: string[]) {
  return tags.filter(tag => !INTERNAL_CLUE_TAGS.has(tag.trim().toLowerCase()))
}

/** 线索联想链：集齐 requires 的低级线索可联想出 result 高级线索 */
export type DeductionRelation = 'supports' | 'contradicts' | 'explains';

export interface Deduction {
  id: string;
  requires: string[];
  result_clue_id: string;
  insight: string;
  relation?: DeductionRelation | null;
}

export interface DeductionEvidence {
  timeline?: TimelineEvent[];
  clue: Clue;
  insight: string;
  deduction_id: string;
  requires: string[];
  remaining: number;
  total_chains: number;
  relation?: DeductionRelation | null;
}

export type DeductionResult = ({ hit: true } & DeductionEvidence) | {
  hit: false;
  message: string;
  already_discovered?: boolean;
  deduction_id?: string;
  deduction?: DeductionEvidence;
};

/** 单个文本生成阶段的服务商 token 统计。 */
export interface GenerationUsageStage {
  stage: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  duration_ms: number;
}

/** 案件文本生成的逐阶段用量。 */
export interface GenerationUsage {
  stages: GenerationUsageStage[];
  totals: Omit<GenerationUsageStage, 'stage'>;
}

/** 图片生成任务的 token 与请求统计。 */
export interface ImageGenerationUsage {
  model: string;
  requests: number;
  successful_requests: number;
  failed_requests: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  duration_ms: number;
  usage_source: 'provider' | 'estimated';
}

export interface ImageGenerationTask {
  id: string;
  kind: 'portrait' | 'scene' | 'site' | string;
  status: 'pending' | 'running' | 'completed' | 'failed' | string;
  attempts: number;
  error: string | null;
  source?: Record<string, string> | null;
  usage?: (Pick<ImageGenerationUsage, 'input_tokens' | 'output_tokens' | 'total_tokens' | 'usage_source'> & { requests: number }) | null;
  duration_ms?: number;
}

// ── 网站内容 ──

/** 网站内容块（一个邮件/一条微博/一篇新闻等） */
export interface SiteContentBlock {
  id: string;
  block_type: string;           // email_detail/chat_log/social_post/news_article/...
  title: string;
  raw_content: string;          // 纯文本内容
  rendered_html: string;        // HTML 版本（预留）
  linked_clue_ids: string[];    // 该块包含的线索 ID
  metadata: Record<string, string>; // 灵活元数据（发件人、时间、点赞数等）
}

/** 完整的虚拟网站 */
export interface SimulatedSite {
  id: string;
  site_type: SiteType;
  name: string;                 // 显示名称如 "QQ邮箱"
  url_base: string;             // URL 如 "https://mail.qq.com/"
  description: string;
  content_blocks: SiteContentBlock[];
}

// ── 案件 ──

/** 完整案件对象 */
export interface CaseReview {
  testimony: Array<{ result_clue_id: string; speaker: string; requires: string[] }>;
  refutations: Array<{
    hypothesis: string;
    explanation: string;
    sources: Array<{ clue_id: string; excerpt: string }>;
  }>;
}

export interface Case {
  id: string;
  title: string;
  crime_type: CrimeType;
  difficulty: Difficulty;
  location: string;
  time_period: string;
  briefing: string;             // 案件简报文本
  victim: string;
  characters: Character[];
  timeline: TimelineEvent[];
  clues: Clue[];
  sites: SimulatedSite[];
  scene_images?: Array<{ url: string; caption: string }>;
  deductions?: Deduction[];
  questionings?: QuestioningView[];
  review?: CaseReview;
  has_character_dialogue?: boolean;
  has_chat_testimony?: boolean;
  verdict?: { mode: 'local' | 'model'; claims: Array<{ id: string; title: string }> };
  /** 所有推理链的数量；deductions 仅包含当前调查已经解锁的链。 */
  deduction_count?: number;
  total_clues?: number;
  generation_usage?: GenerationUsage | null;
  image_generation?: {
    revision?: number;
    status: 'queued' | 'running' | 'completed' | 'completed_with_failures';
    total: number;
    completed: number;
    failed: number;
    tasks: ImageGenerationTask[];
    usage?: ImageGenerationUsage;
  };
  generated_at: string;
  status: string;
  is_tutorial?: boolean;
}

export interface QuestioningView {
  id: string;
  title: string;
  speaker: string;
  site_type: SiteType;
  statement: string;
  completed: boolean;
  response?: string;
  result_clue_id?: string;
}

export type QuestioningResult = { hit: false; message: string } | {
  hit: true; questioning_id: string; response: string; clue: Clue; timeline?: TimelineEvent[];
};

export interface ConversationTurn {
  request_id: string; character_id: string; message: string; reply: string;
  attachments: Array<{ id: string; title: string }>;
  created_at: string; clue_ids: string[];
}
export interface ConversationHistory { turns: ConversationTurn[]; before: number | null }
export interface ConversationResult { turn: ConversationTurn; unlocked_clues: Clue[]; timeline: TimelineEvent[] }

/** 大厅案件列表项（轻量版） */
export interface CaseListItem {
  id: string;
  title: string;
  crime_type: CrimeType;
  difficulty: Difficulty;
  clue_count: number;
  character_count: number;
  generated_at: string;
  status: string;
  is_tutorial?: boolean;
  /** 生成该案件消耗的 token 总数（0 表示未记录） */
  generation_tokens?: number;
  /** 是否已侦破（后端调查记录聚合） */
  solved?: boolean;
  /** 历史最高得分 */
  best_score?: number | null;
}

// ── 前端专用：网站内容视图 ──

/** API 返回的网站内容（含线索发现状态） */
export interface SiteContent {
  site_type: string;
  site_name: string;
  url_base: string;
  content_blocks: SiteContentBlock[];
  discoverable_clues: string[];      // 可通过该网站发现的所有线索 ID
  discovered_clue_ids: string[];     // 玩家已发现的线索 ID
  clue_metadata: Record<string, {
    title: string;
    difficulty: string;
    tags: string[];
  }>;
}
