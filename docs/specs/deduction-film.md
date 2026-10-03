# 简洁联想、推理短片与举证追问

状态更新（2026-10-03）：用户要求移除视频，已恢复两轮改版前的纸卡联想。播放器、部署视频及离线渲染脚本已移除；举证追问保留。当前实现见 [联想恢复与实际参考调研](association-reference-review.md)，以下仅为历史记录，源码可在 `fb093f7` 查看。

日期：2026-10-03。用户反馈关联桌操作过重，授权恢复直接组合，并要求一段独立的视频动画；暴风雪山庄方向仍暂停。

## 目标与假设

多级联想恢复为选择两至三条证据 → 一次提交 → 成立或调整。取消必做的牵线与关系选择。动画在真实命中并保存后播放，可立即跳过。短片采用暗线蓝墨、米纸、黄铜与暗红线；无隐藏答案、无网页录屏。没有可调用的 AI 视频模型，使用原创美术与代码编排的空间镜头、卷曲纸张、线绳和光影渲染成 MP4/WebM 成片。

新增一片原计划的主动调查：在信息源内用已发现证据举证追问张伟，核对电脑包与收银台说法，获取补充证词。判定基于后端明确规则，错误证据不获得结果；过程不调用模型。先在教程可玩，规则支持后续案件扩展，不把整套玩法宣称为已覆盖全部生成案件。

## 结构、契约与风格

React / TypeScript / Zustand / FastAPI / Pydantic。推理 hook 恢复原编排，`DeductionStage` 是短片与结论的轻量模态。成片在 `client/public/video/`，离线渲染源码在 `scripts/`；播放器不在客户端逐帧生成影片。

`Case.questionings` 保存非玩家规则，玩家响应只给说法和已完成内容，隐藏 `requires`、未解锁回答与结果。`POST /api/investigations/{id}/questionings/{question_id}` 接收 `clue_ids`，检查开放调查、发现状态和精确组合；成功返回补充线索及证词。沿用已发现列表作为完成事实源，无数据库迁移。补充证词归为 tier=2，不嵌入网站基础记录，也不能通过普通取证接口直接获得。

```ts
const result = await store.deduceClues(selection)
if (result.hit) setScene({ sources, status: 'success', clue: result.clue, insight: result.insight })
```

## 顺序与验收

1. 短片成片（渲染脚本、美术引用、MP4/WebM、海报）：先确认实际输出能够播放且镜头与物件连续变化；保存静帧验收。
2. 恢复直接联想（hook、模态、样式、页面、E2E）：一次点击直接调用；视频仅成功播放，可跳过、重播、自动结束，减少动画和媒体故障直接显示结论。旧推理链及工作区回归。
3. 举证追问规则（模型、投影、路由、校验及 API 测试）：先失败测试，防止未发现线索、猜 ID、未解锁回答和归档写入。
4. 教程追问与 UI（教程、类型、API、store、信息源组件）：错误组合可调整，正确后补充证词写回与刷新，结案后只读。
5. 回归、文档、启动：后端 pytest，前端 build/lint/unit/E2E，320/390/768/1024/1440；检查真实视频进度与跳过，确认开发服务正常。

## 命令与测试

根目录：`node scripts/render-deduction-film.mjs <本地 FFmpeg 可执行文件>`（已有 Playwright 开发环境用于离线渲染）；开发服务 `powershell -ExecutionPolicy Bypass -File scripts/start-dev.ps1`。
前端 `client`：`npm run build`、`npm run lint`、`npm run test:unit`、`npm run test:e2e`。
后端 `server`：`.\.venv\Scripts\python.exe -m pytest -q`。

## 边界

Always：真实成片及浏览器验证，保留用户存档，减少动画可用；Ask first：生产部署或破坏性迁移；Never：将 UI 录屏称为视频动画、泄露隐藏配方、强制等待短片、复制其他游戏素材。无新增运行时依赖；本地 FFmpeg 渲染工具不加入发行依赖。

## 验证记录

- 成片约 9 秒，1280×720，H.264 MP4 + VP9 WebM。镜头、弯曲纸页、两段线绳、卷宗和微尘由 WebGL 离线渲染；静帧检查修正了纸面相交。无台词与独立音轨，游戏保留原配乐。当前各案件共用这一段视觉短片，具体结论由播放器下方的案件记录呈现。
- 后端全量 110 项通过（追问专项 9 项）；前端 unit 17 项、E2E 19 项通过，build/lint 通过。E2E 验证视频解码尺寸、真实播放进度、跳过、重播、结束、媒体故障、两层联想、断网重试、工作区故障及 320/390/768/1024/1440 视口。
- 举证追问目前在教程微信信息源可玩；既有案件无 questionings 时照常运行。JSON 模型、服务器投影和解锁规则支持后续作者配置，案件生成器尚未自动编写追问。
- 回看旧推理链不重新提交请求；普通取证不能获得追问证词；旧图片刷新与跨调查的异步返回不能覆盖新结果。侧栏计数统一使用总线索数。
- npm 镜像不支持 audit，切换官方 registry 完成运行时审计；发现已有 React Router 1 high / 1 moderate 公告。此轮未新增依赖、未发布。当前 SPA 无 SSR/RSC，链接及 navigate 均为内部固定前缀，未使用外部输入 URL 的跳转；维护事项是在下次发行前升级路由依赖并重跑导航回归（复查日期 2026-10-10）。

渲染与编码参考：[Canvas captureStream](https://developer.mozilla.org/en-US/docs/Web/API/HTMLCanvasElement/captureStream)、[MediaRecorder](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder)。它们只采集离线渲染画布，不采集游戏页面。

- 开发服务实测：前端 `http://localhost:3000` 返回 200，后端 `http://localhost:8000/api/health` 返回 ok；真实开发接口教程有 1 条追问、11 条总线索。开发地址直接解码短片为 1280×720 / 8.867 秒，播放进度前进。
- 五轴审查：直接联想与原兼容契约一致；规则隐藏并校验调查、精确组合和发现状态；以既有已发现列表持久化完成事实；播放器不逐帧计算、不阻塞结果；素材约 1.46MB MP4 / 2.13MB WebM，仅成功时装载。历史关联桌组件与样式已按用户简化要求移除，生图原稿仍用于离线渲染。
- 留存验收图：[简洁推理与短片](../screenshots/24-deduction-film.png)、[举证追问](../screenshots/25-evidence-questioning.png)。
