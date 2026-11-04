# 命令参考

入口：`python wechat_summary.py <子命令>`，等价于 `python -m wechat_summary <子命令>`。所有子命令都支持 `--config PATH` 和 `--json`。

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 成功 |
| 2 | 部分成功（如 PNG 缺浏览器被跳过） |
| 1 | 失败；`--json` 时输出 `{"ok": false, "error": {"code", "message", "hint", "details"}}` |

## 子命令

| 命令 | 作用 | 主要参数 |
|---|---|---|
| `install` | 预检环境并把技能链接到 Agent 技能目录（codex：`~/.agents/skills`；claude：`~/.claude/skills`；with：`~/.bg-agent/config-with-app/skills`）。一句话安装用仓库根目录的 `install.ps1`，它拉取代码后调用本命令 | `--agent codex|claude|with|all|auto` `--force` |
| `setup` | 一键接入：装外部工具、找微信数据、取钥（需 `--extract-key`）、解密、写配置、体检；同时写入用户偏好并返回 `onboarding` 进度。`needs_user` 时退出码 2 | `--extract-key` `--key-wait` `--me-name` `--me-id` `--wechat-data` `--tool-dir` `--skip-decrypt` `--status` |
| `setup`（偏好） | 只写偏好，不重新解密（已接入时自动走快速路径） | `--group-set 名 --chats ...` `--remove-group-set 名` `--theme` `--format` `--schedule-skip` |
| `previews` | 用内置示例数据渲染全部主题，生成 `gallery.html` 供用户挑风格 | `--out` `--png` |
| `schedule add` | 注册 Windows 计划任务（任务计划程序 `\wechat-summary\` 目录） | `--name` `--group-set`/`--chats` `--period daily|weekly|monthly` `--time HH:MM` `--weekday` `--monthday 1..28` `--mode` `--runner codex|claude|stats` `--theme` `--format` `--dry-run` |
| `schedule list` / `remove` / `run` | 查看（含下次运行、上次结果、已覆盖到的时间）、删除、立即执行（自动补出错过的周期，已出过的跳过） | `--name`；`run` 另有 `--force`（重出最新一期）`--dry-run` |
| `doctor` | 数据源可读性、布局、覆盖范围、配置摘要（密钥脱敏）、接入进度 `onboarding` | `--source-dir` / `--source-json` / `--account` |
| `refresh` | 执行配置中的外部解密命令刷新镜像 | — |
| `list-chats` | 列群：名称、ID、成员数、最近消息时间 | `--filter` `--limit` `--all-chats` |
| `prepare` | 取数、统计、生成素材包 | `--chats` `--group-set` `--period` `--date` `--since` `--until` `--mode` `--out-root` |
| `validate` | 校验 semantic.json，生成 report.json | `--run` `--semantic` |
| `render` | 渲染 MD / HTML / PNG | `--run` `--theme` `--format` `--stats-only` |
| `list-themes` | 列出可用主题 | — |

`--chats` 和 `--theme`、`--format` 都可以重复或用逗号分隔。`--theme all` 渲染全部主题。

## 时间窗

一律左闭右开 `[since, until)`，按配置 `timezone`（默认 Asia/Shanghai）。

| period | 不给 `--date` | 给 `--date D` |
|---|---|---|
| daily | 昨天 | D 当天 |
| weekly | 上一个完整自然周（`week_start` 默认周一） | D 所在周 |
| monthly | 上一个完整自然月 | D 所在月 |
| custom | 必须 `--since` + `--until` | — |

只要给了 `--since/--until`，就按 custom 处理。

## 输出目录

```text
<output.root>/<period>/<slug>_<集合名>_<HHMMSS>/
  run.json                 本轮元信息
  status.json              渲染/同步状态（render 后）
  index.html               separate 模式的索引页
  <report_key>/            merged 模式为 report/；separate 模式每群一个
    material.json          统计 + 精简消息 + 写作说明（Agent 读）
    material.md            同内容可读版
    material.part-N.json   消息过多时的分块
    evidence.json          证据原文索引（程序用）
    semantic.json          Agent 写
    report.json            校验后合成的渲染输入
    report.md              GFM Markdown
    report.<theme>.html    单文件 HTML，无外部资源
    report.<theme>.png     长图（可选）
```

每次运行新建目录，不覆盖历史。

## 数据源

| `source.type` | 说明 |
|---|---|
| `decrypted_dir` | 外部工具生成的明文 SQLite 镜像。自动识别 WeinanHu 布局（`<wxid>/db_storage/{contact,session,message}/`）和平铺布局（`contact.db` 与 `message_N.db` 同目录）；也可用 `source.paths` 显式指定 `contact` / `session` / `message_dir` 或 `messages` 列表 |
| `json` | 统一消息 JSON，见 `examples/group-messages.json`；可用 `python -m wechat_summary.export_json` 从任意数据源导出 |

所有数据库都以 SQLite `mode=ro` 打开并设置 `PRAGMA query_only`。

## 新增主题

在 `themes/<name>/` 下放三个文件即可，不需要改代码：

- `theme.json`：`name`、`label`、`description`、`order`、`chart_style`（`clean` 或 `sketch`）、`palette`（图表配色）
- `template.html`：可 `{% include "head.html" %}`、`"footnote.html"`、`"evidence.html" with item`
- `style.css`：会和 `themes/_shared/base.css` 一起内联

模板语法：`{{ x.y | filter }}`（默认转义，`| raw` 不转义）、`{% if %}{% elif %}{% else %}{% endif %}`、`{% for a in xs %}{% else %}{% endfor %}`（`loop.index` / `loop.first` / `loop.last`）。可用过滤器：`pct hm md date num pad2 plus1 join upper length trunc60 first rest`。可用变量见 `wechat_summary/render.py` 的 `build_view`。

渲染时会拦截 `<script src>`、`<img src>`、`<link href>`、CSS `url()` 等外部资源引用。
