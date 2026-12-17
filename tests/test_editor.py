"""编辑器填充与草稿保存：断言 mock 后台实际收到的内容。"""

from __future__ import annotations

from helpers import write_inputs

import pytest

from wechat_publisher import auth, selectors
from wechat_publisher.article import derive_digest, load_article
from wechat_publisher.browser import open_browser
from wechat_publisher.editor import open_editor
from wechat_publisher.errors import EditorError
from wechat_publisher.pipeline import publish_flow


def test_fill_and_save_draft(logged_in, mock_mp, inputs):
    article_path, meta_path = inputs
    article = load_article(article_path, meta_path)

    result = publish_flow(logged_in, article, publish=False)

    assert result.mode == "draft"
    assert len(mock_mp.drafts) == 1, "应只保存一次草稿"
    assert mock_mp.publishes == [], "草稿模式不允许触发发布"

    draft = mock_mp.drafts[0]
    assert draft["title"] == "用 Playwright 写一个公众号发布器"
    assert draft["author"] == "星河尘火"
    assert draft["digest"] == "测试摘要：一条命令完成排版到草稿"
    assert draft["cover"] == "cover.png", "封面文件应真的被上传"
    assert "mock 正文标记段落" in draft["content"]
    assert "font-size:16px" in draft["content"], "内联样式应原样注入"


def test_body_html_keeps_nested_structure(logged_in, mock_mp, inputs):
    article_path, meta_path = inputs
    article = load_article(article_path, meta_path)
    publish_flow(logged_in, article, publish=False)

    content = mock_mp.drafts[0]["content"]
    assert "<h2" in content
    assert "<strong>星河尘火</strong>" in content


def test_digest_derived_when_meta_omits_it(logged_in, mock_mp, tmp_path):
    article_path, meta_path = write_inputs(tmp_path / "input-no-digest", digest=None)
    article = load_article(article_path, meta_path)

    assert article.digest, "meta 未给摘要时应从正文兜底"
    assert article.digest == derive_digest(article.html)

    publish_flow(logged_in, article, publish=False)
    assert mock_mp.drafts[0]["digest"] == article.digest


def test_draft_without_cover_still_saves(logged_in, mock_mp, tmp_path):
    article_path, meta_path = write_inputs(tmp_path / "input-no-cover", with_cover=False)
    article = load_article(article_path, meta_path)
    assert article.cover_path is None

    publish_flow(logged_in, article, publish=False)
    assert mock_mp.drafts[0]["cover"] == ""


def test_set_body_html_skips_title_editor(settings):
    """正文注入必须落在正文编辑器，不能灌进标题（标题也是 contenteditable）。"""
    from wechat_publisher.editor import Editor

    with open_browser(settings) as (_context, page):
        page.set_content(
            """
            <div class="title-editor__input">
              <div class="ProseMirror" contenteditable="true"
                   data-placeholder="请在这里输入标题"></div>
            </div>
            <div id="ueditor_0" class="mock-iframe">
              <div class="mock-iframe-body">
                <div class="rich_media_content">
                  <div class="ProseMirror" contenteditable="true"></div>
                </div>
              </div>
            </div>
            """
        )
        Editor(page, settings).set_body_html("<p>正文标记：函数是一等公民</p>")

        title_text = page.locator(".title-editor__input .ProseMirror").inner_text()
        body_text = page.locator("#ueditor_0 .ProseMirror").inner_text()
        assert "函数是一等公民" not in title_text, "标题不应被正文污染"
        assert "函数是一等公民" in body_text, "正文应注入正文编辑器"


def test_open_editor_falls_back_to_token_home(logged_in, mock_mp):
    """回归：直连编辑器首屏不可用时，兜底首页必须带 token，并能从「新的创作 → 文章」进入。

    真实后台无 token 的首页会渲染「请重新登录」，这里用 strict_home_token 复刻。
    """
    mock_mp.set_strict_home_token(True)
    mock_mp.set_editor_direct_broken(True)

    with open_browser(logged_in) as (context, page):
        token = auth.ensure_session(logged_in, context, page)
        editor = open_editor(logged_in, context, page, token)
        assert "token=MOCKTOKEN" in editor.page.url, "兜底首页与编辑器都应带上 token"
        assert (
            selectors.first_visible(editor.page, selectors.EDITOR_TITLE, per_timeout=2.0)
            is not None
        ), "兜底后应进入真正的编辑器"


def test_save_draft_failure_raises_with_screenshot(logged_in, mock_mp, inputs):
    article_path, meta_path = inputs
    article = load_article(article_path, meta_path)
    mock_mp.set_save_fail(True)

    with pytest.raises(EditorError) as excinfo:
        publish_flow(logged_in, article, publish=False)

    assert "保存草稿失败" in str(excinfo.value)
    assert excinfo.value.screenshot is not None and excinfo.value.screenshot.is_file()
    assert excinfo.value.exit_code == 4
    assert mock_mp.drafts == []
