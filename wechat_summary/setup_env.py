"""setup：一键接入。

编排外部开源工具 WeinanHu/wechat-decrypt 完成安装、取钥、解密，并写好本项目配置，最后体检。
本模块不包含任何取钥、内存读取或解密算法，只做这些事：

1. 克隆外部工具、建虚拟环境、装依赖（不调用其 setup.ps1，规避 PowerShell 5.1 的编码问题）
2. 定位微信数据目录（参数 → 环境变量 → 微信 ini 记录的自定义路径 → 默认 Documents）
3. 数据不在默认位置时，在 ~/Documents/xwechat_files 建目录联接，让外部脚本无需修改即可找到
4. 用户确认后（--extract-key）调用外部取钥脚本；它会关闭微信，需要用户在桌面重新打开
5. 调用外部解密脚本生成明文镜像
6. 写入/更新 ~/.wechat-report/config.yaml（数据源、刷新命令、本人 wxid 与昵称）
7. 用新配置体检
"""
from __future__ import annotations

import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from .config import _strip_comment, load_config, resolve_config_path
from .errors import EXIT_OK, EXIT_PARTIAL, WSError

DEFAULT_REPO = "https://github.com/WeinanHu/wechat-decrypt.git"
DEFAULT_TOOL_DIR = Path("~/.wechat-report/wechat-decrypt")
PIP_DEPS = ["frida", "pycryptodome", "zstandard"]
EXTRACT_SCRIPT = "scripts/windows/extract_raw_key.py"
DECRYPT_SCRIPT = "scripts/windows/decrypt_all.py"
KEY_FILE = "key_windows.txt"
PLACEHOLDER_NAMES = {"我的群昵称", "你在群里的昵称", "你在群里常用的昵称"}
HEX_RE = re.compile(r"\b[0-9a-fA-F]{32,}\b")
REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- 小工具
def _log(msg: str) -> None:
    sys.stderr.write(f"[setup] {msg}\n")
    sys.stderr.flush()


def _scrub(text: str) -> str:
    return HEX_RE.sub("[redacted]", text or "")


def _child_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def _same_path(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))
    except OSError:
        return False


class Steps:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def add(self, name: str, status: str, detail: str = "") -> None:
        self.items.append({"name": name, "status": status, "detail": detail})
        _log(f"{name}: {status}" + (f" - {detail}" if detail else ""))


# ---------------------------------------------------------------- 外部工具
def _venv_python(tool_dir: Path) -> Path:
    return tool_dir / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _tool_ready(tool_dir: Path) -> bool:
    return (tool_dir / EXTRACT_SCRIPT).is_file() and (tool_dir / DECRYPT_SCRIPT).is_file()


def resolve_tool_dir(explicit: str | None, config: dict[str, Any]) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    cwd = (config.get("refresh") or {}).get("cwd")
    if cwd and _tool_ready(Path(cwd).expanduser()):
        return Path(cwd).expanduser()
    return DEFAULT_TOOL_DIR.expanduser()


def _download_zip(repo: str, dest: Path) -> None:
    base = repo[:-4] if repo.endswith(".git") else repo
    last: Exception | None = None
    for branch in ("main", "master"):
        url = f"{base}/archive/refs/heads/{branch}.zip"
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                data = resp.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            continue
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            prefix = zf.namelist()[0].split("/")[0] + "/"
            for member in zf.infolist():
                rel = member.filename[len(prefix):]
                if not rel:
                    continue
                target = dest / rel
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(zf.read(member))
        return
    raise WSError("setup_failed", f"下载外部工具失败：{last}")


