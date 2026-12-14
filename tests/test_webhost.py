"""独立网页入口的真实 HTTP 往返、WSGI 安全边界与工作区隔离。"""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from io import BytesIO
import json
import queue
import threading

import pytest

from fleet_core import __version__, webhost
from fleet_core.engine import Workspace

API = "/api/knowledge/v1/"
HOST = "127.0.0.1:8788"


@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path / "local")


def call(app, op="library.summary", body=b"{}", **updates):
    env = {"REQUEST_METHOD": "POST", "PATH_INFO": API + op,
           "wsgi.url_scheme": "http", "HTTP_HOST": HOST, "HTTP_ORIGIN": "http://" + HOST,
           "HTTP_X_FLEET_WORKSPACE": "1", "CONTENT_TYPE": "application/json; charset=utf-8",
           "CONTENT_LENGTH": str(len(body)), "wsgi.input": BytesIO(body)}
    for key, value in updates.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    response = []
    data = b"".join(app(env, lambda status, headers: response.extend([int(status.split()[0]), dict(headers)])))
    status, headers = response
    assert headers["Cache-Control"] == "no-store"
    assert not any(name.lower().startswith("access-control-") for name in headers)
    return status, headers, data


def test_real_http_and_shutdown(workspace, monkeypatch, capsys):
    made = queue.Queue()
    factory = webhost.make_server

    def server(*args):
        instance = factory(*args)
        made.put(instance)
        return instance

    monkeypatch.setattr(webhost, "make_server", server)
    thread = threading.Thread(target=webhost.serve, args=(workspace, 0), daemon=True)
    thread.start()
    instance = made.get(timeout=10)
    host, port = instance.server_address
    assert host == "127.0.0.1" and port > 0
    origin = f"http://{host}:{port}"

    def request(method, path, args=None, **extra):
        headers = {"Origin": origin, "X-Fleet-Workspace": "1", "Content-Type": "application/json"}
        conn = HTTPConnection(host, port, timeout=10)
        try:
            conn.request(method, path, json.dumps(args) if args is not None else None,
                         {**headers, **extra} if method == "POST" else extra)
            res = conn.getresponse()
            return res.status, json.loads(res.read())
        finally:
            conn.close()

    try:
        health = {"status": "ok", "service": "fleet-core", "version": __version__}
        assert request("GET", "/healthz") == (200, health)
        with pytest.raises(OSError):
            with factory(host, port, webhost.create_app(workspace), webhost._Server, webhost._Handler):
                pytest.fail("不允许复用另一个实例的监听端口")
        duplicate = HTTPConnection(host, port, timeout=10)
        try:
            duplicate.putrequest("POST", API + "library.summary?private-input")
            duplicate.putheader("Content-Length", "0")
            duplicate.putheader("Content-Length", "1")
            duplicate.endheaders()
            assert duplicate.getresponse().status == 400
        finally:
            duplicate.close()
        assert request("GET", "/healthz", Host="127.0.0.1:1")[0] == 403
        assert request("POST", API + "document.add", {}, Origin="https://other.example")[0] == 403
        status, added = request("POST", API + "document.add", {"title": "目录", "body": "第一行\n同步协议说明"})
        assert status == 200 and not added["reused"]
        entry = added["entry"]
        run = {"topic": "同步协议", "request_id": "7" * 32,
               "targets": [{"entry": entry, "source_ids": [entry]}]}
        status, report = request("POST", API + "research.run", run)
        assert status == 200 and report["state"] == "done"
        assert report["items"][0]["references"][0]["line"] == 2
        assert request("POST", API + "research.run", run)[1]["replayed"]
        assert request("POST", API + "document.remove", {"entry": entry})[0] == 400
        status, impact = request("POST", API + "document.impact", {"entry": entry})
        assert status == 200 and impact["runs"] == 1
        confirmation = {"entry": entry, "fingerprint": impact["fingerprint"]}
        assert request("POST", API + "document.remove", confirmation)[0] == 200
        status, error = request("POST", API + "document.get", {"entry": entry})
        assert status == 404 and error["error"] == "no_document" and error["detail"]
    finally:
        instance.shutdown()
        thread.join(timeout=10)
    assert not thread.is_alive() and instance.socket.fileno() == -1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {**health, "url": origin + "/"}
    assert not captured.err


def test_only_local_commands(workspace):
    app = webhost.create_app(workspace)
    for op in ("key", "device.key", "studio.generate", "accounts.list", "command", "../document.get"):
        assert call(app, op)[0] == 404
    assert call(app, REQUEST_METHOD="OPTIONS")[0] == 405
    assert call(app, REQUEST_METHOD="GET")[0] == 405
    assert call(app, REQUEST_METHOD="GET", PATH_INFO="/api/system/info")[0] == 404
    workspace.provider = object()
    with pytest.raises(ValueError):
        webhost.create_app(workspace)
    assert call(app)[0] == 404


