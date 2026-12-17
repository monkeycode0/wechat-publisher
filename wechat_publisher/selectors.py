"""选择器集中管理：每个元素给多个候选，按顺序取第一个可见的。

页面改版时只改这里。候选顺序：先语义稳定/优先级高的选择器，再退到文本匹配。
"""

from __future__ import annotations

import time

from playwright.sync_api import Error as PWError
from playwright.sync_api import Locator, Page
from playwright.sync_api import TimeoutError as PWTimeoutError

# ---- 登录 ----
LOGIN_QR: tuple[str, ...] = (
    "img.login__type__container__scan__qrcode",
    "img[src*='scanloginqrcode']",
    "#js_qrcode img",
    ".login__type__container__scan img",
    "img[alt*='二维码']",
)
# 结构性提示：只在登录页出现，任何页面命中都说明登录态不可用。
LOGIN_EXPIRED_TIP: tuple[str, ...] = ("#js_login_tips",)
# 文本提示：实例页（如无 token 的 /cgi-bin/home）也可能出现「请重新登录」，
# 因此只在登录页路径下判定，避免误报。
LOGIN_EXPIRED_TEXT: tuple[str, ...] = (
    "text=登录超时",
    "text=登录已过期",
    "text=请重新登录",
)
LOGIN_HOME_MARK: tuple[str, ...] = (
    "#js_main",
    ".weui-desktop-account",
    "text=新的创作",
    "text=图文消息",
)

# ---- 编辑器 ----
# 真实新版编辑器：标题是 contenteditable 的 ProseMirror（#title 只是隐藏 textarea），
# 因此优先用「标题 placeholder」定位，文本占位符作为兜底，不依赖 #title。
EDITOR_TITLE: tuple[str, ...] = (
    "div[contenteditable='true'][data-placeholder*='标题']",
    "[contenteditable='true'][data-placeholder*='标题']",
    "text=请在这里输入标题",
    "#title",
    "textarea[placeholder*='标题']",
    "input[placeholder*='标题']",
)
EDITOR_AUTHOR: tuple[str, ...] = (
    "#author",
    "input[placeholder*='作者']",
)
EDITOR_DIGEST: tuple[str, ...] = (
    "#digest",
    "textarea[placeholder*='摘要']",
)
# UEditor 正文 iframe：微信后台沿用 ueditor
EDITOR_BODY_IFRAME: tuple[str, ...] = (
    "#ueditor_0",
    "iframe[name='ueditor_0']",
    "iframe[src*='ueditor']",
    "iframe[class*='ueditor']",
)
EDITOR_BODY_FALLBACK: tuple[str, ...] = (
    # 新版编辑器用 div#ueditor_0 模拟 iframe，正文是里面的 ProseMirror
    "#ueditor_0 [contenteditable='true']",
    ".mock-iframe-body [contenteditable='true']",
    ".rich_media_content [contenteditable='true']",
    "text=从这里开始写正文",
    # 正文编辑器没有 data-placeholder，标题编辑器有，用这个区分，避免把正文灌进标题
    "div[contenteditable='true']:not([data-placeholder])",
    ".edui-body-container",
)

# ---- 封面 ----
COVER_TRIGGER: tuple[str, ...] = (
    "#js_cover_area",
    ".js_cover_trigger",
    "text=选择封面",
    "text=上传封面",
)
COVER_FILE_INPUT: tuple[str, ...] = (
    "#js_cover_area input[type='file']",
    ".weui-desktop-upload input[type='file']",
    "input[type='file'][accept*='image']",
    "input[type='file']",
)
COVER_CONFIRM: tuple[str, ...] = (
    ".weui-desktop-dialog button:has-text('确定')",
    ".weui-desktop-dialog button:has-text('完成')",
    "#js_cover_dialog button:has-text('确定')",
)
COVER_UPLOAD_ENTRY: tuple[str, ...] = (
    "text=上传图片",
    "text=添加图片",
    "text=从本地添加",
)

# ---- 首页入口（直连编辑器失败时兜底） ----
# 真实后台首页是「新的创作」区块 + 「文章」卡片（旧版文案为「图文消息」）
NEW_CREATE_TRIGGER: tuple[str, ...] = (
    "text=新的创作",
    "text=新建",
)
# 兜底入口：优先精确匹配「文章」卡片，再退到旧版「图文消息」。
# text="文章" 用精确匹配，避免命中「文章设置」「历史版本」等含「文章」的节点。
NEW_ARTICLE_ENTRY: tuple[str, ...] = (
    "text=\"文章\"",
    "a[href*='appmsg_edit']",
    "text=图文消息",
)

# ---- 保存草稿 ----
SAVE_DRAFT_BUTTON: tuple[str, ...] = (
    "#js_save",
    "button:has-text('保存为草稿')",
    "button:has-text('保存草稿')",
    "text=保存为草稿",
)
SAVE_SUCCESS: tuple[str, ...] = (
    "text=保存成功",
    "text=已保存",
    ".weui-desktop-toast",
)

# ---- 发表 ----
PUBLISH_BUTTON: tuple[str, ...] = (
    "#js_send",
    "button:has-text('发表')",
    "text=发表",
)
PUBLISH_CONFIRM: tuple[str, ...] = (
    ".weui-desktop-dialog button:has-text('发表')",
    "#js_publish_confirm button:has-text('确定')",
    ".weui-desktop-dialog button:has-text('确定')",
)
PUBLISH_SUCCESS: tuple[str, ...] = (
    "text=发表成功",
    "text=已发表",
)
PUBLISH_FAILURE: tuple[str, ...] = (
    "text=发表失败",
    "text=群发失败",
    "text=操作过于频繁",
)


def first_visible(
    page: Page, candidates: tuple[str, ...], *, per_timeout: float = 1.5
) -> Locator | None:
    """按顺序尝试候选选择器，返回第一个可见的元素；全部落空返回 None。"""
    for selector in candidates:
        try:
            locator = page.locator(selector).first
            locator.wait_for(state="visible", timeout=per_timeout * 1000)
            return locator
        except (PWTimeoutError, PWError):
            continue
    return None


def any_visible(
    page: Page, candidates: tuple[str, ...], *, per_timeout: float = 0.8
) -> bool:
    return first_visible(page, candidates, per_timeout=per_timeout) is not None


def first_attached(
    page: Page, candidates: tuple[str, ...], *, per_timeout: float = 1.0
) -> Locator | None:
    """返回第一个存在于 DOM 的元素（不要求可见，用于隐藏的 file input）。"""
    for selector in candidates:
        try:
            locator = page.locator(selector).first
            locator.wait_for(state="attached", timeout=per_timeout * 1000)
            return locator
        except (PWTimeoutError, PWError):
            continue
    return None


def visible_now(page: Page, candidates: tuple[str, ...]) -> bool:
    """不等待，立刻判断候选里是否有可见元素（用于 URL 已能说明问题的快速判定）。"""
    for selector in candidates:
        try:
            if page.locator(selector).first.is_visible():
                return True
        except PWError:
            continue
    return False


def wait_any_visible(
    page: Page,
    candidates: tuple[str, ...],
    *,
    timeout: float = 15.0,
    poll: float = 0.3,
) -> Locator | None:
    """在总时限内轮询多个候选，命中可见元素即返回（候选间共享超时）。"""
    deadline = time.monotonic() + timeout
    while True:
        for selector in candidates:
            try:
                locator = page.locator(selector).first
                if locator.is_visible():
                    return locator
            except PWError:
                continue
        if time.monotonic() >= deadline:
            return None
        page.wait_for_timeout(poll * 1000)
