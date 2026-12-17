"""流水线集成：format 子命令 + publish --markdown（排版后直接走发布流程）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from helpers import cli_args

from wechat_publisher import cli

MARKDOWN = """# Markdown 流水线标题

正文第一段，包含 **加粗** 与 `行内代码`。

## 二级标题

- 列表一
- 列表二

```python
print("hi")
```

![配图](images/pic.png)
"""


def _write_inputs(tmp_path: Path) -> tuple[Path, Path]:
    """Markdown + meta.json（meta 负责标题/作者/摘要/封面）。"""
    inputs = tmp_path / "input-md"
    (inputs / "images").mkdir(parents=True)
    (inputs / "images" / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    markdown_path = inputs / "post.md"
    markdown_path.write_text(MARKDOWN, encoding="utf-8")

    cover = inputs / "cover.png"
    cover.write_bytes(b"\x89PNG\r\n\x1a\n")

    meta_path = inputs / "meta.json"
    meta_path.write_text(
        json.dumps(
            {
                "title": "来自 meta 的标题",
                "author": "星河尘火",
                "digest": "来自 meta 的摘要",
                "cover_path": "cover.png",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return markdown_path, meta_path


def _common(settings, command: str, *rest: str) -> list[str]:
    return cli_args(
        settings,
        command,
        *rest,
        "--screenshot-dir",
        str(settings.screenshot_dir),
        "--log-dir",
        str(settings.log_dir),
    )


def test_format_fragment_uses_theme_styles(tmp_path):
    markdown_path, _ = _write_inputs(tmp_path)
    output = tmp_path / "article.html"

    code = cli.main(
        [
            "format",
            str(markdown_path),
            "-o",
            str(output),
            "--theme",
            "default",
            "--log-dir",
            str(tmp_path / "logs"),
        ]
    )

    assert code == 0
    html = output.read_text(encoding="utf-8")
    assert html.startswith("<section")
    assert "font-size: 16px" in html, "默认主题的容器样式应写进内联 style"
    assert "class=" not in html
    assert "print" in html


def test_format_preview_page(tmp_path):
    markdown_path, _ = _write_inputs(tmp_path)
    output = tmp_path / "preview.html"

    code = cli.main(
        [
            "format",
            str(markdown_path),
            "-o",
            str(output),
            "--preview",
            "--log-dir",
            str(tmp_path / "logs"),
        ]
    )

    assert code == 0
    page = output.read_text(encoding="utf-8")
    assert page.startswith("<!DOCTYPE html>")
    assert "Markdown 流水线标题" in page
    assert "复制到公众号" in page


def test_format_preview_custom_title(tmp_path):
    markdown_path, _ = _write_inputs(tmp_path)
    output = tmp_path / "preview-title.html"

    code = cli.main(
        [
            "format",
            str(markdown_path),
            "-o",
            str(output),
            "--preview",
            "--title",
            "自定义标题",
            "--log-dir",
            str(tmp_path / "logs"),
        ]
    )

    assert code == 0
    assert "<title>自定义标题 · 公众号预览</title>" in output.read_text(encoding="utf-8")


def test_publish_requires_exactly_one_source(tmp_path):
    """--article 与 --markdown 互斥且必填其一，缺省/同时给出都应由 argparse 以退出码 2 拒绝。"""
    meta_path = tmp_path / "meta.json"
    meta_path.write_text('{"title": "标题"}', encoding="utf-8")

    with pytest.raises(SystemExit) as missing:
        cli.main(["publish", "--meta", str(meta_path)])
    assert missing.value.code == 2

    with pytest.raises(SystemExit) as both:
        cli.main(
            [
                "publish",
                "--article",
                str(tmp_path / "a.html"),
                "--markdown",
                str(tmp_path / "b.md"),
                "--meta",
                str(meta_path),
            ]
        )
    assert both.value.code == 2


def test_format_unknown_theme_exit_code_2(tmp_path):
    markdown_path, _ = _write_inputs(tmp_path)
    code = cli.main(
        [
            "format",
            str(markdown_path),
            "--theme",
            "no-such-theme",
            "--log-dir",
            str(tmp_path / "logs"),
        ]
    )
    assert code == 2


def test_publish_markdown_saves_draft(logged_in, mock_mp, tmp_path, capsys):
    markdown_path, meta_path = _write_inputs(tmp_path)

    code = cli.main(
        _common(
            logged_in,
            "publish",
            "--markdown",
            str(markdown_path),
            "--meta",
            str(meta_path),
            "--theme",
            "default",
        )
    )

    assert code == 0
    assert len(mock_mp.drafts) == 1
    assert mock_mp.publishes == []

    draft = mock_mp.drafts[0]
    assert draft["title"] == "来自 meta 的标题", "标题仍由 meta.json 决定"
    assert draft["author"] == "星河尘火"
    assert draft["digest"] == "来自 meta 的摘要"
    assert draft["cover"] == "cover.png"
    assert "正文第一段" in draft["content"]
    assert "font-size: 16px" in draft["content"], "正文应是排版后的内联样式 HTML"
    assert "data-local-src" not in draft["content"], "临时属性不应进入微信编辑器"


def test_publish_markdown_missing_file_exit_code_2(logged_in, tmp_path):
    _, meta_path = _write_inputs(tmp_path)
    code = cli.main(
        _common(
            logged_in,
            "publish",
            "--markdown",
            str(tmp_path / "nope.md"),
            "--meta",
            str(meta_path),
        )
    )
    assert code == 2