@pytest.mark.parametrize("kwargs", [
    {"HTTP_ORIGIN": None}, {"HTTP_ORIGIN": "null"}, {"HTTP_ORIGIN": "http://localhost:8788"},
    {"HTTP_ORIGIN": "http://127.0.0.1:8789"}, {"HTTP_ORIGIN": "http://" + HOST + "/"},
    {"HTTP_X_FLEET_WORKSPACE": None}, {"HTTP_X_FLEET_WORKSPACE": "0"},
    {"HTTP_HOST": "other.example", "HTTP_ORIGIN": "http://other.example", "HTTP_X_FORWARDED_HOST": HOST},
    {"HTTP_HOST": "localhost.example:8788", "HTTP_ORIGIN": "http://localhost.example:8788"},
    {"HTTP_HOST": None}, {"HTTP_HOST": "127.0.0.1:99999"},
    {"HTTP_SEC_FETCH_SITE": "cross-site"}, {"HTTP_SEC_FETCH_SITE": "same-site"},
    {"HTTP_ORIGIN": "https://" + HOST, "HTTP_X_FORWARDED_PROTO": "https"},
])
def test_origin_and_host(workspace, kwargs):
    assert call(webhost.create_app(workspace), **kwargs)[0] == 403


def test_wsgi_port_mapping_does_not_trust_forwarded_headers(workspace):
    result = call(webhost.create_app(workspace), SERVER_PORT="8000", HTTP_HOST="localhost:8788",
                  HTTP_ORIGIN="http://localhost:8788", HTTP_X_FORWARDED_HOST="other.example")
    assert result[0] == 200 and json.loads(result[2])["documents"] == 0


@pytest.mark.parametrize("kwargs,code", [
    ({"CONTENT_TYPE": "text/plain"}, 415), ({"CONTENT_TYPE": "application/jsonp"}, 415),
    ({"CONTENT_TYPE": "application/json;charset=utf-16"}, 415),
    ({"HTTP_TRANSFER_ENCODING": "chunked"}, 415), ({"HTTP_CONTENT_ENCODING": "gzip"}, 415),
    ({"CONTENT_LENGTH": None}, 411), ({"CONTENT_LENGTH": "-1"}, 411),
    ({"CONTENT_LENGTH": "9000001"}, 413), ({"CONTENT_LENGTH": "20"}, 400),
    ({"body": b"[]"}, 400), ({"body": b"\xff"}, 400), ({"body": b"{"}, 400),
    ({"body": b'{"x":1,"x":2}'}, 400), ({"body": b'{"x":NaN}'}, 400),
])
def test_strict_json_and_length(workspace, kwargs, code):
    status, _, body = call(webhost.create_app(workspace), **kwargs)
    assert status == code and set(json.loads(body)) == {"error", "detail"}


def test_assets_restricted_and_no_inline(workspace, monkeypatch, tmp_path):
    monkeypatch.setattr(webhost, "_WEB", tmp_path)
    app = webhost.create_app(workspace)
    assert call(app, REQUEST_METHOD="GET", PATH_INFO="/")[0] == 503
    for name in ("index.html", "model.js", "workspace.js", "workspace.css", "shell.css"):
        (tmp_path / name).write_text(name, encoding="utf-8")
        path = "/" if name == "index.html" else "/knowledge-ui/" + name
        status, headers, body = call(app, REQUEST_METHOD="GET", PATH_INFO=path, HTTP_ORIGIN=None)
        assert status == 200 and body == name.encode()
        csp = headers["Content-Security-Policy"]
        assert "unsafe-inline" not in csp and "frame-ancestors 'none'" in csp
        assert headers["X-Content-Type-Options"] == "nosniff"
    assert call(app, REQUEST_METHOD="GET", PATH_INFO="/knowledge")[2] == b"index.html"
    for path in ("/knowledge-ui/index.html", "/knowledge-ui/../index.html", "/webhost.py", "/.env"):
        assert call(app, REQUEST_METHOD="GET", PATH_INFO=path)[0] == 404


def test_bounded_parallelism_and_error_privacy(workspace, monkeypatch):
    ready, finish = threading.Barrier(5), threading.Event()

    async def blocked(*args):
        ready.wait(timeout=10)
        finish.wait(timeout=10)
        raise RuntimeError("should-remain-private")

    app = webhost.create_app(workspace)
    monkeypatch.setattr(workspace, "command", blocked)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(call, app) for _ in range(4)]
        try:
            ready.wait(timeout=10)
            assert call(app)[0] == 503
        finally:
            finish.set()
        for f in futures:
            status, _, data = f.result(timeout=10)
            assert status == 500 and b"should-remain-private" not in data


@pytest.mark.parametrize("port", [True, -1, 65536, "8788"])
def test_invalid_listen_port(workspace, port):
    with pytest.raises(ValueError):
        webhost.serve(workspace, port)
