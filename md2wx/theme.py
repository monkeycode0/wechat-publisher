"""主题的加载、校验与内联样式序列化。

主题是纯 JSON：一组「标签名 -> CSS 声明」的映射，外加代码块、图片、
脚注三组结构样式。转换器只认这份数据，不把颜色、字号写死在代码里。
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Mapping

BUILTIN_THEME = "default"

REQUIRED_KEYS = (
    "name",
    "label",
    "pygments_style",
    "page",
    "container",
    "elements",
    "code_block",
    "image",
    "footnote",
)


class ThemeError(Exception):
    """主题不存在、格式非法或字段缺失。"""


@dataclass(frozen=True)
class Theme:
    """一份只读主题。所有 CSS 值保持字符串，直接拼进 style 属性。"""

    name: str
    label: str
    description: str
    pygments_style: str
    page: Mapping[str, str]
    container: Mapping[str, str]
    elements: Mapping[str, Mapping[str, str]]
    code_block: Mapping[str, Mapping[str, str]]
    image: Mapping[str, Mapping[str, str]]
    footnote: Mapping[str, Mapping[str, str]]
    origin: str = "builtin"

    def element(self, tag: str) -> Mapping[str, str]:
        return self.elements.get(tag, {})

    def part(self, group: str, part: str) -> Mapping[str, str]:
        return getattr(self, group, {}).get(part, {})


def to_css(style: Mapping[str, Any] | None) -> str:
    """把声明字典拼成 style 属性值；空值自动跳过。"""
    if not style:
        return ""
    parts = []
    for key, value in style.items():
        if value is None or value == "":
            continue
        parts.append(f"{key}: {value}")
    return "; ".join(parts)


def _themes_dir():
    return resources.files("md2wx").joinpath("themes")


def available_themes() -> list[tuple[str, str, str]]:
    """返回内置主题的 (name, label, description) 列表。"""
    items = []
    for path in sorted(_themes_dir().iterdir(), key=lambda p: p.name):
        if not path.name.endswith(".json"):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        items.append((data.get("name", path.stem), data.get("label", ""), data.get("description", "")))
    return items


def _read_json(path: Any) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ThemeError(f"无法读取主题文件：{path}（{exc}）") from exc
    except json.JSONDecodeError as exc:
        raise ThemeError(f"主题文件不是合法 JSON：{path}（{exc}）") from exc


def _deep_merge(base: dict, override: dict) -> dict:
    """递归合并：override 中出现的键覆盖 base，字典继续下钻。"""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _validate(data: dict, source: str) -> None:
    if not isinstance(data, dict):
        raise ThemeError(f"主题内容必须是 JSON 对象：{source}")
    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ThemeError(f"主题缺少字段 {', '.join(missing)}：{source}")
    for key in ("page", "container", "elements", "code_block", "image", "footnote"):
        if not isinstance(data[key], dict):
            raise ThemeError(f"主题字段 {key} 必须是对象：{source}")
    if not isinstance(data["elements"], dict) or not data["elements"]:
        raise ThemeError(f"主题 elements 不能为空：{source}")
    for tag, style in data["elements"].items():
        if not isinstance(style, dict):
            raise ThemeError(f"elements.{tag} 必须是 CSS 声明对象：{source}")


def _build_theme(data: dict, origin: str) -> Theme:
    _validate(data, origin)
    return Theme(
        name=str(data["name"]),
        label=str(data.get("label", data["name"])),
        description=str(data.get("description", "")),
        pygments_style=str(data["pygments_style"]),
        page=data["page"],
        container=data["container"],
        elements=data["elements"],
        code_block=data["code_block"],
        image=data["image"],
        footnote=data["footnote"],
        origin=origin,
    )


def load_theme(spec: str = BUILTIN_THEME) -> Theme:
    """按内置主题名或 JSON 文件路径加载主题。

    传入文件路径时，会以 default 主题为基底做深合并，因此外部主题
    只需要写想覆盖的部分，例如只改 h2 的颜色。
    """
    spec = str(spec).strip()
    builtin_names = {name for name, _, _ in available_themes()}

    if spec in builtin_names:
        path = _themes_dir().joinpath(f"{spec}.json")
        return _build_theme(_read_json(path), f"内置主题 {spec}")

    candidate = Path(spec).expanduser()
    if candidate.is_file():
        base = _read_json(_themes_dir().joinpath(f"{BUILTIN_THEME}.json"))
        override = _read_json(candidate)
        merged = _deep_merge(base, override)
        if "name" not in override:
            merged["name"] = candidate.stem
        if "label" not in override:
            merged["label"] = candidate.stem
        return _build_theme(merged, str(candidate))

    names = ", ".join(sorted(builtin_names))
    raise ThemeError(f"未找到主题「{spec}」，可用内置主题：{names}；也可以传入自定义主题 JSON 的路径。")
