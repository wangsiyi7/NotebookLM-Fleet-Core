"""使用临时工作区和协议边界测试，不访问任何真实账号。"""
import asyncio
import json
import sqlite3
from dataclasses import replace
import pytest

from fleet_core.agent import tools
from fleet_core.contracts import Entry, Problem, digest
from fleet_core.engine import Workspace
from fleet_core.store import Store

KEY = "1" * 32


def run(coro):
    return asyncio.run(coro)


def target(entry, ids=None):
    return {"entry": entry, "source_ids": ids}


def test_document_roundtrip_replay(tmp_path):
    w = Workspace(tmp_path)
    text = " \n📖 研究方法包含原文核验。\n\n "
    doc = w.store.add_document("论文", text)
    assert w.store.add_document("副本", text)["reused"]
    assert doc["sha"] == digest(text)
    scope = [target(doc["entry"])]
    result = run(w.execute(KEY, scope, "原文核验"))
    assert result["state"] == "done" and not result["replayed"]
    ref = result["items"][0]["references"][0]
    assert ref["quote"] == text[ref["start"]:ref["end"]]
    assert ref["sha"] == digest(text) and "第 2 行" in run(w.brief(KEY))["markdown"]
    assert run(Workspace(tmp_path).execute(KEY, scope, "原文核验"))["replayed"]
    with pytest.raises(Problem, match="请求编号"):
        run(w.execute(KEY, scope, "改变问题"))
    w.store.remove_document(doc["entry"])
    assert run(w.receipt(KEY))["state"] == "removed"
    assert run(w.execute(KEY, scope, "原文核验"))["state"] == "removed"
    assert w.store.add_document("再导入", text)["entry"] != doc["entry"]


def test_prompt_revisions_and_no_recursion(tmp_path):
    w = Workspace(tmp_path)
    row = w.store.save_prompt("简报", "回答 {{topic}}", 0)
    assert row["version"] == 1
    val = w.preview("{{topic}}", "简报")
    assert val["text"] == "回答 {{topic}}"
    w.store.save_prompt("简报", "列举 {{topic}}", 1)
    assert w.preview("{{topic}}", "简报", 1) == val
    with pytest.raises(Problem, match="更新"):
        w.store.save_prompt("简报", "写 {{topic}}", 1)
    for template in ("空", "{{topic}}{{topic}}", "{{x}}{{topic}}", " {{topic}}}}"):
        with pytest.raises(Problem):
            w.store.save_prompt("新", template, 0)
    with pytest.raises(Problem):
        w.preview("问题", "简报", True)


def test_collection_compare_swap(tmp_path):
    w = Workspace(tmp_path)
    a = w.store.add_document("材料甲", "测试甲")["entry"]
    b = w.store.add_document("材料乙", "测试乙")["entry"]
    first = run(w.save_collection("集合", [target(a)]))
    assert first["revision"] == 1
    with pytest.raises(Problem):
        run(w.save_collection("集合", [target(b)]))
    assert run(w.save_collection("集合", [target(a), target(b)], 1))["revision"] == 2
    assert len(Workspace(tmp_path).store.collections()[0]["targets"]) == 2
    with pytest.raises(Problem):
        w.store.remove_collection("集合", 1)
    w.store.remove_collection("集合", 2)
    assert w.store.collections() == []


@pytest.mark.parametrize("scope", [[], [target("unknown")], [{}], [target("doc", [])], [target("a", [""])],
                                    [target("a", ["x", "x"])], [target("a"), target("a")],
                                    [target(str(i)) for i in range(13)], [{"entry": "a"}]])
def test_invalid_scopes_fail_closed(tmp_path, scope):
    w = Workspace(tmp_path)
    with pytest.raises(Problem):
        run(w.execute(KEY, scope, "范围"))
    assert not w.store.recent()


