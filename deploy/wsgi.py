"""单用户 Compose 入口。外部发布地址由 compose.yaml 固定为宿主回环。"""
from __future__ import annotations

from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import signal
import sys

from fleet_core import __version__
from fleet_core.engine import Workspace
from fleet_core.webhost import create_app

PORT = 8788
DATA = Path("/var/lib/fleet-core/workspace")
ENTRY = Path("/opt/fleet/deploy/wsgi.py")


def healthcheck(port: int = PORT) -> bool:
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", "/healthz", headers={"Connection": "close"})
        response = conn.getresponse()
        return response.status == 200 and json.loads(response.read(1024)) == {
            "status": "ok", "service": "fleet-core", "version": __version__,
        }
    except (OSError, HTTPException, ValueError):
        return False
    finally:
        conn.close()


def options(port: int = PORT, *, container: bool = False) -> dict:
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("端口不合法")
    if container and (sys.platform != "linux" or os.geteuid() != 10001
                      or Path(__file__).resolve() != ENTRY or port != PORT):
        raise ValueError("容器监听仅供指定的非特权镜像入口使用")
    return {
        "host": "0.0.0.0" if container else "127.0.0.1", "port": port,
        "threads": 4, "connection_limit": 16, "backlog": 16,
        "channel_timeout": 30, "cleanup_interval": 5, "max_request_header_size": 16_384,
        # Waitress 3.0.2 对等于上限的请求也会拒绝，应用层最大为 9,000,000 字节。
        "max_request_body_size": 9_000_001, "clear_untrusted_proxy_headers": True,
        "expose_tracebacks": False, "log_socket_errors": False, "ident": "Fleet-Core",
    }


def make_server(root: Path, port: int = PORT, *, container: bool = False):
    settings = options(port, container=container)
    if container and (root != DATA or not DATA.is_dir() or DATA.resolve() != DATA):
        raise ValueError("缺少独立的工作区卷目录")
    from waitress import create_server

    return create_server(create_app(Workspace(root)), **settings)


def _shutdown(*_):
    # Waitress 的 run() 收到 KeyboardInterrupt 时会等待工作线程退出。
    raise KeyboardInterrupt


def main() -> int:
    if sys.argv[1:] == ["--healthcheck"]:
        return 0 if healthcheck() else 1
    if sys.argv[1:]:
        raise SystemExit("只支持 --healthcheck")
    os.umask(0o077)
    server = make_server(DATA, container=True)
    signal.signal(signal.SIGTERM, _shutdown)
    try:
        server.run()
    finally:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
