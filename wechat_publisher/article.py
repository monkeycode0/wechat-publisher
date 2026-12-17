"""输入约定：article.html（内联样式 HTML）+ meta.json（标题/作者/摘要/封面/原文链接）。"""

from __future__ import annotations

import html as html_lib
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from .errors import ConfigError

logger = logging.getLogger(__name__)

DIGEST_LIMIT = 120
TITLE_LIMIT = 64
_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.S | re.I)
_WS_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class Article:
    title: str
    author: str
    digest: str
    html: str
    cover_path: Path | None = None
    source_url: str | None = None


def derive_digest(html: str, limit: int = DIGEST_LIMIT) -> str:
    """从正文纯文本截取摘要，供 meta.json 未提供 digest 时兜底。"""
    text = _SCRIPT_RE.sub(" ", html)
    text = _TAG_RE.sub(" ", text)
    text = html_lib.unescape(text)
    text = _WS_RE.sub(" ", text).strip()
    return text[:limit]


def _resolve_cover(raw: object, meta_dir: Path) -> Path | None:
    if not raw:
        return None
    path = Path(str(raw)).expanduser()
    if not path.is_absolute():
        path = (meta_dir / path).resolve()
    if not path.is_file():
        raise ConfigError(f"封面文件不存在：{path}")
    return path


def load_meta(meta_path: str | Path) -> dict:
    meta_path = Path(meta_path)
    if not meta_path.is_file():
        raise ConfigError(f"找不到元数据文件：{meta_path}")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"meta.json 不是合法 JSON：{exc}") from exc
    if not isinstance(meta, dict):
        raise ConfigError("meta.json 顶层必须是对象")
    return meta


def build_article(html: str, meta: dict, *, base_dir: Path) -> Article:
    """用正文 HTML + meta 字典组装 Article（封面相对 base_dir 解析）。"""
    body = html.strip()
    if not body:
        raise ConfigError("正文 HTML 为空")

    title = str(meta.get("title") or "").strip()
    if not title:
        raise ConfigError("meta.json 缺少 title（必填）")
    if len(title) > TITLE_LIMIT:
        logger.warning("标题 %d 字，超过微信标题上限 %d 字，可能被截断", len(title), TITLE_LIMIT)

    author = str(meta.get("author") or "").strip()
    digest = str(meta.get("digest") or "").strip() or derive_digest(body)
    if len(digest) > DIGEST_LIMIT:
        logger.warning("摘要 %d 字，超过 %d 字，已截断", len(digest), DIGEST_LIMIT)
        digest = digest[:DIGEST_LIMIT]

    source_url = str(meta.get("source_url") or "").strip() or None
    if source_url:
        logger.info("meta.json 提供了 source_url，但「阅读原文」需在后台人工设置，本次不自动填充")

    return Article(
        title=title,
        author=author,
        digest=digest,
        html=body,
        cover_path=_resolve_cover(meta.get("cover_path"), base_dir),
        source_url=source_url,
    )


def load_article(article_path: str | Path, meta_path: str | Path) -> Article:
    article_path = Path(article_path)
    meta_path = Path(meta_path)

    if not article_path.is_file():
        raise ConfigError(f"找不到正文文件：{article_path}")

    body = article_path.read_text(encoding="utf-8")
    if not body.strip():
        raise ConfigError(f"正文 HTML 为空：{article_path}")

    return build_article(body, load_meta(meta_path), base_dir=meta_path.parent)
