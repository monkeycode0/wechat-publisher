from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from md2wx import MarkdownToWeChat, convert, load_theme, render_preview

SAMPLE = """# 标题一

正文一段，包含 **加粗**、*斜体* 和 `行内代码`。

> 引用里的一段话。

## 二级标题

- 无序一
- 无序二
    - 嵌套项

1. 有序一
2. 有序二

| 名称 | 数量 |
| --- | :---: |
| 苹果 | 3 |
| 梨 | 5 |

```python
def hello(name: str) -> str:
    return f"hi {name}"
```

```text
plain <script>alert(1)</script> block
```

---

[链接](https://example.com) 和脚注[^1]。

![示例图注](images/demo.png)

[^1]: 这是脚注内容。
"""


@pytest.fixture(scope="module")
def article() -> str:
    return convert(SAMPLE, base_dir=Path("/nonexistent"))


def soup_of(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def test_output_has_no_class_or_external_assets(article: str) -> None:
    assert "class=" not in article
    assert "<style" not in article
    assert "<link" not in article
    assert "<script" not in article


def test_root_section_carries_container_style(article: str) -> None:
    root = soup_of(article).find("section")
    assert root is not None
    style = root["style"]
    assert "font-size: 16px" in style
    assert "background-color: #ffffff" in style


def test_heading_styles(article: str) -> None:
    soup = soup_of(article)
    h1 = soup.find("h1")
    h2 = soup.find("h2")
    assert "text-align: center" in h1["style"]
    assert "border-left: 4px solid #c0392b" in h2["style"]


def test_paragraph_quote_and_inline_marks(article: str) -> None:
    soup = soup_of(article)
    paragraph = soup.find("p")
    quote = soup.find("blockquote")
    assert "margin: 0 0 18px" in paragraph["style"]
    assert "border-left: 3px solid #d6d9dd" in quote["style"]

    quote_paragraph = quote.find("p")
    assert "margin: 0" in quote_paragraph["style"]
    assert "font-size: 15px" in quote_paragraph["style"]

    assert soup.find("strong")["style"]
    assert soup.find("em")["style"]


def test_lists_and_nested_list(article: str) -> None:
    soup = soup_of(article)
    unordered = soup.find("ul")
    ordered = soup.find("ol")
    assert "list-style-type: disc" in unordered["style"]
    assert "list-style-type: decimal" in ordered["style"]

    nested = [item for item in soup.find_all("ul") if item.find_parent("li") is not None]
    assert nested
    assert "margin: 6px 0 0" in nested[0]["style"]
    assert "list-style-type: disc" in nested[0]["style"]


def test_table_cells_and_alignment(article: str) -> None:
    soup = soup_of(article)
    cells = soup.find_all("th")
    assert cells
    assert all("border: 1px solid #e3e5e8" in cell["style"] for cell in cells)
    centered = [cell for cell in cells if "text-align: center" in cell["style"]]
    assert len(centered) == 1
    # 覆盖默认值而不是重复声明
    assert centered[0]["style"].count("text-align") == 1


def test_code_block_highlight_and_label(article: str) -> None:
    soup = soup_of(article)
    blocks = soup.find_all("pre")
    assert len(blocks) == 2
    python_block = blocks[0]
    assert "white-space: pre-wrap" in python_block["style"]
    tokens = python_block.find_all("span")
    assert tokens
    assert all(token.get("style") for token in tokens)
    wrapper = python_block.find_parent("section")
    assert wrapper.get_text().strip().startswith("python")


def test_code_is_escaped(article: str) -> None:
    assert "<script>alert" not in article
    assert "&lt;script&gt;" in article


def test_inline_code_style_does_not_leak_into_block(article: str) -> None:
    soup = soup_of(article)
    inline = [code for code in soup.find_all("code") if code.find_parent("pre") is None]
    assert inline
    assert "background-color: #f5f6f7" in inline[0]["style"]
    block_code = soup.find("pre").find("code")
    assert "background-color: transparent" in block_code["style"]


def test_highlight_can_be_disabled() -> None:
    html = convert("```python\nprint('x')\n```", highlight=False)
    soup = soup_of(html)
    code = soup.find("pre").find("code")
    assert code.find("span") is None
    assert "print('x')" in code.get_text()


def test_image_relative_path_and_local_hint(tmp_path: Path) -> None:
    image = tmp_path / "images" / "demo.png"
    image.parent.mkdir()
    image.write_bytes(b"\x89PNG\r\n\x1a\n")

    html = convert("![示意图](images/demo.png)", base_dir=tmp_path)
    soup = soup_of(html)
    img = soup.find("img")
    assert img["src"] == "images/demo.png"
    assert img["data-local-src"] == str(image.resolve())
    assert "max-width: 100%" in img["style"]

    figure = img.parent
    assert figure.name == "section"
    caption = figure.find_all("section")[-1]
    assert caption.get_text() == "示意图"
    assert "text-align: center" in caption["style"]


def test_missing_image_warns(tmp_path: Path) -> None:
    converter = MarkdownToWeChat()
    html = converter.convert("![缺失](images/none.png)", base_dir=tmp_path)
    assert "images/none.png" in html
    assert converter.warnings and "图片不存在" in converter.warnings[0]


def test_image_caption_can_be_disabled() -> None:
    html = convert("![说明](https://example.com/a.png)", image_caption=False)
    soup = soup_of(html)
    img = soup.find("img")
    assert img.parent.name == "p"
    assert img.find_next_sibling("section") is None


def test_footnote_is_plain_text(article: str) -> None:
    soup = soup_of(article)
    sup = soup.find("sup")
    assert sup.get_text() == "[1]"
    assert "color: #c0392b" in sup["style"]
    assert soup.find("a", href="#fn:1") is None
    assert soup.find("a", class_="footnote-backref") is None
    note = soup.find("section", style=lambda value: value and "border-top: 1px solid #ececec" in value)
    assert note is not None
    assert "这是脚注内容。" in note.get_text()


def test_link_and_rule(article: str) -> None:
    soup = soup_of(article)
    link = soup.find("a", href="https://example.com")
    assert link is not None
    assert "border-bottom" in link["style"]
    rule = soup.find("hr")
    assert "border-top: 1px dashed" in rule["style"]


def test_unsafe_raw_html_is_removed() -> None:
    html = convert("前<script>alert(1)</script>后<style>p{color:red}</style><iframe src='x'></iframe>文")
    assert "<script" not in html
    assert "<style" not in html
    assert "<iframe" not in html
    assert "前" in html and "文" in html


def test_conversion_is_deterministic() -> None:
    assert convert(SAMPLE) == convert(SAMPLE)


def test_preview_shell_contains_copy_entry() -> None:
    article = convert("# 标题\n\n正文。")
    preview = render_preview(article, load_theme("default"), "标题")
    assert preview.startswith("<!DOCTYPE html>")
    assert 'id="wx-article"' in preview
    assert "复制到公众号" in preview
    assert article in preview
    assert "<link" not in preview
    assert "http://" not in preview


def test_sample_file_converts_without_warnings() -> None:
    root = Path(__file__).resolve().parents[1]
    source = root / "sample.md"
    text = source.read_text(encoding="utf-8")
    converter = MarkdownToWeChat("default")
    html = converter.convert(text, base_dir=source.parent)
    assert converter.warnings == []
    assert html.startswith("<section")
    assert "demo-cover.png" in html
