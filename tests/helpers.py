"""测试辅助：构造 Settings、模拟登录、写入样例输入。"""

from __future__ import annotations

import base64
import json
import os
import shutil
import threading
import time
from pathlib import Path

from wechat_publisher import auth
from wechat_publisher.browser import open_browser
from wechat_publisher.config import Settings

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)

SAMPLE_HTML = """<section style="font-size:16px;line-height:1.8;color:#333;">
  <h2 style="color:#111;">第一节 · 为什么要自动化</h2>
  <p>手动排版一次要十分钟，自动化之后只需要一条命令。</p>
  <p style="color:#576b95;"><strong>星河尘火</strong> · mock 正文标记段落</p>
</section>"""


def chrome_executable() -> str | None:
    """本地环境用系统 Chrome 跑测试，避免依赖 playwright 下载的浏览器。"""
    env_path = os.environ.get("WECHAT_BROWSER_PATH")
    if env_path:
        return env_path
    for candidate in (
        "/opt/google/chrome/chrome",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ):
        if Path(candidate).is_file():
            return candidate
    return shutil.which("google-chrome") or shutil.which("chromium")


def make_settings(mock, tmp_path: Path, **overrides) -> Settings:
    defaults: dict = {
        "base_url": mock.base_url,
        "state_path": tmp_path / "state" / "storage_state.json",
        "qr_path": tmp_path / "artifacts" / "login_qr.png",
        "screenshot_dir": tmp_path / "artifacts",
        "log_dir": tmp_path / "logs",
        "headless": True,
        "browser_executable": chrome_executable(),
        "login_timeout": 20.0,
        "action_timeout": 10.0,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def login_once(settings: Settings, mock) -> Path | None:
    """二维码出现后立刻模拟「用户扫码」，避免等待与竞态。"""
    with open_browser(settings) as (context, page):
        return auth.login(
            settings, context, page, on_qr_ready=lambda _path: mock.scan()
        )


def scan_when_qr_ready(mock, qr_path: Path, *, timeout: float = 30.0) -> threading.Thread:
    """给 CLI 用：轮询二维码截图出现后再模拟扫码（CLI 内部无法注入回调）。"""
    qr_path = Path(qr_path)

    def worker() -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if qr_path.is_file() and qr_path.stat().st_size > 0:
                mock.scan()
                return
            time.sleep(0.1)

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    return thread


def write_inputs(directory: Path, *, with_cover: bool = True, digest: str | None = None) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    article_path = directory / "article.html"
    article_path.write_text(SAMPLE_HTML, encoding="utf-8")

    meta: dict = {
        "title": "用 Playwright 写一个公众号发布器",
        "author": "星河尘火",
        "source_url": "https://example.com/posts/wechat-publisher",
    }
    if digest is not None:
        meta["digest"] = digest
    if with_cover:
        cover = directory / "cover.png"
        cover.write_bytes(PNG_1X1)
        meta["cover_path"] = "cover.png"
    meta_path = directory / "meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return article_path, meta_path


def cli_args(settings: Settings, command: str, *extra: str) -> list[str]:
    """把 Settings 转成 CLI 参数，保证测试不依赖环境变量。"""
    args = [
        command,
        "--base-url",
        settings.base_url,
        "--storage-state",
        str(settings.state_path),
        "--timeout",
        str(settings.action_timeout),
        "--headless",
    ]
    if settings.browser_executable:
        args += ["--browser-path", settings.browser_executable]
    return args + list(extra)
