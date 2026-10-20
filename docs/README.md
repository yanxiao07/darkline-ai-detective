# 暗线开发文档

继续开发从[当前开发计划](development-plan.md)开始。它汇总源码核对、玩法与体验不足、原规划的承接，以及分阶段任务和验收标准；M0/M1 与 M2 的 T08–T11 已完成代码和离线自动验收，生成时间来源已补齐，下一代码任务为 T12 银行主动筛查；真实模型质量、新玩家试玩、原生包及 M3 继续待验收。

## 当前实现与规则

| 文档 | 用途 |
| --- | --- |
| [已完成计划复审](specs/completed-plan-audit-2026-10-19.md) | M0/M1 承诺、证据、内容修复和未完成边界 |
| [固定短案与发行种子（T08/T08b）](specs/fixed-short-case.md) | 时间矛盾、替代举证、启动注册及种子边界 |
| [教程恢复与重看（T09）](specs/tutorial-recovery.md) | 实际进度校准、调查隔离、可选追问、旧案兼容与验收 |
| [配方编译与生成门槛（T10）](specs/deduction-compilation.md) | 前向引用、明确诊断、真实层数、发布保护及旧案只读兼容 |
| [生成追问与明确来源（T11）](specs/generated-questioning.md) | 共同编译、回应可见性、明确时间摘录、发布门槛与恢复验收 |
| [微信人物举证对话](specs/wechat-investigation-chat.md) | 聊天气泡内举证、补充回应、独立滚动和手机布局 |
| [生成时间来源决策](adr/0002-generated-timeline-provenance.md) | 私有摘录、调查投影和旧案兼容边界 |
| [调查时间与举证结案（M1）](specs/evidence-verdict.md) | 时间事实、离线裁定、草稿与分级提示 |
| [显式举证规则决策](adr/0001-explicit-evidence-verdict.md) | 本地裁定与旧模型案卷的兼容边界 |
| [调查信息与恢复保护（M0）](specs/investigation-integrity.md) | 玩家投影、助手边界、调查恢复与缓存隔离 |
| [分层证据目录与推理举证](specs/layered-evidence-gameplay.md) | 最近一轮玩法增量与验收 |
| [联想恢复与参考观看记录](specs/association-reference-review.md) | 当前纸卡方案、参考边界与后续方向 |
| [证据即时同步](specs/evidence-sync-fix.md) | 取证、贴墙、慢保存和恢复的规则 |
| [固定教程](specs/tutorial-case-rebuild.md) | 教程目标；以最新源码及分层证据验收为准 |
| [案件记忆](specs/case-generation-memory.md) / [实施记录](specs/case-generation-memory-plan.md) | 本地轻量记忆、去重与标题 |
| [世界回声](specs/world-echoes.md) / [实施记录](specs/world-echoes-plan.md) | 历史事件可见性与虚拟时间 |

## 发行与维护

- [Windows 安装与构建](windows-release.md)
- [Linux 安装与构建](linux-release.md)
- [本次目录清理](maintenance/workspace-cleanup-2026-10-19.md)
- 用户安装与完整开发命令见[项目 README](../README.md)。

## 历史方案和分析

这些文档保留设计理由与原始验收，不能直接当作当前待办。

| 文档 | 状态 |
| --- | --- |
| [升级总规格](darkline-upgrade-spec.md) | 初始总体设计与逐轮记录；当前优先级看新开发计划 |
| [10-01 结构评估](specs/architecture-review-2026-10-01.md) | 可参考；依赖审计与测试数字是当时结果 |
| [多级联想动画](specs/animated-deduction.md) / [素材](specs/animated-deduction-assets.md) | 机制仍沿用，展示以恢复后的纸卡方案为准 |
| [交互推理桌](specs/interactive-deduction.md) / [素材](specs/interactive-deduction-assets.md) | 展示方案已取代，保留历史记录 |
| [推理短片](specs/deduction-film.md) | 已撤回；不重新引入播放器或长演出 |
| [氛围试玩与音频](specs/atmosphere-audio.md) / [素材](specs/atmosphere-assets.md) | 雪线旅馆后续开发暂停；已存在试玩保留 |

`screenshots/` 与 `audio/` 存放文档引用的正式资料，不按临时截图删除。旧文档中的 `.scratch-*` 路径仅是历史过程记录，相关临时文件已按清理记录集中归档。
