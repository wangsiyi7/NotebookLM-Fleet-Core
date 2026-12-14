"""部署清单和健康探针使用标准库验证。核心测试环境无需预装 Waitress 或 Docker。"""
from __future__ import annotations

import ast
from pathlib import Path
import re
import shlex
from threading import Thread
from wsgiref.simple_server import make_server

import pytest

from deploy import wsgi
from fleet_core.engine import Workspace
from fleet_core.webhost import create_app

ROOT = Path(__file__).resolve().parents[1]


def test_compose_restricts_host_and_keeps_data_separate():
    config = (ROOT / "compose.yaml").read_text("utf-8")
    lines = {line.strip() for line in config.splitlines()}
    assert {'host_ip: "127.0.0.1"', 'published: "${FLEET_PORT:-8788}"', "- target: 8788"} <= lines
    assert {"- workspace:/var/lib/fleet-core", "workspace:", "read_only: true",
            'user: "10001:10001"', "- ALL", "- no-new-privileges:true"} <= lines
    assert all(field not in config for field in ("network_mode", "privileged:", "0.0.0.0", "docker.sock", "env_file"))


def test_image_contains_only_required_modules_and_assets():
    instructions = (ROOT / "Dockerfile").read_text("utf-8").replace("\\\n", " ")
    sources = set()
    for row in instructions.splitlines():
        if row.startswith("COPY "):
            sources.update(shlex.split(row)[1:-1])
        assert not row.startswith("ADD ")
    rules = [line for line in (ROOT / ".dockerignore").read_text("utf-8").splitlines()
             if line and not line.startswith("#")]
    assert rules[0] == "**"
    assert {line[1:] for line in rules if line.startswith("!") and not line.endswith("/")} == sources | {"Dockerfile"}
    assert all((ROOT / name).is_file() and not (ROOT / name).is_symlink() for name in sources)
    assert {"LICENSE", "deploy/requirements.txt", "deploy/wsgi.py"} <= sources
    assert {"fleet_core/web/" + name for name in (
        "index.html", "model.js", "workspace.js", "shell.css", "workspace.css"
    )} <= sources
    for name in sources:
        assert name in {"LICENSE", "deploy/requirements.txt", "deploy/wsgi.py"} or re.fullmatch(
            r"fleet_core/(?:[a-z_]+\.py|web/[a-z]+\.(?:html|css|js))", name
        )
        if name.startswith("fleet_core/") and name.endswith(".py"):
            for node in ast.walk(ast.parse((ROOT / name).read_text("utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module:
                    assert "fleet_core/" + node.module + ".py" in sources
    assert {"fleet_core/__main__.py", "fleet_core/agent.py"}.isdisjoint(sources)
    assert "USER 10001:10001" in instructions and "HEALTHCHECK " in instructions
    assert "install -d -o 10001 -g 10001 -m 0700 /var/lib/fleet-core/workspace" in instructions
    assert "--require-hashes" in instructions and "--only-binary=:all:" in instructions
    assert (ROOT / "deploy/requirements.txt").read_text("ascii").strip() == (
        "waitress==3.0.2 --hash=sha256:c56d67fd6e87c2ee598b76abdd4e96cfad1f24cacdea5078d382b1f9d7b5ed2e"
    )


def test_direct_wsgi_binding_is_loopback_only():
    config = wsgi.options()
    assert config["host"] == "127.0.0.1" and config["port"] == 8788
    assert config["max_request_body_size"] == 9_000_001 and config["threads"] == 4
    assert not config["expose_tracebacks"] and config["clear_untrusted_proxy_headers"]
    assert "trusted_proxy" not in config
    with pytest.raises(ValueError):
        wsgi.options(0, container=True)
    with pytest.raises(ValueError):
        wsgi.options(True)


def test_healthcheck_reaches_real_http_workspace(tmp_path):
    with make_server("127.0.0.1", 0, create_app(Workspace(tmp_path / "trial"))) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            assert wsgi.healthcheck(server.server_port)
        finally:
            server.shutdown()
            thread.join(timeout=5)
    assert not thread.is_alive()
