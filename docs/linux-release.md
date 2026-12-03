# Linux 版本

这是前后端一体的命令行程序，适用于 Ubuntu 22.04 x86_64 云服务器。不需要桌面环境，运行发布包也不需要安装 Python、Node.js 或 Docker。请保持 `Darkline` 与 `_internal` 文件夹一起存在。其他架构需要在对应 Linux 架构上重新构建。

当前版本没有账号和用户隔离。同一个服务实例共享案件、调查和模型设置；需要多人独立游玩时，应先为每位玩家单独运行实例、端口和数据目录，并限制相应访问。不要把当前实例作为开放注册的公共服务。

## 上传与启动

从 [v0.2.4 发布页](https://github.com/yanxiao07/darkline-ai-detective/releases/tag/v0.2.4) 下载 Linux x86_64 包及其 SHA-256 文件，上传到服务器同一目录。升级时继续使用原数据目录。

```bash
sha256sum -c Darkline-Linux-x86_64-v0.2.4.tar.gz.sha256
tar -xzf Darkline-Linux-x86_64-v0.2.4.tar.gz
cd Darkline-Linux-x86_64-v0.2.4
chmod +x Darkline
./Darkline --no-browser --host 127.0.0.1 --port 8000 --data-dir "$HOME/darkline-data"
```

可先通过电脑上的 SSH 隧道访问（不需要域名，也无需开放 8000 端口）：

```bash
ssh -N -L 3000:127.0.0.1:8000 ubuntu@你的服务器公网IP
```

保持两个终端运行，电脑浏览器打开 `http://127.0.0.1:3000`。教程和固定短案可以离线体验，生成案件和 AI 问答需要在设置中配置模型。模型调用从云服务器发起。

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
