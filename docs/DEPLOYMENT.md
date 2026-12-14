# 部署、验证与回退

## 独立试用

[Windows 启动器](../start-web.cmd) 从当前仓库、同目录下的桌面仓库、系统 Python 或 uv 中选择可用解释器。设置 `FLEET_PYTHON` 可以指定已有解释器。临时目录与运行数据分别为仓库内的 `.runtime` 和 `data`。Windows 使用可写 D 盘目录。Linux 和 macOS 运行 `sh start-web.sh`。

```powershell
.\start-web.cmd -NoBrowser -Port 0
```

```sh
sh start-web.sh --port 8788
```

端口 0 表示自动分配。根据启动输出访问网页。`/healthz` 返回实例状态和包版本。按 Ctrl+C 停服，保留资料。零依赖的内置服务器只用于本机试用。

## Docker Compose

准备 Linux 容器引擎与支持 `--wait` 的 Docker Compose v2。使用本仓库根目录作为构建上下文。

```sh
docker compose config
docker compose up -d --build --wait
docker compose ps
curl --fail http://127.0.0.1:8788/healthz
```

- [Dockerfile](../Dockerfile) 显式复制服务需要的文件，依赖由 [requirements.txt](../deploy/requirements.txt) 的 SHA-256 固定。镜像构建会使用网络，服务运行无需外部模型。
- [Compose](../compose.yaml) 使用非特权用户、只读根文件系统和独立工作卷。宿主机端口只绑定 `127.0.0.1`，可设置 `FLEET_PORT` 更换。对外访问请使用受控的单用户 SSH 隧道。
- 容器不挂载浏览器、桌面数据或登录配置。该实例的资料保存在命名卷 `workspace` 中的独立目录。宿主端口受限不能替代用户身份鉴别，不要把不受信任的服务加入相同网络。
- 使用 `docker compose down` 停服。保留命名卷。清空磁盘、删除卷或更换项目名之前先验证独立备份。避免将私人数据库加入仓库。

## 升级与回退

1. 停止当前写入者，核对旧版本与数据位置。备份整个工作区目录，包括 SQLite 可能使用的辅助文件。请使用自己的受保护存储。
2. 在新目录试跑目标版本，先用公开文档验证导入、引用、重启和复用。使用容器时先保留旧镜像及卷的独立备份。
3. 升级后核对集合、模板和历史。需要回退时，保留当前目录，单独启动上个版本与升级前的备份。高版本的数据格式会被旧程序拒绝。

桌面主台账、桌面知识工作区与本仓库默认数据是三个独立存储范围。请勿以同步账户为目的覆盖这些目录。

## 复验

```shell
python -m pip install -e ".[test,agent]"
python -m pytest -q
python -m pip install playwright
python -m playwright install chromium
python -B scripts/verify_browser.py --work-root .runtime/check
```

如果 Windows 主机有磁盘限制，请先把临时目录、Python 安装缓存和 `PLAYWRIGHT_BROWSERS_PATH` 指到可写的工作目录。已有 Chromium 时可以向验证脚本提供 `--browser-exe`。脚本在全新数据目录中使用真实项目文档验证页面、原文回读、模板修订、窄屏及重启。

[持续任务与当前验收结果](../TASKS.md) 分列自动化测试、实际主机和未测环境。
