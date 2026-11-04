# Windows 接入：用 WeinanHu/wechat-decrypt 生成明文镜像

本项目只读取**已经解密**的微信库，不包含任何取钥、内存扫描或解密代码。取钥和解密交给外部开源工具，`setup` 命令负责把它装好、调起来、写好配置。

> 只处理你本人设备、本人账号的数据。解密出的数据库和 key 文件包含全部聊天和联系人，请放在受信任的磁盘上，不要上传、分享或提交到 git。

## 自动接入（推荐）

通过 Agent 使用本技能时，Agent 会自己运行这些命令。需要你参与的只有：同意取钥并在桌面双击打开微信，选群，选报告风格，决定要不要定时任务。还没装技能时，把 README 里“一句话接入”那句话发给 Agent 即可，它会先执行 `install.ps1`。

```powershell
irm https://raw.githubusercontent.com/Andrew-liu/wechat-summary/main/install.ps1 | iex   # 拉取技能并链接进 Agent，重复运行即更新
python wechat_summary.py install                # 已有本地仓库时：预检环境，链接到 Codex 技能目录 ~/.agents/skills
python wechat_summary.py setup                  # 安装、找数据、解密、写配置、体检
python wechat_summary.py setup --extract-key    # 没有密钥时：会关闭微信，提示后双击重新打开
python wechat_summary.py setup --status         # 查看接入进度和下一步
```

`setup` 依次做这些事，重复运行是安全的：

1. 把 WeinanHu/wechat-decrypt 克隆到 `~/.wechat-report/wechat-decrypt`（没有 git 时下载压缩包；已配置过 `refresh.cwd` 就沿用那个目录），建虚拟环境，安装 `frida`、`pycryptodome`、`zstandard`。不调用上游的 `setup.ps1`，所以没有 PowerShell 编码问题，也不会注册 Codex MCP。
2. 按"`--wechat-data` 参数 → 环境变量 `WECHAT_DATA_DIR` → 微信 ini 记录的自定义存储位置 → `~/Documents`"的顺序找 `xwechat_files`。数据不在默认位置时，自动建目录联接 `~/Documents/xwechat_files`，让上游脚本不用修改就能找到。
3. 没有密钥时停下来，返回 `needs_user`（退出码 2），等你同意后再用 `--extract-key` 取钥。脚本会结束微信进程，你看到 `Now RESTART WeChat` 后在桌面双击打开微信并登录，默认等 180 秒（`--key-wait` 可调）。key 只写进外部工具目录的 `key_windows.txt`，不会显示出来。
4. 调用上游的 `decrypt_all.py` 生成明文镜像。现有密钥解不开数据库时（微信升级、换账号）返回 `key_stale`，需要重新取钥。
5. 写入 `~/.wechat-report/config.yaml`：`source`（路径和账号）、`refresh.command`、`me.ids`（从账号目录识别出的 wxid）、`me.names`（从 contact.db 读出的你的微信昵称）。只改这几项，其他内容和注释保持原样，改之前备份为 `config.yaml.bak`。
6. 用新配置体检，输出联系人数、群数和最新消息时间。

你提供的信息也通过参数写入，不需要手动编辑配置：

```powershell
python wechat_summary.py setup --me-name 群昵称A --me-name 群昵称B
python wechat_summary.py setup --group-set 工作群 --chats "群A,群B"
python wechat_summary.py previews --png          # 生成 8 种风格预览 ~/.wechat-report/previews/gallery.html
python wechat_summary.py setup --theme newspaper --format md,html,png
python wechat_summary.py schedule add --name 工作群-daily --group-set 工作群 --period daily --time 09:00  # 或 setup --schedule-skip
```

