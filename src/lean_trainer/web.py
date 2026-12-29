"""本地网页界面：`lean-trainer serve`。

只监听 127.0.0.1。为防止其他网页借你的浏览器调用本机 Lean：
- 每次启动生成一次性令牌，写进页面；所有 POST 必须带 `X-Lean-Trainer-Token`；
- 校验 Host 头只能是 127.0.0.1 / localhost（防 DNS rebinding）；
- POST 只接受 application/json（跨站表单无法伪造）。

每个请求都重新读取配置、题库和进度，所以网页和命令行可以同时使用。
写操作（开始/判题/提示/变式/看答案）串行执行。
判题和生成变式期间，页面轮询 GET /api/activity 显示进度；POST /api/cancel 请求停止
（这两个接口不排队，不受写操作的串行锁影响）。
"""

from __future__ import annotations

import json
import secrets
import threading
import webbrowser
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import parse_qs, urlparse

from . import __version__, actions
from .activity import Activity, Cancelled, track
from .config import ConfigError, load_config
from .model import Problem
from .store import Bank, Progress
from .templates import TemplateError, bindings_key, is_template


MAX_SOURCE = 200_000  # 练习文件超过这个大小就不在网页里显示


class App:
    def __init__(self, config_path: str | None):
        self.config_path = config_path
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.port = 0
        self._act_lock = threading.Lock()
        self._activity: Activity | None = None

    # ------------------------------------------------------------ 进度与取消

    def activity(self) -> dict:
        with self._act_lock:
            act = self._activity
        return act.snapshot() if act else {"active": False}

    def cancel(self) -> dict:
        with self._act_lock:
            act = self._activity
        if act is None:
            return {"cancelled": False}
        act.cancel.set()
        return {"cancelled": True}

    def _begin(self, act: Activity) -> Activity:
        with self._act_lock:
            self._activity = act
        return act

    def _end(self) -> None:
        with self._act_lock:
            self._activity = None

    def ctx(self):
        cfg = load_config(self.config_path)
        return cfg, Bank(cfg.bank_file), Progress(cfg.progress_file)

    # ------------------------------------------------------------ 视图

    @staticmethod
    def _status(prog: Progress, key: str) -> str:
        r = prog.records.get(key)
        return r.status if r else "new"

    def state(self) -> dict:
        cfg, bank, prog = self.ctx()
        sets = []
        totals = {"passed": 0, "total": 0, "variants_passed": 0, "variants_total": 0}
        for s in bank.sets():
            items = []
            for p in bank.bases():
                if p.problem_set != s:
                    continue
                st = self._status(prog, p.key)
                variants = [
                    {"key": v.key, "id": v.id, "status": self._status(prog, v.key), "bindings": bindings_key(v.bindings)}
                    for v in bank.variants_of(p.key)
                ]
                totals["total"] += 1
                totals["passed"] += st == "passed"
                totals["variants_total"] += len(variants)
                totals["variants_passed"] += sum(v["status"] == "passed" for v in variants)
                items.append(
                    {
                        "key": p.key,
                        "id": p.id,
                        "title": p.title,
                        "level": p.level,
                        "status": st,
                        "template": is_template(p) and bool(p.solution),
                        "variants": variants,
                    }
                )
            sets.append({"name": s, "problems": items})
        top = sorted(prog.error_counts.items(), key=lambda kv: -kv[1])[:5]
        return {
            "version": __version__,
            "sets": sets,
            "current": prog.current,
            "totals": totals,
            "errors": [{"id": k, "count": v} for k, v in top],
            "config": {
                "lean_project": str(cfg.lean_project or ""),
                "lake": " ".join(cfg.lake),
                "open_with_code": cfg.open_with_code,
            },
        }

    def problem_view(self, bank: Bank, prog: Progress, p: Problem) -> dict:
        cfg = load_config(self.config_path)
        rec = prog.get(p.key)
        source = ""
        try:
            path = actions.exercise_file(cfg, p)
            path_s, exists = str(path), path.is_file()
            if exists and path.stat().st_size <= MAX_SOURCE:
                source = path.read_text(encoding="utf-8", errors="replace")
        except (ConfigError, OSError):
            path_s, exists = "", False
        return {
            "key": p.key,
            "id": p.id,
            "title": p.title,
            "level": p.level,
            "desc": p.desc,
            "tags": p.tags,
            "statement": p.statement.rstrip() + "\n  sorry",
            "status": rec.status,
            "attempts": rec.attempts,
            "hints_total": len(p.hints),
            "hints": actions.shown_hints(prog, p),
            "has_solution": bool(p.solution),
            "viewed_solution": rec.viewed_solution,
            "verified": p.verified,
            "variant_of": p.variant_of,
            "bindings": bindings_key(p.bindings) if p.bindings else "",
            "can_variant": actions.can_variant(bank, p),
            "file": path_s,
            "file_exists": exists,
            "source": source,
            "current": prog.current == p.key,
        }

    # ------------------------------------------------------------ 操作

    def get_problem(self, key: str) -> dict:
        _, bank, prog = self.ctx()
        return self.problem_view(bank, prog, actions.resolve(bank, prog, key))

    def post(self, action: str, body: dict) -> dict:
        key = body.get("key") or None
        with self.lock:
            cfg, bank, prog = self.ctx()
            if action == "start":
                p = actions.resolve(bank, prog, key)
                r = actions.start(cfg, prog, p, force=bool(body.get("reset")))
                opened = actions.open_in_code(cfg, r.path)
                return {"created": r.created, "opened": opened, "problem": self.problem_view(bank, prog, p)}
            if action == "open":
                p = actions.resolve(bank, prog, key)
                r = actions.start(cfg, prog, p)
                if not actions.open_in_code(cfg, r.path, force=True):
                    raise actions.ActionError(f"没能启动 VS Code（`code` 命令不在 PATH 中）。请手动打开：{r.path}")
                return {"opened": True, "problem": self.problem_view(bank, prog, p)}
            if action == "check":
                p = actions.resolve(bank, prog, key)
                act = self._begin(Activity("check", f"判题 {p.id}", cfg.timeout_sec))
                try:
                    with track(act):
                        r = actions.check(cfg, bank, prog, p)
                finally:
                    self._end()
                return {
                    "passed": r.passed,
                    "reason": r.reason,
                    "attempts": r.attempts,
                    "axioms": r.axioms,
                    "messages": [asdict(m) for m in r.messages],
                    "hints_left": r.hints_left,
                    "can_variant": r.can_variant,
                    "elapsed": round(r.elapsed, 1),
                    "problem": self.problem_view(bank, prog, p),
                }
            if action == "hint":
                p = actions.resolve(bank, prog, key)
                actions.next_hint(prog, p, show_all=bool(body.get("all")))
                return {"problem": self.problem_view(bank, prog, p)}
            if action == "solution":
                p = actions.resolve(bank, prog, key)
                text = actions.reveal_solution(prog, p)
                if text is None:
                    raise actions.ActionError("这道题没有（通过校验的）参考证明。")
                return {"solution": text, "verified": p.verified == "solution_ok", "problem": self.problem_view(bank, prog, p)}
            if action == "variant":
                log: list[str] = []
                act = self._begin(Activity("variant", "生成变式", cfg.timeout_sec))

                def note(line: str) -> None:
                    log.append(line)
                    if line.startswith("…"):
                        act.note(line.lstrip("… ").split("，")[0])  # 例：生成变式 1.2~3（参数 a=4, b=2）

                try:
                    with track(act):
                        v = actions.make_variant(cfg, bank, prog, key, tries=int(body.get("tries") or 3), log=note)
                finally:
                    self._end()
                if v is None:
                    raise actions.ActionError("没能生成可用的变式（尝试的参数组合下参考证明都没通过）。\n" + "\n".join(log))
                actions.start(cfg, prog, v)
                actions.open_in_code(cfg, actions.exercise_file(cfg, v))
                return {"log": log, "problem": self.problem_view(bank, prog, v)}
            if action == "next":
                for p in bank.bases():
                    if prog.get(p.key).status != "passed":
                        p = actions.resolve(bank, prog, p.key)
                        actions.start(cfg, prog, p)
                        actions.open_in_code(cfg, actions.exercise_file(cfg, p))
                        return {"problem": self.problem_view(bank, prog, p)}
                return {"problem": None}
        raise actions.ActionError(f"未知操作：{action}")


