"""命令行入口：format / login / check / publish。

- format：Markdown -> 公众号内联样式 HTML（复用 md2wx，不登录、不发布）
- publish：默认只存草稿，真正发布必须显式加 --publish
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__, pipeline
from .article import load_article
from .config import Settings
from .errors import PublisherError
from .format import DEFAULT_THEME
from .logs import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wechat-publisher",
        description="公众号流水线：Markdown 排版（md2wx）+ Playwright 发布，默认只存草稿。",
    )
    parser.add_argument("--version", action="version", version=f"wechat-publisher {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="输出调试日志")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--base-url", help="后台地址，默认 https://mp.weixin.qq.com（mock 测试用）")
    common.add_argument("--storage-state", type=Path, help="登录态文件路径")
    common.add_argument("--headless", action="store_true", default=None, help="无头模式运行")
    common.add_argument("--timeout", type=float, help="单步操作超时（秒）")
    common.add_argument("--browser-path", help="Chrome/Chromium 可执行文件路径")
    common.add_argument("--screenshot-dir", type=Path, help="失败截图输出目录")
    common.add_argument("--log-dir", type=Path, help="日志目录")

    sub = parser.add_subparsers(dest="command", required=True)

    fmt = sub.add_parser(
        "format", help="Markdown -> 公众号内联样式 HTML（只排版，不登录、不发布）"
    )
    fmt.add_argument("input", type=Path, help="Markdown 文件路径")
    fmt.add_argument("-o", "--output", type=Path, help="输出路径；默认与输入同名 .html")
    fmt.add_argument(
        "-t",
        "--theme",
        default=DEFAULT_THEME,
        help=f"主题名（default / night）或自定义主题 JSON，默认 {DEFAULT_THEME}",
    )
    fmt.add_argument(
        "--preview", action="store_true", help="输出带复制按钮的预览页（默认只输出正文片段）"
    )
    fmt.add_argument("--title", help="预览页标题；默认取一级标题")
    fmt.add_argument("--log-dir", type=Path, help="日志目录")

    login = sub.add_parser("login", parents=[common], help="打开后台并截图二维码，扫码后保存登录态")
    login.add_argument("--qr-path", type=Path, help="二维码截图输出路径")
    login.add_argument("--login-timeout", type=float, help="等待扫码的秒数")

    sub.add_parser("check", parents=[common], help="检查登录态是否仍然有效")

    publish = sub.add_parser(
        "publish", parents=[common], help="填充图文并保存草稿（加 --publish 才真正发布）"
    )
    source = publish.add_mutually_exclusive_group(required=True)
    source.add_argument("--article", type=Path, help="已排版好的 article.html 路径")
    source.add_argument(
        "--markdown", type=Path, help="Markdown 源文件；先排版成 HTML 再发布"
    )
    publish.add_argument("--meta", type=Path, required=True, help="meta.json 路径（标题/作者/摘要/封面）")
    publish.add_argument(
        "--theme",
        default=DEFAULT_THEME,
        help=f"--markdown 时的排版主题，默认 {DEFAULT_THEME}",
    )
    publish.add_argument(
        "--publish",
        action="store_true",
        help="显式开启发布模式；不加此参数只保存草稿",
    )
    publish.add_argument(
        "--auto-login", action="store_true", help="登录态缺失/过期时当场重新扫码"
    )
    publish.add_argument("--qr-path", type=Path, help="重新扫码时的二维码截图路径")
    return parser


def _settings_from_args(args: argparse.Namespace) -> Settings:
    overrides = {
        "base_url": getattr(args, "base_url", None),
        "state_path": getattr(args, "storage_state", None),
        "headless": getattr(args, "headless", None),
        "action_timeout": getattr(args, "timeout", None),
        "login_timeout": getattr(args, "login_timeout", None),
        "browser_executable": getattr(args, "browser_path", None),
        "qr_path": getattr(args, "qr_path", None),
        "screenshot_dir": getattr(args, "screenshot_dir", None),
        "log_dir": getattr(args, "log_dir", None),
    }
    return Settings.from_env(**overrides)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = _settings_from_args(args)
    except (ValueError, TypeError) as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 2

    configure_logging(settings.log_dir, verbose=args.verbose)
    logger = logging.getLogger("wechat_publisher.cli")

    try:
        if args.command == "login":
            result = pipeline.login_flow(settings, qr_path=args.qr_path)
        elif args.command == "check":
            result = pipeline.check_flow(settings)
        elif args.command == "format":
            result = pipeline.format_flow(
                args.input,
                args.output,
                theme=args.theme,
                preview=args.preview,
                title=args.title,
            )
        else:
            article = (
                pipeline.article_from_markdown(args.markdown, args.meta, theme=args.theme)
                if args.markdown
                else load_article(args.article, args.meta)
            )
            result = pipeline.publish_flow(
                settings,
                article,
                publish=args.publish,
                auto_login=args.auto_login,
                qr_path=args.qr_path,
            )
    except PublisherError as exc:
        logger.error("%s", exc)
        if exc.screenshot is not None:
            logger.error("失败截图：%s", exc.screenshot)
        return exc.exit_code

    logger.info("%s", result.message)
    if result.qr_path is not None:
        logger.info("二维码截图：%s", result.qr_path)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
