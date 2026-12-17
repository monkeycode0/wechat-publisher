# 从 Markdown 到公众号：一套可维护的排版流水线

> 写作只负责内容，排版交给模板。这篇文章本身，就是用下面这套命令排出来的。

公众号后台的编辑器有两个硬约束：**不加载外链样式表**，也会把 `class` 和 `<style>` 清掉。因此所有样式都必须写进 `style` 属性，而且要在粘贴之前就写死。

## 为什么需要转换器

手写内联样式不是不行，只是每改一次主题就要全篇返工。把「结构」和「样式」拆开之后，流程变成三件事：

1. 用 Markdown 写正文，专心处理内容；
2. 转换器把 HTML 标签映射到主题里的 CSS 声明；
    - 标签级样式来自主题的 `elements`；
    - 代码高亮由 Pygments 生成内联 token 样式；
3. 粘贴进编辑器，只做最后的人工检查。

![Markdown 转换流程示意](images/demo-cover.png)

## 一条命令完成转换

安装依赖后，在项目根目录执行：

```bash
python -m md2wx sample.md -o preview.html --theme default
```

命令会读入 Markdown，输出一个可以双击打开的 `preview.html`。页面右上角的「复制到公众号」按钮，复制的是**正文 HTML**，不含预览页的头部和按钮。

### 主题只是一份 JSON

主题文件长这样，改颜色不需要动 Python：

```json
{
  "name": "default",
  "pygments_style": "friendly",
  "elements": {
    "h2": {
      "border-left": "4px solid #c0392b",
      "padding-left": "10px"
    }
  }
}
```

转换器只认 `elements` 里的「标签 → CSS 声明」，所以新增主题就是复制一份 JSON 再改值。

## 支持的元素

| 元素 | Markdown 写法 | 输出处理 |
| --- | --- | :---: |
| 标题 | 井号开头 | 左侧 4px 强调色竖线 |
| 引用 | 大于号开头 | 浅灰底 + 左侧细线 |
| 列表 | 短横线或数字 | 自定义行距与缩进 |
| 表格 | 竖线分隔 | 全边框、表头浅灰 |
| 代码块 | 三个反引号 | Pygments 内联高亮 |
| 行内代码 | 单个反引号 | 强调色 + 浅底 |
| 图片 | 感叹号加方括号 | alt 自动变图注 |
| 分割线 | 三个短横线 | 虚线 |

> 表格单元格里如果需要竖线，必须用反斜杠转义，这是 Markdown 语法本身的限制。

## 代码高亮是怎么做的

Pygments 默认输出 `class`，而公众号会丢弃它。这里用 `noclasses=True` 让每种 token 直接带上 `style`：

```python
from pygments import highlight
from pygments.formatters import HtmlFormatter

formatter = HtmlFormatter(noclasses=True, nowrap=True, style="friendly")
inner = highlight(code, lexer, formatter)
```

长代码在手机上不会横向截断，`pre` 使用 `pre-wrap` 自动换行：

```text
$ python -m md2wx sample.md --theme night
已生成 sample.html（38,412 字符，主题 night，模式 preview）
```

## 发布端还要做什么

转换器只负责排版，不碰账号。图片需要发布端自己上传：

- `src` 保留 Markdown 里的相对路径，方便本地预览；
- `data-local-src` 是解析后的本地绝对路径，发布端按它读文件、上传素材库；
- 上传完成后，把 `src` 换成微信返回的图片地址。

---

## 已知限制

- 外链在公众号正文里会被降级为纯文本，只有公众号文章链接可以保留；
- 脚注的锚点跳转在公众号里无效，所以输出把角标改成纯文本 `[1]`；
- 复杂 HTML、折叠面板、脚本不会生效，公众号会直接过滤；
- 表格列数太多时，手机上仍然显得拥挤，建议控制在 4 列以内。

这套流程的目标不是「一键发布」，而是把重复劳动压到一条命令，剩下的判断留给人[^1]。

[^1]: 比如封面图选哪张、开头要不要加一句钩子，这些暂时不打算交给脚本。