def _page(token: str) -> bytes:
    html = resources.files("lean_trainer").joinpath("data/index.html").read_text(encoding="utf-8")
    return html.replace("__LEAN_TRAINER_TOKEN__", token).replace("__LEAN_TRAINER_VERSION__", __version__).encode("utf-8")


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "lean-trainer"

        def log_message(self, *args):  # 安静
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").lower()
            return host in {f"127.0.0.1:{app.port}", f"localhost:{app.port}"}

        def _guard(self, fn):
            try:
                self._json(200, fn())
            except Cancelled:
                self._json(409, {"error": "已停止，本次没有记录。", "cancelled": True})
            except (actions.ActionError, ConfigError, TemplateError) as e:
                self._json(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                self._json(500, {"error": f"内部错误：{type(e).__name__}: {e}"})

        def do_GET(self):
            if not self._host_ok():
                return self._send(403, b"forbidden host", "text/plain")
            u = urlparse(self.path)
            if u.path in ("/", "/index.html"):
                return self._send(200, _page(app.token), "text/html; charset=utf-8")
            if u.path == "/api/activity":
                return self._guard(app.activity)
            if u.path == "/api/state":
                return self._guard(app.state)
            if u.path == "/api/problem":
                key = (parse_qs(u.query).get("key") or [""])[0]
                return self._guard(lambda: app.get_problem(key))
            self._send(404, b"not found", "text/plain")

        def do_POST(self):
            if not self._host_ok():
                return self._send(403, b"forbidden host", "text/plain")
            if not secrets.compare_digest(self.headers.get("X-Lean-Trainer-Token", ""), app.token):
                return self._json(403, {"error": "令牌无效。请刷新页面（服务重启后令牌会变）。"})
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return self._json(415, {"error": "需要 application/json"})
            u = urlparse(self.path)
            if not u.path.startswith("/api/"):
                return self._send(404, b"not found", "text/plain")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(min(n, 1 << 20)) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self._json(400, {"error": "请求体不是合法 JSON"})
            if u.path == "/api/cancel":  # 不进入串行锁，判题进行中也能立即响应
                return self._guard(app.cancel)
            self._guard(lambda: app.post(u.path[len("/api/") :], body))

    return Handler


def create_server(config_path: str | None, port: int = 8765) -> tuple[ThreadingHTTPServer, App]:
    app = App(config_path)
    load_config(config_path)  # 提前暴露配置错误
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    httpd.daemon_threads = True
    app.port = httpd.server_address[1]
    return httpd, app


def serve(config_path: str | None, port: int = 8765, open_browser: bool = True, out=print) -> int:
    try:
        httpd, app = create_server(config_path, port)
    except OSError as e:
        out(f"✗ 无法在端口 {port} 启动：{e}。可以换一个端口：lean-trainer serve --port 8800")
        return 1
    url = f"http://127.0.0.1:{app.port}/"
    out(f"lean-trainer 网页界面已启动：{url}")
    out("只在本机可访问。按 Ctrl+C 停止。")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        out("\n已停止。")
    finally:
        httpd.server_close()
    return 0