已接入时这些命令只写偏好，不会重新解密。定时任务注册在任务计划程序的 `\wechat-summary\` 目录下，到点由 `codex exec` 无人值守写报告；电脑需开机并登录 Windows，错过的周期会在下次开机后依次补出（默认最多 3 期）。

自动接入失败，或者你想自己掌控每一步时，按下面的手动方式操作。

## 为什么选它（2026-10 调研）

| 工具 | 现状 |
|---|---|
| ylytdeng/wechat-decrypt 及其 fork | 已下架（HTTP 451） |
| ycccccccy/wx_key | 收到 DMCA，代码已清空 |
| xaoyaoo/PyWxDump | 已删库 |
| **[WeinanHu/wechat-decrypt](https://github.com/WeinanHu/wechat-decrypt)** | MIT，可用；Windows / macOS 都有验证过的取钥流程。**默认方案** |
| [LifeArchiveProject/WeChatDataAnalysis](https://github.com/LifeArchiveProject/WeChatDataAnalysis) | 可用，带 Web UI。**备选方案** |

上游随时可能变化，使用前请以对应仓库的最新 README 为准。本文流程已在 Windows 11 + 微信 4.x（数据放在非默认目录）上完整跑通。

## 前置条件

- Python 3.10+，并在 `PATH` 中（`python --version` 能输出版本）。
- 电脑版微信 4.x 已登录，且是你**在桌面上双击启动**的（不要用远程会话、计划任务、服务启动）。
- 以普通用户打开 PowerShell 即可；如果后面挂载进程失败，再改用"以管理员身份运行"。

下文用 `$Root` 表示 wechat-decrypt 的安装目录，请换成你自己的路径：

```powershell
$Root = "D:\wechat-decrypt"
$Python = "$Root\.venv\Scripts\python.exe"
```

## 手动接入步骤

### 1. 安装

```powershell
git clone https://github.com/WeinanHu/wechat-decrypt.git $Root
cd $Root
powershell -ExecutionPolicy Bypass -File setup.ps1
```

`setup.ps1` 会在 `$Root\.venv` 建虚拟环境，安装 `frida`、`pycryptodome`、`zstandard` 等依赖。最后一步注册 Codex MCP，如果提示"未找到 Codex CLI"可以忽略，本项目不需要它。

如果报 `语句块或类型定义中缺少右"}"`（`MissingEndCurlyBrace`），原因是脚本为无 BOM 的 UTF-8，Windows PowerShell 5.1 按 GBK 读取后中文字符串乱码。二选一：

```powershell
pwsh -File setup.ps1
```

```powershell
$p = "$Root\setup.ps1"
[IO.File]::WriteAllText($p, [IO.File]::ReadAllText($p, [Text.Encoding]::UTF8), (New-Object Text.UTF8Encoding $true))
powershell -ExecutionPolicy Bypass -File setup.ps1
```

### 2. 确认微信数据目录

上游脚本只在默认位置 `C:\Users\<用户>\Documents\xwechat_files` 找数据。如果你在微信"设置 → 文件管理"里改过存储位置，脚本会报 `ERR: message_0.db not found`。

先找到实际目录（微信把自定义路径记在这个 ini 里）：

```powershell
Get-Content "$env:APPDATA\Tencent\xwechat\config\*.ini"
Get-ChildItem "<上面输出的目录>\xwechat_files\*\db_storage\message\message_0.db"
```

能列出 `message_0.db` 就说明找对了。如果数据就在默认 Documents 下，跳过本步。

数据在自定义目录时，推荐建一个目录联接，让上游脚本无需修改就能找到：

```powershell
New-Item -ItemType Junction -Path "$HOME\Documents\xwechat_files" -Target "D:\WeChat\MyDocument\xwechat_files"
```

`-Target` 换成你实际的 `xwechat_files` 路径；如果 `Documents\xwechat_files` 已经存在（例如残留的空目录），先确认里面没有数据再删除。

> 另一种做法是给上游打补丁：新增 `wx_paths.py`，按"环境变量 `WECHAT_DATA_DIR` → 微信 ini 记录的路径 → 默认 Documents"的顺序定位，并让 `extract_raw_key.py`、`decrypt_all.py`、`config.py` 改用它。补丁在上游更新时可能冲突，所以优先用目录联接。

### 3. 取钥（一次性，需要桌面交互）

```powershell
cd $Root
& $Python scripts\windows\extract_raw_key.py
```

流程是这样的：

1. 脚本会**直接结束微信进程**，然后打印 `>>> Now RESTART WeChat from the desktop (double-click). Race-attaching... <<<`。
2. 看到这行后，在桌面或开始菜单**双击**打开微信并登录。默认等待 90 秒，可用 `extract_raw_key.py 180` 延长。
3. 成功时输出 `*** RAW KEY captured and verified ***` 和 `DONE. verified key saved to ...\key_windows.txt`。key 不会打印到屏幕。

脚本在微信启动后可能看起来"卡住"一段时间。判断是否已成功，看 `key_windows.txt` 是否出现且修改时间是刚才：

```powershell
Get-Item "$Root\key_windows.txt" | Select-Object LastWriteTime
```

想再确认 key 正确，可以拿它试解 `message_0.db` 的第一页：

```powershell
& $Python -c "import glob,hashlib,os;from Crypto.Cipher import AES;k=bytes.fromhex(open(r'$Root\key_windows.txt').read().strip());db=glob.glob(os.path.expanduser(r'~\Documents\xwechat_files\*\db_storage\message\message_0.db'))[0];p=open(db,'rb').read(4096);e=hashlib.pbkdf2_hmac('sha512',k,p[:16],256000,32);t=AES.new(e,AES.MODE_CBC,p[4016:4032]).decrypt(p[16:32]);print('KEY OK' if t[0]==0x10 and t[4]==0x50 else 'KEY BAD')"
```

### 4. 解密

```powershell
& $Python scripts\windows\decrypt_all.py
```

正常输出每个库一行 `OK`，最后是 `N decrypted, 0 skipped -> ...`。明文镜像生成在 `$Root\decrypted\<wxid_设备>\db_storage\`，包含 `contact`、`session`、`message\message_*.db` 等。整个过程只读原库。

### 5. 配置本项目

复制模板并修改：

```powershell
New-Item -ItemType Directory -Force "$HOME\.wechat-report" | Out-Null
Copy-Item config.example.yaml "$HOME\.wechat-report\config.yaml"
```

至少改这几项（路径用正斜杠）：

```yaml
source:
  type: decrypted_dir
  path: "D:/wechat-decrypt/decrypted"
