# Windows 版本

从 [v0.2.4 发布页](https://github.com/yanxiao07/darkline-ai-detective/releases/tag/v0.2.4) 下载 `Darkline-Windows-v0.2.4.zip`，解压后双击 `Darkline.exe`。程序会启动前后端并打开浏览器；关闭程序窗口即可停止服务。请保持 `Darkline.exe` 和 `_internal` 文件夹一起存在。

教程和固定短案可以直接体验，生成案件与 AI 问答需要在游戏设置中配置模型。无需安装 Python 或 Node.js。

存档和模型设置保存在 `%LOCALAPPDATA%\Darkline\data`。升级时将新包解压到新目录即可继续使用此处的存档。

需要指定数据目录或关闭自动打开浏览器时，可在 PowerShell 中执行：

```powershell
.\Darkline.exe --no-browser --host 127.0.0.1 --port 8000 --data-dir "$env:LOCALAPPDATA\Darkline\data"
```

在浏览器打开 `http://127.0.0.1:8000`。

当前没有账号隔离；同一实例共享案件、调查和模型设置。多人独立游玩需使用不同的服务实例、端口及数据目录，并限制相应访问。
