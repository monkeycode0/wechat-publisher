# 公众号流水线（wechat-publisher）

一条链路：**Markdown →（md2wx 排版）内联样式 HTML →（Playwright）存草稿 / 发布**。

两边职责分开：

| 模块 | 职责 | 入口 |
| --- | --- | --- |
| `md2wx` | Markdown 转成公众号可用的内联样式 HTML（无 class、无外链 CSS/JS） | `python -m md2wx` / `wechat-publisher format` |
| `wechat_publisher` | 扫码登录、填标题/作者/摘要、注入正文、上传封面、存草稿/发布 | `python -m wechat_publisher` |

两步也可以一步走：`publish --markdown post.md --meta meta.json` 会先排版再走发布流程。

## 目录结构

```
wechat-publisher/
├── md2wx/                     # 排版模块
│   ├── converter.py           # Markdown -> 内联样式 HTML
│   ├── theme.py               # 主题加载 / 校验 / 深合并
│   ├── preview.py             # 预览页外壳 + 复制按钮
│   ├── cli.py / __main__.py   # 独立 CLI：python -m md2wx
│   └── themes/                # default.json（素白）/ night.json（夜航）
├── wechat_publisher/          # 发布模块
│   ├── cli.py                 # format / login / check / publish
│   ├── pipeline.py            # 编排：排版 → 登录态 → 编辑器 → 草稿/发布
│   ├── format.py              # 排版桥接（复用 md2wx）
│   ├── article.py             # article.html + meta.json 的读取与校验
│   ├── auth.py                # 二维码截图、扫码、storage state、过期检测
│   ├── editor.py              # 编辑器填充、正文注入、封面、保存/发表
│   ├── selectors.py           # 所有页面选择器集中管理
│   ├── browser.py / config.py / logs.py / errors.py
│   └── __main__.py            # python -m wechat_publisher
├── sample.md                  # 排版演示样例（覆盖全部支持元素）
├── images/demo-cover.png      # 样例配图
├── preview.html               # sample.md 生成的预览页（交付物）
├── examples/                  # 发布样例：article.html + meta.json + cover.png
├── tests/
│   ├── test_format_converter.py   # 排版：结构与样式
│   ├── test_format_theme.py       # 排版：主题
│   ├── test_format_cli.py         # 排版：python -m md2wx
│   ├── test_pipeline_markdown.py  # 流水线：format / publish --markdown
│   ├── test_login.py / test_session.py / test_auto_login.py
│   ├── test_editor.py / test_publish.py / test_config.py
│   ├── test_cli.py / test_article.py
│   ├── test_real_backend.py       # 真实后台只读检查（默认跳过）
│   ├── mock_mp_server.py + mock_site/   # 本地 mock 公众号后台
│   └── conftest.py / helpers.py
├── requirements.txt
├── pytest.ini
├── .env.example
└── .gitignore
```

## 安装

需要 Python 3.10+。

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 发布模块需要 Chromium：二选一
python -m playwright install chromium          # 用 playwright 自带浏览器
export WECHAT_BROWSER_PATH=/usr/bin/google-chrome   # 或复用本机 Chrome

cp .env.example .env                           # 按需修改登录态/截图/日志路径
```

`.env`、`.secrets/`、`artifacts/`、`logs/` 都在 `.gitignore` 里，登录态不会进版本库。

## 快速开始

```bash
# 1. 只排版：Markdown -> 正文 HTML 片段
python -m wechat_publisher format sample.md -o article.html

# 2. 扫码登录（二维码截图到指定路径），成功后保存登录态
python -m wechat_publisher login --qr-path artifacts/login_qr.png

# 3. 一步到位：排版 + 存草稿（默认不发布）
python -m wechat_publisher publish --markdown sample.md --meta examples/meta.json

