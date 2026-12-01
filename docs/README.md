# 暗线开发文档

单机源码的安装与运行见[项目 README](../README.md#从源码运行)，本轮开发重点见[当前开发计划](development-plan.md#当前开发主线)。Windows 和 Linux 安装文档对应已经发布的 `v0.2.3`，新增玩法从源码体验。

继续开发从[当前开发计划](development-plan.md)开始。M0/M1 与 M2 的 T08–T11 已完成代码和离线自动验收；[10-23第三轮复审与生成主张](specs/generated-verdict-contract.md)已将显式结案主张及早期门禁接入正式生成。三份作者候选与新生成的固定离线响应均有本地调查闭环，下一片安排有预算的真实抽样；前端生成恢复独立推进，T12银行筛查顺延。旧案内容缺口、真实模型质量、新玩家试玩、原生包及 M3 继续待验收。

## 当前实现与规则

| 文档 | 用途 |
| --- | --- |
| [正式生成显式结案主张与早期门禁](specs/generated-verdict-contract.md) | 第三轮严格复审、正式作者契约、恢复及本地结案验收 |
| [生成主张决策](adr/0006-generated-verdict-claims.md) | 规范元数据、私有允许集合与历史案兼容边界 |
| [10-23第二轮复审与《赎罪钟》作者候选](specs/completed-plan-audit-2026-10-23-clock.md) | 当前结论、同任务图片增量修复、历史与当前命案独立举证 |
| [10-23严格复审与《伪潮》作者候选](specs/completed-plan-audit-2026-10-23.md) | 上一轮三项遗漏修复、独立证明链与当轮验收 |
| [《代笔寒江》作者候选](specs/hanjiang-proof-candidate.md) | 前一份独立证明链；添加动作摘要遗漏已由10-23复审修正 |
| [推理依据契约与旧案义务](specs/inference-evidence-basis.md) | 私有逐字摘录、R2产物及9项历史开放补证义务 |
| [记录渲染、图片与统一核对修复](specs/source-rendering-and-unified-dialogue-fix.md) | 当前截图问题：微信发言人、原文资料、生图提示词隔离及各来源证词统一微信核对 |
| [10-20 严格复审与旧案修订方案](specs/completed-plan-audit-2026-10-20.md) | 历史审查结论、确认/排除的问题与当轮生成失败实测 |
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
| [独立案卷与已破旧案回声](specs/case-isolation-and-resolved-echoes.md) | 当前规则：全部姓名避重，回声限已侦破且早于本案的旧案 |
| [来源记录与网站事实契约](specs/generation-source-and-site-facts.md) | 单一原始正文、网站背景编排及历史真实草稿验证 |

## 发行与维护

- [Windows 安装与构建](windows-release.md)
- [Linux 安装与构建](linux-release.md)
- [2026-10-19 工作区整理记录](maintenance/workspace-cleanup-2026-10-19.md)
- 用户安装与完整开发命令见[项目 README](../README.md)。

## 历史方案和分析

这些文档保留设计理由与原始验收，不能直接当作当前待办。

| 文档 | 状态 |
| --- | --- |
| [世界回声原规格](specs/world-echoes.md) / [原实施记录](specs/world-echoes-plan.md) | 未破旧案可出现的规则已由当前独立案卷规格取代 |
| [升级总规格](darkline-upgrade-spec.md) | 初始总体设计与逐轮记录；当前优先级看新开发计划 |
| [10-01 结构评估](specs/architecture-review-2026-10-01.md) | 可参考；依赖审计与测试数字是当时结果 |
| [多级联想动画](specs/animated-deduction.md) / [素材](specs/animated-deduction-assets.md) | 机制仍沿用，展示以恢复后的纸卡方案为准 |
| [交互推理桌](specs/interactive-deduction.md) / [素材](specs/interactive-deduction-assets.md) | 展示方案已取代，保留历史记录 |
| [推理短片](specs/deduction-film.md) | 已撤回；不重新引入播放器或长演出 |
| [氛围试玩与音频](specs/atmosphere-audio.md) / [素材](specs/atmosphere-assets.md) | 雪线旅馆后续开发暂停；已存在试玩保留 |

`screenshots/` 与 `audio/` 存放文档引用的正式资料，不按临时截图删除。旧文档中的 `.scratch-*` 路径仅是历史过程记录，相关临时文件已按清理记录集中归档。
