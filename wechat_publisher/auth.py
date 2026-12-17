"""登录流程：二维码截图 → 等待扫码 → 保存登录态；以及登录态过期检测。"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import BrowserContext, Page
from playwright.sync_api import TimeoutError as PWTimeoutError

from . import selectors
from .browser import capture_screenshot, save_state
from .config import Settings
from .errors import LoginError, SessionExpiredError

logger = logging.getLogger(__name__)

_HOME_MARK = "cgi-bin/home"
_LOGIN_PATH_MARK = "loginpage"
_TOKEN_IN_HTML_RE = re.compile(r"token\s*[:=]\s*['\"]?(\d{3,})")


def _is_login_page(page: Page) -> bool:
    path = urlsplit(page.url).path.lower()
    return _LOGIN_PATH_MARK in path or path in ("", "/")


def qr_visible(page: Page, per_timeout: float = 1.0, *, quick: bool = False) -> bool:
    # 二维码只可能出现在登录页；实例页（首页/编辑器）里的「二维码」图标
    # 会被 img[alt*='二维码'] 误命中，因此这里先按路径收窄。
    if not _is_login_page(page):
        return False
    if quick:
        return selectors.visible_now(page, selectors.LOGIN_QR)
    return selectors.any_visible(page, selectors.LOGIN_QR, per_timeout=per_timeout)


def expired_hint_visible(page: Page) -> bool:
    if selectors.wait_any_visible(page, selectors.LOGIN_EXPIRED_TIP, timeout=0.3) is not None:
        return True
    # 实例页也可能出现「请重新登录」文案（例如无 token 的 /cgi-bin/home），
    # 文本判定只在登录页路径下生效。
    if _is_login_page(page):
        return (
            selectors.wait_any_visible(page, selectors.LOGIN_EXPIRED_TEXT, timeout=0.5)
            is not None
        )
    return False


def _on_home(page: Page) -> bool:
    return _HOME_MARK in page.url


def extract_token(page: Page) -> str | None:
    """token 在首页 URL 的 query 里；兜底从页面脚本里找一遍。"""
    token = parse_qs(urlsplit(page.url).query).get("token", [None])[0]
    if token:
        return token
    try:
        match = _TOKEN_IN_HTML_RE.search(page.content())
    except Exception:  # 页面可能在跳转
        return None
    return match.group(1) if match else None


def login(
    settings: Settings,
    context: BrowserContext,
    page: Page,
    *,
    qr_path: Path | None = None,
    on_qr_ready: Callable[[Path], None] | None = None,
) -> Path | None:
    """打开后台，把二维码截图到 qr_path，扫码成功后保存登录态。

    返回二维码截图路径；如果打开时登录态仍然有效，返回 None。
    """
    target_qr = Path(qr_path) if qr_path else settings.qr_path

    page.goto(settings.login_url, wait_until="domcontentloaded")
    if _on_home(page) and not qr_visible(page, quick=True):
        save_state(context, settings)
        logger.info("检测到已有有效登录态，已刷新 %s", settings.state_path)
        return None

    qr = selectors.first_visible(page, selectors.LOGIN_QR, per_timeout=3.0)
    if qr is None:
        if _on_home(page):  # 极快扫码：二维码还没截到就已经进后台
            save_state(context, settings)
            logger.info("页面已进入后台首页，登录态已保存：%s", settings.state_path)
            return None
        shot = capture_screenshot(page, settings, "login-no-qrcode")
        raise LoginError(
            "登录页没有找到二维码元素：可能是页面改版、网络异常，或被风控拦截，"
            "请查看截图确认。",
            screenshot=shot,
        )

    target_qr.parent.mkdir(parents=True, exist_ok=True)
    qr.screenshot(path=str(target_qr))
    logger.info("登录二维码已保存：%s（请用微信「扫一扫」登录）", target_qr)
    if on_qr_ready is not None:
        on_qr_ready(target_qr)

    try:
        page.wait_for_url(f"**{_HOME_MARK}**", timeout=settings.login_timeout * 1000)
    except PWTimeoutError as exc:
        shot = capture_screenshot(page, settings, "login-timeout")
        raise LoginError(
            f"等待扫码超时（{settings.login_timeout:.0f}s）。"
            "若已扫码，请确认手机上是否还有「确认登录」步骤；也可重新执行 login。",
            screenshot=shot,
        ) from exc

    page.wait_for_load_state("domcontentloaded")
    save_state(context, settings)
    logger.info("登录成功，登录态已保存：%s", settings.state_path)
    return target_qr


def ensure_session(settings: Settings, context: BrowserContext, page: Page) -> str | None:
    """确认登录态可用并返回 token；失效时抛 SessionExpiredError。

    真实后台的 /cgi-bin/home 必须带 token，直接访问不带 token 的地址会渲染
    「请重新登录」。因此这里先访问登录根路径，让后台用已有 cookie 302 到
    带 token 的首页，再从最终 URL 里取 token。
    """
    if not settings.state_path.is_file():
        raise SessionExpiredError(
            f"未找到登录态文件 {settings.state_path}，请先执行："
            "python -m wechat_publisher login"
        )

    page.goto(settings.login_url, wait_until="domcontentloaded")
    if not _on_home(page) and not qr_visible(page, quick=True):
        # 极少数情况下跳转由前端完成，稍等一次，避免把有效登录态误判为过期。
        try:
            page.wait_for_url(f"**{_HOME_MARK}**", timeout=3.0 * 1000)
        except PWTimeoutError:
            pass

    if not _on_home(page) or expired_hint_visible(page) or qr_visible(page, quick=True):
        shot = capture_screenshot(page, settings, "session-expired")
        raise SessionExpiredError(
            "登录态已失效，请重新扫码：python -m wechat_publisher login"
            "（登录态过期通常由长时间未使用或异地登录引起）",
            screenshot=shot,
        )

    token = extract_token(page)
    if token is None:
        logger.warning("首页 URL 里没有 token，编辑器地址可能不完整，继续尝试打开编辑器")
    save_state(context, settings)  # 顺带刷新 cookie，延长复用时间
    return token
