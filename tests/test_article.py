"""输入文件校验：meta.json 与正文的边界条件。"""

from __future__ import annotations

import json

import pytest

from wechat_publisher.article import derive_digest, load_article
from wechat_publisher.errors import ConfigError


def _write(tmp_path, meta: dict, html: str = "<p>正文</p>"):
    article_path = tmp_path / "article.html"
    article_path.write_text(html, encoding="utf-8")
    meta_path = tmp_path / "meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return article_path, meta_path


def test_missing_title_is_config_error(tmp_path):
    article_path, meta_path = _write(tmp_path, {"author": "星河尘火"})
    with pytest.raises(ConfigError) as excinfo:
        load_article(article_path, meta_path)
    assert "title" in str(excinfo.value)
    assert excinfo.value.exit_code == 2


def test_missing_cover_file_is_config_error(tmp_path):
    article_path, meta_path = _write(tmp_path, {"title": "标题", "cover_path": "nope.png"})
    with pytest.raises(ConfigError) as excinfo:
        load_article(article_path, meta_path)
    assert "封面" in str(excinfo.value)


def test_empty_article_html_is_config_error(tmp_path):
    article_path, meta_path = _write(tmp_path, {"title": "标题"}, html="   ")
    with pytest.raises(ConfigError):
        load_article(article_path, meta_path)


def test_invalid_json_is_config_error(tmp_path):
    article_path = tmp_path / "article.html"
    article_path.write_text("<p>正文</p>", encoding="utf-8")
    meta_path = tmp_path / "meta.json"
    meta_path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError) as excinfo:
        load_article(article_path, meta_path)
    assert "JSON" in str(excinfo.value)


def test_overlong_digest_is_truncated(tmp_path):
    article_path, meta_path = _write(tmp_path, {"title": "标题", "digest": "长" * 130})
    article = load_article(article_path, meta_path)
    assert len(article.digest) == 120, "超过 120 字的摘要应截断"


def test_overlong_title_is_kept_for_manual_trimming(tmp_path):
    title = "标" * 70
    article_path, meta_path = _write(tmp_path, {"title": title})
    article = load_article(article_path, meta_path)
    assert article.title == title, "超长标题只告警，不擅自截断"


def test_source_url_is_recorded_not_filled(tmp_path):
    article_path, meta_path = _write(
        tmp_path,
        {"title": "标题", "source_url": "https://example.com/post"},
    )
    article = load_article(article_path, meta_path)
    assert article.source_url == "https://example.com/post"
    assert article.cover_path is None
    assert article.digest, "未给 digest 时应从正文兜底"


def test_derive_digest_strips_tags_and_entities(tmp_path):
    digest = derive_digest("<p>Hello&nbsp;<strong>世界</strong></p><script>x=1</script>")
    assert digest == "Hello 世界"
    assert "x=1" not in digest
