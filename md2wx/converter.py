"""Markdown -> 微信公众号内联样式 HTML。

流程：markdown 解析 -> 代码高亮 -> 脚注/图片结构化处理 -> 按主题注入
内联样式 -> 清掉 class/id 等公众号编辑器会丢弃的属性 -> 包一层 section。
"""

from __future__ import annotations

import re
from pathlib import Path, PurePath

import markdown
from bs4 import BeautifulSoup, NavigableString, Tag
from pygments import highlight as pygments_highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound

from .theme import Theme, load_theme, to_css

MARKDOWN_EXTENSIONS = ["extra", "sane_lists"]

# 输出里保留的属性；其余（class/id/data-* 等）一律删除。
KEEP_ATTRS = {
    "style",
    "href",
    "src",
    "alt",
    "title",
    "colspan",
    "rowspan",
    "start",
    "data-local-src",
}

TEMP_SKIP_ATTR = "data-wx-skip"

REMOTE_PREFIXES = ("http://", "https://", "//", "data:")

# 公众号本身会过滤这些标签；预览页也不应执行它们。
UNSAFE_TAGS = ("script", "style", "iframe", "object", "embed")


def _is_local_image(src: str) -> bool:
    lowered = src.strip().lower()
    return bool(lowered) and not lowered.startswith(REMOTE_PREFIXES)


def _is_blank(node: object) -> bool:
    return isinstance(node, NavigableString) and not str(node).strip()


def _parse_css(text: str) -> dict[str, str]:
    declarations: dict[str, str] = {}
    for part in text.split(";"):
        if ":" not in part:
            continue
        key, value = part.split(":", 1)
        declarations[key.strip()] = value.strip()
    return declarations