def test_partial_no_match_and_key(tmp_path):
    w = Workspace(tmp_path)
    a = w.store.add_document("a", "短讯\n白鹤迁徙")["entry"]
    b = w.store.add_document("b", "太阳黑子")["entry"]
    steps = [target(a), target(b)]
    result = run(w.execute(KEY, steps, "白鹤"))
    assert result["state"] == "partial"
    assert [r["state"] for r in result["items"]] == ["done", "no_match"]
    assert run(w.execute("b"*32, steps, "海洋"))["state"] == "no_match"
    event = dict(v=1, event_id=KEY, preset="library.summary")
    assert run(w.key(event))["result"] == run(w.summary())
    assert run(Workspace(tmp_path).key(event))["replayed"]
    assert "白鹤" not in json.dumps(run(w.key(event)), ensure_ascii=False)


def test_prevent_foreign_database(tmp_path):
    with sqlite3.connect(tmp_path / "knowledge.sqlite3") as conn:
        conn.execute("CREATE TABLE my_data (key TEXT)")
        conn.execute("INSERT INTO my_data VALUES('untouched')")
    with pytest.raises(Problem):
        Store(tmp_path)
    with sqlite3.connect(tmp_path / "knowledge.sqlite3") as conn:
        assert conn.execute("SELECT key FROM my_data").fetchone()[0] == "untouched"
        assert len(list(conn.execute("SELECT name FROM sqlite_master"))) == 1


class ContractProvider:
    """隔离云服务，专门向执行器注入可重现的异常与权限变化。"""
    def __init__(self):
        self.books = [Entry("one", "book-1", "一", "A", "甲", "notebook", "owner", 2),
                      Entry("shared", "book-1", "一", "B", "乙", "notebook", "editor", 2),
                      Entry("two", "book-2", "二", "B", "乙", "notebook", "owner", 2)]
        self.mode = ""
        self.calls = []

    async def catalog(self):
        return self.books, [{"id": "A"}, {"id": "B"}]

    async def sources(self, entry):
        return [{"id": "source", "title": "本书来源"}]

    async def capabilities(self):
        return {}

    async def ask(self, entry, prompt, source_ids, conversation_id):
        self.calls.append((entry.entry, source_ids, conversation_id))
        await asyncio.sleep(0.01)
        if self.mode == "timeout":
            raise TimeoutError("hidden upstream error")
        return {"answer": "" if self.mode == "blank" else "引用[1]", "conversation_id": "thread",
                "turn": 1, "used_sources": ["source"], "raw_response": "hidden response",
                "references": [] if self.mode == "no_ref" else [
                    {"source_id": "cross" if self.mode == "cross" else "source", "quote": "证据", "secret": "hidden"}]}


def test_federation_and_access(tmp_path):
    adapter = ContractProvider()
    w = Workspace(tmp_path, adapter)
    assert run(w.summary())["notebooks"] == 2
    with pytest.raises(Problem, match="共享"):
        run(w.plan([target("one"), target("shared")], "例"))
    targets = [target("one", ["source"]), target("two")]
    with pytest.raises(Problem, match="确认"):
        run(w.execute(KEY, targets, "例"))
    assert not adapter.calls
    plan = run(w.plan(targets, "例"))
    assert plan["cloud_calls"] == 2
    row = run(w.execute(KEY, targets, "例", approval=plan["approval"]))
    assert row["state"] == "done" and "hidden" not in json.dumps(row)
    assert len(adapter.calls) == 2
    assert "[1.1]" in run(w.brief(KEY))["markdown"] and "[2.1]" in run(w.brief(KEY))["markdown"]
    adapter.books[0] = replace(adapter.books[0], readable=False)
    redacted = run(w.receipt(KEY))
    assert redacted["restricted"] and "answer" not in redacted["items"][0]
    assert run(w.execute(KEY, targets, "例"))["replayed"]
    assert len(adapter.calls) == 2


def test_follow_is_narrow_and_explicit(tmp_path):
    adapter = ContractProvider()
    w = Workspace(tmp_path, adapter)
    scope = [target("one", ["source"])]
    approval = run(w.plan(scope, "首问"))["approval"]
    run(w.execute(KEY, scope, "首问", approval=approval))
    for wrong in ([target("one")], [target("shared", ["source"])], [target("two", ["source"])]):
        with pytest.raises(Problem):
            run(w.plan(wrong, "续问", follow=KEY))
    next_plan = run(w.plan(scope, "续问", follow=KEY))
    run(w.execute("2"*32, scope, "续问", follow=KEY, approval=next_plan["approval"]))
    assert adapter.calls == [("one", ("source",), None), ("one", ("source",), "thread")]


