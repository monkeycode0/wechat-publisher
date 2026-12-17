"""异常类型与退出码约定。

每一类失败对应一个退出码，便于外部脚本按失败环节分流（选择器失效 / 登录态 / 网络 / 发布被拒）。
"""

from __future__ import annotations

from pathlib import Path


class PublisherError(Exception):
    """所有可预期失败的基类，带退出码与失败截图路径。"""

    exit_code = 1

    def __init__(self, message: str, *, screenshot: Path | None = None) -> None:
        super().__init__(message)
        self.screenshot = screenshot


class ConfigError(PublisherError):
    """配置或输入文件不合法（meta.json、article.html、.env）。"""

    exit_code = 2


class LoginError(PublisherError):
    """登录流程失败：二维码未出现、扫码超时等。"""

    exit_code = 3


class SessionExpiredError(LoginError):
    """登录态缺失或已失效，需要重新扫码。"""

    exit_code = 3


class EditorError(PublisherError):
    """编辑器阶段失败：选择器找不到、字段填不进去、草稿未保存成功。"""

    exit_code = 4


class PublishError(PublisherError):
    """发布动作失败（平台拒绝、需要人工确认、风控拦截等）。"""

    exit_code = 5