def ensure_tool(tool_dir: Path, repo: str, steps: Steps) -> None:
    if _tool_ready(tool_dir):
        steps.add("外部工具", "ok", f"已存在 {tool_dir}")
        return
    if tool_dir.exists() and any(tool_dir.iterdir()):
        raise WSError("setup_conflict", f"{tool_dir} 已存在但不是 wechat-decrypt，请换 --tool-dir 或清空该目录")
    tool_dir.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("git"):
        _log(f"克隆 {repo} -> {tool_dir}")
        proc = subprocess.run(["git", "clone", "--depth", "1", repo, str(tool_dir)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise WSError("setup_failed", "git clone 失败", details={"stderr": proc.stderr[-800:]})
    else:
        _log("未找到 git，改为下载源码压缩包")
        tool_dir.mkdir(parents=True, exist_ok=True)
        _download_zip(repo, tool_dir)
    if not _tool_ready(tool_dir):
        raise WSError("setup_failed", f"外部工具缺少 {EXTRACT_SCRIPT} / {DECRYPT_SCRIPT}，上游结构可能已变化")
    steps.add("外部工具", "installed", str(tool_dir))


def ensure_venv(tool_dir: Path, steps: Steps) -> Path:
    py = _venv_python(tool_dir)
    created = False
    if not py.is_file():
        _log("创建虚拟环境")
        proc = subprocess.run([sys.executable, "-m", "venv", str(tool_dir / ".venv")],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0 or not py.is_file():
            raise WSError("setup_failed", "创建虚拟环境失败", details={"stderr": proc.stderr[-800:]})
        created = True
    check = subprocess.run([str(py), "-c", "import frida, Crypto, zstandard"], capture_output=True)
    if check.returncode != 0:
        _log("安装依赖：" + " ".join(PIP_DEPS) + "（首次可能需要几分钟）")
        proc = subprocess.run([str(py), "-m", "pip", "install", "--disable-pip-version-check", "-q", *PIP_DEPS],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise WSError("setup_failed", "安装 Python 依赖失败", details={"stderr": proc.stderr[-1200:]})
        steps.add("Python 依赖", "installed", ", ".join(PIP_DEPS))
    else:
        steps.add("Python 依赖", "ok", "虚拟环境已就绪" if not created else "新建虚拟环境")
    return py


# ---------------------------------------------------------------- 微信数据目录
def _read_ini_path(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except OSError:
        return ""
    for enc in ("utf-8-sig", "utf-16", "gbk"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        return ""
    return text.replace("\x00", "").strip()


def find_wechat_roots(explicit: str | None = None, env: dict[str, str] | None = None,
                      home: Path | None = None) -> list[Path]:
    """返回含 */db_storage/message/message_0.db 的 xwechat_files 目录，按优先级排序并去重。"""
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    bases: list[Path] = []
    if explicit:
        bases.append(Path(explicit).expanduser())
    if env.get("WECHAT_DATA_DIR"):
        bases.append(Path(env["WECHAT_DATA_DIR"]).expanduser())
    if env.get("APPDATA"):
        cfg = Path(env["APPDATA"]) / "Tencent" / "xwechat" / "config"
        for ini in sorted(cfg.glob("*.ini")) if cfg.is_dir() else []:
            text = _read_ini_path(ini)
            if text and len(text) < 260 and Path(text).is_dir():
                bases.append(Path(text))
    bases.append(home / "Documents")
    roots: list[Path] = []
    seen: set[str] = set()
    for base in bases:
        root = base if base.name.lower() == "xwechat_files" else base / "xwechat_files"
        if not root.is_dir() or not any(root.glob("*/db_storage/message/message_0.db")):
            continue
        try:
            key = os.path.normcase(str(root.resolve()))
        except OSError:
            continue
        if key not in seen:
            seen.add(key)
            roots.append(root)
    return roots


def newest_account(root: Path) -> Path:
    def _latest_mtime(db0: Path) -> float:
        storage = db0.parents[1]
        return max((p.stat().st_mtime for p in storage.rglob("*.db*")), default=db0.stat().st_mtime)

    dbs = sorted(root.glob("*/db_storage/message/message_0.db"), key=_latest_mtime, reverse=True)
    return dbs[0].parents[2]


def ensure_default_location(root: Path, home: Path, steps: Steps) -> None:
    default = home / "Documents" / "xwechat_files"
    if os.path.normcase(os.path.abspath(root)) == os.path.normcase(os.path.abspath(default)):
        steps.add("数据目录", "ok", f"{root}（默认位置）")
        return
    if default.exists():
        if _same_path(default, root):
            steps.add("数据目录", "ok", f"{root}（已有目录联接 {default}）")
            return
        if default.is_dir() and not any(default.iterdir()):
            default.rmdir()
        else:
            raise WSError(
                "setup_conflict",
                f"{default} 已存在且指向其他数据，无法建立到 {root} 的联接",
                hint="确认该目录没有需要的数据后手动移走，再重新运行 setup。",
            )
    default.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(default), str(root)], capture_output=True)
    if proc.returncode != 0 or not _same_path(default, root):
        raise WSError("setup_failed", f"创建目录联接失败：{default} -> {root}",
                      details={"stderr": proc.stderr.decode("gbk", "replace")[-400:]})
    steps.add("数据目录", "linked", f"{root}（已建目录联接 {default}）")


# ---------------------------------------------------------------- 取钥 / 解密（调用外部脚本）
def _key_file_ok(path: Path, newer_than: float = 0) -> bool:
    try:
        if path.stat().st_mtime <= newer_than:
            return False
        text = path.read_text(encoding="ascii", errors="ignore").strip()
    except OSError:
        return False
    return bool(re.fullmatch(r"[0-9a-fA-F]{64}", text))


def run_extract(py: Path, tool_dir: Path, wait_seconds: int) -> tuple[bool, str]:
    key = tool_dir / KEY_FILE
    before = key.stat().st_mtime if key.exists() else 0.0
    _log("即将关闭微信。看到 “Now RESTART WeChat” 后，请在桌面双击打开微信并登录。")
    proc = subprocess.Popen([str(py), "-u", EXTRACT_SCRIPT, str(wait_seconds)], cwd=str(tool_dir),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", env=_child_env())
    tail: list[str] = []

    def pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = _scrub(line.rstrip())
            if line:
                tail.append(line)
                del tail[:-15]
                _log("  " + line)

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    deadline = time.time() + wait_seconds + 60
    while time.time() < deadline and proc.poll() is None:
        if _key_file_ok(key, before):
            # 外部脚本写完 key 后偶尔卡在 detach，给它几秒自然退出，否则结束它
            for _ in range(10):
                if proc.poll() is not None:
                    break
                time.sleep(0.5)
            break
        time.sleep(0.5)
    if proc.poll() is None:
        proc.kill()
    reader.join(2)
    return _key_file_ok(key, before), "\n".join(tail)


def run_decrypt(py: Path, tool_dir: Path, timeout: int = 1800) -> dict[str, Any]:
    _log("解密数据库（只读原库，约 1 分钟）")
    try:
        proc = subprocess.run([str(py), DECRYPT_SCRIPT], cwd=str(tool_dir), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, env=_child_env())
    except subprocess.TimeoutExpired as exc:
        raise WSError("setup_failed", f"解密超时（{timeout} 秒）") from exc
    out = proc.stdout or ""
    m = re.search(r"(\d+) decrypted, (\d+) skipped -> (.+)", out)
    return {
        "returncode": proc.returncode,
        "decrypted": int(m.group(1)) if m else 0,
        "skipped": int(m.group(2)) if m else 0,
        "out_dir": m.group(3).strip() if m else "",
        "tail": _scrub("\n".join(out.strip().splitlines()[-6:]) + ("\n" + proc.stderr[-400:] if proc.stderr else "")),
    }


# ---------------------------------------------------------------- 配置读写
def yaml_literal(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(yaml_literal(v) for v in value) + "]"
    return json.dumps(str(value), ensure_ascii=False)


def set_yaml_value(text: str, section: str, key: str, value: Any) -> str:
    """在顶层 section 下设置一级 key（保留行尾注释与其他内容）；不存在则插入。"""
    literal = yaml_literal(value)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.match(rf"^{re.escape(section)}:\s*\{{\s*\}}\s*(#.*)?$", line):
            lines[i] = f"{section}:"
    sec = next((i for i, line in enumerate(lines) if re.match(rf"^{re.escape(section)}:\s*(#.*)?$", line)), None)
    if sec is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [f"{section}:", f"  {key}: {literal}"]
        return "\n".join(lines) + "\n"
    end = sec + 1
    while end < len(lines) and (not lines[end].strip() or lines[end][:1] in (" ", "\t")):
        end += 1
    children = [i for i in range(sec + 1, end) if lines[i].strip() and not lines[i].lstrip().startswith("#")]
    indent = (len(lines[children[0]]) - len(lines[children[0]].lstrip())) if children else 2
    key_text = key if re.fullmatch(r"[A-Za-z_][\w-]*", key) else json.dumps(key, ensure_ascii=False)
    pattern = re.compile(rf"^ {{{indent}}}(\"?){re.escape(key)}\1:(\s|$)")
    for i in children:
        if pattern.match(lines[i]):
            stripped = _strip_comment(lines[i])
            comment = lines[i][len(stripped):]
            had_block = stripped.split(":", 1)[1].strip() == ""
            lines[i] = f"{' ' * indent}{key_text}: {literal}{comment}"
            if had_block:
                j = i + 1
                while j < end and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip()) > indent):
                    j += 1
                del lines[i + 1:j]
            return "\n".join(lines) + "\n"
    insert_at = max(children) + 1 if children else sec + 1
    lines.insert(insert_at, f"{' ' * indent}{key_text}: {literal}")
    return "\n".join(lines) + "\n"


REMOVE = object()


def write_config(path: Path, updates: list[tuple[str, str, Any]]) -> bool:
    """应用更新（值为 REMOVE 时删除该键），返回是否有改动。已有文件改动前备份为 .bak。"""
    from .onboarding import remove_yaml_key

    if path.is_file():
        original = path.read_text(encoding="utf-8-sig")
    else:
        example = REPO_ROOT / "config.example.yaml"
        original = example.read_text(encoding="utf-8-sig") if example.is_file() else ""
    text = original
    for section, key, value in updates:
        text = remove_yaml_key(text, section, key) if value is REMOVE else set_yaml_value(text, section, key, value)
    if path.is_file() and text == original:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
    path.write_text(text, encoding="utf-8")
    return True


def _real_names(names: list[Any]) -> list[str]:
    return [str(n) for n in names or [] if n and str(n) not in PLACEHOLDER_NAMES]


def detect_self(decrypted_root: Path, account: str, tz_name: str) -> tuple[str, str]:
    from zoneinfo import ZoneInfo

    from .sources.decrypted_dir import DecryptedDirSource

    src = DecryptedDirSource(str(decrypted_root), tz=ZoneInfo(tz_name), me={}, account=account, paths={})
    try:
        wxid = src.self_wxid()
        nick = (src.contacts().get(wxid) or {}).get("nick_name", "") if wxid else ""
    finally:
        src.close()
    return wxid, nick


# ---------------------------------------------------------------- 主流程
def run_setup(config: dict[str, Any], args: Any) -> tuple[dict[str, Any], int]:
    if platform.system() != "Windows":
        raise WSError("setup_unsupported", "setup 目前只支持 Windows",
                      hint="macOS 请按 WeinanHu/wechat-decrypt 的 README 取钥解密，再手动填写 source.path。")
    steps = Steps()
    home = Path.home()
    config_path = resolve_config_path(getattr(args, "config", None))
    result: dict[str, Any] = {"ok": True, "status": "ready", "steps": steps.items, "needs": [],
                              "suggestions": [], "config_path": str(config_path)}

    def need(code: str, message: str, how: str) -> tuple[dict[str, Any], int]:
        result.update(status="needs_user", ok=False)
        result["needs"].append({"code": code, "message": message, "how": how})
        return result, EXIT_PARTIAL

    source_path = (config.get("source") or {}).get("path")
    prefs_only = (_has_prefs(args) and not args.extract_key and not args.wechat_data and not args.tool_dir
                  and bool(source_path) and Path(str(source_path)).expanduser().is_dir())
    if prefs_only or getattr(args, "status_only", False):
        if not source_path or not Path(str(source_path)).expanduser().is_dir():
            return need("not_set_up", "还没完成接入", "先运行 setup --json。")
        apply_prefs(config_path, config, args, result, steps, include_me=True)
        result["status"] = "ready"
        return result, EXIT_OK

    from .install import preflight

    result["preflight"] = [c for c in preflight()["checks"] if not c["ok"]]
    tool_dir = resolve_tool_dir(args.tool_dir, config)
    result["tool_dir"] = str(tool_dir)
    ensure_tool(tool_dir, args.repo or DEFAULT_REPO, steps)
    py = ensure_venv(tool_dir, steps)

    roots = find_wechat_roots(args.wechat_data, home=home)
    if not roots:
        return need("wechat_data_missing", "没有找到微信 4.x 数据（message_0.db）",
                    "先在本机登录电脑版微信；如果改过存储位置，用 --wechat-data 指定 xwechat_files 目录。")
    root = roots[0]
    account_dir = newest_account(root)
    account = account_dir.name
    result["wechat_data"] = str(root)
    result["account"] = account
    ensure_default_location(root, home, steps)

    key = tool_dir / KEY_FILE
    extracted = False
    if args.extract_key or not _key_file_ok(key):
        if not args.extract_key:
            return need("extract_key", "还没有数据库密钥，需要取钥一次",
                        "取钥会关闭微信；用户同意后运行 setup --extract-key，看到提示时在桌面双击打开微信并登录。")
        ok, tail = run_extract(py, tool_dir, args.key_wait)
        if not ok:
            result["extract_tail"] = tail
            return need("extract_key_failed", "没有捕获到密钥",
                        "确认微信是从桌面双击启动的，再运行 setup --extract-key；仍失败时用管理员 PowerShell 重试。")
        extracted = True
        steps.add("取钥", "ok", f"已写入 {key.name}（内容不显示）")
    else:
        steps.add("取钥", "skip", "已有密钥文件")

    if not args.skip_decrypt:
        dec = run_decrypt(py, tool_dir)
        if dec["returncode"] != 0 or dec["decrypted"] == 0:
            result["decrypt_tail"] = dec["tail"]
            if not extracted:
                return need("key_stale", "现有密钥解不开当前数据库（微信升级或换了账号）",
                            "用户同意后运行 setup --extract-key 重新取钥。")
            raise WSError("setup_failed", "取钥成功但解密失败", details={"tail": dec["tail"]})
        steps.add("解密", "ok", f"{dec['decrypted']} 个库，跳过 {dec['skipped']} 个")
    else:
        steps.add("解密", "skip", "--skip-decrypt")

    decrypted_root = tool_dir / "decrypted"
    if not (decrypted_root / account).is_dir():
        raise WSError("setup_failed", f"未找到解密产物 {decrypted_root / account}")

    tz_name = config.get("timezone") or "Asia/Shanghai"
    wxid, nick = detect_self(decrypted_root, account, tz_name)
    current_ids = [str(i) for i in (config.get("me") or {}).get("ids") or [] if i]
    current_names = _real_names((config.get("me") or {}).get("names") or [])
    ids = args.me_id or current_ids or ([wxid] if wxid else [])
    names = args.me_name or current_names or ([nick] if nick else [])
    names_auto = not args.me_name and not current_names and bool(nick)

    updates: list[tuple[str, str, Any]] = [
        ("source", "type", "decrypted_dir"),
        ("source", "path", decrypted_root.as_posix()),
        ("source", "account", account),
        ("refresh", "command", [py.as_posix(), DECRYPT_SCRIPT]),
        ("refresh", "cwd", tool_dir.as_posix()),
        ("me", "ids", ids),
        ("me", "names", names),
    ]
    changed = write_config(config_path, updates)
    steps.add("配置", "updated" if changed else "ok", str(config_path))

    from .sources import open_source

    new_config = load_config(str(config_path))
    with open_source(new_config) as source:
        doctor = source.doctor()
    result["source"] = doctor
    result["me"] = {"ids": ids, "names": names, "names_auto_detected": names_auto}
    steps.add("体检", "ok", f"联系人 {doctor.get('contacts')} / 群 {doctor.get('groups')}，最新消息 {doctor.get('latest')}")

    if names_auto:
        result["suggestions"].append(
            f"已用微信昵称“{nick}”识别“与我相关”；如果你在群里改了群昵称，请告诉我，用 setup --me-name 补上。")
    elif not names:
        result["suggestions"].append("没有识别到你的昵称，“与我相关”只能靠 wxid 匹配；可用 setup --me-name 补上。")
    apply_prefs(config_path, new_config, args, result, steps, include_me=False)
    return result, EXIT_OK


# ---------------------------------------------------------------- 用户偏好（选群 / 风格 / 定时）
PREF_FLAGS = ("group_set", "remove_group_set", "theme", "format", "schedule_skip", "me_name", "me_id")


def _has_prefs(args: Any) -> bool:
    return any(getattr(args, f, None) for f in PREF_FLAGS)


def apply_prefs(config_path: Path, config: dict[str, Any], args: Any, result: dict[str, Any], steps: Steps,
                *, include_me: bool) -> dict[str, Any]:
    from .onboarding import (check_render_prefs, group_set_key, is_sample_group_set, load_state, onboarding,
                             resolve_for_set, save_state)

    state = load_state(config_path)
    updates: list[tuple[str, str, Any]] = []
    sets = config.get("group_sets") or {}

    if getattr(args, "remove_group_set", None):
        name = group_set_key(args.remove_group_set)
        if name not in sets:
            raise WSError("group_set_unknown", f"没有名为“{name}”的群集合", details=sorted(sets))
        updates.append(("group_sets", name, REMOVE))
    if getattr(args, "group_set", None):
        if not getattr(args, "chats", None):
            raise WSError("setup_invalid", "--group-set 需要同时用 --chats 给出群名或群 ID")
        name = group_set_key(args.group_set)
        resolved = resolve_for_set(config, args.chats)
        updates.append(("group_sets", name, [r["id"] for r in resolved]))
        for k, v in sets.items():
            if is_sample_group_set(k, v):
                updates.append(("group_sets", k, REMOVE))
        result["group_set"] = {"name": name, "chats": resolved}

    themes, fmts = check_render_prefs(getattr(args, "theme", None) or [], getattr(args, "format", None) or [])
    if themes:
        updates.append(("render", "themes", themes))
        state["theme_confirmed"] = True
    if fmts:
        updates.append(("render", "formats", fmts))

    if getattr(args, "schedule_skip", False):
        state["schedule"] = "declined"
    if include_me:
        if getattr(args, "me_name", None):
            updates.append(("me", "names", args.me_name))
        if getattr(args, "me_id", None):
            updates.append(("me", "ids", args.me_id))

    if updates:
        changed = write_config(config_path, updates)
        steps.add("偏好", "updated" if changed else "ok", "、".join(sorted({u[0] for u in updates})))
    save_state(config_path, state)
    new_config = load_config(str(config_path))

    result["onboarding"] = onboarding(new_config, state)
    return new_config
