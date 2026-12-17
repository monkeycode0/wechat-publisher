"""本地 mock 公众号后台：复刻真实的 URL 路径、cookie 会话、编辑器字段 id。

它同时是「被测系统的对手」和「断言数据源」：
- 未登录访问 /cgi-bin/home、/cgi-bin/appmsg 会 302 到 /?expired=1（模拟登录态过期）
- 编辑器页面把标题/作者/摘要/正文 innerHTML/封面文件名 POST 到 /cgi-bin/draft/save
- /cgi-bin/publish 可按开关返回成功或 500，用于覆盖发布失败路径
"""

from __future__ import annotations

import json
import threading
import urllib.request
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

TOKEN = "MOCKTOKEN"

QR_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="220" height="220">
<rect width="220" height="220" fill="#ffffff"/>
<rect x="10" y="10" width="60" height="60" fill="#000000"/>
<rect x="20" y="20" width="40" height="40" fill="#ffffff"/>
<rect x="30" y="30" width="20" height="20" fill="#000000"/>
<rect x="150" y="10" width="60" height="60" fill="#000000"/>
<rect x="160" y="20" width="40" height="40" fill="#ffffff"/>
<rect x="170" y="30" width="20" height="20" fill="#000000"/>
<rect x="10" y="150" width="60" height="60" fill="#000000"/>
<rect x="20" y="160" width="40" height="40" fill="#ffffff"/>
<rect x="30" y="170" width="20" height="20" fill="#000000"/>
<rect x="90" y="20" width="10" height="10" fill="#000000"/>
<rect x="110" y="40" width="10" height="10" fill="#000000"/>
<rect x="90" y="60" width="10" height="10" fill="#000000"/>
<rect x="90" y="90" width="10" height="10" fill="#000000"/>
<rect x="120" y="90" width="10" height="10" fill="#000000"/>
<rect x="100" y="120" width="10" height="10" fill="#000000"/>
<rect x="140" y="120" width="10" height="10" fill="#000000"/>
<rect x="90" y="150" width="10" height="10" fill="#000000"/>
<rect x="120" y="170" width="10" height="10" fill="#000000"/>
</svg>"""


@dataclass
class MockState:
    scanned: bool = False
    sid: str | None = None
    publish_fail: bool = False
    save_fail: bool = False
    # 复刻真实后台：/cgi-bin/home 不带 token 时渲染「请重新登录」而非补 token
    strict_home_token: bool = False
    # 模拟直连编辑器地址首屏不可用（真实后台改版/慢加载），迫使走首页兜底
    editor_direct_broken: bool = False
    drafts: list[dict] = field(default_factory=list)
    publishes: list[dict] = field(default_factory=list)


class MockMP:
    """线程内启动的 HTTP 服务，默认监听随机端口。"""

    def __init__(self, pages_dir: Path) -> None:
        self.pages_dir = Path(pages_dir)
        self.state = MockState()
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), self._make_handler())
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    # ---- 生命周期 ----
    def start(self) -> "MockMP":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()

    @property
    def base_url(self) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host}:{port}"

    # ---- 控制面（供测试模拟用户行为） ----
    def scan(self) -> None:
        """模拟用户扫码成功。"""
        self.state.scanned = True
        self.state.sid = f"sid-{uuid4().hex[:8]}"

    def expire(self) -> None:
        """模拟登录态过期：服务端作废 cookie。"""
        self.state.scanned = False
        self.state.sid = None

    def set_publish_fail(self, fail: bool = True) -> None:
        self.state.publish_fail = fail

    def set_save_fail(self, fail: bool = True) -> None:
        self.state.save_fail = fail

    def set_strict_home_token(self, strict: bool = True) -> None:
        """开启后模拟真实后台：无 token 访问首页会显示「请重新登录」。"""
        self.state.strict_home_token = strict

    def set_editor_direct_broken(self, broken: bool = True) -> None:
        """开启后直连编辑器 URL（带 isNew=1）只返回占位页，迫使走首页兜底。"""
        self.state.editor_direct_broken = broken

    # ---- 断言数据 ----
    @property
    def drafts(self) -> list[dict]:
        return self.state.drafts

    @property
    def publishes(self) -> list[dict]:
        return self.state.publishes

    def _make_handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args) -> None:  # 静默，避免污染测试输出
                pass

            # ---- 响应工具 ----
            def _send(self, code: int, body: bytes = b"", ctype: str = "text/html; charset=utf-8", headers=()):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for key, value in headers:
                    self.send_header(key, value)
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def _json(self, payload: dict, code: int = 200) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self._send(code, body, "application/json; charset=utf-8")

            def _redirect(self, location: str, headers=()) -> None:
                self._send(302, b"", headers=[("Location", location), *headers])

            def _page(self, name: str) -> None:
                self._send(200, (server.pages_dir / name).read_bytes())

            def _valid_session(self) -> bool:
                sid = server.state.sid
                if not sid:
                    return False
                cookie = self.headers.get("Cookie") or ""
                return f"mock_sid={sid}" in cookie

            def _home_location(self) -> str:
                return f"/cgi-bin/home?t=home/index&lang=zh_CN&token={TOKEN}"

            # ---- GET ----
            def do_GET(self) -> None:  # noqa: N802
                path = urlsplit(self.path).path
                if path == "/mock/qr.svg":
                    self._send(200, QR_SVG.encode("utf-8"), "image/svg+xml")
                elif path == "/mock/status":
                    self._json({"scanned": server.state.scanned})
                elif path == "/mock/state":
                    self._json(
                        {
                            "drafts": server.state.drafts,
                            "publishes": server.state.publishes,
                            "publish_fail": server.state.publish_fail,
                            "session_active": bool(server.state.sid),
                        }
                    )
                elif path == "/mock/landing":
                    if not server.state.sid:
                        self._redirect("/?expired=1")
                        return
                    cookie = f"mock_sid={server.state.sid}; Path=/; HttpOnly"
                    self._redirect(self._home_location(), [("Set-Cookie", cookie)])
                elif path == "/":
                    if self._valid_session():
                        self._redirect(self._home_location())
                        return
                    self._page("login.html")
                elif path == "/cgi-bin/home":
                    if not self._valid_session():
                        self._redirect("/?expired=1")
                        return
                    if "token=" not in (urlsplit(self.path).query or ""):
                        if server.state.strict_home_token:
                            # 真实后台行为：无 token 的首页只显示「请重新登录」
                            self._page("relogin.html")
                            return
                        # 真实后台登录后首页 URL 自带 token，这里同样补上
                        self._redirect(self._home_location())
                        return
                    self._page("home.html")
                elif path == "/cgi-bin/appmsg":
                    if not self._valid_session():
                        self._redirect("/?expired=1")
                        return
                    if server.state.editor_direct_broken and "isNew=1" in (
                        urlsplit(self.path).query or ""
                    ):
                        self._page("appmsg_placeholder.html")
                        return
                    self._page("editor.html")
                else:
                    self._send(404, b"not found", "text/plain; charset=utf-8")

            # ---- POST ----
            def do_POST(self) -> None:  # noqa: N802
                path = urlsplit(self.path).path
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    payload = json.loads(raw.decode("utf-8")) if raw else {}
                except json.JSONDecodeError:
                    payload = {}

                if path == "/mock/scan":
                    server.scan()
                    self._json({"ok": True})
                elif path == "/mock/expire":
                    server.expire()
                    self._json({"ok": True})
                elif path == "/mock/publish_mode":
                    server.set_publish_fail(bool(payload.get("fail")))
                    self._json({"ok": True})
                elif path == "/mock/draft_mode":
                    server.set_save_fail(bool(payload.get("fail")))
                    self._json({"ok": True})
                elif path == "/mock/reset":
                    server.state = MockState()
                    self._json({"ok": True})
                elif path == "/cgi-bin/draft/save":
                    if server.state.save_fail:
                        self._send(
                            500,
                            "mock 后台拒绝保存：标题重复".encode("utf-8"),
                            "text/plain; charset=utf-8",
                        )
                        return
                    server.state.drafts.append(payload)
                    self._json({"ok": True})
                elif path == "/cgi-bin/publish":
                    if server.state.publish_fail:
                        self._send(
                            500,
                            "mock 后台拒绝发布：内容校验未通过".encode("utf-8"),
                            "text/plain; charset=utf-8",
                        )
                        return
                    server.state.publishes.append(payload)
                    self._json({"ok": True})
                else:
                    self._send(404, b"not found", "text/plain; charset=utf-8")

        return Handler


def post_json(base_url: str, path: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload or {}).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}{path}", data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))
