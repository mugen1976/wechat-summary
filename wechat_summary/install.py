"""install：把本技能装进 Agent（默认 Codex），并做环境预检、补齐本项目依赖。

- Codex：链接到 ~/.agents/skills/wechat-summary（官方用户级目录，Codex 跟随目录联接）
- Claude Code：~/.claude/skills/wechat-summary
- With：~/.bg-agent/config-with-app/skills/wechat-summary
Windows 上用目录联接（mklink /J，不需要管理员），其他系统用符号链接。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .errors import EXIT_OK, EXIT_PARTIAL, WSError

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_NAME = "wechat-summary"
AGENT_DIRS = {
    "codex": Path("~/.agents/skills"),
    "claude": Path("~/.claude/skills"),
    "with": Path("~/.bg-agent/config-with-app/skills"),
}


# ---------------------------------------------------------------- 预检
def find_codex() -> str | None:
    """Codex CLI 或桌面版自带的 codex.exe（桌面版升级后目录名会变，取最新的）。"""
    for name in ("codex", "codex.cmd", "codex.exe"):
        found = shutil.which(name)
        if found:
            return found
    local = os.environ.get("LOCALAPPDATA")
    if local:
        exes = sorted(Path(local, "OpenAI", "Codex", "bin").glob("*/codex.exe"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
        if exes:
            return str(exes[0])
    return None


def preflight() -> dict[str, Any]:
    from .render import find_browser

    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, required: bool = True, fix: str = "") -> None:
        checks.append({"name": name, "ok": ok, "required": required, "detail": detail, "fix": fix})

    v = sys.version_info
    add("Python", v >= (3, 10), f"{v.major}.{v.minor}.{v.micro}（{sys.executable}）",
        fix="Python 3.10 이상 설치: winget install Python.Python.3.12")
    if v < (3, 14):
        try:
            import zstandard  # noqa: F401

            add("zstandard", True, "설치됨")
        except ImportError:
            add("zstandard", False, "설치되지 않음 (긴 WeChat 메시지를 읽는 데 필요)", fix="install 명령으로 zstandard를 설치합니다.")
    else:
        add("zstandard", True, "Python 3.14 이상에 compression.zstd 포함")
    git = shutil.which("git")
    add("git", bool(git), git or "Git을 찾지 못했습니다. setup은 소스 ZIP을 사용합니다.", required=False)
    browser = find_browser()
    add("Chrome/Edge", bool(browser), browser or "브라우저를 찾지 못했습니다. Markdown과 HTML은 생성할 수 있습니다.", required=False)
    codex = find_codex()
    add("Codex", bool(codex), codex or "Codex 실행 파일을 찾지 못해 예약 작업에서 Codex를 실행할 수 없습니다.", required=False)
    skill_md = REPO_ROOT / "SKILL.md"
    bom = skill_md.read_bytes()[:3] == b"\xef\xbb\xbf" if skill_md.is_file() else False
    add("SKILL.md", skill_md.is_file() and not bom, "UTF-8 BOM이 있어 Codex에서 읽을 수 없습니다." if bom else str(skill_md))
    return {"ok": all(c["ok"] for c in checks if c["required"]), "checks": checks}


def ensure_deps(checks: list[dict[str, Any]]) -> list[str]:
    done: list[str] = []
    for c in checks:
        if c["name"] == "zstandard" and not c["ok"]:
            proc = subprocess.run([sys.executable, "-m", "pip", "install", "--user", "--disable-pip-version-check",
                                   "-q", "zstandard>=0.22"], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
            if proc.returncode != 0:
                raise WSError("install_failed", "zstandard 설치에 실패했습니다.", details={"stderr": proc.stderr[-800:]})
            c.update(ok=True, detail="자동 설치 완료")
            done.append("zstandard")
    return done


# ---------------------------------------------------------------- 链接
def _points_to(link: Path, target: Path) -> bool:
    try:
        return os.path.normcase(str(link.resolve())) == os.path.normcase(str(target.resolve()))
    except OSError:
        return False


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if is_junction and is_junction():
        return True
    try:
        return bool(os.readlink(path))
    except (OSError, ValueError):
        return False


def link_skill(base: Path, force: bool = False) -> dict[str, Any]:
    base = base.expanduser()
    dest = base / SKILL_NAME
    if dest.exists() or _is_link(dest):
        if _points_to(dest, REPO_ROOT):
            return {"path": str(dest), "status": "ok"}
        if not force:
            raise WSError("install_conflict", f"{dest}에 다른 스킬이 있습니다.",
                          hint="교체 여부를 확인한 뒤 --force를 사용하세요. 기존 링크는 제거되고 일반 폴더는 .bak으로 이름이 바뀝니다.")
        if _is_link(dest):
            os.rmdir(dest) if os.name == "nt" else dest.unlink()
        else:
            backup = dest.with_name(dest.name + ".bak")
            if backup.exists():
                shutil.rmtree(backup)
            dest.rename(backup)
    base.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(dest), str(REPO_ROOT)], capture_output=True)
        if proc.returncode != 0:
            raise WSError("install_failed", f"디렉터리 연결을 만들지 못했습니다: {dest}",
                          details={"stderr": proc.stderr.decode("gbk", "replace")[-300:]})
    else:
        dest.symlink_to(REPO_ROOT, target_is_directory=True)
    return {"path": str(dest), "status": "linked"}


# 判断某个 Agent 是否装在本机：看它的用户级配置目录是否存在
AGENT_HOMES = {
    "codex": (Path("~/.codex"), Path("~/.agents")),
    "claude": (Path("~/.claude"),),
    "with": (Path("~/.bg-agent/config-with-app"),),
}


def resolve_agents(requested: list[str] | None) -> tuple[list[str], set[str]]:
    """返回 (要安装的 Agent, 其中用户明确点名的 Agent)。

    auto：总是装 Codex（优先适配），再加上本机检测到的 Claude Code / With；
    auto 带出来的 Agent 遇到同名技能冲突时只跳过，不报错。
    """
    names: list[str] = []
    for item in requested or ["codex"]:
        names += [x.strip().lower() for x in str(item).split(",") if x.strip()]
    explicit: set[str] = set()
    out: list[str] = []

    def add(name: str, is_explicit: bool) -> None:
        if name not in out:
            out.append(name)
        if is_explicit:
            explicit.add(name)

    for name in names:
        if name == "all":
            for a in AGENT_DIRS:
                add(a, True)
        elif name == "auto":
            add("codex", False)
            for a, homes in AGENT_HOMES.items():
                if any(h.expanduser().is_dir() for h in homes):
                    add(a, False)
        elif name in AGENT_DIRS:
            add(name, True)
        else:
            raise WSError("install_failed", f"지원하지 않는 에이전트: {name}. 가능한 값은 {', '.join(AGENT_DIRS)}, all, auto입니다.")
    return out, explicit


def run_install(args: Any) -> tuple[dict[str, Any], int]:
    agents, explicit = resolve_agents(args.agent)
    pre = preflight()
    installed = ensure_deps(pre["checks"])
    pre["ok"] = all(c["ok"] for c in pre["checks"] if c["required"])
    result: dict[str, Any] = {"ok": pre["ok"], "skill_dir": str(REPO_ROOT), "preflight": pre["checks"],
                              "installed_deps": installed, "links": {}}
    if not pre["ok"]:
        result["status"] = "needs_user"
        return result, EXIT_PARTIAL
    skipped: dict[str, str] = {}
    for agent in agents:
        try:
            info = link_skill(AGENT_DIRS[agent], force=args.force and agent in explicit)
        except WSError as exc:
            if agent in explicit or exc.code != "install_conflict":
                raise
            skipped[agent] = exc.message
            continue
        info["skill_md"] = str(Path(info["path"]) / "SKILL.md")
        result["links"][agent] = info
    if skipped:
        result["skipped"] = skipped
    if not result["links"]:
        raise WSError("install_conflict", "모든 대상에 같은 이름의 스킬이 있습니다.",
                      hint="교체 여부를 확인한 뒤 --agent로 대상을 지정하고 --force를 사용하세요.", details={"skipped": skipped})
    skill_md = REPO_ROOT / "SKILL.md"
    result["status"] = "ready"
    result["skill_md"] = str(skill_md)
    result["next"] = (f"재시작할 필요가 없습니다. {skill_md}에서 초기 설정을 확인하세요. "
"데이터 소스, 보고서 대상, 테마, 예약을 설정할 수 있습니다. "
                      "Codex에서 ‘그룹 일간 보고서 만들어 줘’라고 요청하거나 $wechat-summary를 입력하세요.")
    result["update"] = "같은 설치 명령으로 스킬을 업데이트할 수 있습니다. Git 설치는 pull을 사용하고 ZIP 설치는 소스 폴더를 교체합니다."
    return result, EXIT_OK
