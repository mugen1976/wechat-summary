"""WeChat 데이터 소스와 보고서 기본 설정을 관리한다.

외부 도구에서 생성한 평문 사본을 찾아 설정에 기록한다.
설정 단계는 다음과 같다.

1. 외부 도구의 가상 환경과 의존성을 준비한다.
2. 인수, 환경 변수, WeChat 설정, 기본 폴더 순서로 데이터 경로를 확인한다.
3. 데이터 폴더가 기본 위치에 없으면 디렉터리 연결을 사용할 수 있다.
4. 외부 도구가 필요하면 진행 상태를 보고한다.
5. 보고서 입력으로 사용할 평문 사본을 준비한다.
6. ~/.wechat-report/config.yaml에 데이터 소스, 갱신 명령, 내 wxid와 별명을 저장한다.
7. 새 설정으로 데이터 소스를 확인한다.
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


# ---------------------------------------------------------------- 외부 도구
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
    raise WSError("setup_failed", f"외부 도구 다운로드 실패: {last}")


def ensure_tool(tool_dir: Path, repo: str, steps: Steps) -> None:
    if _tool_ready(tool_dir):
        steps.add("외부 도구", "ok", f"{tool_dir}에 설치되어 있습니다.")
        return
    if tool_dir.exists() and any(tool_dir.iterdir()):
        raise WSError("setup_conflict", f"{tool_dir}에 다른 파일이 있습니다. --tool-dir에 다른 경로를 지정하세요.")
    tool_dir.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("git"):
        _log(f"{repo}을(를) {tool_dir}에 복제하는 중")
        proc = subprocess.run(["git", "clone", "--depth", "1", repo, str(tool_dir)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise WSError("setup_failed", "Git 복제에 실패했습니다.", details={"stderr": proc.stderr[-800:]})
    else:
        _log("Git을 찾지 못해 소스 ZIP을 다운로드합니다.")
        tool_dir.mkdir(parents=True, exist_ok=True)
        _download_zip(repo, tool_dir)
    if not _tool_ready(tool_dir):
        raise WSError("setup_failed", f"외부 도구에서 예상한 파일을 찾을 수 없습니다: {EXTRACT_SCRIPT}, {DECRYPT_SCRIPT}.")
    steps.add("외부 도구", "installed", str(tool_dir))


def ensure_venv(tool_dir: Path, steps: Steps) -> Path:
    py = _venv_python(tool_dir)
    created = False
    if not py.is_file():
        _log("가상 환경을 생성하는 중")
        proc = subprocess.run([sys.executable, "-m", "venv", str(tool_dir / ".venv")],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0 or not py.is_file():
            raise WSError("setup_failed", "가상 환경 생성에 실패했습니다.", details={"stderr": proc.stderr[-800:]})
        created = True
    check = subprocess.run([str(py), "-c", "import frida, Crypto, zstandard"], capture_output=True)
    if check.returncode != 0:
        _log("의존성을 설치하는 중: " + " ".join(PIP_DEPS) + " (처음에는 몇 분 걸릴 수 있음)")
        proc = subprocess.run([str(py), "-m", "pip", "install", "--disable-pip-version-check", "-q", *PIP_DEPS],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise WSError("setup_failed", "Python 의존성 설치에 실패했습니다.", details={"stderr": proc.stderr[-1200:]})
        steps.add("Python 의존성", "installed", ", ".join(PIP_DEPS))
    else:
        steps.add("Python 의존성", "ok", "기존 가상 환경 사용" if not created else "가상 환경 생성 완료")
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
        steps.add("데이터 폴더", "ok", f"{root} (기본 위치)")
        return
    if default.exists():
        if _same_path(default, root):
            steps.add("데이터 폴더", "ok", f"{root} (기존 디렉터리 연결 {default})")
            return
        if default.is_dir() and not any(default.iterdir()):
            default.rmdir()
        else:
            raise WSError(
                "setup_conflict",
                f"{default}이(가) 다른 데이터를 가리켜 {root}에 연결할 수 없습니다.",
                hint="해당 경로가 사용 중인지 확인한 뒤 설정에서 데이터 폴더를 확인하세요.",
            )
    default.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(default), str(root)], capture_output=True)
    if proc.returncode != 0 or not _same_path(default, root):
        raise WSError("setup_failed", f"디렉터리 연결 생성 실패: {default} -> {root}",
                      details={"stderr": proc.stderr.decode("gbk", "replace")[-400:]})
    steps.add("데이터 폴더", "linked", f"{root} (디렉터리 연결 {default} 생성)")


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
    _log("외부 도구에서 WeChat을 종료합니다. 이어지는 실행 상태를 확인하세요.")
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
    _log("데이터베이스 사본 생성 중 (원본 읽기 전용, 약 1분)")
    try:
        proc = subprocess.run([str(py), DECRYPT_SCRIPT], cwd=str(tool_dir), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, env=_child_env())
    except subprocess.TimeoutExpired as exc:
        raise WSError("setup_failed", f"복호화 제한 시간 {timeout}초를 초과했습니다.") from exc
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
        raise WSError("setup_unsupported", "setup은 Windows에서만 지원됩니다.",
                      hint="macOS에서는 사용할 데이터 소스의 경로를 source.path에 지정하세요.")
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
            return need("not_set_up", "연결 설정이 완료되지 않았습니다.", "데이터 소스 설정을 확인하세요.")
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
        return need("wechat_data_missing", "WeChat 4.x 데이터(message_0.db)를 찾을 수 없습니다.",
                    "PC WeChat 로그인 상태와 데이터 폴더 위치를 확인하세요.")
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
            return need("extract_key", "데이터베이스 키가 없습니다.",
                        "보고서에 사용할 평문 사본이나 메시지 JSON을 지정하세요.")
        ok, tail = run_extract(py, tool_dir, args.key_wait)
        if not ok:
            result["extract_tail"] = tail
            return need("extract_key_failed", "데이터베이스 키를 확인하지 못했습니다.",
                        "데이터 소스 설정을 확인하세요.")
        extracted = True
        steps.add("키 확인", "ok", f"{key.name} 파일에 저장했습니다.")
    else:
        steps.add("키 확인", "skip", "기존 키 파일 사용")

    if not args.skip_decrypt:
        dec = run_decrypt(py, tool_dir)
        if dec["returncode"] != 0 or dec["decrypted"] == 0:
            result["decrypt_tail"] = dec["tail"]
            if not extracted:
                return need("key_stale", "현재 키로 데이터베이스를 읽을 수 없습니다. WeChat 버전이나 계정이 바뀌었을 수 있습니다.",
                            "보고서에 사용할 데이터 소스를 확인하세요.")
            raise WSError("setup_failed", "키를 확인했으나 복호화에 실패했습니다.", details={"tail": dec["tail"]})
        steps.add("복호화", "ok", f"{dec['decrypted']}개 처리, {dec['skipped']}개 건너뜀")
    else:
        steps.add("복호화", "skip", "--skip-decrypt")

    decrypted_root = tool_dir / "decrypted"
    if not (decrypted_root / account).is_dir():
        raise WSError("setup_failed", f"평문 사본을 찾을 수 없습니다: {decrypted_root / account}")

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
    steps.add("설정", "updated" if changed else "ok", str(config_path))

    from .sources import open_source

    new_config = load_config(str(config_path))
    with open_source(new_config) as source:
        doctor = source.doctor()
    result["source"] = doctor
    result["me"] = {"ids": ids, "names": names, "names_auto_detected": names_auto}
    steps.add("상태 확인", "ok", f"연락처 {doctor.get('contacts')}명 / 그룹 {doctor.get('groups')}개, 최신 메시지 {doctor.get('latest')}")

    if names_auto:
        result["suggestions"].append(
            f"WeChat 별명 ‘{nick}’으로 나와 관련된 메시지를 찾습니다. 채팅방에서 쓰는 별명은 setup --me-name으로 추가할 수 있습니다.")
    elif not names:
        result["suggestions"].append("별명을 인식하지 못해 wxid로만 나와 관련된 메시지를 찾습니다. setup --me-name으로 별명을 추가할 수 있습니다.")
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
            raise WSError("group_set_unknown", f"‘{name}’ 그룹 모음을 찾을 수 없습니다.", details=sorted(sets))
        updates.append(("group_sets", name, REMOVE))
    if getattr(args, "group_set", None):
        if not getattr(args, "chats", None):
            raise WSError("setup_invalid", "--group-set을 사용할 때는 --chats에 그룹 이름이나 ID도 지정하세요.")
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
        steps.add("기본 설정", "updated" if changed else "ok", "、".join(sorted({u[0] for u in updates})))
    save_state(config_path, state)
    new_config = load_config(str(config_path))

    result["onboarding"] = onboarding(new_config, state)
    return new_config
