# Linux 发布包（测试版）

这是前后端一体的命令行程序，适用于 Ubuntu 22.04 x86_64 云服务器。不需要桌面环境，运行发布包也不需要安装 Python、Node.js 或 Docker。请保持 `Darkline` 与 `_internal` 文件夹一起存在。其他架构需要在对应 Linux 架构上重新构建。

当前版本没有账号和用户隔离。同一个服务实例共享案件、调查和模型设置；需要多人独立游玩时，应先为每位玩家单独运行实例、端口和数据目录，并限制相应访问。不要把当前实例作为开放注册的公共服务。新包不会自动迁移你电脑上的存档。

## 上传与启动

将 `.tar.gz` 和 `.sha256` 文件上传到服务器同一目录，执行：

```bash
sha256sum -c Darkline-Linux-x86_64-v0.2.3-rc.2.tar.gz.sha256
tar -xzf Darkline-Linux-x86_64-v0.2.3-rc.2.tar.gz
cd Darkline-Linux-x86_64-v0.2.3-rc.2
chmod +x Darkline
./Darkline --no-browser --host 127.0.0.1 --port 8000 --data-dir "$HOME/darkline-data"
```

可先通过电脑上的 SSH 隧道访问（不需要域名，也无需开放 8000 端口）：

```bash
ssh -N -L 3000:127.0.0.1:8000 ubuntu@你的服务器公网IP
```

保持两个终端运行，电脑浏览器打开 `http://127.0.0.1:3000`。教程案件可以离线体验，生成案件和 AI 问答需要在设置中配置模型。模型调用从云服务器发起。

如需通过公网 IP 直连，启动参数改成 `--host 0.0.0.0`，并在腾讯云安全组和服务器防火墙放行 TCP 8000，尽量仅允许指定来源 IP，访问 `http://服务器公网IP:8000`。当前 HTTP 直连不加密；在公网填写模型密钥请使用 SSH 隧道或配置 HTTPS 反向代理。

默认不传参数时，只监听本机随机端口，并尝试打开浏览器。服务器应明确使用 `--no-browser` 和固定端口。Linux 默认数据目录为 `${XDG_DATA_HOME:-$HOME/.local/share}/darkline`；相对的 XDG_DATA_HOME 会被忽略。`--data-dir` 优先于环境变量 `DARKLINE_DATA_DIR`。

## 开机自启

将包内文件安装到 `/opt/darkline`，示例服务固定使用 `/var/lib/darkline` 保存数据：

```bash
sudo useradd --system --home-dir /var/lib/darkline --shell /usr/sbin/nologin darkline
sudo mkdir -p /opt/darkline
sudo cp -a Darkline _internal LICENSE README-Linux.md build-info.json /opt/darkline/
sudo cp darkline.service /etc/systemd/system/darkline.service
sudo systemctl daemon-reload
sudo systemctl enable --now darkline
sudo systemctl status darkline
```

用户已存在时跳过 `useradd`。服务默认只监听本机，配合 SSH 隧道或反向代理使用。查看日志：`sudo journalctl -u darkline -n 100 --no-pager`。停止：`sudo systemctl stop darkline`。不要给同一数据目录同时启动多个进程。

更新前停止服务，备份整个数据目录和旧程序目录，再替换程序文件；保留存档目录。回退时恢复相配套的旧程序和备份数据。数据中包含模型密钥，备份文件应妥善保存。

## 从源码构建

必须在 Linux 上构建，PyInstaller 不支持从 Windows 交叉编译。构建机需 Python 3.11+、Node.js 22.12+ 和 binutils；建议 Ubuntu 22.04，使用较新的 glibc 构建的程序可能无法在旧系统运行。

```bash
python3.11 -m venv .venv-release
.venv-release/bin/python -m pip install -r server/requirements-release.txt
.venv-release/bin/python scripts/build-linux-release.py --version 0.2.3-rc.2
```

构建脚本会构建网页、打包程序，并实际验证健康检查、静态页面、教程调查、全部教程图片、旧数据目录补图、模拟模型接口和重启后存档。模型检查不使用真实密钥，也不产生模型费用。产物位于 `release/`。包包含教程案件及其 10 张配图，不包含 `server/.env`、本地数据库、生成案件或自定义音乐。

仓库中的 `Linux release` Actions 工作流也可构建包，产物位于运行结果的 Artifacts；工作流不会自动发布公开 Release。请先将新增构建文件推送到所用分支，默认分支包含工作流后才会显示手动运行入口。

参考：[PyInstaller 的 Linux 兼容性](https://pyinstaller.org/en/stable/usage.html#making-gnu-linux-apps-forward-compatible)、[XDG 数据目录规范](https://specifications.freedesktop.org/basedir/latest/)。

## 已安装 rc.1 的图片补丁

v0.2.3-rc.1 漏带了教程图片，图片地址存在但访问返回 404。rc.2 已修复；升级后使用原来的 `--data-dir` 启动，会自动补齐缺失的教程图片，并保留案件、调查和已有图片。

如果暂时继续使用 rc.1，也可从 [rc.2 发布页](https://github.com/yanxiao07/darkline-ai-detective/releases/tag/v0.2.3-rc.2) 下载 `Darkline-tutorial-images-v1.tar.gz` 和同名 `.sha256`，在服务器执行：

```bash
sha256sum -c Darkline-tutorial-images-v1.tar.gz.sha256
mkdir -p "$HOME/darkline-data"
tar --skip-old-files -xzf Darkline-tutorial-images-v1.tar.gz -C "$HOME/darkline-data"
```

请将 `$HOME/darkline-data` 换成你启动时 `--data-dir` 的实际路径；systemd 示例使用 `/var/lib/darkline`，写入时需要 `sudo -u darkline`。补丁只包含教程图片，不覆盖现有文件，也不改数据库或调查进度。完成后刷新页面即可，不需要重新生图。
