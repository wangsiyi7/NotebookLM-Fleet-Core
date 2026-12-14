# 操作协议 v1

[使用手册](../README.md) · [执行器](../fleet_core/engine.py) · [访问关系](../fleet_core/contracts.py) · [桌面宿主](https://github.com/wangsiyi7/NotebookLM-Fleet-Desktop)

## 入口与数据范围

| 入口 | 可执行内容 | 信任范围 |
| --- | --- | --- |
| `Workspace.command(operation, args)` | 名称需在当前命令表内，所有参数按函数签名校验 | 嵌入方控制固定的数据目录与 Provider |
| `python -m fleet_core command` | 从标准输入读取单个 JSON 对象 | 当前本机用户选择的目录 |
| `POST /api/knowledge/v1/{operation}` | JSON 请求体只含参数，接口按入口收窄 | 同源页面，工作区标头 `X-Fleet-Workspace: 1`，独立版还需 Origin |
| `python -m fleet_core mcp` | 统计、文档清单、提示词渲染、本地检索 | 指定工作区，Agent 只能调用已注册工具 |
| `python -m fleet_core key` | 仅 `library.summary` | 本机受限按键，不对外提供任意命令 |

操作入口由调用方决定，不能在请求里提供通道 URL、浏览器配置文件或用户令牌。HTTP 接口只接受单用户环境的本机请求，工作区标头用于识别协议。不要把它当作网络身份认证方案。

## 原子操作

| 名称 | 输入重点 | 输出与影响 |
| --- | --- | --- |
| `workspace.state`、`library.summary` | 空对象 | 状态包含当前索引、集合、模板与最近运行，统计只返回四项计数 |
| `capabilities.list` | 空对象 | 版本、命令名、本机执行器与宿主信息 |
| `document.add`、`document.get` | 标题和原文，或资料标识 | 本机追加和原文回读。按原始正文 SHA-256 去重 |
| `document.impact`、`document.remove` | 标识与删除影响摘要 | 先核对关联集合及混合结果，范围变更时拒绝删除 |
| `collection.save`、`collection.remove` | 名称、访问关系、基准修订号 | 只有同一修订可更新。移除集合不会删除原文 |
| `prompt.draft`、`prompt.save`、`prompt.render` | 模板、基准版本、输入内容 | 试填不写入，保存追加版本。只允许一个 `{{topic}}` |
| `source.list` | 明确的一条访问关系 | 本地文档或原生会话当前可用的来源 |
| `research.plan`、`research.run` | 目标、问题、版本及确认摘要 | 预览后执行，逐本记录答复、原文位置与异常 |
| `run.get`、`run.brief` | 请求编号 | 读取回执和分组 Markdown 汇编，重新检查本机访问关系 |

桌面另提供 `catalog.sources`，基于官方 API 分页读取元数据。`studio.plan`、`studio.submit`、`studio.status` 使用已有编辑关系，必须复核提示词、来源和目标并明确确认后才能排队。终端事件使用专用受限入口。独立网页不注册这些桌面操作。

## 最短闭环

以下程序使用本仓库内的真实文件，不预装样例数据。在可写的仓库根目录运行。

```python
import asyncio
from pathlib import Path
from uuid import uuid4
from fleet_core.engine import Workspace

async def main():
    workspace = Workspace(Path("data"))
    doc = workspace.store.add_document("README", Path("README.md").read_text("utf-8"))
    args = dict(targets=[dict(entry=doc["entry"], source_ids=None)], topic="整体架构")
    plan = await workspace.plan(**args)
    key = uuid4().hex
    row = await workspace.execute(key, approval=plan["approval"], **args)
    assert row["state"] == "done"
    replay = await workspace.execute(key, **args)
    assert replay["replayed"]
    print((await workspace.brief(key))["markdown"])

asyncio.run(main())
```

在脚本或命令行中调用 `command` 时使用如下格式。

```json
{"operation":"prompt.render","args":{"name":"核对证据","version":1,"topic":"如何验证引用？"}}
```

## 几条不可省略的约束

- `entry` 是一次访问关系，`book` 是共享笔记本的合并依据。同轮最多 12 个不同目标。切换账号要重新选择，不能默默改用同一笔记本的另一个账号。
- `source_ids` 的空数组表示输入错误。显式 `null` 表示执行时的全部来源。指定来源或显式续聊时锁定实际标识，缺失即拒绝。原生 SDK 的默认问答可能延续当前会话。
- 同一请求编号与不同参数组合会发生冲突。同一编号重试返回原回执。若上游结果不确定，不自动重发，须到原生界面复核。该约束保证本机去重，无法为上游服务提供全局恰好一次语义。
- 本地原文位置采用从零开始、右端不含的 Python 字符下标，行号从 1 开始。原生位置沿用上游 UTF-16 单位，正文中的链接可能已遮蔽，不能以展示文本反推原文位置。
- `done` 代表本次检索或答复已经取得，原生回答仍可能缺少引用。`partial` 代表至少一个分支完成。`blocked`、`no_match`、`uncertain` 分别表示未执行或被拒绝、没有匹配、结果待核实。队列的“已提交”不能作为生成成功的依据。

## 软件按键

先在 CLI 使用 `python -m fleet_core key`，再使用 `python -m fleet_core key --event-id <上一步编号>`。同一事件应返回相同四项计数和 `replayed: true`。测试只涵盖软件接口。

```json
{"v":1,"event_id":"4dd9a74c9f064bffa522ee8b216eb394","preset":"library.summary"}
```

终端只能得到账号数、去重本数、文档数和集合数。设备重发须保留同一事件编号。超过 60 秒没有最终回执时，重新查询会标记为待核实。接入物理设备之前，应在网关实现设备身份、配对、撤销与最小权限。网页服务不充当公开设备网关，不接收任意脚本、账号密码或 OAuth 令牌。
