# 暗线 Darkline

暗线是一款 AI 驱动的数字痕迹侦探推理游戏。玩家通过调查邮箱、聊天、社交媒体、热点新闻、银行和公安系统等虚拟信息源，收集证据、还原时间线、建立人物关系，最后提交自己的推理。

案件由模型动态生成，并经过案件结构校验后才会进入档案库。案件生成记忆会避让近期标题、人物、地点和故事模式；已破解案件还会以受控的世界回声出现在后续虚拟新闻、社交动态和朋友圈中。

## 当前版本

这是一个本地单人游戏。模型 API Key、Pexels API Key、案件数据、数据库和生成图片都保存在玩家自己的电脑上，不会写入仓库，也不会随 Windows 下载包发布。

## 功能演示

### 档案大厅

查看案件卷宗、难度、线索数量、角色数量和调查状态，也可以从这里开始新调查。

![档案大厅](docs/screenshots/01-archive.png)

### 案件简报

正式开始前先阅读案件摘要、案发地点、时间范围和相关人物，再进入调查工作台。

![案件简报](docs/screenshots/02-case-briefing.png)

### 生成案件

选择简单、中等或困难难度，案件架构、人物、时间线、线索和虚拟网站内容会按阶段生成，并在发布前通过结构校验。

![生成案件](docs/screenshots/05-create-case.png)

### 多来源调查

每个案件可以包含邮箱、微信、新浪微博、热点新闻、公安系统和网上银行等信息源。玩家需要在分散的数字痕迹中找到可验证的证据。

### 设置与图片来源

大模型、图片生成模型、Pexels 素材检索和背景音乐都可以在设置页配置。图片默认优先检索 Pexels，找不到合适素材时才使用生图模型，以减少模型消耗。

![设置](docs/screenshots/03-settings.png)

### 调查记录

调查进度会保存在本地，可以继续未完成的调查，也可以回看历史调查。

![调查记录](docs/screenshots/04-history.png)

## Windows 下载版

打开 GitHub 仓库的 [Releases](https://github.com/yanxiao07/darkline-ai-detective/releases) 页面，下载最新的 `Darkline-Windows-v*.zip`，解压后双击解压目录中的 `Darkline.exe`。

程序会自动启动本地前后端并打开浏览器。第一次启动自带教程案件，不配置模型也可以体验已有案件；需要生成新案件、AI 解读或图片检索时，再到设置页填写自己的服务配置。

Windows 版的用户数据目录为：

```text
%LOCALAPPDATA%\Darkline\data
```

这里包含用户自己的 `settings.json`、案件、调查进度、数据库、记忆索引和图片。删除程序目录不会自动删除这些数据。

## 从源码运行

环境要求：Windows、Python 3.11+、Node.js 20+。

1. 安装后端依赖：

   ```powershell
   cd server
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   copy .env.example .env
   ```

2. 启动后端：

   ```powershell
   python -m uvicorn src.main:app --reload --port 8000
   ```

3. 另开一个终端启动前端：

   ```powershell
   cd client
   npm ci
   npm run dev
   ```

4. 打开 <http://localhost:3000/>。

也可以直接运行 `scripts/start-dev.ps1`，它会分别启动后端和前端开发服务。

## 模型与图片配置

大模型和图片服务的配置可以直接在游戏的“设置”页面完成。仓库只提供 `server/.env.example`，不要把真实 Key 写入 `.env`、`settings.json` 或任何提交内容。

图片来源建议按以下顺序配置：

1. 启用 Pexels 图片检索并填写自己的 Pexels API Key。
2. 可选：启用 OpenAI Images API 兼容的生图服务作为兜底。
3. 生成案件后，素材图会优先从 Pexels 检索；未找到合适结果时才调用生图模型。

## 构建 Windows 版本

在 Windows 开发机上执行：

```powershell
.\scripts\build-windows-release.ps1 -Version 0.1.0
```

脚本会构建前端、安装 PyInstaller、生成目录版 `Darkline.exe` 并压缩到 `release/Darkline-Windows-v0.1.0.zip`。构建内容只包含前端静态文件和教程案件，不会打包：

- `.env` 或真实 API Key
- `settings.json`
- SQLite 数据库和调查进度
- 用户生成的案件、图片和自定义音乐

## 开发检查

```powershell
cd client
npm run lint
npm run build

cd ..\server
.\.venv\Scripts\python.exe -m pytest -q
```

## 许可证

[MIT](LICENSE)
