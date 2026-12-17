"""pytest 公共夹层：启动 mock 后台、构造 Settings、隔离环境变量。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "tests"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from helpers import login_once, make_settings, write_inputs  # noqa: E402
from mock_mp_server import MockMP  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_wechat_env(monkeypatch):
    """避免宿主机上的 WECHAT_* 变量影响测试。"""
    for key in list(os.environ):
        if key.startswith("WECHAT_"):
            monkeypatch.delenv(key, raising=False)


@pytest.fixture()
def mock_mp():
    server = MockMP(ROOT / "tests" / "mock_site").start()
    try:
        yield server
    finally:
        server.stop()


@pytest.fixture()
def settings(mock_mp, tmp_path):
    return make_settings(mock_mp, tmp_path)


@pytest.fixture()
def logged_in(settings, mock_mp):
    login_once(settings, mock_mp)
    assert settings.state_path.is_file(), "登录态应该已经保存"
    return settings


@pytest.fixture()
def inputs(tmp_path):
    return write_inputs(tmp_path / "input", digest="测试摘要：一条命令完成排版到草稿")
