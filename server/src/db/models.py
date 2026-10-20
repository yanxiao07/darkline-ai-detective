"""
数据库 ORM 模型 — SQLAlchemy DeclarativeBase
=============================================

定义两个核心表：
1. CaseRecord:      案件元数据（标题、类型、难度等）— JSON 文件路径引用
2. InvestigationRecord: 调查进度持久化（发现线索、推理历史、结论等）

设计原则:
- SQLAlchemy 2.0 DeclarativeBase 声明式模型
- JSON 数组字段使用 Text 列存储（SQLite 无原生 JSON 列）
- 路径分离：Pydantic 模型 (src.models) 用于业务逻辑 + API；
  ORM 模型 (src.db.models) 仅用于持久化
"""
from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, UniqueConstraint, Index
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """SQLAlchemy 声明式基类 — 所有 ORM 模型继承此类"""
    pass


class ConversationTurn(Base):
    """One atomically accepted player message and character reply."""
    __tablename__ = 'conversation_turns'
    __table_args__ = (
        UniqueConstraint('investigation_id', 'request_id'),
        Index('ix_conversation_history', 'investigation_id', 'character_id', 'id'),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    investigation_id = Column(String(24), nullable=False)
    character_id = Column(String(24), nullable=False)
    request_id = Column(String(80), nullable=False)
    input_json = Column(Text, nullable=False)
    result_json = Column(Text, nullable=False)


class CaseRecord(Base):
    """
    案件元数据 ORM 模型。

    注意：案件的完整数据（人物、线索、网站内容等）以 JSON 文件存储在
    data/cases/ 目录下。此表仅保存索引元数据用于列表展示和查询。
    """
    __tablename__ = "cases"

    id = Column(String(24), primary_key=True)                     # 12-24 位十六进制 ID
    title = Column(String(200), nullable=False)                   # 案件标题
    crime_type = Column(String(50), nullable=False)               # 犯罪类型: murder/theft/kidnapping/...
    difficulty = Column(String(20), nullable=False)               # 难度: easy/medium/hard
    location = Column(String(200), default="")                    # 案发地点
    generated_at = Column(DateTime, default=datetime.now)         # AI 生成时间
    status = Column(String(20), default="generating")             # generating/ready/archived
    json_path = Column(String(500), default="")                   # 完整数据 JSON 文件路径
    clue_count = Column(Integer, default=0)                       # 线索总数
    character_count = Column(Integer, default=0)                  # 人物数量
    generation_tokens = Column(Integer, default=0)                # 生成消耗 token 总数


class InvestigationRecord(Base):
    """
    调查进度 ORM 模型。

    每个调查实例对应一个玩家对某个案件的调查。
    线索发现列表、笔记、推理历史等以 JSON 字符串存储在 Text 列中
    （SQLite 不支持原生 JSON 列，使用 json.loads/dumps 手动序列化）。
    """
    __tablename__ = "investigations"

    id = Column(String(24), primary_key=True)                     # 调查 ID
    case_id = Column(String(24), nullable=False)                  # 关联的案件 ID
    case_title = Column(String(200), default="")                  # 案件标题（冗余，便于列表展示）
    phase = Column(String(30), default="briefing")                # 调查阶段: briefing/exploration/...
    discovered_clue_ids = Column(Text, default="[]")              # JSON: 已发现线索 ID 列表
    visited_sites = Column(Text, default="[]")                    # JSON: 已访问网站类型列表
    open_site_types = Column(Text, default="[]")                  # JSON: 打开的站点标签
    active_site_type = Column(String(30), nullable=True)           # 当前激活站点标签
    notes_json = Column(Text, default="[]")                       # JSON: 玩家笔记数组
    theories_json = Column(Text, default="[]")                    # JSON: 推理历史数组
    hint_count = Column(Integer, default=0)                       # 已使用提示次数
    hints_used = Column(Text, default="[]")                       # JSON: 提示内容数组
    board_clues = Column(Text, default="[]")                      # JSON: 证据墙上的线索卡片
    board_connections = Column(Text, default="[]")                # JSON: 证据墙连线
    reasoning_deadline = Column(Integer, nullable=True)            # 推理时限（毫秒时间戳）
    started_at = Column(DateTime, default=datetime.now)           # 调查开始时间
    completed_at = Column(DateTime, nullable=True)                # 调查结束时间
    solved = Column(Boolean, nullable=True)                       # 是否破解
    score = Column(Integer, nullable=True)                        # 最终得分 0-100
    time_seconds = Column(Float, nullable=True)                   # 总用时（秒）
    total_clues = Column(Integer, default=0)                      # 案件线索总数
    # Keep the physical name for compatibility with existing SQLite files.
    outcome_json = Column("conclusion_json", Text, nullable=True) # JSON: 自动结案结果
