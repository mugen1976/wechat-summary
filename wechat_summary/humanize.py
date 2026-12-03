"""명령 결과를 읽기 쉬운 텍스트로 표시한다."""
from __future__ import annotations

from typing import Any


def _kv(label: str, value: Any) -> str:
    return f"{label}: {value}"


def format_human(command: str, p: dict[str, Any]) -> str:
    fn = globals().get("_fmt_" + command.replace("-", "_"))
    if fn:
        return fn(p)
    import json

    return json.dumps(p, ensure_ascii=False, indent=2, default=str)


def _fmt_setup(p):
    title = {"ready": "연결 설정 완료", "needs_user": "연결 설정을 계속하려면 확인이 필요합니다."}.get(p.get("status"), str(p.get("status")))
    lines = [title]
    for s in p.get("steps", []):
        lines.append(f"- {s['name']}: {s['status']}" + (f" ({s['detail']})" if s.get("detail") else ""))
    for n in p.get("needs", []):
        lines.append(f"확인할 항목　{n['message']}")
        lines.append(f"  진행 방법　{n['how']}")
    if p.get("extract_tail"):
        lines.append("키 처리 로그의 마지막 부분\n" + p["extract_tail"])
    if p.get("decrypt_tail"):
        lines.append("복호화 로그의 마지막 부분\n" + p["decrypt_tail"])
    me = p.get("me")
    if me:
        lines.append(_kv("내 계정 정보", f"wxid {', '.join(me['ids']) or '없음'} · 별명 {', '.join(me['names']) or '없음'}"))
    for s in p.get("suggestions", []):
        lines.append("제안　" + s)
    lines.extend(_onboarding_lines(p.get("onboarding")))
    return "\n".join(lines)


ONBOARD_LABELS = {"groups": "보고서 대상 그룹", "theme": "보고서 테마", "schedule": "예약 작업"}


def _onboarding_lines(o):
    if not o:
        return []
    head = "설정 완료" if o.get("complete") else "남은 항목　" + ", ".join(ONBOARD_LABELS[k] for k in o["pending"])
    lines = ["초기 설정 상태　" + head]
    for k, item in o["items"].items():
        mark = "x" if item["done"] else " "
        lines.append(f"  [{mark}] {ONBOARD_LABELS[k]}: {item['value']}")
    n = o.get("next")
    if n:
        lines.append("다음 선택　" + n["ask"])
        lines.append("  진행 방법　" + n["how"])
        for c in n.get("candidates") or []:
            lines.append(f"  - {c.get('remark') or c['name']} ({c['id']}, {c.get('member_count') or '?'}명, 최근 {c.get('last_time')})")
    return lines


def _fmt_install(p):
    lines = ["설치 완료" if p.get("status") == "ready" else "설치에 필요한 구성 요소가 없습니다."]
    for c in p.get("preflight", []):
        mark = "ok" if c["ok"] else ("누락" if c["required"] else "선택 항목, 준비되지 않음")
        fix = f" 해결 방법　{c['fix']}" if not c["ok"] and c.get("fix") else ""
        lines.append(f"- {c['name']}: {mark} ({c['detail']}){fix}")
    for agent, info in p.get("links", {}).items():
        lines.append(f"- {agent}: {info['status']} {info['skill_md']}")
    for agent, why in (p.get("skipped") or {}).items():
        lines.append(f"- {agent}: 건너뜀 ({why})")
    if p.get("next"):
        lines.append("다음 단계　" + p["next"])
    return "\n".join(lines)


def _fmt_previews(p):
    lines = ["미리보기　" + p["gallery"]]
    for t in p["themes"]:
        lines.append(f"- {t['name']}: {t['label']}  {t['description']}")
    lines.append("현재 기본 테마　" + ", ".join(p.get("current_default") or []))
    return "\n".join(lines)


def _fmt_schedule(p):
    import json

    if "schedules" in p:
        if not p["schedules"]:
            return "예약 작업이 없습니다."
        out = []
        for s in p["schedules"]:
            last = s.get("last_run") or {}
            nxt = (s.get("task") or {}).get("next", "?")
            out.append(f"- {s['name']}: {s['summary']} · 다음 실행 {nxt} · 최근 실행 {last.get('status', '실행 기록 없음')}")
        return "\n".join(out)
    if "schedule" in p:
        return f"생성 완료　{p['schedule']['summary']}\n{p.get('note', '')}"
    return json.dumps(p, ensure_ascii=False, indent=2, default=str)


def _fmt_doctor(p):
    s = p.get("source", {})
    lines = ["데이터 소스 확인 완료" if s.get("ok", True) else "데이터 소스를 확인하세요."]
    lines.append(_kv("설정 파일", p.get("config_path") or "파일 없음 (기본값 사용)"))
    lines.append(_kv("데이터 소스 유형", s.get("type")))
    if s.get("layout"):
        lines.append(_kv("폴더 구조", s.get("layout")))
    if s.get("root"):
        lines.append(_kv("폴더", s.get("root")))
    if "message_dbs" in s:
        lines.append(_kv("메시지 DB 파일", f"{s.get('message_dbs')}개 중 읽을 수 있는 파일 {s.get('readable_message_dbs')}개"))
    lines.append(_kv("연락처 / 그룹", f"{s.get('contacts', '?')} / {s.get('groups', '?')}"))
    if s.get("earliest") or s.get("latest"):
        lines.append(_kv("메시지 기간", f"{s.get('earliest')} ~ {s.get('latest')}"))
    for w in s.get("warnings", []):
        lines.append("주의　" + w)
    lines.append(_kv("사용 가능한 테마", ", ".join(p.get("themes", []))))
    lines.append(_kv("내 계정 정보", "설정 완료" if p.get("me_configured") else "설정 없음 (나와 관련된 내용 생략)"))
    lines.extend(_onboarding_lines(p.get("onboarding")))
    return "\n".join(lines)


def _fmt_refresh(p):
    return f"갱신 완료 ({p.get('elapsed_seconds')}초, 종료 코드 {p.get('returncode')})"


def _fmt_list_chats(p):
    rows = [f"전체 {p['total']}개 중 {len(p['chats'])}개 표시"]
    for c in p["chats"]:
        count = c.get("member_count")
        rows.append(f"- {c['name']}  [{c['id']}]  참여자 {count if count is not None else '?'}  최근 {c.get('last_time') or '없음'}")
    return "\n".join(rows)


def _fmt_prepare(p):
    lines = [f"작성 자료 생성　{p['run_dir']}"]
    for r in p.get("reports", []):
        lines.append(f"- {r['title']}: {r['message_count']}건 중 작성 자료 {r['material_count']}건 → {r['dir']}")
    lines.append("material.md를 읽고 지침에 따라 semantic.json을 작성한 뒤 validate를 실행하세요.")
    return "\n".join(lines)


def _fmt_validate(p):
    if p.get("ok"):
        lines = [f"검증 완료. report.json {len(p.get('reports', []))}개를 생성했습니다."]
        for w in p.get("warnings", []):
            lines.append("안내　" + w)
        return "\n".join(lines)
    lines = ["검증에서 발견한 문제"]
    for e in p.get("errors", []):
        lines.append(f"- {e}")
    return "\n".join(lines)


def _fmt_render(p):
    lines = [f"렌더링 상태　{p.get('status')}"]
    for f in p.get("files", []):
        lines.append(f"- {f}")
    for w in p.get("warnings", []):
        lines.append("주의　" + w)
    return "\n".join(lines)


def _fmt_list_themes(p):
    return "\n".join(f"- {t['name']}: {t.get('label', '')}  {t.get('description', '')}" for t in p["themes"])
