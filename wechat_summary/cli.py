"""명령줄 진입점. 모든 하위 명령은 --json을 지원한다."""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable

from . import __version__
from .config import load_config, redact
from .errors import EXIT_FAIL, EXIT_OK, WSError

PERIODS = ("daily", "weekly", "monthly", "custom")


def _csv_list(values: list[str] | None) -> list[str]:
    result: list[str] = []
    for value in values or []:
        result.extend(v.strip() for v in str(value).split(",") if v.strip())
    return result


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--config", help="설정 파일 경로 (기본값 ~/.wechat-report/config.yaml 또는 환경 변수 WS_CONFIG)")
    p.add_argument("--json", action="store_true", help="결과를 JSON으로 출력")


def _add_source(p: argparse.ArgumentParser) -> None:
    p.add_argument("--source-dir", help="이번 실행에서 source.path 대신 사용할 평문 사본 폴더")
    p.add_argument("--source-json", help="오프라인 입력으로 메시지 JSON 파일 사용")
    p.add_argument("--account", help="사본에 계정이 여러 개일 때 계정 폴더 이름 일부로 선택")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wechat-summary",
        description="로컬 WeChat 대화에서 일간, 주간, 월간 보고서를 만듭니다. 데이터 소스는 읽기 전용입니다.",
    )
    parser.add_argument("--version", action="version", version=f"wechat-summary {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("setup", help="WeChat 데이터 소스를 설정하고 연결 상태 확인")
    _add_common(p)
    p.add_argument("--extract-key", action="store_true",
                   help="외부 도구의 키 추출 기능 허용 (WeChat 종료)")
    p.add_argument("--key-wait", type=int, default=180, help="키 추출 시 WeChat 재시작 대기 시간(초)")
    p.add_argument("--tool-dir", help="외부 도구 폴더 (기본값 refresh.cwd 또는 ~/.wechat-report/wechat-decrypt)")
    p.add_argument("--repo", help="외부 도구의 저장소 주소 (기본값 WeinanHu/wechat-decrypt)")
    p.add_argument("--wechat-data", help="WeChat 데이터 폴더 (xwechat_files 또는 상위 폴더, 기본값 자동 검색)")
    p.add_argument("--skip-decrypt", action="store_true", help="복호화 없이 설정만 갱신")
    p.add_argument("--me-name", action="append", help="내 채팅방 별명 (여러 번 지정 가능, 자동 인식 값보다 우선)")
    p.add_argument("--me-id", action="append", help="내 wxid (여러 번 지정 가능, 기본값 계정 폴더에서 인식)")
    p.add_argument("--group-set", help="저장할 그룹 모음 이름 (--chats와 함께 사용)")
    p.add_argument("--chats", action="append", help="모음에 넣을 그룹 이름 또는 ID (여러 번 지정하거나 쉼표로 구분)")
    p.add_argument("--remove-group-set", help="그룹 모음 삭제")
    p.add_argument("--theme", action="append", help="기본 테마 설정 (여러 개 지정 가능, all은 전체)")
    p.add_argument("--format", action="append", help="기본 출력 형식 (md, html, png 중 선택)")
    p.add_argument("--schedule-skip", action="store_true", help="예약 보고서를 사용하지 않도록 기록")
    p.add_argument("--status", dest="status_only", action="store_true", help="초기 설정 상태와 다음 단계를 표시")

    p = sub.add_parser("install", help="실행 환경을 확인하고 에이전트의 skills 폴더에 스킬 설치")
    _add_common(p)
    p.add_argument("--agent", action="append", help="대상 에이전트: codex, claude, with, all, auto (기본값 codex, auto는 Codex와 감지된 에이전트)")
    p.add_argument("--force", action="store_true", help="같은 이름의 기존 스킬 교체")

    p = sub.add_parser("previews", help="예시 데이터로 전체 테마 비교 페이지 만들기")
    _add_common(p)
    p.add_argument("--out", help="출력 폴더 (기본값 ~/.wechat-report/previews)")
    p.add_argument("--png", action="store_true", help="PNG 긴 이미지도 생성 (Chrome 또는 Edge 필요)")

    p = sub.add_parser("schedule", help="Windows 작업 스케줄러로 보고서 생성 예약")
    ssub = p.add_subparsers(dest="schedule_cmd", required=True)
    sp = ssub.add_parser("add", help="예약 작업 추가 또는 교체")
    _add_common(sp)
    sp.add_argument("--name", required=True, help="예약 작업 이름 (예: team-daily)")
    sp.add_argument("--group-set", help="설정에 저장된 그룹 모음 이름")
    sp.add_argument("--chats", action="append", help="그룹 이름 또는 ID 직접 지정")
    sp.add_argument("--period", choices=("daily", "weekly", "monthly"), default="daily")
    sp.add_argument("--time", default="09:00", help="실행 시각 (HH:MM)")
    sp.add_argument("--weekday", help="주간 보고서 실행 요일 (기본값 monday)")
    sp.add_argument("--monthday", type=int, help="월간 보고서 실행일 (기본값 1일)")
    sp.add_argument("--mode", choices=("merged", "separate"), default="merged")
    sp.add_argument("--runner", choices=("codex", "claude", "stats"), help="기본값 codex. stats는 통계 보고서만 생성")
    sp.add_argument("--theme", action="append", help="기본 테마 대신 사용할 테마")
    sp.add_argument("--format", action="append", help="기본 출력 형식 대신 사용할 형식")
    sp.add_argument("--dry-run", action="store_true", help="등록할 작업만 출력")
    sp = ssub.add_parser("list", help="예약 작업 목록과 다음 실행 시각, 최근 실행 결과 표시")
    _add_common(sp)
    sp = ssub.add_parser("remove", help="예약 작업 삭제")
    _add_common(sp)
    sp.add_argument("--name", required=True)
    sp = ssub.add_parser("run", help="예약 작업을 즉시 한 번 실행")
    _add_common(sp)
    sp.add_argument("--name", required=True)
    sp.add_argument("--force", action="store_true", help="실행 이력이나 예약일과 관계없이 최근 회차 다시 생성")
    sp.add_argument("--dry-run", action="store_true", help="실행할 에이전트 명령과 프롬프트만 출력")
    p = sub.add_parser("doctor", help="데이터 소스의 가독성, 기간, 설정 확인")
    _add_common(p)
    _add_source(p)

    p = sub.add_parser("refresh", help="설정된 외부 명령으로 평문 사본 갱신")
    _add_common(p)

    p = sub.add_parser("list-chats", help="채팅방 이름, ID, 참여자 수, 최근 메시지 시각 표시")
    _add_common(p)
    _add_source(p)
    p.add_argument("--filter", default="", help="이름, 메모, ID를 검색어로 필터링")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--all-chats", action="store_true", help="1:1 채팅도 포함 (기본값 그룹 채팅만 표시)")

    p = sub.add_parser("prepare", help="메시지와 통계를 수집해 보고서 작성 자료 만들기")
    _add_common(p)
    _add_source(p)
    p.add_argument("--chats", action="append", help="채팅방 이름 또는 ID (여러 번 지정하거나 쉼표로 구분)")
    p.add_argument("--group-set", help="group_sets에 저장된 모음 이름")
    p.add_argument("--period", choices=PERIODS, default="daily")
    p.add_argument("--date", help="보고서 기간에 속하는 날짜 (YYYY-MM-DD). 해당 일, 주, 월을 선택")
    p.add_argument("--since", help="사용자 지정 기간 시작 (포함, 예: 2026-10-01 또는 2026-10-01T08:00)")
    p.add_argument("--until", help="사용자 지정 기간 종료 (제외)")
    p.add_argument("--mode", choices=("merged", "separate"), default="merged", help="여러 대화를 통합하거나 각각 출력")
    p.add_argument("--out-root", help="출력 상위 폴더 (기본값 output.root)")
    p.add_argument("--now", help=argparse.SUPPRESS)

    p = sub.add_parser("validate", help="semantic.json을 검증하고 report.json 생성")
    _add_common(p)
    p.add_argument("--run", required=True, help="prepare에서 생성한 출력 폴더")
    p.add_argument("--semantic", help="요약 파일 경로 (기본값 <run>/semantic.json)")

    p = sub.add_parser("render", help="테마를 적용해 Markdown, HTML, PNG 출력")
    _add_common(p)
    p.add_argument("--run", required=True)
    p.add_argument("--theme", action="append", help="테마 이름 (여러 번 지정하거나 쉼표로 구분, all은 전체)")
    p.add_argument("--format", action="append", help="md, html, png 중 선택")
    p.add_argument("--stats-only", action="store_true", help="작성한 요약 없이 통계 보고서 생성")

    p = sub.add_parser("list-themes", help="사용 가능한 테마 표시")
    _add_common(p)
    return parser


# ---------------------------------------------------------------- 子命令
def _source_overrides(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "source_dir": getattr(args, "source_dir", None),
        "source_json": getattr(args, "source_json", None),
        "account": getattr(args, "account", None),
    }


def cmd_doctor(args, config):
    from .sources import open_source

    report: dict[str, Any] = {"ok": True, "config_path": config.get("_path"), "config": redact(_public_config(config))}
    with open_source(config, **_source_overrides(args)) as source:
        report["source"] = source.doctor()
    from .themes import list_themes

    report["themes"] = [t["name"] for t in list_themes()]
    report["me_configured"] = bool(config["me"]["ids"] or config["me"]["names"])
    from .config import resolve_config_path
    from .onboarding import load_state, onboarding

    report["onboarding"] = onboarding(config, load_state(resolve_config_path(args.config)), with_candidates=False)
    return report, EXIT_OK


def _public_config(config: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in config.items() if not k.startswith("_")}


def cmd_refresh(args, config):
    from .sources.refresh import run_refresh

    return run_refresh(config), EXIT_OK


def cmd_list_chats(args, config):
    from .sources import open_source

    with open_source(config, **_source_overrides(args)) as source:
        chats = source.list_chats(include_private=args.all_chats)
    keyword = args.filter.strip().lower()
    if keyword:
        chats = [c for c in chats if keyword in c.name.lower() or keyword in c.remark.lower() or keyword in c.id.lower()]
    chats.sort(key=lambda c: (c.last_time is None, -(c.last_time.timestamp() if c.last_time else 0)))
    total = len(chats)
    chats = chats[: max(1, args.limit)]
    return {"ok": True, "total": total, "chats": [c.to_dict() for c in chats]}, EXIT_OK


def cmd_prepare(args, config):
    from .prepare import prepare

    result = prepare(
        config,
        chats=_csv_list(args.chats),
        group_set=args.group_set,
        period=args.period,
        date=args.date,
        since=args.since,
        until=args.until,
        mode=args.mode,
        out_root=args.out_root,
        now=args.now,
        source_overrides=_source_overrides(args),
    )
    return result, EXIT_OK


def cmd_validate(args, config):
    from .semantic import validate_run

    return validate_run(args.run, args.semantic)


def cmd_render(args, config):
    from .render import render_run

    return render_run(
        config,
        args.run,
        themes=_csv_list(args.theme),
        formats=_csv_list(args.format),
        stats_only=args.stats_only,
    )


def cmd_list_themes(args, config):
    from .themes import list_themes

    return {"ok": True, "themes": list_themes()}, EXIT_OK


def cmd_setup(args, config):
    from .setup_env import run_setup

    args.me_name = _csv_list(args.me_name)
    args.me_id = _csv_list(args.me_id)
    args.chats = _csv_list(args.chats)
    args.theme = _csv_list(args.theme)
    args.format = _csv_list(args.format)
    return run_setup(config, args)


def cmd_install(args, config):
    from .install import run_install

    args.agent = _csv_list(args.agent)
    return run_install(args)


def cmd_previews(args, config):
    from .previews import build_previews

    return build_previews(config, args)


def cmd_schedule(args, config):
    from . import schedule

    if hasattr(args, "chats"):
        args.chats = _csv_list(args.chats)
    for key in ("theme", "format"):
        if hasattr(args, key):
            setattr(args, key, _csv_list(getattr(args, key)))
    handler = {"add": schedule.add_schedule, "list": schedule.cmd_list,
               "remove": schedule.remove_schedule, "run": schedule.run_schedule}[args.schedule_cmd]
    return handler(config, args)


COMMANDS: dict[str, Callable] = {
    "setup": cmd_setup,
    "install": cmd_install,
    "previews": cmd_previews,
    "schedule": cmd_schedule,
    "doctor": cmd_doctor,
    "refresh": cmd_refresh,
    "list-chats": cmd_list_chats,
    "prepare": cmd_prepare,
    "validate": cmd_validate,
    "render": cmd_render,
    "list-themes": cmd_list_themes,
}


# ---------------------------------------------------------------- 输出
def _human(command: str, payload: dict[str, Any]) -> str:
    from .humanize import format_human

    return format_human(command, payload)


def emit(command: str, payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n")
    else:
        sys.stdout.write(_human(command, payload) + "\n")


def _configure_stdio() -> None:
    import os

    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:  # pythonw（定时任务）没有控制台
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        payload, code = COMMANDS[args.command](args, config)
    except WSError as exc:
        if getattr(args, "json", False):
            emit(args.command, exc.to_dict(), True)
        else:
            sys.stderr.write(str(exc) + "\n")
        return EXIT_FAIL
    except KeyboardInterrupt:
        sys.stderr.write("취소했습니다.\n")
        return EXIT_FAIL
    emit(args.command, payload, args.json)
    return code


if __name__ == "__main__":
    sys.exit(main())
