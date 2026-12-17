"""排版桥接：复用 md2wx 把 Markdown 转成公众号内联样式 HTML。"""

from __future__ import annotations

import logging
from pathlib import Path

from md2wx.converter import MarkdownToWeChat, extract_title
from md2wx.preview import render_preview
from md2wx.theme import Theme, ThemeError, load_theme

from bs4 import BeautifulSoup

from .errors import ConfigError

logger = logging.getLogger(__name__)

DEFAULT_THEME = "default"


def load_markdown_theme(spec: str) -> Theme:
    try:
        return load_theme(spec)
    except ThemeError as exc:
        raise ConfigError(str(exc)) from exc


def read_markdown(markdown_path: str | Path) -> tuple[Path, str]:
    source = Path(markdown_path)
    if not source.is_file():
        raise ConfigError(f"找不到 Markdown 文件：{source}")
    try:
        return source, source.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{source} 不是 UTF-8 编码") from exc


def convert_markdown(
    markdown_path: str | Path,
    *,
    theme: str = DEFAULT_THEME,
    highlight: bool = True,
    caption: bool = True,
) -> tuple[str, list[str]]:
    """Markdown -> 正文 HTML 片段；返回 (html, 转换告警)。"""
    source, text = read_markdown(markdown_path)
    theme_obj = load_markdown_theme(theme)
    converter = MarkdownToWeChat(theme_obj, highlight=highlight, image_caption=caption)
    html = converter.convert(text, base_dir=source.parent)
    return html, list(converter.warnings)


def markdown_title(markdown_path: str | Path) -> str:
    """取一级标题作为预览页标题，没有则用文件名。"""
    source, text = read_markdown(markdown_path)
    return extract_title(text) or source.stem


def render_preview_page(html: str, *, theme: str = DEFAULT_THEME, title: str) -> str:
    return render_preview(html, load_markdown_theme(theme), title)


def strip_local_image_markers(html: str) -> tuple[str, int]:
    """移除排版阶段留下的 data-local-src（绝对路径不该进编辑器）。

    返回 (处理后 HTML, 图片数量)；没有该属性时原样返回，避免不必要的重新序列化。
    """
    if "data-local-src" not in html:
        return html, 0

    soup = BeautifulSoup(html, "html.parser")
    local_images = 0
    for img in soup.find_all("img"):
        if img.has_attr("data-local-src"):
            del img["data-local-src"]
            local_images += 1
    return str(soup), local_images
