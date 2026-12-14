# NotebookLM Fleet Core

**一个可独立运行的知识工作区。** 把笔记本、资料范围、提示词版本和有出处的结果组织在一起，让桌面、浏览器与 Agent 共用同一套操作。

[![Python](https://img.shields.io/badge/Python-3.11%2B-18675c?style=flat-square)](pyproject.toml)
[![协议](https://img.shields.io/badge/Protocol-v1-405e69?style=flat-square)](docs/PROTOCOL.md)
[![许可](https://img.shields.io/badge/License-MIT-54756a?style=flat-square)](LICENSE)

[下载核心](https://github.com/wangsiyi7/NotebookLM-Fleet-Core/releases/tag/v0.1.0) · [下载桌面客户端](https://github.com/wangsiyi7/NotebookLM-Fleet-Desktop/releases) · [让 Agent 安装](#让-agent-安装) · [快速登录模式](#快速登录模式) · [整体架构](#整体架构) · [持续任务与验收](TASKS.md)

本项目从 [NotebookLM-Fleet](https://github.com/wangsiyi7/NotebookLM-Fleet) 的多账号实践出发，独立实现可移植的知识工作区、执行协议和证据记录。[NotebookLM Fleet Desktop](https://github.com/wangsiyi7/NotebookLM-Fleet-Desktop) 在此基础上接入实际账号、原生问答、Studio 和 Windows 桌面能力。两个仓库均开放源码，与 Google 无隶属关系。

![真实运行的独立网页工作台，已选择两份项目文档](docs/images/workspace.png)

## 先选入口

| 想完成的事 | 从这里开始 | 数据与权限 |
| --- | --- | --- |
| 在电脑上快速试用、验证原文引用 | [独立网页](#一分钟试用) | 本地资料，无需登录或模型密钥 |
| 使用 Google 笔记本、跨账号问答和 Studio | [Windows 桌面客户端](https://github.com/wangsiyi7/NotebookLM-Fleet-Desktop) | 独立登录，运行前核对账号和来源 |
| 让 AI 检索一组指定的本地资料 | [CLI 与 MCP](#命令行与-agent) | 固定工作区，四个受限工具 |
| 在自己的服务器做试验 | [Compose 部署](#服务器一键试用) | 单用户、独立卷、回环端口，不含桌面管理接口 |
| 为按键或小屏预留接入 | [终端协议](docs/PROTOCOL.md#软件按键) | 固定统计动作和持久回执，当前不含硬件固件 |

## 让 Agent 安装

将这句话复制给可操作本机的 Agent。

```text
请从 https://github.com/wangsiyi7/NotebookLM-Fleet-Core 的 v0.1.0 标签安装到一个新的可写目录（Windows 请放在 D 盘），核对 README 和 Python 版本，用仓库的一键启动入口运行独立网页，导入 README.md、TASKS.md，检索“本地”并验证原文引用，最后给我实际访问地址。保留已有数据，不复制浏览器会话，不向外发送资料。
```

## 一分钟试用

下载 Release 源码并解压，或使用 Git 获取代码。需要 Python 3.11 或更高版本，已有 Python 时基础工作台不需要安装第三方包。启动器也可用 uv 准备解释器。

```shell
git clone --branch v0.1.0 https://github.com/wangsiyi7/NotebookLM-Fleet-Core.git
cd NotebookLM-Fleet-Core
```

- **Windows** 请在 D 盘解压或克隆，双击 [start-web.cmd](start-web.cmd)。如果默认端口已占用，在命令行运行 `.\start-web.cmd -Port 0`。
- **Linux / macOS** 运行 `sh start-web.sh --open`。无桌面环境时省略 `--open`。
- **直接调用 Python** 运行 `python -B -m fleet_core --data-dir ./data serve --port 8788`。

打开终端打印的本机地址，默认是 `http://127.0.0.1:8788/`。按 Ctrl+C 停止服务。导入你有权使用的 UTF-8 文本或 Markdown，在“研究”页选择资料，输入关键词，按 Ctrl+Enter 预览，再开始检索。点击任意引用可回到高亮原文。运行记录与集合会在重启后保留。

## 快速登录模式

本地使用无需登录。需要远端资料时，在[桌面端](https://github.com/wangsiyi7/NotebookLM-Fleet-Desktop#快速登录模式)的“账号与同步”连接 Edge 或 Chrome，按账号分别完成授权。

| 通道 | 作用 | 如何确认 |
| --- | --- | --- |
| 浏览器扩展 | 发现账号与槽位 | 核对最近同步时间 |
| CH1 官方 OAuth | 已授权的笔记本和来源目录 | 在知识工作台选择“CH1 目录”，实际读取来源元数据 |
| CH2 独立会话 | 原生问答、实际用量和适配器支持的 Studio 操作 | 核对本机身份、来源和当前会话，按操作验证 |

## 服务器一键试用

在有 Docker Engine 与 Compose v2 的主机上，从仓库根目录运行以下命令。

```shell
docker compose up -d --build --wait
```

访问 `http://127.0.0.1:8788/`，健康探针为 `/healthz`。可通过 `FLEET_PORT` 调整宿主端口。使用 `docker compose down` 停服并保留命名卷。容器不会读取你的桌面台账或浏览器配置。

在远端服务器试用时，通过已获权限的 SSH 连接转发回环端口，例如 `ssh -N -L 8788:127.0.0.1:8788 user@your-server`。本服务面向单一可信用户，没有公网账号隔离。不要将它或桌面管理接口直接暴露到互联网。详见[部署与回退](docs/DEPLOYMENT.md)。

## 命令行与 Agent

```powershell
$doc = python -m fleet_core add README.md | ConvertFrom-Json
$result = python -m fleet_core search "整体架构" $doc.entry | ConvertFrom-Json
python -m fleet_core brief $result.id
python -m fleet_core summary
```

在单独的虚拟环境中安装 `python -m pip install ".[agent]"` 后，通过标准输入输出启动 `python -m fleet_core --data-dir ./data mcp`。将示例中的工作目录和解释器换成自己的绝对路径。只给受信任的 Agent 指定有权读取的工作区。

```json
{
  "mcpServers": {
    "fleet-core": {
      "command": "D:/vibecoding/NotebookLM-Fleet-Core/.venv/Scripts/python.exe",
      "args": ["-B", "-m", "fleet_core", "--data-dir", "D:/vibecoding/NotebookLM-Fleet-Core/data", "mcp"]
    }
  }
}
```

支持 `fleet_summary`、`fleet_library`、`fleet_prompt` 和 `fleet_search`。MCP 不接收任意文件路径，不开放云端授权与生成。查询会保存本地结果。[请求与回执示例](docs/PROTOCOL.md)

## 整体架构

```mermaid
flowchart LR
    A["桌面与网页"] --> W["Workspace"]
    B["本地 Agent"] --> W
    C["软件按键"] --> D["DeviceBridge"]
    D -->|仅四项计数| W
    W --> S[("独立 SQLite 工作区")]
    W --> L["原文检索与证据汇编"]
    W --> P["Provider 接口"]
    P --> F["Fleet Desktop 适配器"]
    F --> G["已授权的 Notebook 与 Studio"]
```

| 入口 | 能做什么 | 边界 |
| --- | --- | --- |
| 本机原文 | 导入 UTF-8 文本，逐条回到行号，保存集合与提示词修订 | 资料上限 200 万字符，单次最多 12 本。检索分数仅用于排序 |
| 桌面宿主 | 按账号定位已同步的远端笔记本，进行真实能力核验和原生问答 | 需要有效会话。云端功能取决于账号和适配器 |
| MCP 标准输入输出 | 统计、列出本地文档、渲染模板、查询本地原文 | 只给受信任的 Agent 指定可读取的工作区，工具不接受任意文件路径 |
| 软件按键 v1 | 读取账号、本数、文档与集合四项计数，重投取回同一回执 | 只开放 `library.summary`，尚未连接实体设备 |

## 数据和重试

默认目录是当前工作目录下的 `data`。使用 `python -m fleet_core --data-dir <独立目录> summary` 或环境变量 `FLEET_CORE_DATA` 切换。每个目录对应一个本机用户的可信工作区。数据库含本地正文、提示词与回答，按敏感资料保护。切勿提交数据库或将目录放在公开网盘。

- `source_ids` 必须明确指定，`null` 表示选中执行时的全部来源，空数组会被拒绝。一次请求不允许同一共享本选择两个账号。
- 预览不会向云端提问。运行前复查账号身份和范围，返回的审批摘要用于防止计划被改动。它不承担身份认证。
- 同一请求编号重试只能取回原回执，参数变更会被拒绝。云端超时标为待核实，先到原生界面核对，避免重发。
- 本地引用使用 Python 字符下标，云端返回的区间保留原有单位。编号按笔记本分组，缺少引用会明确说明。
- 保存提示词会新增版本。只有 `{{topic}}` 一个变量，不执行模板代码。原文检索使用输入的问题，提示词内容仅用于已确认的原生问答。

## 开发与验证

[协议说明](docs/PROTOCOL.md) · [部署与回退](docs/DEPLOYMENT.md) · [发布验收](TASKS.md) · [安全说明](SECURITY.md)

```shell
python -m pip install -e ".[test,agent]"
python -m pytest -q
python -m fleet_core mcp
```

`mcp` 子命令通过标准输入输出等待客户端连接。使用浏览器实测前，另行准备 Playwright 和 Chromium，然后运行 `python scripts/verify_browser.py --work-root .runtime/check`。基础运行依赖为零，测试和 MCP 需安装对应可选依赖。[执行器](fleet_core/engine.py) · [协议](fleet_core/contracts.py) · [本地检索](fleet_core/retrieval.py) · [数据层](fleet_core/store.py) · [终端回执](fleet_core/device.py)

## 来源与许可

延续 [NotebookLM-Fleet](https://github.com/wangsiyi7/NotebookLM-Fleet) 的本机优先和多账号思路，采用 [MIT 许可](LICENSE)。接口设计参考 [MCP 工具规范](https://modelcontextprotocol.io/docs/learn/server-concepts)、[Langfuse 提示词版本](https://langfuse.com/docs/prompt-management/features/prompt-version-control) 与 [Google 官方 Notebook MCP](https://developers.google.com/notebook/docs/mcp)。第三方服务与 SDK 的可用范围以实际接口和授权为准。
