"""用仓库内两份真实文档验收本机网页。另需 Playwright 和 Chromium。

python -B scripts/verify_browser.py --work-root .runtime/check [--browser-exe <Chromium 路径>]
每次保留独立工作区供排查。只允许当前测试服务的回环地址，不连接个人浏览器。
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import queue
import re
import stat
import subprocess
import sys
import threading
import uuid

ROOT = Path(__file__).resolve().parents[1]


def prepare(folder: Path) -> Path:
    folder = Path(os.path.abspath(folder))
    if os.name == "nt":
        if folder.drive.upper() != "D:" or ":" in str(folder)[2:]:
            raise SystemExit("Windows 验收目录必须位于 D 盘")
        for node in (folder, *folder.parents):
            try:
                if node.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise SystemExit("验收路径不能包含联接点或符号链接")
            except FileNotFoundError:
                continue
    run = folder.resolve() / ("browser-" + uuid.uuid4().hex)
    run.mkdir(parents=True, mode=0o700)
    for name in ("TEMP", "TMP", "TMPDIR", "SQLITE_TMPDIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME"):
        os.environ[name] = str(run)
    os.environ.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD="1")
    sys.dont_write_bytecode = True
    print(f"独立验收目录 {run}", flush=True)
    return run


@contextmanager
def site(browser, run, errors):
    """只信任新进程回报的端口，超时或断言失败也要回收服务。"""
    args = [sys.executable, "-S", "-B", "-m", "fleet_core", "--data-dir", str(run / "data"),
            "serve", "--port", "0"]
    with subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, encoding="utf-8",
                          env={**os.environ, "PYTHONPATH": str(ROOT)}) as proc:
        try:
            ready = queue.Queue()
            threading.Thread(target=lambda: ready.put(proc.stdout.readline()), daemon=True).start()
            try:
                hello = json.loads(ready.get(timeout=20))
            except (queue.Empty, ValueError) as exc:
                raise RuntimeError("工作区启动超时或未返回地址") from exc
            url = hello["url"]
            assert hello["service"] == "fleet-core" and re.fullmatch(r"http://127\.0\.0\.1:\d+/", url)

            def local_only(route):
                if route.request.url.startswith(url):
                    route.continue_()
                else:
                    errors.append("检测到非本实例请求，已拦截")
                    route.abort()

            with browser.new_context(color_scheme="light", service_workers="block") as context:
                context.route("**/*", local_only)
                page = context.new_page()
                page.set_default_timeout(15_000)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("response", lambda r: errors.append(f"HTTP {r.status} {r.url}") if r.status >= 400 else None)
                page.goto(url)
                page.locator("fleet-research #work").wait_for()
                yield page
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


def verify(page, expect):
    ui = page.locator("fleet-research")
    docs = {}
    for name in ("README.md", "TASKS.md"):
        path = ROOT / name
        assert path.resolve() == path
        docs[name] = path.read_bytes().decode("utf-8-sig")
        ui.get_by_role("button", name="导入", exact=True).click()
        ui.locator("#docFile").set_input_files(path)
        expect(ui.locator("#docTitle")).to_have_value(name)
        ui.locator('[data-do="add-save"]').click()
        expect(ui.locator("#scope .target")).to_have_count(len(docs))

    ui.locator('[data-do="save-set"]').click()
    ui.locator("#setName").fill("项目资料")
    ui.locator('[data-do="set-save"]').click()
    expect(ui.locator("#selectionTitle")).to_have_text("项目资料")
    page.reload()
    ui.locator("#setMenu").select_option(label="项目资料 · 2 本")
    expect(ui.locator("#scope .target")).to_have_count(2)

    topic = next(word for word in ("本地", "资料", "研究", "集合") if all(word in s for s in docs.values()))
    ui.locator("#question").fill(topic)
    ui.locator('[data-do="edit-prompt"]').click()
    ui.locator("#pBody").fill("请列出关于{{topic}}的原文。")
    ui.locator('[data-do="prompt-preview"]').click()
    expect(ui.locator("#promptPeek")).to_have_text(f"请列出关于{topic}的原文。")
    ui.locator('[data-do="prompt-save"]').click()
    expect(ui.locator("#template option:checked")).to_have_text("直接提问 · v2")
    expect(ui.locator("#template")).to_contain_text("直接提问 · v1")

    ui.locator("#question").press("Control+Enter")
    expect(ui.locator("#result .target")).to_have_count(2)
    with page.expect_response("**/api/knowledge/v1/research.run") as response:
        ui.locator('[data-do="run-plan"]').click()
    result = response.value.json()
    assert result["state"] == "done" and result["prompt"]["version"] == 2
    assert {item["title"] for item in result["items"]} == docs.keys()
    answers = ui.locator("#result .answer")
    expect(answers).to_have_count(2)
    for i, item in enumerate(result["items"]):
        body = docs[item["title"]]
        for ref in item["references"]:
            assert body[ref["start"]:ref["end"]] == ref["quote"]
            assert topic in ref["quote"]
            assert len(re.findall(r"\r\n?|\n", body[:ref["start"]])) + 1 == ref["line"]
        answers.nth(i).locator('[data-do="quote"]').first.click()
        mark = ui.locator("dialog .original mark")
        expect(mark).to_be_visible()
        assert mark.text_content() == item["references"][0]["quote"]
        page.keyboard.press("Escape")

    ui.locator('[data-do="brief"]').click()
    brief = ui.locator("#brief").input_value()
    assert result["id"] in brief and all(name in brief for name in docs)
    page.keyboard.press("Escape")
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator("#appearance").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "obsidian")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "窄屏出现横向溢出"
    return result


def main():
    parser = argparse.ArgumentParser(description="Fleet Core 本机网页验收")
    parser.add_argument("--work-root", type=Path, required=True, help="创建独立验收目录的位置")
    parser.add_argument("--browser-exe", type=Path, help="现有 Chromium 可执行文件")
    args = parser.parse_args()
    if not __debug__:
        parser.error("请关闭 Python 优化模式，确保断言有效")
    run = prepare(args.work_root)
    try:
        from playwright.sync_api import expect, sync_playwright
    except ImportError as exc:
        raise SystemExit("请先在验收环境安装 Playwright 与 Chromium。") from exc

    expect.set_options(timeout=15_000)
    errors = []
    with sync_playwright() as pw:
        # 仅安装完整版 Chromium 时，Playwright 的默认无头专用程序可能不存在。
        binary = args.browser_exe
        if binary is None and Path(pw.chromium.executable_path).is_file():
            binary = pw.chromium.executable_path
        with pw.chromium.launch(headless=True, executable_path=binary,
                                args=["--no-proxy-server", "--disable-background-networking"]) as browser:
            with site(browser, run, errors) as page:
                result = verify(page, expect)
            with site(browser, run, errors) as page:
                page.locator('[data-tab="history"]').click()
                with page.expect_response("**/api/knowledge/v1/run.get") as saved:
                    page.locator(f'[data-rid="{result["id"]}"]').click()
                assert saved.value.json()["items"] == result["items"]
                expect(page.locator("#result .answer")).to_have_count(2)
    assert not errors, errors
    print("通过双文档导入、集合重载、模板修订、预览检索、原文高亮、汇编、窄屏深色与重启回查。")


if __name__ == "__main__":
    main()
