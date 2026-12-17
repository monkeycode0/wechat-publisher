"""登录流程：二维码截图、扫码后保存登录态、复用已有登录态。"""

from __future__ import annotations

import json

from helpers import login_once

from wechat_publisher import auth
from wechat_publisher.browser import open_browser


def test_login_saves_qr_screenshot_and_storage_state(settings, mock_mp):
    qr_path = login_once(settings, mock_mp)

    assert qr_path is not None
    assert qr_path.is_file()
    assert qr_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", "二维码应截图成 PNG"
    assert qr_path.stat().st_size > 200

    assert settings.state_path.is_file()
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    cookie_names = {cookie["name"] for cookie in state.get("cookies", [])}
    assert "mock_sid" in cookie_names, "登录态里应包含会话 cookie"
    assert "password" not in settings.state_path.read_text(encoding="utf-8").lower()


def test_login_reuses_valid_storage_state(logged_in):
    """已有有效登录态时，login 不再要求扫码。"""
    with open_browser(logged_in) as (context, page):
        qr_path = auth.login(logged_in, context, page)
    assert qr_path is None


def test_login_timeout_raises_login_error(settings):
    """没人扫码时应超时报错，并留下截图。"""
    from dataclasses import replace

    from wechat_publisher.errors import LoginError

    slow = replace(settings, login_timeout=2.0)
    with open_browser(slow) as (context, page):
        try:
            auth.login(slow, context, page)
        except LoginError as exc:
            assert "超时" in str(exc)
            assert exc.screenshot is not None and exc.screenshot.is_file()
        else:  # pragma: no cover
            raise AssertionError("未扫码时应抛 LoginError")
