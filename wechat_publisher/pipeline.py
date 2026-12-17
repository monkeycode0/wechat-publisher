"""流程编排：把登录 / 登录态检查 / 图文发布串起来，CLI 与测试都调用这里。"""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from pathlib import Path

from . import auth
from .article import Article, build_article, load_meta
from .browser import open_browser
from .config import Settings
from .editor import open_editor
from .errors import SessionExpiredError
from .format import (
    DEFAULT_THEME,
    convert_markdown,
    markdown_title,
    render_preview_page,
    strip_local_image_markers,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FlowResult:
    mode: str  # login / check / draft / publish
    message: str
    qr_path: Path | None = None


def login_flow(settings: Settings, *, qr_path: Path | None = None) -> FlowResult:
    with open_browser(settings) as (context, page):
        saved_qr = auth.login(settings, context, page, qr_path=qr_path)
        if saved_qr is None:
            return FlowResult("login", "登录态仍有效，已刷新", None)
        return FlowResult("login", "登录成功，登录态已保存", saved_qr)


def check_flow(settings: Settings) -> FlowResult:
    with open_browser(settings) as (context, page):
        auth.ensure_session(settings, context, page)
        return FlowResult("check", "登录态有效")


def format_flow(
    input_path: Path,
    output_path: Path | None = None,
    *,
    theme: str = DEFAULT_THEME,
    preview: bool = False,
    title: str | None = None,
) -> FlowResult:
    """Markdown -> 正文 HTML 片段（或预览页），只做排版，不碰后台。"""
    html, warnings = convert_markdown(input_path, theme=theme)
    for warning in warnings:
        logger.warning("排版提示：%s", warning)

    output = (
        render_preview_page(html, theme=theme, title=title or markdown_title(input_path))
        if preview
        else html
    )
    target = Path(output_path) if output_path else Path(input_path).with_suffix(".html")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(output, encoding="utf-8")
    mode = "预览页" if preview else "正文片段"
    return FlowResult("format", f"已生成{mode} {target}（{len(output):,} 字符，主题 {theme}）")


def article_from_markdown(
    markdown_path: Path, meta_path: Path, *, theme: str = DEFAULT_THEME
) -> Article:
    """排版 + meta.json 组装成发布用 Article，供 publish --markdown 使用。"""
    html, warnings = convert_markdown(markdown_path, theme=theme)
    for warning in warnings:
        logger.warning("排版提示：%s", warning)
    return build_article(html, load_meta(meta_path), base_dir=Path(meta_path).parent)


def _prepare_session(
    settings: Settings,
    context,
    page,
    *,
    auto_login: bool,
    qr_path: Path | None,
) -> str | None:
    if not settings.state_path.is_file():
        if not auto_login:
            raise SessionExpiredError(
                f"未找到登录态文件 {settings.state_path}，请先执行 login，"
                "或给本次命令加 --auto-login"
            )
        auth.login(settings, context, page, qr_path=qr_path)
    try:
        return auth.ensure_session(settings, context, page)
    except SessionExpiredError:
        if not auto_login:
            raise
        logger.warning("登录态已过期，按 --auto-login 重新扫码")
        auth.login(settings, context, page, qr_path=qr_path)
        return auth.ensure_session(settings, context, page)


def publish_flow(
    settings: Settings,
    article: Article,
    *,
    publish: bool = False,
    auto_login: bool = False,
    qr_path: Path | None = None,
) -> FlowResult:
    """打开编辑器并落稿；publish=False 时只存草稿（默认行为）。"""
    cleaned_html, local_images = strip_local_image_markers(article.html)
    if local_images:
        logger.warning(
            "正文包含 %d 张本地图片：公众号不会上传本地文件，发布前需人工替换为素材库地址",
            local_images,
        )
    if cleaned_html != article.html:
        article = replace(article, html=cleaned_html)

    with open_browser(settings) as (context, page):
        token = _prepare_session(
            settings, context, page, auto_login=auto_login, qr_path=qr_path
        )
        editor = open_editor(settings, context, page, token)

        logger.info("开始填充图文：%s", article.title)
        editor.fill_meta(article)
        editor.set_body_html(article.html)
        if article.cover_path:
            editor.upload_cover(article.cover_path)
        else:
            logger.info("meta.json 未提供 cover_path，跳过封面上传（后台可能需要人工补封面）")

        if publish:
            editor.publish()
            return FlowResult("publish", f"已发表：{article.title}")

        editor.save_draft()
        return FlowResult("draft", f"已保存草稿：{article.title}")
