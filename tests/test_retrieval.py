"""仅使用内联文本验证本地引用检索，不访问用户文件。"""
import pytest

from fleet_core.retrieval import MAX_QUERY, MAX_RESULTS, MAX_TEXT, search


def test_multilingual_and_question():
    text = "计划设立调度队列。\n下一阶段进行调度策略更新。\n跨账号策略需复查。"
    result = search(text, "请问，如何更新调度策略？")
    assert result[0]["quote"] == "下一阶段进行调度策略更新。"
    assert result[0]["score"] > result[1]["score"] > 0
    assert len(result) == 3
    assert search("有水则灵", "水？")[0]["quote"] == "有水则灵"
    assert search("中文里的OAuth和SSL参数。\nOAuth 选项。", "What is oauth / SSL?")[0]["line"] == 1


def test_offsets_and_original_spelling():
    text = "🧭\r\n  \t第一处 eDgE 用户端。\r\n\r第二处 EDGE 资料。\n\n \tEDGE\t "
    result = search(text, "Edge")
    assert {r["line"] for r in result} == {2, 4, 6}
    assert result[0]["line"] == 6
    assert {r["quote"] for r in result} == {"第一处 eDgE 用户端。", "第二处 EDGE 资料。", "EDGE"}
    for hit in result:
        assert set(hit) == {"quote", "start", "end", "line", "score"}
        assert text[hit["start"] : hit["end"]] == hit["quote"]


@pytest.mark.parametrize("query", ["", " \t", "?! ——", "请问，是什么？", "how does it work?"])
def test_no_matches_for_empty_or_unrelated(query):
    assert search("请问，这是怎么回事？ How does it fit?", query) == []


def test_word_boundary_and_duplicate_lines():
    text = "uncatalogued\ncatapult\nCAT\nCAT\nCAT 123\ncat 456"
    result = search(text, "The cat", 2)
    assert [(r["quote"], r["line"]) for r in result] == [("CAT", 3), ("CAT 123", 5)]
    assert search("catalog catapult", "cat") == []
    assert search("", "任意") == []


def test_long_line_boundary_and_tail():
    text = "甲" * 398 + "跨账号笔记本" + "乙" * 1200 + "跨账号笔记本管理"
    result = search(text, "跨账号笔记本")
    assert len(result) == 2
    for hit in result:
        assert hit["line"] == 1 and len(hit["quote"]) <= 400
        assert "跨账号笔记本" in hit["quote"] == text[hit["start"] : hit["end"]]


def test_limit_and_large_input():
    text = "甲" * (MAX_TEXT - 2) + "结尾"
    assert search(text, "结尾")[0]["end"] == MAX_TEXT
    assert len(search("\n".join(f"要点 {i}" for i in range(80)), "要点")) == 5
    query = "".join(chr(0x4E00 + i) for i in range(MAX_QUERY))
    assert search(query[-15:], query)
    for invalid in [0, -1, True, 1.0, MAX_RESULTS + 1]:
        with pytest.raises(ValueError):
            search("查询", "查询", invalid)
    with pytest.raises(ValueError):
        search(text + "!", "甲")
    with pytest.raises(ValueError):
        search("甲", query + "甲")
    with pytest.raises(TypeError):
        search(None, "关键字")


def test_windows_do_not_create_false_boundaries_or_hide_distinct_hits():
    assert search(" " * 397 + "catapult", "cat") == []
    assert search(" " * 317 + "notcat" + " " * 200, "cat") == []
    text = "云端" + "甲" * 500 + "云端"
    hits = search(text, "云端")
    assert len(hits) == 2
    assert any(r["start"] == 0 for r in hits)
    assert any(r["end"] == len(text) for r in hits)


def test_short_lines_prefilter_keeps_case_and_mixed_matches():
    text = "一行\r\n" * 30000 + "Term 文本"
    assert search(text, "account") == []
    assert search(text, "无关") == []
    assert search(text, "TERM 无关")[0]["line"] == 30001
    assert search(text, "account 文本")[0]["line"] == 30001
