import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "md2wx", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_article_mode_writes_fragment(tmp_path: Path) -> None:
    source = tmp_path / "post.md"
    target = tmp_path / "post.html"
    source.write_text("# 你好\n\n正文。\n", encoding="utf-8")

    result = run_cli(str(source), "-o", str(target), "--mode", "article")
    assert result.returncode == 0, result.stderr
    content = target.read_text(encoding="utf-8")
    assert content.startswith("<section")
    assert "正文。" in content


def test_preview_mode_writes_full_page(tmp_path: Path) -> None:
    source = tmp_path / "post.md"
    target = tmp_path / "preview.html"
    source.write_text("# 标题\n\n正文。\n", encoding="utf-8")

    result = run_cli(str(source), "-o", str(target))
    assert result.returncode == 0, result.stderr
    content = target.read_text(encoding="utf-8")
    assert content.startswith("<!DOCTYPE html>")
    assert "<title>标题 · 公众号预览</title>" in content


def test_default_output_path(tmp_path: Path) -> None:
    source = tmp_path / "post.md"
    source.write_text("# 标题\n", encoding="utf-8")
    result = run_cli(str(source), "--mode", "article")
    assert result.returncode == 0
    assert (tmp_path / "post.html").is_file()


def test_stdout_output(tmp_path: Path) -> None:
    source = tmp_path / "post.md"
    source.write_text("# 标题\n", encoding="utf-8")
    result = run_cli(str(source), "-o", "-", "--mode", "article")
    assert result.returncode == 0
    assert result.stdout.startswith("<section")


def test_list_themes() -> None:
    result = run_cli("--list-themes")
    assert result.returncode == 0
    assert "default" in result.stdout
    assert "night" in result.stdout


def test_missing_input_file(tmp_path: Path) -> None:
    result = run_cli(str(tmp_path / "missing.md"))
    assert result.returncode == 1
    assert "找不到文件" in result.stderr


def test_unknown_theme_exit_code(tmp_path: Path) -> None:
    source = tmp_path / "post.md"
    source.write_text("# 标题\n", encoding="utf-8")
    result = run_cli(str(source), "--theme", "nope")
    assert result.returncode == 2
    assert "未找到主题" in result.stderr
