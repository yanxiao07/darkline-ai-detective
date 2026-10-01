# 暗线结构评估与下一轮优先级

日期：2026-10-01。依据现有源码与只读架构审查；当前改动参见 [多级联想验收](animated-deduction.md)。

## 判断

现有 FastAPI 的 routes → services → domain 边界和 React/Zustand 基础可以继续使用。优先围绕玩家可见信息、调查生命周期和档案写入建立清晰接口，逐步缩小热点文件。当前规模不需要整仓重写，也没有证据支持立即迁移状态库或引入新的向量数据库。

本轮已将原证据墙页面约 350 行缩小至约 160 行，页面负责组合工作区；`useDeduction` 管选择与舞台、`useEvidenceDrag` 管拖动、`useBoardInvestigation` 管恢复与计时，证据卡、目录和舞台各自展示。推理结果由 store 原子接收，工作区保存共用顺序队列。后端增加 `player_site` 投影与推理图可达性校验。

## 继续推进的顺序

| 优先级 | 模块与入口 | 需要深入的实现 | 下一片验收 |
| --- | --- | --- | --- |
| P1 | 玩家案卷投影：`routes/cases.py`、`routes/investigations.py`、`domain/player_visibility.py` | 收敛多处玩家字段过滤，统一预览、调查、已解锁与归档四种可见状态；全面核查秘密、时间线与线索关联字段 | 四种状态的响应测试，前端不再猜测隐藏规则 |
| P1 | 联想规则编译：`agent/case_generator.py::_build_deductions` 与 `domain/case_validator.py` | 目前标题映射依赖输出顺序。改为先分配全部结果，再解析输入；返回具体丢弃原因，保留确定性可达性校验 | 正序、倒序、重复标题、未知引用和循环均有明确结果，不再静默缩短链 |
| P1 | 调查会话：`InvestigationPage.tsx`、`useBoardInvestigation.ts`、`investigationStore.ts` | 共用恢复/启动/切换入口，防止旧启动或加载响应覆盖新会话；页面计时与退出保存统一。当前写入队列仅协调同一页面运行实例 | 快速切换两案、返回/刷新、结案途中响应测试；明确多窗口写入策略 |
| P2 | 图片与档案存储：`case_service.py`、`image_generator.py`、`routes/cases.py` | 同一案件的发布、图片任务与重试共同写完整 JSON；抽出原子替换和按案协调写入，统一缓存更新 | 并行图片完成与重试不会丢图或覆盖新状态；失败文件仍可读取 |
| P2 | 调查工作区与样式：`InvestigationPage.tsx`、`Sidebar.tsx`、`index.css`、`workbench.css` | 按实际工作区责任拆组件，页面样式逐步归属到页面，继续共用纸/墨/黄铜 tokens | 每片保持1440/768/390预览与核心流程回归，避免一次性移动全站 CSS |

这些模块都有多个真实调用入口，封装的是可见性、编译、会话顺序和持久化规则；若删除封装，调用者就必须重复知道内部步骤。先做能消除重复规则的薄接口，再将验证、协调和失败恢复留在其内部，不提前建立泛用框架。

## 依赖维护

本轮 `npm audit --registry=https://registry.npmjs.org --json` 报告 7 个告警（5 high / 2 moderate），无 critical。下表各版本与本轮开始时的 lockfile 一致，新加的 Playwright 不在告警项中。

| 依赖 | 锁定版本 |
| --- | --- |
| baseline-browser-mapping | 2.10.34 |
| brace-expansion | 5.0.6 |
| browserslist | 4.28.2 |
| nanoid | 3.3.12 |
| postcss | 8.5.15 |
| react-router | 7.17.0 |
| react-router-dom | 7.17.0 |

依赖修复安排为独立维护片：核对可升级版本与实际 SPA 使用范围，更新 lockfile 后跑构建、路由、工作区和浏览器回归。此次保留既有版本，是为了使动画与可见性修复能独立审查；没有执行可能同时升级整套工具链的 `npm audit fix --force`。正式发布前应重新审计和处理。

## 计划边界

当前完成的是多级联想动画、原创装饰、对应模块拆分与回归。支持/冲突/解释等关系类型、全流程案件生成浏览器回归、生成任务局部重试和运行记录仍在原升级计划内，未标记为完成。
