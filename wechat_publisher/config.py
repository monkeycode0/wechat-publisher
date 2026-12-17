"""运行配置：环境变量 + .env，路径/超时/浏览器均可配置。"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Mapping

try:  # .env 支持是可选的，未安装 dotenv 时只读环境变量
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None  # type: ignore[assignment]

DEFAULT_BASE_URL = "https://mp.weixin.qq.com"
HOME_PATH = "/cgi-bin/home?t=home/index&lang=zh_CN"
EDITOR_PATH = "/cgi-bin/appmsg?t=media/appmsg_edit_v2&action=edit&isNew=1&type=10&lang=zh_CN"


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """一次运行所需的全部配置。测试可直接构造该对象，无需环境变量。"""

    base_url: str = DEFAULT_BASE_URL
    state_path: Path = Path(".secrets/storage_state.json")
    qr_path: Path = Path("artifacts/login_qr.png")
    screenshot_dir: Path = Path("artifacts")
    log_dir: Path = Path("logs")
    headless: bool = False
    browser_executable: str | None = None
    login_timeout: float = 240.0
    action_timeout: float = 30.0

    # ---- URL 拼装（mock 后台复用同样的路径，便于端到端测试） ----
    @property
    def login_url(self) -> str:
        return f"{self.base_url}/"

    @property
    def home_url(self) -> str:
        return f"{self.base_url}{HOME_PATH}"

    def editor_url(self, token: str | None = None) -> str:
        url = f"{self.base_url}{EDITOR_PATH}"
        if token:
            url += f"&token={token}"
        return url

    @classmethod
    def from_env(
        cls, env: Mapping[str, str] | None = None, **overrides: object
    ) -> "Settings":
        """优先级：显式参数 > 环境变量 > .env > 默认值。"""
        if load_dotenv is not None:
            load_dotenv(override=False)
        env = os.environ if env is None else env

        def get(name: str, default: str) -> str:
            value = env.get(f"WECHAT_{name}")
            return default if value is None or value == "" else value

        base = cls(
            base_url=get("MP_BASE_URL", DEFAULT_BASE_URL).rstrip("/"),
            state_path=Path(get("STORAGE_STATE", ".secrets/storage_state.json")),
            qr_path=Path(get("QR_PATH", "artifacts/login_qr.png")),
            screenshot_dir=Path(get("SCREENSHOT_DIR", "artifacts")),
            log_dir=Path(get("LOG_DIR", "logs")),
            headless=_as_bool(env.get("WECHAT_HEADLESS"), False),
            browser_executable=env.get("WECHAT_BROWSER_PATH") or None,
            login_timeout=float(get("LOGIN_TIMEOUT", "240")),
            action_timeout=float(get("ACTION_TIMEOUT", "30")),
        )
        clean = {k: v for k, v in overrides.items() if v is not None}
        return replace(base, **clean) if clean else base