# 4. 真正发布：必须显式加 --publish
python -m wechat_publisher publish --markdown sample.md --meta examples/meta.json --publish
```

## 排版

### 统一入口：`format`

```bash
python -m wechat_publisher format sample.md -o article.html            # 正文片段（默认）
python -m wechat_publisher format sample.md -o preview.html --preview  # 带复制按钮的预览页
python -m wechat_publisher format sample.md -o out.html --theme night  # 换主题
python -m wechat_publisher format sample.md --title 自定义标题 --preview
```

- 默认输出**正文片段**（根节点 `<section>`），给发布流程用；
- `--preview` 输出完整预览页，右上角「复制到公众号」复制的是正文 HTML；
- 主题可以是内置名（`default` / `night`）或自定义 JSON 路径。

### 独立入口：`python -m md2wx`

排版模块保留自己的 CLI，参数与测试完全不变：

```bash
python -m md2wx sample.md                          # 默认生成 sample.html（预览页）
python -m md2wx sample.md -o - --mode article      # 输出正文片段到标准输出
python -m md2wx --list-themes
python -m md2wx sample.md --no-highlight --no-caption
```

### 主题

主题是纯 JSON（`md2wx/themes/*.json`）：`page` 控制预览页配色，`container` 控制正文根节点，
`elements` 是「标签名 → CSS 声明」，另有 `code_block` / `image` / `footnote` 三组结构样式。
复制 `default.json` 改颜色即可新增主题；外部主题以 `default` 为基底深合并，只写要覆盖的部分：

```bash
python -m md2wx sample.md -o preview.html --theme ./my-theme.json
```

## 发布

### 输入约定

- `article.html`：已排版好的内联样式 HTML（可用 `format` 生成）；
- `meta.json`：标题、作者、摘要、封面，始终由它决定，与 Markdown 内容无关。

```json
{
  "title": "标题（必填，≤64 字）",
  "author": "作者（选填）",
  "digest": "摘要（选填，≤120 字；不填则从正文取前 120 字）",
  "cover_path": "cover.png（选填，相对 meta.json 所在目录或绝对路径）",
  "source_url": "原文链接（选填，当前只记录不自动填写）"
}
```

```bash
# 已有 HTML
python -m wechat_publisher publish --article article.html --meta meta.json

# 直接从 Markdown 开始（先排版再发布）
python -m wechat_publisher publish --markdown post.md --meta meta.json --theme default
```

`--article` 与 `--markdown` 互斥且必填其一。发布流程：确认登录态 → 打开编辑器（直连 `cgi-bin/appmsg`，失败则从首页「图文消息」进入）→ 填标题/作者/摘要 → 注入正文 → 上传封面 → 存草稿或发表。

登录态缺失或过期时，默认直接失败退出（退出码 3）；加 `--auto-login` 则当场重新扫码再继续，二维码截图路径由 `--qr-path` 指定。

### 配置

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `WECHAT_MP_BASE_URL` | `https://mp.weixin.qq.com` | 后台地址（mock 测试时指向本地） |
| `WECHAT_STORAGE_STATE` | `.secrets/storage_state.json` | 登录态（cookie/localStorage）路径 |
| `WECHAT_QR_PATH` | `artifacts/login_qr.png` | 登录二维码截图路径 |
| `WECHAT_SCREENSHOT_DIR` | `artifacts` | 失败截图目录 |
| `WECHAT_LOG_DIR` | `logs` | 日志目录（不输出 cookie/token） |
| `WECHAT_HEADLESS` | `false` | 是否无头运行 |
| `WECHAT_BROWSER_PATH` | 空 | 自定义 Chrome/Chromium 可执行文件 |
| `WECHAT_LOGIN_TIMEOUT` | `240` | 等待扫码的秒数 |
| `WECHAT_ACTION_TIMEOUT` | `30` | 单步操作超时 |

命令行参数（`--base-url`、`--storage-state`、`--qr-path`、`--browser-path` 等）优先于环境变量。

### 退出码

| 码 | 含义 |
| --- | --- |
| 0 | 成功 |
| 2 | 配置/输入不合法（Markdown、主题、meta.json、article.html、封面） |
| 3 | 登录态缺失或过期，需要扫码 |
| 4 | 编辑器阶段失败（选择器失效、草稿未保存成功） |
| 5 | 发布失败（平台拒绝、需要人工确认/风控） |

失败时自动截图到 `artifacts/`，日志写到 `logs/publisher-YYYYMMDD.log`。

## 图片约定

排版阶段为了让预览页能直接显示本地图片，会保留原始 `src` 并附加绝对路径：

```html
<img src="images/demo-cover.png"
     data-local-src="/abs/path/images/demo-cover.png"
     alt="示意图" style="max-width: 100%; ..." />
```

公众号只接受素材库 / CDN 地址，本地路径不会被上传。因此：

- `publish` 在注入正文前会移除 `data-local-src`（避免把本机绝对路径带进编辑器），并打印告警：
  `正文包含 N 张本地图片……发布前需人工替换为素材库地址`；
- 图片替换需要人工（或后续接入素材库上传）：在后台正文里逐张重新上传，或在 `format` 之后自行把 `src` 换成 CDN 地址。

## 测试

```bash
pytest tests -v
```

- **排版**（34 个）：无 class/外链、根容器与各级样式、表格列对齐、代码高亮与转义、脚注纯文本化、
  图片路径与图注、输出确定性、预览页复制入口、`sample.md` 全量转换、`python -m md2wx` 各模式与退出码；
- **发布**（51 个）：跑在本地 mock 后台（`tests/mock_mp_server.py`），覆盖二维码截图、storage state 保存与复用、
  扫码超时、登录态过期、`--auto-login` 自动重新扫码、首页必须带 token 的重定向回归、直连编辑器失败后
  「新的创作 → 文章」兜底、标题/正文 contenteditable 选择器、字段填充、正文注入、封面上传、草稿保存失败、
  `--publish` 发布成功/失败、CLI 退出码、输入校验边界（摘要截断、超长标题、source_url）、配置解析优先级；
- **流水线**（7 个）：`format` 正文/预览/自定义标题/未知主题、`publish --markdown` 存草稿（标题等仍来自 meta.json）、
  Markdown 缺失、`--article`/`--markdown` 互斥校验。

真实后台测试默认跳过，只做只读检查（不会发布）：

```bash
python -m wechat_publisher login
WECHAT_REAL_TEST=1 pytest tests/test_real_backend.py -v
```

## 选择器维护

发布侧所有选择器都在 `wechat_publisher/selectors.py`，每个元素是按优先级排列的候选列表，
命中第一个可见（file input 用「已挂载」）即用。页面改版时看失败截图，只改这个文件，再跑 `pytest tests -q`。

## 真实环境待验证项

1. **登录二维码选择器**与扫码后的「确认登录」步骤；
2. **登录态有效期**，过期时是弹窗（「登录超时/重新登录」）还是跳转登录页；
3. **直连编辑器地址**（`cgi-bin/appmsg?...isNew=1`）是否可用，首页「图文消息」兜底是否新开标签页；
4. **正文注入**：UEditor（`#ueditor_0`）是否接受 `innerHTML` 注入并同步保存（否则需改 `setContent`）；
5. **封面**：入口/文件输入/裁剪确认弹窗流程（当前为「直写 file input → 点入口触发选择器」兜底）；
6. **保存/发表反馈**：toast 文案、发表确认弹窗、是否触发手机验证；
7. **图片**：正文本地图片仍需人工上传素材库（未实现自动上传）；
8. **风控**：频繁操作、异地登录的拦截形式（只做报错 + 截图，不做绕过）。

## 安全与边界

- 不保存账号密码：登录只走扫码，`storage_state` 只含 cookie/localStorage。
- 不绕过验证码与平台安全验证；遇到风控直接失败退出并留截图。
- 默认只存草稿，发布必须显式 `--publish`；不实现批量群发。
- 排版阶段会移除 `script` / `style` / `iframe` / `object` / `embed`，只保留展示所需属性。
- 已知限制：公众号过滤外链 `<a>`、脚注只有编号无跳转、表格建议不超过 4 列、预览页宽度 420px 仅为近似值。