class MarkdownToWeChat:
    """把一篇 Markdown 转成一段可粘贴的 HTML（根节点是 section）。"""

    def __init__(
        self,
        theme: Theme | str = "default",
        *,
        highlight: bool = True,
        image_caption: bool = True,
    ) -> None:
        self.theme = load_theme(theme) if isinstance(theme, str) else theme
        self.highlight = highlight
        self.image_caption = image_caption
        self.warnings: list[str] = []

    # ------------------------------------------------------------------ public
    def convert(self, markdown_text: str, base_dir: str | PurePath | None = None) -> str:
        """转换 Markdown；base_dir 用于解析本地图片相对路径。"""
        self.warnings = []
        html = markdown.markdown(markdown_text, extensions=MARKDOWN_EXTENSIONS)
        soup = BeautifulSoup(html, "html.parser")

        for unsafe in soup.find_all(UNSAFE_TAGS):
            unsafe.decompose()

        self._highlight_code_blocks(soup)
        self._process_footnotes(soup)
        self._process_images(soup, Path(base_dir) if base_dir else None)
        self._apply_inline_styles(soup)
        self._strip_attributes(soup)

        root = soup.new_tag("section")
        root["style"] = to_css(self.theme.container)
        for node in list(soup.contents):
            root.append(node.extract())
        return str(root)

    # ------------------------------------------------------------------- code
    def _highlight_code_blocks(self, soup: BeautifulSoup) -> None:
        for pre in soup.find_all("pre"):
            code = pre.find("code")
            source = code.get_text() if code else pre.get_text()
            language = ""
            if code:
                for cls in code.get("class", []):
                    if cls.startswith("language-"):
                        language = cls[len("language-") :]
                        break

            wrapper = soup.new_tag("section")
            wrapper["style"] = to_css(self.theme.part("code_block", "wrapper"))
            wrapper[TEMP_SKIP_ATTR] = "1"

            if language:
                label = soup.new_tag("section")
                label["style"] = to_css(self.theme.part("code_block", "label"))
                label[TEMP_SKIP_ATTR] = "1"
                label.string = language
                wrapper.append(label)

            pre_tag = soup.new_tag("pre")
            pre_tag["style"] = to_css(self.theme.part("code_block", "pre"))
            pre_tag[TEMP_SKIP_ATTR] = "1"

            code_tag = soup.new_tag("code")
            code_tag["style"] = to_css(self.theme.part("code_block", "code"))
            code_tag[TEMP_SKIP_ATTR] = "1"

            if self.highlight:
                inner = self._render_highlight(source, language)
                fragment = BeautifulSoup(inner, "html.parser")
                for child in list(fragment.contents):
                    code_tag.append(child.extract())
            else:
                code_tag.string = source.rstrip("\n")

            pre_tag.append(code_tag)
            wrapper.append(pre_tag)
            pre.replace_with(wrapper)

    def _render_highlight(self, source: str, language: str) -> str:
        try:
            lexer = get_lexer_by_name(language) if language else TextLexer()
        except ClassNotFound:
            lexer = TextLexer()
        formatter = HtmlFormatter(noclasses=True, nowrap=True, style=self.theme.pygments_style)
        return pygments_highlight(source, lexer, formatter).rstrip("\n")

    # --------------------------------------------------------------- footnote
    def _process_footnotes(self, soup: BeautifulSoup) -> None:
        for sup in soup.find_all("sup", id=re.compile(r"^fnref")):
            number = sup.get_text(strip=True)
            sup.clear()
            sup.string = f"[{number}]"
            sup.attrs = {}

        for backref in soup.find_all("a", class_="footnote-backref"):
            backref.decompose()

        # 去掉 backref 后可能留下 &nbsp; 和行尾空格。
        for paragraph in soup.find_all("p"):
            if paragraph.find_parent("div", class_=re.compile(r"^footnotes?$")) is None:
                continue
            last = paragraph.contents[-1] if paragraph.contents else None
            if isinstance(last, NavigableString):
                last.replace_with(str(last).rstrip("\xa0 "))

        note = soup.find("div", class_=re.compile(r"^footnotes?$"))
        if note is None:
            return

        note.name = "section"
        note["style"] = to_css(self.theme.part("footnote", "wrapper"))
        note[TEMP_SKIP_ATTR] = "1"

        # markdown 会在脚注区顶部插一条 <hr>，与 wrapper 的上边框重复。
        for rule in note.find_all("hr"):
            rule.decompose()

        ordered = note.find("ol")
        if ordered is None:
            return
        ordered["style"] = to_css(self.theme.part("footnote", "list"))
        ordered[TEMP_SKIP_ATTR] = "1"
        for item in ordered.find_all("li", recursive=False):
            item["style"] = to_css(self.theme.part("footnote", "item"))
            item[TEMP_SKIP_ATTR] = "1"
            for paragraph in item.find_all("p"):
                paragraph["style"] = to_css(self.theme.part("footnote", "p"))
                paragraph[TEMP_SKIP_ATTR] = "1"

    # ------------------------------------------------------------------ image
    def _process_images(self, soup: BeautifulSoup, base_dir: Path | None) -> None:
        for img in soup.find_all("img"):
            src = (img.get("src") or "").strip()
            alt = (img.get("alt") or "").strip()
            img["style"] = to_css(self.theme.part("image", "img"))

            if _is_local_image(src) and base_dir is not None:
                candidate = (base_dir / src).expanduser()
                if candidate.is_file():
                    # 保留原始相对 src 供预览/替换，绝对路径给发布端上传用。
                    img["data-local-src"] = str(candidate.resolve())
                else:
                    self.warnings.append(f"图片不存在，已按原路径输出：{src}（基于 {base_dir}）")

            if not (self.image_caption and alt):
                continue

            figure = soup.new_tag("section")
            figure["style"] = to_css(self.theme.part("image", "figure"))
            figure[TEMP_SKIP_ATTR] = "1"

            caption = soup.new_tag("section")
            caption["style"] = to_css(self.theme.part("image", "caption"))
            caption[TEMP_SKIP_ATTR] = "1"
            caption.string = alt

            parent = img.parent
            meaningful = [child for child in parent.children if not _is_blank(child)] if parent else []
            if parent is not None and parent.name == "p" and meaningful == [img]:
                parent.replace_with(figure)
            else:
                img.replace_with(figure)

            figure.append(img)
            figure.append(caption)

    # ----------------------------------------------------------------- styles
    def _apply_inline_styles(self, soup: BeautifulSoup) -> None:
        for tag in soup.find_all(True):
            if tag.attrs.get(TEMP_SKIP_ATTR):
                continue
            self._style_for(tag)

    def _style_for(self, tag: Tag) -> bool:
        """给单个标签写入 style；返回是否处理过。"""
        name = tag.name
        if name in ("pre", "img", "html", "body", "section"):
            return False
        if name == "code" and tag.find_parent("pre") is not None:
            return False

        style = self.theme.element(name)
        if name == "p":
            if tag.find_parent("blockquote") is not None:
                style = {**style, **self.theme.element("blockquote_p")}
            elif tag.find_parent("li") is not None:
                style = {**style, **self.theme.element("li_p")}
        elif name in ("ul", "ol") and tag.find_parent("li") is not None:
            style = {**style, **self.theme.element(f"{name}-nested")}

        if not style:
            return False

        base = to_css(style)
        existing = tag.get("style") or ""
        if existing:
            # 已有声明（例如表格列的 text-align）覆盖主题默认值。
            merged = dict(style)
            merged.update(_parse_css(existing))
            base = to_css(merged)
        tag["style"] = base
        return True

    # -------------------------------------------------------------- attributes
    @staticmethod
    def _strip_attributes(soup: BeautifulSoup) -> None:
        for tag in soup.find_all(True):
            for attr in list(tag.attrs):
                if attr not in KEEP_ATTRS:
                    del tag[attr]


def extract_title(markdown_text: str) -> str:
    """取第一个一级标题作为默认标题，没有则返回空串。"""
    for line in markdown_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip().strip("#").strip()
    return ""


def convert(
    markdown_text: str,
    *,
    theme: Theme | str = "default",
    base_dir: str | PurePath | None = None,
    highlight: bool = True,
    image_caption: bool = True,
) -> str:
    """一次性转换的便捷函数。"""
    return MarkdownToWeChat(theme, highlight=highlight, image_caption=image_caption).convert(
        markdown_text, base_dir=base_dir
    )