@pytest.mark.parametrize(("mode", "expected"), [("cross", "blocked"), ("timeout", "uncertain"),
                                               ("blank", "blocked"), ("no_ref", "done")])
def test_untrusted_results(tmp_path, mode, expected):
    adapter = ContractProvider()
    adapter.mode = mode
    w = Workspace(tmp_path, adapter)
    scope = [target("one")]
    plan = run(w.plan(scope, "提问"))
    result = run(w.execute(KEY, scope, "提问", approval=plan["approval"]))
    assert result["state"] == expected
    assert "hidden" not in json.dumps(result)
    if mode == "no_ref":
        assert "未收到可核验引用" in run(w.brief(KEY))["markdown"]


def test_concurrent_replay(tmp_path):
    adapter = ContractProvider()
    w = Workspace(tmp_path, adapter)

    async def check():
        args = (KEY, [target("one")], "问题")
        result = await w.plan(*args[1:])
        return await asyncio.gather(*(w.execute(*args, approval=result["approval"]) for _ in range(5)))
    results = run(check())
    assert len(adapter.calls) == 1 and sum(row["replayed"] for row in results) == 4


def test_unknown_ops_and_mcp_boundary(tmp_path):
    w = Workspace(tmp_path, ContractProvider())
    for op, args in [("__dict__", {}), ("store.connection", {}), ("library.summary", {"admin": True})]:
        with pytest.raises(Problem):
            run(w.command(op, args))
    functions = {t.__name__: t for t in tools(w)}
    assert sorted(functions) == ["fleet_library", "fleet_prompt", "fleet_search", "fleet_summary"]
    with pytest.raises(Problem):
        run(functions["fleet_search"](KEY, ["one"], "跨号"))
    assert not w.provider.calls


def test_follow_freezes_previously_all_sources(tmp_path):
    adapter = ContractProvider()
    w = Workspace(tmp_path, adapter)
    scope = [target("one")]
    approval = run(w.plan(scope, "首问"))["approval"]
    run(w.execute(KEY, scope, "首问", approval=approval))
    plan = run(w.plan(scope, "续问", follow=KEY))
    assert plan["items"][0]["locked_ids"] == ["source"]
    run(w.execute("2"*32, scope, "续问", follow=KEY, approval=plan["approval"]))
    assert adapter.calls[-1] == ("one", ("source",), "thread")


def test_document_removal_preview_and_collections(tmp_path):
    w = Workspace(tmp_path)
    a = w.store.add_document("甲", "本地文件第一份")["entry"]
    b = w.store.add_document("乙", "本地文件第二份")["entry"]
    run(w.save_collection("混合", [target(a), target(b)]))
    one = run(w.command("document.impact", {"entry": a}))
    run(w.save_collection("单条", [target(a)]))
    run(w.execute(KEY, [target(a), target(b)], "本地文件"))
    with pytest.raises(Problem):
        run(w.command("document.remove", {"entry": a, "fingerprint": one["fingerprint"]}))
    two = w.store.impact(a)
    assert two["runs"] == 1 and two["empty"] == ["单条"]
    run(w.command("document.remove", {"entry": a, "fingerprint": two["fingerprint"]}))
    sets = w.store.collections()
    assert len(sets) == 1 and sets[0]["revision"] == 2 and sets[0]["targets"] == [target(b)]


def test_not_logged_in_does_not_revoke_other_answers(tmp_path):
    p = ContractProvider()
    p.books[2] = replace(p.books[2], blocked="登录", readable=False)
    w = Workspace(tmp_path, p)
    scope = [target("one"), target("two")]
    result = run(w.execute(KEY, scope, "出示证据", approval=run(w.plan(scope, "出示证据"))["approval"]))
    assert result["state"] == "partial" and not result.get("restricted")
    assert result["items"][1]["state"] == "blocked" and result["items"][1]["reason"] == "登录"
