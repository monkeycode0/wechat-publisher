"""浏览器上下文：统一的启动参数、登录态加载/保存、失败截图。"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from playwright.sync_api import BrowserContext, Error as PWError, Page, sync_playwright

from .config import Settings
from .errors import ConfigError

logger = logging.getLogger(__name__)

LAUNCH_ARGS = ("--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu")


@contextmanager
def open_browser(settings: Settings) -> Iterator[tuple[BrowserContext, Page]]:
    """启动 Chromium；存在登录态文件时自动复用。"""
    with sync_playwright() as pw:
        launch_kwargs: dict[str, object] = {
            "headless": settings.headless,
            "args": list(LAUNCH_ARGS),
        }
        if settings.browser_executable:
            launch_kwargs["executable_path"] = settings.browser_executable
        try:
            browser = pw.chromium.launch(**launch_kwargs)
        except PWError as exc:
            raise ConfigError(
                "无法启动 Chromium：请先执行 `python -m playwright install chromium`，"
                "或用 WECHAT_BROWSER_PATH 指定本机 Chrome/Chromium 可执行文件。"
                f"原始错误：{' '.join(str(exc).split())}"
            ) from exc

        context_kwargs: dict[str, object] = {
            "viewport": {"width": 1440, "height": 960},
            "locale": "zh-CN",
            "timezone_id": "Asia/Shanghai",
        }
        if settings.state_path.is_file():
            context_kwargs["storage_state"] = str(settings.state_path)

        context = browser.new_context(**context_kwargs)
        context.set_default_timeout(settings.action_timeout * 1000)
        page = context.new_page()
        try:
            yield context, page
        finally:
            context.close()
            browser.close()


def save_state(context: BrowserContext, settings: Settings) -> None:
    """保存 storage state（只含 cookie/localStorage，不含账号密码）。"""
    settings.state_path.parent.mkdir(parents=True, exist_ok=True)
    context.storage_state(path=str(settings.state_path))
    logger.debug("登录态已写入 %s", settings.state_path)


def capture_screenshot(page: Page, settings: Settings, step: str) -> Path | None:
    """失败时落盘截图，便于判断是选择器、登录态还是网络问题。"""
    try:
        settings.screenshot_dir.mkdir(parents=True, exist_ok=True)
        path = settings.screenshot_dir / f"{step}-{datetime.now():%Y%m%d-%H%M%S}.png"
        page.screenshot(path=str(path), full_page=True)
        logger.info("已保存失败截图：%s", path)
        return path
    except Exception as exc:  # 截图失败不应该盖住原始错误
        logger.warning("截图失败（%s）：%s", step, exc)
        return None
