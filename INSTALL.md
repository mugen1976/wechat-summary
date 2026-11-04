# wechat-summary 安装指引（给 Agent 看）

用户把这个文件或仓库地址交给你，说“安装/接入微信群聊总结”时，按下面做。整个过程只有标注“问用户”的地方需要停下来，其他都直接执行。

## 1. 安装或更新技能

在 Windows PowerShell 里执行一条命令（重复执行就是更新）：

```powershell
irm https://raw.githubusercontent.com/Andrew-liu/wechat-summary/main/install.ps1 | iex
```

- 你是 Claude Code 就加参数：`& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Andrew-liu/wechat-summary/main/install.ps1))) -Agent claude`；With 用 `-Agent with`。不加时默认 `auto`：装进 Codex，并顺带装进本机检测到的 Claude Code / With。
- 用户给的是本地目录或 zip 时：`powershell -ExecutionPolicy Bypass -File <目录>\install.ps1 -Source <目录或zip>`。
- 命令需要联网，并写入用户目录 `~/.wechat-report/skill` 和 Agent 的 skills 目录。沙箱拦截时申请提权后重跑，不要换别的安装方式。

脚本先打印几行 `[wechat-summary] ...` 进度，最后输出一个 JSON：

- `status` 为 `ready`：记下 `skill_md`，进入第 2 步。
- `status` 为 `needs_user`：`code=python_missing` 时问用户能否执行 `fix` 里的 winget 命令安装 Python；`preflight` 里 `required` 为 true 且未通过的项按 `fix` 处理。处理完重跑同一条命令。
- `status` 为 `error`：按 `fix` 处理。涉及删除目录、`--force`、`git stash` 的，先问用户。

## 2. 在当前对话继续接入

不用重启，也不用让用户新开会话：读取 JSON 里 `skill_md` 指向的 `SKILL.md`，从「首次接入」第 1 步 `setup --json` 开始往下走。之后只会在这几处问用户：

1. 取钥：会关闭微信，用户同意后再执行；看到提示时请用户在桌面双击打开微信。
2. 选群：给出最近活跃的群让用户勾选，并给这组群起个名字。
3. 选风格：给用户看 8 种风格的预览页，再定默认风格和是否出长图。
4. 定时：要不要每天或每周自动出报告，几点出。

全部完成后，用刚选的群出第一份报告交给用户，并告诉用户技能装在哪里（`skill_md` 路径）、以后怎么调用（直接说“出个群日报”，或在 Codex 里输入 `$wechat-summary`）。

## 边界

- 安装脚本不碰微信、不取钥、不读聊天记录；技能目录里不存任何用户数据（配置在 `~/.wechat-report/config.yaml`，报告默认在 `~/Documents/wechat-summary`）。
- 目前只支持 Windows 上的微信 4.x 桌面版。
