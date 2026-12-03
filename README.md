# 暗线 Darkline

<p align="center">
  <strong>AI 驱动的数字痕迹侦探推理游戏</strong><br>
  在邮箱、聊天、微博、新闻、银行和公安系统之间，拼出一条能够自洽的真相。
</p>

<p align="center">
  <a href="https://github.com/yanxiao07/darkline-ai-detective/releases"><img src="https://img.shields.io/github/v/release/yanxiao07/darkline-ai-detective?display_name=tag&sort=semver" alt="Latest release"></a>
  <a href="https://github.com/yanxiao07/darkline-ai-detective/releases"><img src="https://img.shields.io/github/downloads/yanxiao07/darkline-ai-detective/total" alt="Downloads"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/yanxiao07/darkline-ai-detective" alt="License"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB" alt="Python 3.11+"></a>
  <a href="https://nodejs.org/"><img src="https://img.shields.io/badge/Node.js-22.12%2B-339933" alt="Node.js 22.12+"></a>
</p>

<p align="center">
  <a href="#从源码运行">从源码运行</a>
  ·
  <a href="https://github.com/yanxiao07/darkline-ai-detective/releases/tag/v0.2.4">下载 v0.2.4</a>
  ·
  <a href="#常见问题">常见问题</a>
  ·
  <a href="https://github.com/yanxiao07/darkline-ai-detective/issues">反馈问题</a>
</p>

![暗线档案大厅](docs/screenshots/01-archive.png)

