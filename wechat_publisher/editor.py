"""编辑器自动化：新建图文、填写元信息、注入正文、上传封面、保存草稿/发表。"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from playwright.sync_api import BrowserContext, Error as PWError, Page
from playwright.sync_api import TimeoutError as PWTimeoutError

from . import selectors
from .article import Article
from .auth import expired_hint_visible, qr_visible
from .browser import capture_screenshot
from .config import Settings
from .errors import ConfigError, EditorError, PublishError, SessionExpiredError

logger = logging.getLogger(__name__)

_FRAME_BODY_JS = """(html) => {
    const body = document.body;
    body.innerHTML = html;
    body.dispatchEvent(new Event('input', { bubbles: true }));
    body.dispatchEvent(new Event('change', { bubbles: true }));
}"""

_ELEMENT_BODY_JS = """(el, html) => {
    el.innerHTML = html;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
}"""


def _require(
    page: Page,
    settings: Settings,
    candidates: tuple[str, ...],
    label: str,
    *,
    per_timeout: float = 4.0,
    step: str = "editor-missing-element",
):
    locator = selectors.first_visible(page, candidates, per_timeout=per_timeout)
    if locator is None:
        shot = capture_screenshot(page, settings, step)
        raise EditorError(
            f"未找到{label}，选择器可能已失效（首个候选：{candidates[0]}），"
            "请对照截图更新 wechat_publisher/selectors.py",
            screenshot=shot,
        )
    return locator


class Editor:
    """对图文编辑页的薄封装，所有选择器都来自 selectors.py。"""

    def __init__(self, page: Page, settings: Settings) -> None:
        self.page = page
        self.settings = settings

    # ---- 元信息 ----
    def fill_meta(self, article: Article) -> None:
        title_input = _require(self.page, self.settings, selectors.EDITOR_TITLE, "标题输入框")
        title_input.fill(article.title)
        logger.info("已填写标题：%s", article.title)

        if article.author:
            author_input = _require(
                self.page, self.settings, selectors.EDITOR_AUTHOR, "作者输入框"
            )
            author_input.fill(article.author)
            logger.info("已填写作者：%s", article.author)

        if article.digest:
            digest_input = _require(
                self.page, self.settings, selectors.EDITOR_DIGEST, "摘要输入框"
            )
            digest_input.fill(article.digest)
            logger.info("已填写摘要（%d 字）", len(article.digest))

    # ---- 正文 ----
    def _editor_frame(self, timeout: float = 15.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for selector in selectors.EDITOR_BODY_IFRAME:
                try:
                    handle = self.page.query_selector(selector)
                except PWError:
                    handle = None
                if handle is not None:
                    frame = handle.content_frame()
                    if frame is not None:
                        return frame
                    # 新版编辑器用 div#ueditor_0 模拟 iframe，直接交给 contenteditable 兜底
                    if handle.evaluate("(el) => el.tagName !== 'IFRAME'"):
                        return None
            for frame in self.page.frames:
                name_or_url = f"{frame.name} {frame.url}"
                if "ueditor" in name_or_url.lower():
                    return frame
            self.page.wait_for_timeout(300)
        return None

    def set_body_html(self, html: str) -> None:
        frame = self._editor_frame()
        if frame is not None:
            frame.evaluate(_FRAME_BODY_JS, html)
            logger.info("正文已注入编辑器 iframe（%d 字符）", len(html))
            return

        fallback = selectors.first_visible(
            self.page, selectors.EDITOR_BODY_FALLBACK, per_timeout=3.0
        )
        if fallback is None:
            shot = capture_screenshot(self.page, self.settings, "editor-body")
            raise EditorError(
                "找不到正文编辑区（UEditor iframe 与 contenteditable 均未命中），"
                "请检查截图并更新选择器",
                screenshot=shot,
            )
        fallback.evaluate(_ELEMENT_BODY_JS, html)
        injected = fallback.evaluate("(el) => (el.innerText || '').trim().length")
        if not injected:
            # ProseMirror 等富文本可能忽略直接写 innerHTML，宁可失败也不要存空正文
            shot = capture_screenshot(self.page, self.settings, "editor-body-empty")
            raise EditorError(
                "正文注入后编辑器内容为空（富文本可能未同步 innerHTML），"
                "请检查截图；必要时改用剪贴板 / setContent 方式注入",
                screenshot=shot,
            )
        logger.info("正文已注入 contenteditable 区域（%d 字符）", len(html))

    # ---- 封面 ----
    def upload_cover(self, image_path: Path) -> None:
        image_path = Path(image_path)
        if not image_path.is_file():
            raise ConfigError(f"封面文件不存在：{image_path}")

        uploaded = False
        # 优先直接写入 file input：隐藏的 input 不会弹系统文件选择器，最快也最稳
        file_input = selectors.first_attached(
            self.page, selectors.COVER_FILE_INPUT, per_timeout=1.0
        )
        if file_input is not None:
            file_input.set_input_files(str(image_path))
            uploaded = True
            logger.debug("已直接写入封面文件输入框")

        if not uploaded:
            trigger = _require(
                self.page,
                self.settings,
                selectors.COVER_TRIGGER,
                "封面上传入口",
                step="cover-trigger",
            )
            try:
                with self.page.expect_file_chooser(timeout=5000) as chooser_info:
                    trigger.click()
                chooser_info.value.set_files(str(image_path))
                uploaded = True
            except PWTimeoutError:
                logger.debug("点击封面入口后没有出现文件选择器，尝试「上传图片」入口")

        if not uploaded:
            entry = selectors.first_visible(
                self.page, selectors.COVER_UPLOAD_ENTRY, per_timeout=2.0
            )
            if entry is not None:
                try:
                    with self.page.expect_file_chooser(timeout=5000) as chooser_info:
                        entry.click()
                    chooser_info.value.set_files(str(image_path))
                    uploaded = True
                except PWTimeoutError:
                    pass

        if not uploaded:
            shot = capture_screenshot(self.page, self.settings, "cover-upload")
            raise EditorError(
                "找不到可用的封面上传控件（file input 与文件选择器都未命中）",
                screenshot=shot,
            )

        confirm = selectors.wait_any_visible(self.page, selectors.COVER_CONFIRM, timeout=2.0)
        if confirm is not None:
            try:
                confirm.click()
            except PWError as exc:
                logger.warning("点击封面确认按钮失败（可能已自动完成）：%s", exc)
        logger.info("封面已上传：%s", image_path.name)

    # ---- 保存 / 发表 ----
    def save_draft(self) -> None:
        button = _require(
            self.page, self.settings, selectors.SAVE_DRAFT_BUTTON, "「保存为草稿」按钮"
        )
        button.click()
        toast = selectors.wait_any_visible(
            self.page, selectors.SAVE_SUCCESS, timeout=max(15.0, self.settings.action_timeout)
        )
        if toast is None:
            shot = capture_screenshot(self.page, self.settings, "save-draft")
            raise EditorError(
                "点击保存草稿后没有出现成功提示（可能被平台校验拦截，例如标题重复、正文为空）",
                screenshot=shot,
            )

        text = (toast.inner_text() or "").strip()
        if "失败" in text or "错误" in text:
            shot = capture_screenshot(self.page, self.settings, "save-draft-failed")
            raise EditorError(f"保存草稿失败：{text}", screenshot=shot)
        logger.info("草稿已保存")

    def publish(self) -> None:
        button = _require(
            self.page, self.settings, selectors.PUBLISH_BUTTON, "「发表」按钮", step="publish-button"
        )
        button.click()

        confirm = selectors.wait_any_visible(
            self.page, selectors.PUBLISH_CONFIRM, timeout=6.0
        )
        if confirm is not None:
            try:
                confirm.click()
            except PWError as exc:
                logger.warning("点击发表确认框失败：%s", exc)

        outcome = selectors.wait_any_visible(
            self.page,
            selectors.PUBLISH_SUCCESS + selectors.PUBLISH_FAILURE,
            timeout=max(20.0, self.settings.action_timeout),
        )
        if outcome is None:
            shot = capture_screenshot(self.page, self.settings, "publish-unknown")
            raise PublishError(
                "点击发表后没有捕获到成功或失败提示：可能需要人工确认（手机验证/风控校验），"
                "请查看截图与后台草稿箱确认状态",
                screenshot=shot,
            )

        text = (outcome.inner_text() or "").strip()
        if any(keyword in text for keyword in ("失败", "错误", "异常", "频繁")):
            shot = capture_screenshot(self.page, self.settings, "publish-failed")
            raise PublishError(f"发布失败：{text or '平台返回失败提示'}", screenshot=shot)
        logger.info("已发表：%s", text or "发表成功")


def _home_url_with_token(settings: Settings, token: str | None) -> str:
    """首页必须带 token，否则真实后台会渲染「请重新登录」。"""
    return f"{settings.home_url}&token={token}" if token else settings.home_url


def _open_via_home(
    settings: Settings, context: BrowserContext, page: Page, token: str | None = None
) -> Page:
    """直连编辑器地址失败时，退化为首页「新的创作 → 文章」新建。"""
    page.goto(_home_url_with_token(settings, token), wait_until="domcontentloaded")
    link = selectors.first_visible(page, selectors.NEW_ARTICLE_ENTRY, per_timeout=4.0)
    if link is None:
        trigger = selectors.first_visible(page, selectors.NEW_CREATE_TRIGGER, per_timeout=3.0)
        if trigger is not None:
            trigger.click()
            page.wait_for_timeout(500)
        link = selectors.first_visible(page, selectors.NEW_ARTICLE_ENTRY, per_timeout=5.0)
    if link is None:
        shot = capture_screenshot(page, settings, "editor-entry")
        raise EditorError("在首页找不到「文章 / 图文消息」入口", screenshot=shot)

    try:
        with context.expect_page(timeout=8000) as new_page_info:
            link.click()
        editor_page = new_page_info.value
    except PWTimeoutError:
        editor_page = page  # 同页打开
    editor_page.wait_for_load_state("domcontentloaded")
    return editor_page


def open_editor(
    settings: Settings, context: BrowserContext, page: Page, token: str | None
) -> Editor:
    page.goto(settings.editor_url(token), wait_until="domcontentloaded")

    # 真实编辑器首屏渲染较慢，等待放宽到 15s；多个候选共享这一个总时限，
    # 避免逐个候选累计等待。
    if selectors.wait_any_visible(page, selectors.EDITOR_TITLE, timeout=15.0) is not None:
        return Editor(page, settings)

    if expired_hint_visible(page) or qr_visible(page, per_timeout=1.0):
        shot = capture_screenshot(page, settings, "editor-session-expired")
        raise SessionExpiredError(
            "打开编辑器时登录态已失效，请重新扫码：python -m wechat_publisher login",
            screenshot=shot,
        )

    logger.info("直连编辑器地址未就绪，改为从首页「新的创作」进入")
    editor_page = _open_via_home(settings, context, page, token)
    if selectors.wait_any_visible(editor_page, selectors.EDITOR_TITLE, timeout=15.0) is None:
        shot = capture_screenshot(editor_page, settings, "editor-open")
        raise EditorError(
            "编辑器没有出现标题输入框：可能是登录态、页面改版或网络问题，请查看截图",
            screenshot=shot,
        )
    return Editor(editor_page, settings)
