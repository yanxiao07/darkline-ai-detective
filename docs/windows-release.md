# Windows 版本

从 [v0.2.3 发布页](https://github.com/yanxiao07/darkline-ai-detective/releases/tag/v0.2.3) 下载 `Darkline-Windows-v0.2.3.zip`，解压后双击 `Darkline.exe`。程序会启动前后端并打开浏览器；关闭程序窗口即可停止服务。请保持 `Darkline.exe` 和 `_internal` 文件夹一起存在。

本版带齐教程的 10 张图片，无需重新生图。教程可离线体验，生成案件与 AI 问答需要在设置里配置模型。安装包不需要另行安装 Python 或 Node.js。

默认存档和模型设置仍保存在 `%LOCALAPPDATA%\Darkline\data`。升级前关闭旧版、备份该数据目录，解压新版本后启动即可；程序只补齐缺失的教程图片，不覆盖已有图片，也不重置调查进度。

需要指定数据目录或关闭自动打开浏览器时，可在 PowerShell 中执行：

```powershell
.\Darkline.exe --no-browser --host 127.0.0.1 --port 8000 --data-dir "$env:LOCALAPPDATA\Darkline\data"
```

程序包和存档目录应分开保存，不要使用旧包中的 `_internal` 替换新版资源。校验 ZIP 文件可执行 `Get-FileHash .\Darkline-Windows-v0.2.3.zip -Algorithm SHA256`，与发布页附件中的校验文件比对。

当前没有账号隔离；同一实例共享案件、调查和模型设置。多人独立游玩需使用不同的服务实例、端口及数据目录，并限制相应访问。
