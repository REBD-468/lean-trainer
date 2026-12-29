import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from lean_trainer.cli import main
from lean_trainer.web import create_server

ROOT = Path(__file__).resolve().parents[1]
FAKE_LAKE = [sys.executable, str(Path(__file__).with_name("fake_lake.py"))]


@pytest.fixture
def server(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    conf = tmp_path / "c.toml"
    lake = "[" + ", ".join(f"'{a}'" for a in FAKE_LAKE) + "]"
    conf.write_text(
        f"lean_project = '{proj}'\nlake = {lake}\ndata_dir = '{tmp_path / 'data'}'\nopen_with_code = false\n",
        encoding="utf-8",
    )
    assert main(["--config", str(conf), "import", str(ROOT / "problems" / "core")]) == 0
    httpd, app = create_server(str(conf), port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield app, proj
    httpd.shutdown()
    httpd.server_close()


def _req(app, path, body=None, token=True, host=None):
    url = f"http://127.0.0.1:{app.port}{path}"
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
        if token:
            headers["X-Lean-Trainer-Token"] = app.token
    if host:
        headers["Host"] = host
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _j(resp):
    code, raw = resp
    return code, json.loads(raw)


def test_page_and_state(server):
    app, _ = server
    code, html = _req(app, "/")
    assert code == 200 and app.token.encode() in html and b"__LEAN_TRAINER_TOKEN__" not in html
    code, st = _j(_req(app, "/api/state"))
    assert code == 200 and st["totals"]["total"] == 58
    core = st["sets"][0]
    assert core["name"] == "core"
    assert {p["id"] for p in core["problems"] if p["template"]} == {"1.2", "2.3", "3.3", "4.5", "5.8", "6.4", "6.5", "7.8", "8.2", "8.4", "9.3"}


def test_security(server):
    app, _ = server
    assert _req(app, "/api/start", {"key": "core/1.1"}, token=False)[0] == 403
    assert _req(app, "/api/state", host="evil.example.com")[0] == 403
    assert _req(app, "/", host=f"evil.example.com:{app.port}")[0] == 403
    # 非 JSON 的 POST（跨站表单）被拒绝
    req = urllib.request.Request(
        f"http://127.0.0.1:{app.port}/api/start",
        data=b"key=core/1.1",
        headers={"Content-Type": "application/x-www-form-urlencoded", "X-Lean-Trainer-Token": app.token},
        method="POST",
    )
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=10)
    assert e.value.code == 415


def test_full_flow(server):
    app, proj = server
    code, r = _j(_req(app, "/api/problem?key=core/2.1"))
    assert code == 200 and r["file_exists"] is False and r["statement"].endswith("sorry")
    code, r = _j(_req(app, "/api/start", {"key": "core/2.1"}))
    assert code == 200 and r["created"] and r["problem"]["file_exists"]
    code, r = _j(_req(app, "/api/check", {"key": "core/2.1"}))
    assert code == 200 and r["passed"] is False and r["hints_left"] == 3
    code, r = _j(_req(app, "/api/hint", {"key": "core/2.1"}))
    assert len(r["problem"]["hints"]) == 1
    f = Path(r["problem"]["file"])
    f.write_text(f.read_text(encoding="utf-8").replace("  sorry", "  nlinarith [BAD]"), encoding="utf-8")
    code, r = _j(_req(app, "/api/check", {"key": "core/2.1"}))
    assert r["passed"] is False and "elapsed" in r
    assert r["messages"][0]["rule_id"] == "unknown-identifier" and r["messages"][0]["explain"]
    # 网页显示的练习文件内容与报错行号对得上
    src_lines = r["problem"]["source"].splitlines()
    assert "BAD" in src_lines[r["messages"][0]["line"] - 1]
    f.write_text(f.read_text(encoding="utf-8").replace("nlinarith [BAD]", "nlinarith"), encoding="utf-8")
    code, r = _j(_req(app, "/api/check", {"key": "core/2.1"}))
    assert r["passed"] is True and r["attempts"] == 3
    code, st = _j(_req(app, "/api/state"))
    assert st["totals"]["passed"] == 1

    # 陈述被改动：返回第一处不一致的位置和解释
    f.write_text(f.read_text(encoding="utf-8").replace("(x y z : ℝ)", "(x y z : R)"), encoding="utf-8")
    code, r = _j(_req(app, "/api/check", {"key": "core/2.1"}))
    m = r["messages"][0]
    assert r["passed"] is False and m["rule_id"] == "statement-changed"
    assert "\\R" in m["explain"] and "R" in r["problem"]["source"].splitlines()[m["line"] - 1]
    f.write_text(f.read_text(encoding="utf-8").replace("(x y z : R)", "(x y z : ℝ)"), encoding="utf-8")

    code, r = _j(_req(app, "/api/solution", {"key": "core/2.1"}))
    assert "nlinarith" in r["solution"] and r["problem"]["viewed_solution"]

    code, r = _j(_req(app, "/api/variant", {"key": "core/1.2"}))
    assert code == 200 and r["problem"]["variant_of"] == "core/1.2" and r["problem"]["file_exists"]
    code, st = _j(_req(app, "/api/state"))
    p12 = next(p for p in st["sets"][0]["problems"] if p["id"] == "1.2")
    assert len(p12["variants"]) == 1 and st["current"] == r["problem"]["key"]

    code, r = _j(_req(app, "/api/variant", {"key": "core/1.1"}))
    assert code == 400 and "不是模板题" in r["error"]
    code, r = _j(_req(app, "/api/next", {}))
    assert r["problem"]["key"] == "core/1.1"
    code, r = _j(_req(app, "/api/problem?key=nope"))
    assert code == 400


def _gone(pid: int) -> bool:
    import os

    try:
        os.kill(pid, 0)
    except (ProcessLookupError, OSError):
        return True
    try:  # 已退出但未被回收的僵尸进程也算结束
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split()[2] == "Z"
    except OSError:
        return True


def test_progress_and_cancel(server, tmp_path, monkeypatch):
    """判题进行中：/api/activity 显示进度，/api/cancel 能停止并结束 Lean 进程树，且不计入尝试次数。"""
    import time

    app, proj = server
    assert _j(_req(app, "/api/activity")) == (200, {"active": False})
    assert _j(_req(app, "/api/cancel", {})) == (200, {"cancelled": False})
    assert _j(_req(app, "/api/start", {"key": "core/1.1"}))[0] == 200

    pidfile = tmp_path / "child.pid"
    monkeypatch.setenv("FAKE_LAKE_HANG", str(pidfile))
    box = {}
    th = threading.Thread(target=lambda: box.setdefault("r", _j(_req(app, "/api/check", {"key": "core/1.1"}))))
    t0 = time.monotonic()
    th.start()
    act = {}
    while time.monotonic() - t0 < 20:
        act = _j(_req(app, "/api/activity"))[1]
        if act.get("active") and act.get("lines") and pidfile.exists():
            break
        time.sleep(0.1)
    assert act["active"] and act["kind"] == "check" and act["runs"] == 1
    assert act["run_elapsed"] is not None and act["timeout"] > 0 and "Lean" in act["phase"]
    # 判题占着写操作的锁，但 activity / cancel 仍能立即响应
    assert _j(_req(app, "/api/cancel", {})) == (200, {"cancelled": True})
    th.join(timeout=20)
    code, r = box["r"]
    assert code == 409 and r["cancelled"] is True
    assert time.monotonic() - t0 < 20
    if sys.platform != "win32":  # Windows 上 os.kill 会直接结束进程，无法用来探测；那里由 taskkill /T 负责
        child = int(pidfile.read_text())
        for _ in range(50):
            if _gone(child):
                break
            time.sleep(0.1)
        else:
            raise AssertionError("停止后 lake 启动的子进程仍在运行")
    assert _j(_req(app, "/api/activity")) == (200, {"active": False})
    monkeypatch.delenv("FAKE_LAKE_HANG")
    code, r = _j(_req(app, "/api/check", {"key": "core/1.1"}))
    assert code == 200 and r["attempts"] == 1  # 被停止的那次不算
