"""生成预览页：把转换后的正文放进一个手机宽度的白色卡片里，并提供
「复制到公众号」按钮（复制的是正文 HTML，不含预览页外壳）。
"""

from __future__ import annotations

import html as html_lib

from .theme import Theme

_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>__TITLE__ · 公众号预览</title>
<style>
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    background: __PAGE_BG__;
    color: __PAGE_TEXT__;
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  .bar {
    position: sticky; top: 0; z-index: 10;
    display: flex; align-items: center; justify-content: space-between; gap: 16px;
    padding: 12px 22px;
    background: __BAR_BG__;
    border-bottom: 1px solid rgba(127, 127, 127, .18);
    backdrop-filter: blur(10px);
  }
  .bar-title { font-size: 14px; font-weight: 600; margin: 0 0 2px; }
  .bar-meta { font-size: 12px; color: __PAGE_MUTED__; }
  .actions { display: flex; align-items: center; gap: 10px; }
  button {
    font: inherit; font-size: 13px; line-height: 1;
    padding: 9px 16px; border-radius: 6px; border: 1px solid transparent;
    cursor: pointer; transition: opacity .15s ease;
  }
  button:hover { opacity: .88; }
  button:active { opacity: .72; }
  #btn-copy { background: __ACCENT__; color: __ACCENT_TEXT__; font-weight: 600; }
  #btn-theme { background: transparent; color: __PAGE_TEXT__; border-color: rgba(127, 127, 127, .35); }
  .stage { display: flex; justify-content: center; padding: 28px 16px 20px; }
  .phone {
    width: 420px; max-width: 100%;
    background: __CARD_BG__;
    border-radius: 14px;
    box-shadow: 0 14px 44px rgba(15, 20, 30, .14);
    overflow: hidden;
  }
  .phone-head {
    display: flex; justify-content: space-between;
    padding: 10px 18px;
    font-size: 12px; color: __PAGE_MUTED__;
    border-bottom: 1px solid rgba(127, 127, 127, .18);
  }
  #wx-article { padding: 22px 20px 28px; }
  .tip {
    max-width: 720px; margin: 0 auto; padding: 0 20px 56px;
    font-size: 12px; line-height: 1.9; color: __PAGE_MUTED__; text-align: center;
  }
  .tip code {
    font-family: SFMono-Regular, Consolas, Menlo, monospace;
    background: rgba(127, 127, 127, .14); padding: 1px 5px; border-radius: 3px;
  }
  .toast {
    position: fixed; left: 50%; bottom: 32px; transform: translate(-50%, 12px);
    padding: 10px 18px; border-radius: 8px;
    background: rgba(24, 28, 36, .92); color: #fff;
    font-size: 13px; opacity: 0; pointer-events: none;
    transition: opacity .2s ease, transform .2s ease;
  }
  .toast.show { opacity: 1; transform: translate(-50%, 0); }
  @media (max-width: 560px) {
    .bar { flex-wrap: wrap; padding: 10px 14px; }
    .stage { padding: 14px 8px 12px; }
    .phone { border-radius: 10px; }
    #wx-article { padding: 18px 16px 24px; }
  }
</style>
</head>
<body>
  <header class="bar">
    <div>
      <p class="bar-title">公众号预览</p>
      <div class="bar-meta">主题 __THEME_LABEL__ · 内容宽度 420px</div>
    </div>
    <div class="actions">
      <button id="btn-copy" type="button">复制到公众号</button>
    </div>
  </header>

  <main class="stage">
    <div class="phone">
      <div class="phone-head"><span>星河尘火</span><span>图文预览</span></div>
      <article id="wx-article">__ARTICLE__</article>
    </div>
  </main>

  <p class="tip">
    点「复制到公众号」后，在公众号图文编辑器正文区粘贴（Ctrl/Cmd + V）。<br />
    粘贴时会带入内联样式；图片仍是本地路径，需按 README 的约定先上传到素材库再替换。<br />
    预览宽度为手机近似值，最终效果以公众号编辑器为准。
  </p>

  <div class="toast" id="toast"></div>

<script>
(function () {
  var article = document.getElementById('wx-article');
  var toastEl = document.getElementById('toast');
  var timer = null;

  function toast(message) {
    toastEl.textContent = message;
    toastEl.classList.add('show');
    clearTimeout(timer);
    timer = setTimeout(function () { toastEl.classList.remove('show'); }, 2200);
  }

  function legacyCopy() {
    var range = document.createRange();
    range.selectNodeContents(article);
    var selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
    selection.removeAllRanges();
    return ok;
  }

  document.getElementById('btn-copy').addEventListener('click', function () {
    var html = article.innerHTML;
    var text = article.innerText;
    if (navigator.clipboard && window.ClipboardItem) {
      var item = new ClipboardItem({
        'text/html': new Blob([html], { type: 'text/html' }),
        'text/plain': new Blob([text], { type: 'text/plain' })
      });
      navigator.clipboard.write([item]).then(function () {
        toast('已复制，去公众号编辑器粘贴吧');
      }).catch(function () {
        toast(legacyCopy() ? '已复制（兼容模式）' : '复制失败，请手动全选复制');
      });
    } else {
      toast(legacyCopy() ? '已复制（兼容模式）' : '复制失败，请手动全选复制');
    }
  });
})();
</script>
</body>
</html>
"""

_TRANSPARENT_BAR = "rgba(255, 255, 255, .86)"


def render_preview(article_html: str, theme: Theme, title: str) -> str:
    """把正文包进一个独立的预览页，返回完整 HTML 文本。"""
    page = theme.page
    card = page.get("card", "#ffffff")
    if theme.name == "night":
        bar_bg = "rgba(18, 20, 26, .86)"
    else:
        bar_bg = _TRANSPARENT_BAR

    replacements = {
        "__TITLE__": html_lib.escape(title or "未命名文章"),
        "__THEME_LABEL__": html_lib.escape(theme.label or theme.name),
        "__ARTICLE__": article_html,
        "__PAGE_BG__": page.get("background", "#eceff3"),
        "__PAGE_TEXT__": page.get("text", "#3f3f3f"),
        "__PAGE_MUTED__": page.get("muted", "#8a8f98"),
        "__CARD_BG__": card,
        "__ACCENT__": page.get("accent", "#c0392b"),
        "__ACCENT_TEXT__": page.get("accent_text", "#ffffff"),
        "__BAR_BG__": bar_bg,
    }
    output = _TEMPLATE
    for token, value in replacements.items():
        output = output.replace(token, value)
    return output
