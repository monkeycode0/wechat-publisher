import json
from pathlib import Path

import pytest

from md2wx import ThemeError, available_themes, load_theme
from md2wx.theme import to_css


def test_builtin_themes_available() -> None:
    names = [name for name, _, _ in available_themes()]
    assert "default" in names
    assert "night" in names


def test_default_theme_contract() -> None:
    theme = load_theme("default")
    assert theme.name == "default"
    assert theme.pygments_style
    assert theme.origin == "内置主题 default"
    for tag in ("h1", "h2", "p", "blockquote", "ul", "ol", "li", "table", "th", "td", "hr", "a", "code"):
        assert theme.element(tag), f"缺少 {tag} 样式"


def test_night_theme_differs() -> None:
    night = load_theme("night")
    assert night.pygments_style == "monokai"
    assert night.container["background-color"] == "#1f2229"
    assert night.element("p")["color"] == "#d7dbe0"


def test_external_theme_is_merged_over_default(tmp_path: Path) -> None:
    custom = tmp_path / "warm.json"
    custom.write_text(
        json.dumps({"label": "暖色", "elements": {"h2": {"border-left": "4px solid #ff8800"}}}),
        encoding="utf-8",
    )
    theme = load_theme(str(custom))
    assert theme.name == "warm"
    assert theme.label == "暖色"
    assert theme.element("h2")["border-left"] == "4px solid #ff8800"
    # 未覆盖的默认值仍在
    assert theme.element("h2")["font-size"] == "19px"
    assert theme.element("p")["line-height"] == "1.85"


def test_unknown_theme_raises() -> None:
    with pytest.raises(ThemeError) as excinfo:
        load_theme("no-such-theme")
    message = str(excinfo.value)
    assert "default" in message
    assert "night" in message


def test_invalid_json_raises(tmp_path: Path) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ThemeError):
        load_theme(str(broken))


def test_wrong_type_raises(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"elements": "not-an-object"}), encoding="utf-8")
    with pytest.raises(ThemeError):
        load_theme(str(bad))


def test_to_css_skips_empty_values() -> None:
    assert to_css({"color": "#fff", "margin": "", "padding": None}) == "color: #fff"
    assert to_css({}) == ""