refresh:
  command: "D:/wechat-decrypt/.venv/Scripts/python.exe scripts/windows/decrypt_all.py"
  cwd: "D:/wechat-decrypt"
me:
  ids: [wxid_你的微信ID]       # 可从 decrypted 下的账号目录名得到（去掉末尾 _xxxx 设备后缀）
  names: [你在群里的昵称]      # 模板里的“我的群昵称”是占位符，务必改掉
```

然后检查：

```powershell
python wechat_summary.py doctor
python wechat_summary.py list-chats --filter 关键词
```

`doctor` 显示"数据源检查通过"、能看到联系人数、群数和消息覆盖时间段，就说明接通了。

### 6. 日常刷新

同一台设备上 key 长期有效，重启微信一般也不会变。之后每次出报告前重新解密即可读到新消息：

```powershell
python wechat_summary.py refresh
```

需要重新执行第 3 步的情况：微信大版本升级、换设备、重新登录了其他账号，或者 `refresh` 解密出 0 个库、全部 `skip`。

## 备选：WeChatDataAnalysis

如果 WeinanHu 方案失效，可以用 WeChatDataAnalysis（或它的命令行封装 [wizizm/wechat4-db-decryptor](https://github.com/wizizm/wechat4-db-decryptor)）把 `db_storage` 解密成普通 SQLite：

```powershell
wechat4-decrypt --db-storage "D:\xwechat_files\wxid_xxx\db_storage" --wechat-install "D:\Weixin" --out "D:\wechat4-decrypted"
```

输出在 `D:\wechat4-decrypted\databases\<account>\*.db`（库文件平铺）。本项目会自动识别这种布局：

```yaml
source:
  type: decrypted_dir
  path: "D:/wechat4-decrypted/databases"
refresh:
  command: "wechat4-decrypt --db-storage D:/xwechat_files/wxid_xxx/db_storage --key-file D:/keys/wechat_db_key.txt --out D:/wechat4-decrypted"
```

如果目录结构不同，可以显式指定：

```yaml
source:
  type: decrypted_dir
  paths:
    contact: "D:/somewhere/contact.db"
    message_dir: "D:/somewhere/message"
```

## 常见问题

- **`setup.ps1` 报缺少右 `}`**：编码问题，见第 1 步。
- **`ERR: message_0.db not found`**：微信数据不在默认 Documents 下，见第 2 步；或者微信从未在本机登录过。
- **`ERR: WeChat did not start`**：等待期内没检测到微信启动。重跑脚本，看到 `Now RESTART WeChat` 后再双击微信。
- **`ERR: raw key not captured`**：微信不是从桌面启动的，或者启动太晚错过了建库时机。确认微信完全退出后重跑；仍失败时用管理员 PowerShell 再试。
- **`frida` 挂载报 `ACCESS_DENIED`**：杀毒软件或权限拦截。用管理员 PowerShell，并把 `$Root` 加入安全软件白名单。
- **`database_unreadable`：不是明文 SQLite**：`source.path` 指向了微信原始加密目录（`xwechat_files`），应改为解密产物目录 `decrypted`。
- **`layout_ambiguous`：发现多个账号**：在 `source.account` 填账号目录名的一部分。
- **`doctor` 提示"可能未同步到最新"**：先 `refresh`；仍旧过旧说明手机消息还没同步到电脑，打开电脑版微信等待同步。
- **"与我相关"识别不到自己**：`me.ids` / `me.names` 还是模板占位值。
- **群昵称没生效**：确认 `contact.db` 中有 `chat_room` 表；没有时会退回备注或昵称。
