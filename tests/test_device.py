"""终端只可读取四个汇总值。重启、重发和中断都不得重复执行。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from fleet_core.device import DeviceBridge

EVENT = {"v": 1, "event_id": "1234567890abcdef" * 2, "preset": "library.summary"}
COUNTS = {"accounts": 0, "notebooks": 5, "documents": 12, "collections": 3}


def _unexpected():
    pytest.fail("重复事件不应再次调用执行器")


def test_receipt_redacts_result_and_survives_restart(tmp_path):
    path = tmp_path / "device.sqlite"
    device = DeviceBridge(path)
    first = device.dispatch(EVENT, lambda: {**COUNTS, "title": "private-title", "roles": ["editor"]})
    assert first == {**EVENT, "status": "done", "replayed": False, "result": COUNTS}
    first["result"]["documents"] = 999
    again = DeviceBridge(path).dispatch(EVENT, _unexpected)
    assert again == {**EVENT, "status": "done", "replayed": True, "result": COUNTS}
    assert b"private-title" not in path.read_bytes()


@pytest.mark.parametrize("event", [
    None, [], {}, {"v": 1}, {**EVENT, "v": True}, {**EVENT, "v": 1.0}, {**EVENT, "v": 2},
    {**EVENT, "event_id": "A" * 32}, {**EVENT, "event_id": "a" * 31},
    {**EVENT, "event_id": "a" * 32 + "\n"}, {**EVENT, "event_id": None},
    {**EVENT, "preset": "studio.generate"}, {**EVENT, "args": {}}, {**EVENT, "access_token": "private"},
])
def test_only_v1_exact_preset_allowed(tmp_path, event):
    device = DeviceBridge(tmp_path / "device.sqlite")
    with pytest.raises(ValueError) as exc:
        device.dispatch(event, _unexpected)
    assert "private" not in str(exc.value)
    assert device.dispatch(EVENT, lambda: COUNTS)["status"] == "done"


@pytest.mark.parametrize("bad", [None, {}, [], *(
    {**COUNTS, "documents": value} for value in (-1, True, 0.0, "12", 2**63)
)])
def test_invalid_summary_is_not_a_success(tmp_path, bad):
    path = tmp_path / "device.sqlite"
    result = DeviceBridge(path).dispatch(EVENT, lambda: bad)
    assert result == {**EVENT, "status": "failed", "replayed": False, "result": None}
    assert DeviceBridge(path).dispatch(EVENT, _unexpected) == {**result, "replayed": True}


def test_callback_exception_stays_private_and_is_not_retried(tmp_path):
    def broken():
        raise RuntimeError("sensitive-message")

    path = tmp_path / "device.sqlite"
    result = DeviceBridge(path).dispatch(EVENT, broken)
    assert result == {**EVENT, "status": "failed", "replayed": False, "result": None}
    assert DeviceBridge(path).dispatch(EVENT, _unexpected) == {**result, "replayed": True}
    assert b"sensitive-message" not in path.read_bytes()


def test_concurrent_redelivery_during_callback(tmp_path):
    path = tmp_path / "device.sqlite"
    entered, finish = Event(), Event()

    def slow_summary():
        entered.set()
        if not finish.wait(timeout=10):
            pytest.fail("按键回调期间有未释放的写锁")
        return COUNTS

    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(DeviceBridge(path).dispatch, EVENT, slow_summary)
        try:
            assert entered.wait(timeout=5)
            assert DeviceBridge(path).dispatch(EVENT, _unexpected) == {
                **EVENT, "status": "pending", "replayed": True, "result": None,
            }
        finally:
            finish.set()
        assert first.result(timeout=5)["status"] == "done"
    assert DeviceBridge(path).dispatch(EVENT, _unexpected)["result"] == COUNTS


def test_interruption_expires_to_uncertain_without_retry(tmp_path, monkeypatch):
    def interrupted():
        raise KeyboardInterrupt

    path = tmp_path / "device.sqlite"
    monkeypatch.setattr("fleet_core.device.time", lambda: 1234.0)
    with pytest.raises(KeyboardInterrupt):
        DeviceBridge(path).dispatch(EVENT, interrupted)
    monkeypatch.setattr("fleet_core.device.time", lambda: 1294.0)
    assert DeviceBridge(path).dispatch(EVENT, _unexpected) == {
        **EVENT, "status": "uncertain", "replayed": True, "result": None,
    }
    monkeypatch.setattr("fleet_core.device.time", lambda: 1235.0)
    assert DeviceBridge(path).dispatch(EVENT, _unexpected)["status"] == "uncertain"
    new_event = {**EVENT, "event_id": "f" * 32}
    assert DeviceBridge(path).dispatch(new_event, lambda: COUNTS)["status"] == "done"
