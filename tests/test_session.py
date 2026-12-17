"""登录态过期检测：没有登录态、服务端作废 cookie 两条路径。"""

from __future__ import annotations

import pytest

from wechat_publisher import auth
from wechat_publisher.browser import open_browser
from wechat_publisher.errors import SessionExpiredError


def test_missing_state_file_raises_before_opening_page(settings):
    with open_browser(settings) as (context, page):
        with pytest.raises(SessionExpiredError) as excinfo:
            auth.ensure_session(settings, context, page)

    message = str(excinfo.value)
    assert "登录态" in message
    assert "login" in message
    assert excinfo.value.exit_code == 3


def test_server_side_expiry_is_detected(logged_in, mock_mp):
    mock_mp.expire()  # 服务端作废会话，等价于真实后台登录超时

    with open_browser(logged_in) as (context, page):
        with pytest.raises(SessionExpiredError) as excinfo:
            auth.ensure_session(logged_in, context, page)

    assert "扫码" in str(excinfo.value)
    screenshots = list(logged_in.screenshot_dir.glob("session-expired-*.png"))
    assert screenshots, "过期时应留下截图便于定位"


def test_ensure_session_returns_token(logged_in):
    with open_browser(logged_in) as (context, page):
        token = auth.ensure_session(logged_in, context, page)
    assert token == "MOCKTOKEN"


def test_ensure_session_enters_via_root_when_home_requires_token(logged_in, mock_mp):
    """回归：真实后台无 token 的首页会渲染「请重新登录」。

    ensure_session 必须先访问 `/` 让后台带 cookie 重定向到带 token 的首页，
    不能把实例页上的「请重新登录」误判成登录态过期。
    """
    mock_mp.set_strict_home_token(True)

    with open_browser(logged_in) as (context, page):
        token = auth.ensure_session(logged_in, context, page)
        assert "cgi-bin/home" in page.url
        assert "token=" in page.url, "应落在带 token 的首页"

    assert token == "MOCKTOKEN"


def test_strict_home_still_detects_expired_session(logged_in, mock_mp):
    """严格首页模式下，登录态真失效仍必须报错，不能因放宽文本判定而漏报。"""
    mock_mp.set_strict_home_token(True)
    mock_mp.expire()

    with open_browser(logged_in) as (context, page):
        with pytest.raises(SessionExpiredError) as excinfo:
            auth.ensure_session(logged_in, context, page)

    assert excinfo.value.exit_code == 3
    assert "扫码" in str(excinfo.value)
