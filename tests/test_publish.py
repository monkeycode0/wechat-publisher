"""发布模式：--publish 显式开启；默认不发布；发布失败要带截图报错。"""

from __future__ import annotations

import pytest

from wechat_publisher.article import load_article
from wechat_publisher.errors import PublishError
from wechat_publisher.pipeline import publish_flow


def test_publish_success(logged_in, mock_mp, inputs):
    article_path, meta_path = inputs
    article = load_article(article_path, meta_path)

    result = publish_flow(logged_in, article, publish=True)

    assert result.mode == "publish"
    assert len(mock_mp.publishes) == 1
    assert mock_mp.publishes[0]["title"] == article.title
    assert mock_mp.drafts == [], "发布模式不应再走保存草稿分支"


def test_publish_failure_raises_with_screenshot(logged_in, mock_mp, inputs):
    article_path, meta_path = inputs
    article = load_article(article_path, meta_path)
    mock_mp.set_publish_fail(True)

    with pytest.raises(PublishError) as excinfo:
        publish_flow(logged_in, article, publish=True)

    assert "发表失败" in str(excinfo.value)
    screenshot = excinfo.value.screenshot
    assert screenshot is not None and screenshot.is_file()
    assert mock_mp.publishes == []
    assert excinfo.value.exit_code == 5
