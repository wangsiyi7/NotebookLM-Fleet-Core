# NotebookLM Fleet Core

**把一次跨笔记本研究拆成可核验、能复用的操作。** 同一个工作区管理本地资料、知识集合、提示词版本、引用和运行回执。想直接使用 Google 账号与 Studio，请安装 [NotebookLM Fleet Desktop](https://github.com/wangsiyi7/NotebookLM-Fleet-Desktop)。

[快速试用](#快速试用) · [让 Agent 安装](#让-agent-安装) · [整体架构](#整体架构) · [持续任务与验收](TASKS.md) · [许可](LICENSE)

基于 [NotebookLM-Fleet](https://github.com/wangsiyi7/NotebookLM-Fleet) 的多账号实践独立设计。核心用 Python 标准库实现，导入即用，无需浏览器、模型密钥或后台常驻进程。由社区维护，与 Google 无隶属关系。

## 快速试用

使用 Python 3.11 及以上版本，在当前用户可写的目录解压或克隆源码。以下命令以仓库说明为输入，实际建立一份本地资料，不预装演示账号。

```powershell
git clone https://github.com/wangsiyi7/NotebookLM-Fleet-Core.git
Set-Location NotebookLM-Fleet-Core
$doc = python -m fleet_core add README.md | ConvertFrom-Json
python -m fleet_core search "整体架构" $doc.entry
python -m fleet_core summary
```

同样的命令在 Linux 或 macOS 上可换用 `python3`。每个引用包含文档摘要、行号和原文区间。使用 `python -m fleet_core brief <运行编号>` 读取逐本证据汇编。原文按关键词检索，默认不会调用大模型。

## 让 Agent 安装

```text
请在我的可写工作目录克隆 https://github.com/wangsiyi7/NotebookLM-Fleet-Core ，核对 README 和 Python 版本，用独立数据目录导入仓库的 README.md，检索“整体架构”并验证原文引用。不得复制浏览器会话或上传任何私人文档。
```

## 快速登录模式

本地资料无需登录。Google 笔记本需通过 [桌面端账号与同步](https://github.com/wangsiyi7/NotebookLM-Fleet-Desktop#快速登录模式) 绑定账号。浏览器发现、官方 OAuth 授权和原生会话分别展示。桌面版管理登录和网络，核心只接收已限定的访问关系与操作结果。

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

```shell
python -m pip install -e ".[test,agent]"
python -m pytest -q
python -m fleet_core mcp
```

`mcp` 子命令通过标准输入输出等待客户端连接。核心依赖为零，测试和 MCP 需安装对应可选依赖。[执行器](fleet_core/engine.py) · [协议](fleet_core/contracts.py) · [本地检索](fleet_core/retrieval.py) · [数据层](fleet_core/store.py) · [终端回执](fleet_core/device.py)

## 来源与许可

延续 [NotebookLM-Fleet](https://github.com/wangsiyi7/NotebookLM-Fleet) 的本机优先和多账号思路，采用 [MIT 许可](LICENSE)。接口设计参考 [MCP 工具规范](https://modelcontextprotocol.io/docs/learn/server-concepts)、[Langfuse 提示词版本](https://langfuse.com/docs/prompt-management/features/prompt-version-control) 与 [Google 官方 Notebook MCP](https://developers.google.com/notebook/docs/mcp)。第三方服务与 SDK 的可用范围以实际接口和授权为准。
