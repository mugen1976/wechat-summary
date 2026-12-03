"""refresh：调用用户配置的外部解密命令刷新明文镜像。

本项目不内置取钥或解密逻辑，只负责按配置执行命令并记录结果。
命令输出可能包含路径等信息，但绝不应包含密钥；这里仍做一次十六进制长串脱敏。
"""
from __future__ import annotations

import re
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any

from ..errors import WSError

HEX_SECRET_RE = re.compile(r"\b[0-9a-fA-F]{32,}\b")


def _split_command(command: Any) -> list[str]:
    if isinstance(command, list):
        return [str(c) for c in command]
    text = str(command).strip()
    if not text:
        return []
    return shlex.split(text, posix=False) if "\\" in text else shlex.split(text)


def _scrub(text: str) -> str:
    return HEX_SECRET_RE.sub("[redacted]", text or "")


def run_refresh(config: dict[str, Any]) -> dict[str, Any]:
    refresh = config.get("refresh") or {}
    argv = [a.strip('"') for a in _split_command(refresh.get("command"))]
    if not argv:
        raise WSError("refresh_not_configured", "refresh.command가 설정되어 있지 않습니다.")
    cwd = Path(refresh["cwd"]).expanduser() if refresh.get("cwd") else None
    if cwd and not cwd.is_dir():
        raise WSError("refresh_not_configured", f"refresh.cwd 폴더가 없습니다: {cwd}")
    timeout = int(refresh.get("timeout_seconds") or 1800)
    started = time.monotonic()
    try:
        proc = subprocess.run(argv, cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except FileNotFoundError as exc:
        raise WSError("refresh_failed", f"실행 파일을 찾을 수 없습니다: {argv[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise WSError("refresh_failed", f"외부 복호화 명령이 {timeout}초 안에 끝나지 않았습니다.") from exc
    elapsed = round(time.monotonic() - started, 1)
    tail = _scrub("\n".join((proc.stdout or "").strip().splitlines()[-8:]))
    if proc.returncode != 0:
        raise WSError("refresh_failed", f"외부 복호화 명령 종료 코드 {proc.returncode}",
                      details={"stdout_tail": tail, "stderr_tail": _scrub((proc.stderr or "")[-1200:])})
    return {"ok": True, "returncode": proc.returncode, "elapsed_seconds": elapsed, "stdout_tail": tail}
