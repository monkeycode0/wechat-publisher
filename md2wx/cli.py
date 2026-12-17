"""命令行入口：python -m md2wx input.md -o output.html"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .converter import MarkdownToWeChat, extract_title
from .preview import render_preview
from .theme import ThemeError, available_themes, load_theme


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md2wx",
        description="把 Markdown 转成微信公众号图文编辑器可直接粘贴的内联样式 HTML。",
    )
    parser.add_argument("input", nargs="?", help="输入的 Markdown 文件")
    parser.add_argument(
        "-o",
        "--output",
        help="输出文件；传 - 写到标准输出。默认与输入同名 .html",
    )
    parser.add_argument(
        "-t",
        "--theme",
        default="default",
        help="内置主题名（default / night）或自定义主题 JSON 路径",
    )
    parser.add_argument("--title", help="预览页标题；默认取第一个一级标题")
    parser.add_argument(
        "--mode",
        choices=("preview", "article"),
        default="preview",
        help="preview=带外壳和复制按钮的预览页；article=仅正文片段（供发布端使用）",
    )
    parser.add_argument("--no-highlight", action="store_true", help="关闭代码高亮，仅保留等宽样式")
    parser.add_argument("--no-caption", action="store_true", help="不把图片 alt 文本渲染成图注")
    parser.add_argument("--list-themes", action="store_true", help="列出内置主题后退出")
    parser.add_argument("--version", action="version", version=f"md2wx {__version__}")
    return parser


def _print_themes() -> None:
    print("内置主题：")
    for name, label, description in available_themes():
        print(f"  {name:<10} {label:<6} {description}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_themes:
        _print_themes()
        return 0

    if not args.input:
        parser.error("请提供 Markdown 文件，或用 --list-themes 查看主题")

    source = Path(args.input).expanduser()
    if not source.is_file():
        print(f"错误：找不到文件 {source}", file=sys.stderr)
        return 1

    try:
        markdown_text = source.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        print(f"错误：{source} 不是 UTF-8 编码", file=sys.stderr)
        return 1

    try:
        theme = load_theme(args.theme)
    except ThemeError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    converter = MarkdownToWeChat(
        theme,
        highlight=not args.no_highlight,
        image_caption=not args.no_caption,
    )
    article = converter.convert(markdown_text, base_dir=source.parent)

    title = args.title or extract_title(markdown_text) or source.stem
    if args.mode == "preview":
        output_text = render_preview(article, theme, title)
    else:
        output_text = article

    for warning in converter.warnings:
        print(f"提示：{warning}", file=sys.stderr)

    if args.output == "-":
        sys.stdout.write(output_text + "\n")
        return 0

    target = Path(args.output).expanduser() if args.output else source.with_suffix(".html")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(output_text, encoding="utf-8")
    print(f"已生成 {target}（{len(output_text):,} 字符，主题 {theme.name}，模式 {args.mode}）")
    return 0
