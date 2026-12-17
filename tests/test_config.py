"""运行配置：环境变量解析、显式参数优先级、布尔解析与 URL 拼装。"""

from __future__ import annotations

from pathlib import Path

import pytest

from wechat_publisher.config import DEFAULT_BASE_URL, Settings


def test_defaults_when_env_is_empty():
    settings = Settings.from_env(env={})
    assert settings.base_url == DEFAULT_BASE_URL
    assert settings.state_path == Path(".secrets/storage_state.json")
    assert settings.qr_path == Path("artifacts/login_qr.png")
    assert settings.screenshot_dir == Path("artifacts")
    assert settings.log_dir == Path("logs")
    assert settings.headless is False
    assert settings.browser_executable is None
    assert settings.login_timeout == 240.0
    assert settings.action_timeout == 30.0


def test_env_overrides_paths_timeouts_and_bool():
    settings = Settings.from_env(
        env={
            "WECHAT_MP_BASE_URL": "http://127.0.0.1:8000/",
            "WECHAT_STORAGE_STATE": "/tmp/state.json",
            "WECHAT_QR_PATH": "/tmp/qr.png",
            "WECHAT_SCREENSHOT_DIR": "/tmp/shots",
            "WECHAT_LOG_DIR": "/tmp/logs",
            "WECHAT_HEADLESS": "true",
            "WECHAT_BROWSER_PATH": "/usr/bin/google-chrome",
            "WECHAT_LOGIN_TIMEOUT": "5",
            "WECHAT_ACTION_TIMEOUT": "2.5",
        }
    )
    # 末尾斜杠必须去掉，否则 editor_url 会拼出 //cgi-bin
    assert settings.base_url == "http://127.0.0.1:8000"
    assert settings.state_path == Path("/tmp/state.json")
    assert settings.qr_path == Path("/tmp/qr.png")
    assert settings.screenshot_dir == Path("/tmp/shots")
    assert settings.log_dir == Path("/tmp/logs")
    assert settings.headless is True
    assert settings.browser_executable == "/usr/bin/google-chrome"
    assert settings.login_timeout == 5.0
    assert settings.action_timeout == 2.5


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes", "on", " On "])
def test_headless_true_values(raw):
    assert Settings.from_env(env={"WECHAT_HEADLESS": raw}).headless is True


@pytest.mark.parametrize("raw", ["0", "false", "no", "off", "随便写的"])
def test_headless_false_values(raw):
    assert Settings.from_env(env={"WECHAT_HEADLESS": raw}).headless is False


def test_empty_env_value_falls_back_to_default():
    settings = Settings.from_env(env={"WECHAT_STORAGE_STATE": "", "WECHAT_MP_BASE_URL": ""})
    assert settings.state_path == Path(".secrets/storage_state.json")
    assert settings.base_url == DEFAULT_BASE_URL


def test_explicit_overrides_beat_env_and_none_is_ignored():
    settings = Settings.from_env(
        env={"WECHAT_MP_BASE_URL": "http://from-env", "WECHAT_HEADLESS": "true"},
        base_url="http://from-flag",
        headless=False,
        action_timeout=None,
    )
    assert settings.base_url == "http://from-flag", "命令行/显式参数优先于环境变量"
    assert settings.headless is False, "显式 False 不能被环境变量的 true 覆盖"
    assert settings.action_timeout == 30.0, "None 覆盖项应被忽略，保留默认值"


def test_url_building():
    settings = Settings(base_url="http://127.0.0.1:9000")
    assert settings.login_url == "http://127.0.0.1:9000/"
    assert settings.home_url == "http://127.0.0.1:9000/cgi-bin/home?t=home/index&lang=zh_CN"
    assert "token=" not in settings.editor_url()
    assert settings.editor_url("TK").endswith("&token=TK")
