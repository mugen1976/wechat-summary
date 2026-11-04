<div align="center">

[![wechat-summary](docs/images/logo.svg)](#项目介绍)

</div>

<h1 align="center">wechat-summary</h1>

<div align="center">

[![version](https://img.shields.io/badge/version-2.0.0-b8412c?style=flat-square&labelColor=2e4a62)](#) [![license](https://img.shields.io/badge/license-MIT-b8412c?style=flat-square&labelColor=2e4a62)](#协议) [![platform](https://img.shields.io/badge/platform-Windows-b8412c?style=flat-square&labelColor=2e4a62)](#安装与接入) [![tests](https://img.shields.io/badge/tests-114%20passed-b8412c?style=flat-square&labelColor=2e4a62)](#测试)<br>
[![python](https://img.shields.io/badge/Python-3.10%2B-b8412c?style=flat-square&labelColor=2e4a62&logo=python&logoColor=white)](https://www.python.org/) [![stdlib](https://img.shields.io/badge/runtime-stdlib%20only-b8412c?style=flat-square&labelColor=2e4a62)](#技术栈) [![codex](https://img.shields.io/badge/Agent%20Skill-Codex%20%7C%20Claude%20Code-b8412c?style=flat-square&labelColor=2e4a62)](#作为-skill-使用) [![read-only](https://img.shields.io/badge/WeChat-read--only-b8412c?style=flat-square&labelColor=2e4a62)](#数据与隐私)

</div>

<p align="center"><b>把一个或多个微信群，变成可核查的日报、周报、月报。</b></p>

<div align="center">

![报纸风格周报](docs/images/hero-newspaper.jpg)

</div>

## 项目介绍

wechat-summary 是一个本地运行的 Agent Skill，读取本机微信 4.x 的聊天记录，按你指定的一个或多个群生成日报、周报、月报。

报告输出为 Markdown 和不依赖外部资源的单文件 HTML，可选长图，提供 8 种版式风格。数据只在本机处理，脚本不调用任何大模型 API，语义部分由调用它的 Agent（Codex、Claude Code 等）自带的模型完成。

## 为何开发 wechat-summary

群聊一天几百条，真正有用的是几个结论、几条链接和几件要跟进的事。直接把聊天记录丢给大模型总结，常见问题是数字靠猜、引用对不上原话、把别人的观点安到你头上。

wechat-summary 把工作拆成三层：程序负责事实（取数、统计、链接、证据校验），Agent 负责表达（话题、观点、待跟进），模板负责版式。每条结论都必须绑定真实的消息 ID，引文必须逐字摘录，校验不过就不出报告。

## 功能特性

- 多群报告：一次选多个群，合并成一份（`merged`）或每群一份加索引页（`separate`），常用组合可以存成群集合
- 多种周期：日报、周报、月报和任意时段，时间窗左闭右开、时区显式，周报和月报先按天切片再汇总
- 可核查：统计数字由程序计算，结论绑定消息 ID，凭空 ID、跨群引用、改写过的引文都会被拦下
- 与我相关：按你的 wxid 和群昵称识别 @你、回复你的消息，单独成章
- 8 种风格：报纸（默认）、暖调、涂鸦手账、终端、瑞士网格、便当仪表盘、新粗野主义、水墨国风，章节编号居中、配色各异，带目录
- 单文件 HTML：内联 SVG 图表，无外部请求，手机和桌面都能看；长图用本机 Chrome / Edge 截取
- 一句话接入：把一句话发给 Agent，它自己装好技能和解密工具、定位微信数据（含自定义存储位置）、解密并写好配置，只在取钥、选群、选风格、定时这几步问你
- 定时出报告：注册到 Windows 任务计划程序，到点用 `codex exec` 无人值守写完整报告，没有 Codex 时退回统计版

## 报告结构

| 章节 | 内容 | 由谁生成 |
| ---- | ---- | -------- |
| 数据概览 | 消息数、发言人数、链接数、最活跃时段 | 程序 |
| 主线话题 | 当天或本期最重要的几件事，每条附原话证据 | Agent |
| 观点与分歧 | 谁持什么观点、哪里有争议 | Agent |
| 值得跟进 | 约定、待办、悬而未决的问题 | Agent |
| 重要链接 | 群里分享的链接，附分享人和上下文 | 程序 + Agent |
| 与我相关 | @我、回复我、需要我回应的消息 | 程序 + Agent |
| 每日动态 / 分群概览 | 周报月报按天汇总，多群时按群汇总 | 程序 + Agent |
| 活跃数据 | 发言排行、时段分布、消息类型 | 程序 |

## 风格预览

<div align="center">

|                  newspaper 报纸                   |                 claude 暖调                  |                 doodle 涂鸦手账                 |                 terminal 终端                   |
| :-----------------------------------------------: | :------------------------------------------: | :---------------------------------------------: | :---------------------------------------------: |
| ![newspaper](docs/images/theme-newspaper.jpg)     | ![claude](docs/images/theme-claude.jpg)      | ![doodle](docs/images/theme-doodle.jpg)         | ![terminal](docs/images/theme-terminal.jpg)     |

|                 swiss 瑞士网格                    |               bento 便当仪表盘               |               brutal 新粗野主义                 |                  ink 水墨国风                   |
| :-----------------------------------------------: | :------------------------------------------: | :---------------------------------------------: | :---------------------------------------------: |
| ![swiss](docs/images/theme-swiss.jpg)             | ![bento](docs/images/theme-bento.jpg)        | ![brutal](docs/images/theme-brutal.jpg)         | ![ink](docs/images/theme-ink.jpg)               |

</div>

> 预览图均由 `previews` 命令用虚构的示例数据生成，不包含真实聊天内容。运行 `python wechat_summary.py previews --png` 可在本机生成可交互的对比页 `gallery.html`。

## 功能详解

<details>
<summary><b>取数与解析</b></summary>

- 只读外部工具解密好的明文镜像，SQLite 以 `mode=ro` 打开，不写微信目录、不发消息。
- 自动识别 [WeinanHu/wechat-decrypt](https://github.com/WeinanHu/wechat-decrypt) 和 [WeChatDataAnalysis](https://github.com/LifeArchiveProject/WeChatDataAnalysis) 两种目录结构，多个消息分片合并读取。
- 支持 zstd 压缩的长消息、群消息发送者拆分，识别文本、图片、链接、引用回复、文件、小程序等约 20 种消息类型。
- 群成员优先显示群昵称（从 `chat_room.ext_buffer` 解析），同名成员自动区分。
- 也可用 JSON 离线导入，便于测试或接入其他数据源。

</details>

<details>
<summary><b>报告生成流程</b></summary>

1. `prepare`：按群和时间窗取数，计算统计，输出素材包 `material.md` / `material.json`，每条消息带唯一 ID。
2. Agent 按 [references/writing-guide.md](references/writing-guide.md) 阅读素材，写 `semantic.json`。
3. `validate`：校验消息 ID 是否存在、是否跨群、引文是否逐字一致，通过后合成 `report.json`。
4. `render`：按主题输出 `report.md`、`report.<theme>.html`，可选 `.png`。

报告都会标注 `semantic_truth: not-verified`：格式校验通过不代表观点已经核实。

</details>

<details>
<summary><b>首次接入</b></summary>

Agent 会按 `setup --status` 返回的 `onboarding.next` 一步步带你完成，每步只问一个必要问题：

1. 安装：环境预检（Python、git、Chrome / Edge），补齐依赖，把技能链接进 Agent。
2. 解密：下载解密工具，定位微信数据目录，自定义存储位置会自动建目录联接。
3. 取钥：征得你同意后结束微信，等你按提示双击打开微信一次。微信重启后密钥一般不变，之后只需 `refresh`。
4. 选群：列出最近活跃的群让你勾选，存成一个群集合。
5. 选风格：生成 8 种风格的对比页给你看，再定默认风格和是否出长图。
6. 定时：需要时问好时间，注册任务。

你拒绝过的步骤（例如定时）会记下来，之后不再问。

</details>

<details>
<summary><b>定时任务</b></summary>

- `schedule add` 注册到 Windows 任务计划程序的 `\wechat-summary\` 目录下，`schedule list` 查看下次运行时间和上次结果。
- 到点后先 `refresh` 刷新数据、取素材，再用 `codex exec` 无人值守只写语义稿；校验和渲染由调度器在沙箱外完成，校验不过会把错误发回 Codex 修一轮，仍不过则降级为统计版。
- 早上的日报、周报、月报出上一个完整周期；18:00 以后的日报出“上次运行到此刻”的滚动窗口，不会漏掉触发之后的消息。
- 本机没有 Codex 时只生成统计版报告。
- 需要电脑开机并已登录 Windows，错过的周期会在下次开机后依次补出（默认最多 3 期）；`schedule run --force` 可重出最新一期。

</details>

## 安装与接入

运行环境：Windows 10/11，Python 3.10+，微信 4.x 桌面版。长图需要本机安装 Chrome 或 Edge。

### 一句话接入

把下面这句话发给 Codex（Claude Code、With 同样适用）：

> 帮我安装并接入微信群聊总结：https://github.com/Andrew-liu/wechat-summary ，按仓库里的 INSTALL.md 操作。

Agent 会执行一条安装命令，然后在同一个对话里带你走完接入流程，不用重启。整个过程你只需要回答这几件事：

1. 同意取钥，看到提示后在桌面双击打开微信
2. 勾选要出报告的群
3. 看过风格预览后，选一个默认风格
4. 要不要定时出报告，几点出

以后想更新，对 Agent 说“更新微信群聊总结”就行，配置和已出的报告都不受影响。

### 手动安装

Agent 实际执行的就是这条命令，你也可以自己在 PowerShell 里运行：

```powershell
irm https://raw.githubusercontent.com/Andrew-liu/wechat-summary/main/install.ps1 | iex
```

它会找到 Python，把技能拉到 `~/.wechat-report/skill`（有 git 就 clone，没有就下载 zip），补装依赖，再链接进 Codex 的 `~/.agents/skills`，本机装了 Claude Code 或 With 的话也会一并链接。重复运行即更新。其他用法：

```powershell
# 指定 Agent：codex / claude / with / all
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Andrew-liu/wechat-summary/main/install.ps1))) -Agent claude

# 从本地仓库或 zip 安装
powershell -ExecutionPolicy Bypass -File install.ps1 -Source D:\Downloads\wechat-summary-main.zip
```

装好后接入微信数据：

```powershell
python ~/.wechat-report/skill/wechat_summary.py setup
# 首次没有密钥时，同意后再执行，并按提示双击打开微信
python ~/.wechat-report/skill/wechat_summary.py setup --extract-key
```

配置写在 `~/.wechat-report/config.yaml`，模板见 [config.example.yaml](config.example.yaml)。手动接入和常见问题见 [docs/setup-windows.md](docs/setup-windows.md)。

### 作为 Skill 使用

接入完成后，新开会话直接说需求即可，Codex 里也可以输入 `$wechat-summary`：

> 把 AI 群和产品群上周的聊天做成周报，用报纸风格。

## 命令

| 命令 | 作用 |
| ---- | ---- |
| `install` | 环境预检、补依赖，把技能链接进 Agent（`--agent auto` 自动检测 Claude Code / With） |
| `setup` | 一键接入：安装解密工具、取钥解密、写配置、体检；`--status` 查看接入进度 |
| `doctor` | 检查数据源可读性、覆盖范围和配置 |
| `refresh` | 调用外部解密命令刷新明文镜像 |
| `list-chats` | 列出群名、ID、成员数、最近消息时间 |
| `prepare` | 取数、统计，生成素材包 |
| `validate` | 校验语义稿，生成 `report.json` |
| `render` | 输出 MD / HTML / PNG |
| `previews` | 用示例数据生成 8 种风格的对比页 |
| `schedule` | 定时任务：`add` / `list` / `remove` / `run` |
| `list-themes` | 列出可用主题 |

全部参数、退出码和输出目录结构见 [references/cli.md](references/cli.md)。

## 快速体验

不需要微信，用虚构数据 3 分钟跑通全流程：

```bash
python -m wechat_summary.demo_data ./demo-mirror
python wechat_summary.py doctor --source-dir ./demo-mirror
python wechat_summary.py list-chats --source-dir ./demo-mirror

python wechat_summary.py prepare --source-dir ./demo-mirror \
  --chats "独立开发者交流群,周末徒步小队" --period weekly --date 2026-10-21 --out-root ./out
# 记下输出的 run_dir，用示例语义稿代替 Agent：
python wechat_summary.py validate --run <run_dir> --semantic examples/semantic.weekly.json
python wechat_summary.py render --run <run_dir> --theme all --format md,html
```

## 测试

```bash
python -m unittest discover -s tests
```

共 114 个离线测试，覆盖消息解析、群昵称、时间窗、统计、语义稿校验、8 种主题在多种场景下的渲染、端到端流程、接入流程和定时任务（补跑、滚动窗口、修正轮与降级）。

## 技术栈

| 层级 | 选型 |
| ---- | ---- |
| 运行时 | Python 3.10+ 标准库；3.10 到 3.13 读真实库时需要 `zstandard` |
| 取钥与解密 | 外部工具 [WeinanHu/wechat-decrypt](https://github.com/WeinanHu/wechat-decrypt)，本仓库不含解密代码 |
| 数据 | SQLite 只读模式读取明文镜像 |
| 渲染 | 自研模板，主题 = 共享章节骨架 + 各自 `style.css`，内联 SVG 图表 |
| 长图 | 本机 Chrome / Edge headless 截图 |
| 调度 | Windows 任务计划程序 + `codex exec` |
| 测试 | `unittest` + 合成样例数据 |

## 数据与隐私

- 聊天数据只在本机处理，脚本不调用任何大模型 API，也不收集遥测，报告只保存在本地。
- 本仓库不含解密、注入、Hook 或取钥代码，这部分由外部工具完成。
- 解密产物 `decrypted/` 和密钥文件 `key_windows.txt` 都是明文敏感数据，不要提交到 git 或拷到别处。
- 只处理你本人有权访问的数据。报告含真实聊天和联系人信息，分享前请确认符合群约定和当地法律。
- 本项目与腾讯、微信无关。

## 项目结构

```text
wechat-summary/
├── wechat_summary/      # 核心包：sources 数据源、parsing、stats、prepare、semantic、render、setup、schedule
├── wechat_summary.py    # 命令行入口
├── themes/              # 8 个主题 + _shared 公共章节骨架
├── tests/               # 单元测试与端到端测试
├── examples/            # 虚构的 JSON 样例与示例语义稿
├── references/          # Agent 写作指南、命令参考
├── docs/                # Windows 接入、README 图片
├── SKILL.md             # Agent Skill 入口
├── INSTALL.md           # 给 Agent 看的一句话接入指引
├── install.ps1          # 一行安装 / 更新脚本
├── LICENSE              # MIT 协议
└── config.example.yaml  # 配置模板
```

## 参与贡献

欢迎通过 Issues 反馈问题或提出建议。新增主题只需在 `themes/` 下新建目录，写 `theme.json` 和 `style.css`，无需改代码；提交前请跑一遍全部测试。

## 协议

本项目采用 [MIT License](LICENSE) 开源。