> v0.2.4 提供 Windows 和 Linux x86_64 可玩包。教程和固定短案支持离线游玩。新案生成及自由对话需要兼容的文本模型。 [下载与发行说明](https://github.com/yanxiao07/darkline-ai-detective/releases/tag/v0.2.4)

教程和固定短案《慢了十分钟的出库单》支持离线调查与举证结案。玩家可以在分层线索目录中查阅原文，跨层选择两至三条证据进行联想，也可以在人物对话中带着已有证据追问。见[固定短案](docs/specs/fixed-short-case.md)与[分层证据玩法](docs/specs/layered-evidence-gameplay.md)。

新案生成需要配置兼容模型。生成流程已接入可核对的时间来源、举证追问和显式结案主张，并保存阶段检查点。离线夹具已通过回归，真实模型的生成质量仍待抽样验收。见[生成流程说明](docs/specs/generated-verdict-contract.md)和[开发计划](docs/development-plan.md)。

![分层线索目录与跨层联想](docs/screenshots/28-layered-evidence-register.png)

「暴风雪山庄／雪线旅馆」方向已暂停后续规划。已有独立短篇试玩仍可从大厅或 `/atmosphere` 进入，作为历史音画实验保留；本轮重点回到网页取证、多级推理与游戏性。声音设置仍支持配乐与环境声独立控制。见 [历史试玩记录](docs/specs/atmosphere-audio.md)。

![雪线旅馆音画试玩](docs/screenshots/17-snowbound-preview.png)

## 目录

- [项目简介](#项目简介)
- [核心体验](#核心体验)
- [功能一览](#功能一览)
- [界面预览](#界面预览)
- [快速开始](#快速开始)
- [配置模型与图片来源](#配置模型与图片来源)
- [数据与隐私](#数据与隐私)
- [项目结构](#项目结构)
- [从源码开发](#从源码开发)
- [构建 Windows 发布版](#构建-windows-发布版)
- [常见问题](#常见问题)
- [路线图](#路线图)
- [参与贡献](#参与贡献)
- [许可证与致谢](#许可证与致谢)

## 项目简介

暗线是一款本地运行的单人侦探推理游戏。案件不是一篇直接展示给玩家的故事，而是一组分散在不同数字空间里的记录：一封邮件、一段聊天、一条新闻、一笔交易、一个公安档案，可能分别只提供真相的一部分。

玩家需要自行浏览信息源、发现线索、保存证据、还原时间关系、建立人物关联，并在调查结束时提交自己的判断。AI 用来生成案件、填充虚拟网站内容和提供有限的调查辅助；最终的案件结构、证据和结案规则由本地程序校验和保存。

## 核心体验

- **数字痕迹调查**：通过多个仿真网站交叉验证信息，而不是只阅读一段线性剧情。
- **可控案件生成**：创建案卷时可明确选择盗窃、欺诈、失踪、绑架、勒索、纵火、事故、阴谋或谋杀；选择会作为最终案卷类型的强约束。
- **持续变化的案件库**：已生成案件会形成轻量记忆，用于减少近期标题、人物、地点和故事模式的重复。
- **有时间感的世界**：早于当前案件且玩家已经侦破的旧案，可以在新闻、微博或朋友圈留下后续。一个新案最多出现两起旧案，每起各占一个站点；朋友圈仅由本案可联系的人物转述。
- **可恢复图片生成**：图片默认优先从 Pexels 检索，找不到合适结果时调用生图模型；所有人物和声明需要配图的内容都会记录生成进度，失败项可在调查页重试。场景、资料图和人物肖像均可在调查窗口内放大、缩放与拖动核验细节。
- **用量可追溯**：控制台的“用量”页用环形图展示 Token 构成，并按案件列出文本模型各生成阶段的输入/输出 Token、耗时，以及生图模型逐任务的请求与 Token 统计；未返回用量的生图服务会明确标记为提示词估算。
- **本地优先**：游戏数据和模型配置写入玩家自己的电脑，不依赖账号系统或云端数据库。

## 功能一览

| 模块 | 作用 |
| --- | --- |
| 档案大厅 | 查看案件编号、难度、线索数量、人物数量和调查状态 |
| 案件生成 | 选择案件类型和简单、中等或困难，生成新的案件档案 |
| 案件简报 | 在开始调查前查看摘要、地点、时间范围和相关人物 |
| 虚拟信息源 | 调查邮箱、微信、微博、热点新闻、网上银行和公安系统 |
| 证据墙 | 保存线索、整理人物关系、查看线索来源和调查进度 |
| 调查助手 | 在已发现的调查上下文内请求线索分析、提示和关系建议 |
| 调查记录 | 保存调查进度、笔记、访问过的站点和已发现线索 |
| 世界回声 | 让案件结果在后续虚拟新闻、社交内容和朋友圈中留下痕迹 |
| 图片资料 | Pexels 素材检索优先，OpenAI Images API 兼容服务兜底；显示生成进度、失败重试，并支持在窗口内放大、缩放和拖动查看 |
| 模型用量 | 在档案大厅控制台按案卷查看文本生成阶段、生图请求、Token 与耗时构成 |
| 背景音乐 | 使用内置音乐，也可以在本地加入自定义曲目 |

## 界面预览

以下截图均来自当前 `v0.2.2` 源码版本，按一次完整调查的实际操作顺序排列。

### 1. 档案大厅

选择已有案件、查看当前案卷和调查记录，或从左上角建立新调查。

![档案大厅](docs/screenshots/01-archive.png)

### 2. 建立新案卷

选择难度与案件类型；选中的类型会作为生成案件的最终约束，而不是只作为提示词参考。

![建立新案卷](docs/screenshots/03-create-case.png)

### 3. 案件简报

开始调查前，先确认案件摘要、时间范围、案发地点和相关人物。

![案件简报](docs/screenshots/02-case-briefing.png)

### 4. 调查工作台

案件简报关闭后，进入调查工作台。场景资料、信息源入口、人物、线索、时间线与推理助手在同一工作区协作。

![调查工作台](docs/screenshots/04-investigation-hub.png)

### 5. 图片资料查看

点击场景图、新闻图、社交配图、公安资料图或人物肖像，可在当前窗口中放大查看；滚轮可按约 5% 缩放，放大后按住图片可拖动查看细节，按 `Esc`、点击遮罩或关闭按钮即可返回调查。

![图片资料查看器](docs/screenshots/05-image-preview.png)

### 6. 信息源：微信会话

从信息源入口进入仿真网站。每个案件只呈现与案情自然相关的邮件、聊天、社交动态、新闻或系统记录。

![微信会话列表](docs/screenshots/06-wechat-source.png)

### 7. 聊天取证

在原始对话、时间戳和附件中寻找可疑之处；发光的取证入口会打开线索详情，不会直接告诉玩家结论。

![聊天取证](docs/screenshots/07-chat-investigation.png)

### 8. 线索详情与辅助分析

线索需要由玩家自行记录或钉到推理板。分析只说明证据的可靠性和可疑点，不替玩家标出真凶。

![发现线索](docs/screenshots/08-clue-discovery.png)

### 9. 线索推理板

将发现的线索钉到推理板，拖动整理、建立关系，并使用联想推理解锁更深层的证据链。

![线索推理板](docs/screenshots/09-evidence-wall.png)

### 10. 调查记录

本地保存的调查可以继续，也可以回看已经完成的调查。

![调查记录](docs/screenshots/10-investigation-history.png)

### 11. 设置与图片来源

大模型、生图模型、Pexels 图片检索和线人信息都可以在设置页配置。图片服务是可选项，不配置时仍可游玩教程案件和已有案件。启用后，所有人物肖像、场景图和声明需要图片的网站内容都会纳入生成任务；调查页会显示完成数量，失败时可以重试未完成的图片，不会覆盖已经成功的图片。

![设置](docs/screenshots/11-settings.png)

### 12. 模型用量构成

打开档案大厅的“控制台”，在“用量”页选择当前案卷即可查看。环形图按文本生成阶段和生图模型 Token 展示构成；下方保留各阶段的输入、输出、耗时以及生图请求成功/失败统计。旧案卷、Pexels 素材和服务商未返回 Token 的调用不会伪造数据：前者会显示未记录，后者会明确标为提示词估算；图片模型的实际费用仍应以服务商按张数、尺寸等维度出具的账单为准。

![模型用量构成](docs/screenshots/12-model-usage.png)

## v0.2.4 更新

- 大厅显示真实生成阶段和已知用量。刷新后可重新接入同一次运行，恢复时复用已保存的阶段。
- 困难案先保存来源原文，再生成联想、追问和结案依据。空简报在骨架阶段拦截，时间线截断时允许局部重写。
- 调查存档保留笔记与访问记录，已有调查的案卷受到删除保护。结案复盘可回看实际提交的证据和命中的组合。

## 快速开始

首次体验教程可以使用已有安装包。要体验本轮新增玩法或继续开发，请直接跳到[从源码运行](#从源码运行)。

### 下载 Windows 版

1. 打开 [v0.2.4 发布页](https://github.com/yanxiao07/darkline-ai-detective/releases/tag/v0.2.4)。
2. 下载 `Darkline-Windows-v0.2.4.zip`。
3. 将 ZIP 解压到一个有写入权限的目录。
4. 双击解压目录中的 `Darkline.exe`。

程序会自动启动本地前后端并打开浏览器。首次启动自带教程案件，不配置模型也可以直接体验。

> Windows 版目前是目录型发布包，请保持 `Darkline.exe` 和同目录的 `_internal` 文件夹一起存在，不要只复制 EXE 文件。

### Linux 单机实例

Linux 上可使用 `v0.2.4` 前后端一体包运行个人实例。同一个服务实例共享存档和设置，适合通过本机或 SSH 隧道访问。见 [Linux 启动说明](docs/linux-release.md)。

### 从源码运行

环境要求：

- Windows 10 或更高版本
- Python `3.11+`
- Node.js `22.12+`（也支持 `20.19+` 的 20.x）

在 PowerShell 中执行：

```powershell
git clone https://github.com/yanxiao07/darkline-ai-detective.git
cd darkline-ai-detective

cd server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
cd ..

cd client
npm ci
cd ..
```

然后启动开发服务：

```powershell
.\scripts\start-dev.ps1
```

启动后访问 <http://localhost:3000/>。开发模式下，前端运行在 Vite，后端运行在 `http://localhost:8000`。

首次启动会注册教程和固定短案。要生成新案件，在大厅的设置页配置模型，保存后可先测试连接。

也可以手动启动：

```powershell
# 终端一：后端
cd server
.\.venv\Scripts\Activate.ps1
python -m uvicorn src.main:app --reload --port 8000

# 终端二：前端
cd client
npm run dev
```

后端启动后可以打开 [http://localhost:8000/docs](http://localhost:8000/docs) 查看 FastAPI 自动生成的 API 文档。

## 配置模型与图片来源

### 推荐配置顺序

游戏内设置页优先于环境变量，适合普通玩家直接配置。源码开发和自动化部署可以使用 `server/.env`。

| 能力 | 是否必需 | 配置位置 | 未配置时的行为 |
| --- | --- | --- | --- |
| 游玩教程案件 | 否 | 无 | 可以直接游玩 |
| 生成新案件 | 是 | 设置页或 `server/.env` | 无法生成新案件 |
| 线人分析与问答 | 否 | 与大模型相同 | 仍可使用离线调查提示、浏览和整理证据 |
| 旧案文本结案评估 | 是 | 与大模型相同 | 没有显式举证规则的旧案仍需模型 |
| Pexels 图片检索 | 否 | 设置页 | 跳过素材检索 |
| 生图模型 | 否 | 设置页 | Pexels 未命中时不生成图片 |

### 大模型

设置页支持 OpenAI 兼容接口。源码运行时也可以在 `server/.env` 中填写：

```dotenv
LLM_API_KEY=your_api_key_here
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
LLM_COMPATIBILITY_MODE=auto
```

`LLM_BASE_URL` 应填写服务商的兼容 API 根地址，程序会在其后调用聊天接口。不同服务商的模型名称和参数兼容性可能不同；设置页提供连接测试。

### 图片检索与生图

在设置页的图片配置区域：

1. 启用 Pexels 图片检索并填写你自己的 [Pexels API Key](https://www.pexels.com/api/)。
2. 可选地配置 OpenAI Images API 兼容的生图服务，包括 Base URL、模型和尺寸。
3. 生成案件后，程序先尝试根据图片描述检索 Pexels 素材；检索没有合适结果时才调用生图模型。

图片会下载或生成到本机案件媒体目录，不会提交到仓库。Pexels API Key 和其他模型密钥属于个人凭据，请不要写入 README、截图、Issue 或 Git 提交；如果密钥曾经公开，应立即在服务商后台撤销并重新生成。

### 环境变量模板

完整模板见 [server/.env.example](server/.env.example)。用户设置页保存的配置位于本机 `settings.json`，仓库只提交模板，不提交真实配置。

## 数据与隐私

暗线是本地优先的单人游戏：

- API Key 只由本机后端用于请求你配置的模型服务和图片服务；使用外部模型时，案件相关提示词和内容会按功能发送给对应服务商，请同时遵守服务商的隐私政策。
- 案件、数据库、调查进度、记忆索引和图片保存在本机。
- Windows 下载包不包含开发者的 API Key、`settings.json`、数据库或生成图片。
- 程序不会把用户案件自动上传到本项目仓库，也没有内置的云端账号或同步服务。

Windows 版默认数据目录：

```text
%LOCALAPPDATA%\Darkline\data
```

源码运行时默认使用 `server/data/`。如需为打包版指定其他可写目录，可以设置 `DARKLINE_DATA_DIR` 环境变量。删除程序目录不会自动删除用户数据；卸载前请根据需要备份或清理上述目录。

## 项目结构

```text
darkline-ai-detective/
├─ client/                    # React + TypeScript + Vite 前端
│  ├─ src/components/         # 档案、大厅、浏览器壳层和虚拟网站
│  ├─ src/pages/              # 大厅、调查、历史、设置等页面
│  ├─ src/services/           # 前端 API 客户端
│  └─ src/stores/             # 调查和教程状态
├─ server/                    # FastAPI 后端
│  ├─ src/agent/              # 案件生成、调查助手和图片服务
│  ├─ src/domain/             # 案件业务规则与确定性校验
│  ├─ src/routes/             # cases、sites、investigations、settings 等 API
│  ├─ src/services/           # 案件、调查、记忆和世界回声服务
│  └─ tests/                  # 后端单元与接口测试
├─ docs/
│  ├─ screenshots/            # README 使用的当前版本截图
│  └─ specs/                  # 设计规格与实现记录
└─ scripts/                   # 开发启动和 Windows 构建脚本
```

案件事实以 JSON 和 SQLite 为本地事实源；案件生成记忆用于减少重复，世界回声服务负责把已知案件结果投影到后续虚拟内容中。详细的技术决策和阶段规划见 [docs/](docs/)。

## 从源码开发

### 常用命令

| 命令 | 作用 |
| --- | --- |
| `./scripts/start-dev.ps1` | 同时启动后端和前端开发服务 |
| `npm run dev` | 只启动 Vite 前端 |
| `npm run lint` | 检查前端代码规范 |
| `npm run build` | 构建前端静态文件 |
| `npm run test:unit` | 运行调查状态与保存顺序回归 |
| `npm run test:e2e` | 启动隔离服务，验证联想、即时同步、举证追问与五种屏幕尺寸 |
| `python -m pytest -q` | 运行后端测试 |
| `python -m compileall src` | 检查后端源码是否可编译 |

前端命令需要在 `client/` 目录执行，Python 命令需要在 `server/` 目录执行。例如：

```powershell
cd client
npm run lint
npm run build

cd ..\server
.\.venv\Scripts\python.exe -m pytest -q
```

首次运行浏览器回归前，在 `client/` 执行 `npx playwright install chromium`，并确保 `server/.venv` 已安装后端依赖。回归使用3100/8100端口和独立临时数据目录，不会写入玩家的调查数据；可通过 `DARKLINE_TEST_PYTHON` 指定 Python 路径。

### 生成流程概览

案件生成遵循“生成 -> 校验 -> 发布”的边界：

```text
难度选择
   ↓
案件骨架、人物、时间线、线索和虚拟网站内容
   ↓
Pydantic 数据校验 + 案件业务规则校验
   ↓
保存案件、更新生成记忆、异步准备图片
   ↓
进入档案大厅
```

模型输出只作为候选数据，必须先通过结构化解析和案件校验后才会成为可调查案件。图片准备在案件发布后异步进行，不阻塞案件进入大厅。

终审若发现推断越过证据、未绑定来源的时间描述有误，或结案依据组合不充分，可以随退回报告提交局部修订。程序先核对引用和可达性，再把修订后的整案重新送审一次。两次审核都保留原始站点记录；复审通过并完成案件校验后，案卷才进入大厅。

困难案件先生成各站点可阅读的基础记录，核对标题、站点和时间依据并保存，再用这些记录编写联想、追问和结案依据。推理生成超时后，显式恢复可以沿用已保存的原文。

如果模型在线索阶段达到输出上限，程序会尝试保留已经完整返回的基础记录。记录须覆盖本案站点，标题须唯一，并能与已确认的时间事实逐字核对。满足条件时，下一次请求只补写联想、追问、时间来源和结案依据。模型响应超时或案件骨架被截断时，页面会显示对应原因和诊断编号。

## 构建 Windows 发布版

在 Windows 开发机上完成源码安装后执行：

```powershell
.\scripts\build-windows-release.ps1 -Version 0.2.4
```

脚本会：

1. 构建 React 前端。
2. 安装发布所需的 Python 依赖和 PyInstaller。
3. 将前端、后端、教程与固定短案打包成目录型 `Darkline.exe`。
4. 输出 `release/Darkline-Windows-v0.2.4.zip`。

发布包只包含程序依赖、前端静态资源、教程与固定短案，不包含：

- `.env` 和真实 API Key
- `settings.json`
- SQLite 数据库、调查记录和案件记忆
- 用户生成的案件、图片和自定义音乐

发布前建议至少执行：

```powershell
cd client
npm run lint
npm run build

cd ..\server
.\.venv\Scripts\python.exe -m pytest -q
```

## 常见问题

### 不配置 API Key 能玩吗？

可以。已有安装包自带教程案件，从当前源码运行还可游玩固定短案。浏览、取证、证据墙和本地举证结案可以离线完成。生成新案件、AI 分析和图片服务需要在设置页配置对应服务。

### 为什么推荐先配置 Pexels？

Pexels 直接提供现成图片，通常比每张图调用生图模型更快、更省模型额度。暗线会先按图片描述检索素材，只有没有合适结果时才使用生图模型兜底。

### 更换电脑后案件还在吗？

案件和调查进度默认保存在本机数据目录，不会自动同步。迁移前请备份 `%LOCALAPPDATA%\Darkline\data`，在新电脑上关闭程序后再恢复到对应位置。

### 为什么设置页里的 Key 显示为一串脱敏文本？

这是正常行为。读取设置时只返回脱敏标记，保存时会保留本机已有的真实 Key，避免密钥出现在前端响应和界面中。

### Windows 启动时浏览器没有自动打开怎么办？

确认 Windows 防火墙没有阻止 `Darkline.exe`，然后手动打开程序输出的 `http://127.0.0.1:端口` 地址。也可以访问 [Issues](https://github.com/yanxiao07/darkline-ai-detective/issues) 提交系统版本和启动日志。

### 如何报告生成案件的问题？

请在 Issue 中附上难度、复现步骤、错误信息和相关日志。不要附 API Key、`settings.json`、数据库文件或包含个人凭据的截图；案件内容如需提供，请先删除敏感信息。

## 路线图

当前路线图以“可玩性、可解释性和生成稳定性”为优先：

按[开发计划](docs/development-plan.md)继续推进：M0/M1、固定短案、教程恢复、配方编译及T11生成追问与来源映射已完成代码和离线验收；运行恢复、图片协调及《寒江》《伪潮》《赎罪钟》三份独立作者候选已有验证。[正式生成显式结案主张与早期门禁](docs/specs/generated-verdict-contract.md)已完成，下一片安排有预算的真实抽样。候选未发布，旧案缺口及真实生成质量仍待验收；前端生成恢复、手机操作与证据链复盘继续按计划单列。原升级规格保留为历史设计依据。

- [x] 案件生成后的结构校验与失败隔离
- [x] 案件生成记忆，减少标题、人物、地点和模式重复
- [x] 新闻、社交内容和朋友圈的世界回声
- [x] Pexels 素材优先、生图模型兜底
- [x] Windows 单目录下载版
- [x] 离线结构/来源/可达性评测与后端生成运行记录（真实模型质量待验收）
- [ ] 更完整的线索支持、冲突和依赖关系
- [x] 后端生成阶段检查点、局部重试、超时、取消及显式恢复（前端恢复操作待完成）
- [x] 浏览器端核心调查流程回归测试（隔离SQLite与Chromium，源码已完成）
- [x] 多级联想动画、刷新/回看、失败重试和三个屏幕尺寸的浏览器回归（源码已完成，待发布）
- [ ] 更多可配置的信息源和案件主题

已实现功能的详细边界和后续设计记录在 [docs/specs/](docs/specs/) 中；其中带有“规划”或“待实现”标记的内容不代表当前版本已经提供。

## 参与贡献

欢迎提交：

- 可复现的 bug 报告
- 虚拟网站交互和调查流程建议
- 案件生成质量反馈
- UI 可用性和无障碍改进
- 文档、测试和代码改进

建议在提交 Issue 前先搜索已有问题。提交 Pull Request 前请确保前端 lint/build 和后端测试通过，并在描述中说明行为变化和验证方式。

## 许可证与致谢

本项目以 [MIT License](LICENSE) 发布。

主要技术与服务：

- [React](https://react.dev/)、[TypeScript](https://www.typescriptlang.org/)、[Vite](https://vite.dev/)
- [FastAPI](https://fastapi.tiangolo.com/)、[SQLAlchemy](https://www.sqlalchemy.org/)、[SQLite](https://www.sqlite.org/)
- [LangChain](https://www.langchain.com/)、[LangGraph](https://langchain-ai.github.io/langgraph/)
- [Pexels API](https://www.pexels.com/api/)

感谢所有提交反馈、测试案件和改进建议的人。
