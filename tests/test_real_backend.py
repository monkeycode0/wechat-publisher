"""真实后台测试：默认跳过，设置了 WECHAT_REAL_TEST=1 且已扫码登录后才运行。

刻意只做「只读」检查，不触发任何发布动作。
"""

from __future__ import annotations

import os

import pytest

from wechat_publisher import auth
from wechat_publisher.browser import open_browser
from wechat_publisher.config import Settings

pytestmark = pytest.mark.skipif(
    os.environ.get("WECHAT_REAL_TEST") != "1",
    reason="真实后台测试默认跳过：设置 WECHAT_REAL_TEST=1 并先执行 login 后再运行",
)


def test_real_login_page_has_qrcode():
    """未登录访问后台时应能定位二维码元素（验证 selectors.LOGIN_QR 是否仍有效）。"""
    settings = Settings.from_env(state_path=".secrets/real-test-state.json")
    with open_browser(settings) as (context, page):
        page.goto(settings.login_url, wait_until="domcontentloaded")
        assert auth.qr_visible(page, per_timeout=5.0), "登录二维码选择器可能已失效"


def test_real_session_still_valid():
    settings = Settings.from_env()
    assert settings.state_path.is_file(), "请先执行 python -m wechat_publisher login"
    with open_browser(settings) as (context, page):
        assert auth.ensure_session(settings, context, page)
