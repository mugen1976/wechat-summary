"""首次接入的“需要用户拍板”部分：选群、报告风格、定时任务。

程序只记录用户的决定并给出下一步该问什么；问话由 Agent 完成。
决定保存在两处：
- config.yaml：group_sets、render.themes/formats（生效配置）
- state.json：用户明确拒绝/确认过的事项（例如“不要定时”“默认风格已确认”），避免反复追问
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .errors import WSError

FORMATS = ("md", "html", "png")
SAMPLE_GROUP_SET = ("ai-groups", ["AI 제품 토론방", "12345678901@chatroom"])
_LEGACY_SAMPLE_MEMBERS = ["AI 产品交流群", "12345678901@chatroom"]
ORDER = ("groups", "theme", "schedule")


# ---------------------------------------------------------------- 状态文件
def state_path(config_path: Path) -> Path:
    return config_path.parent / "state.json"


def load_state(config_path: Path) -> dict[str, Any]:
    try:
        return json.loads(state_path(config_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(config_path: Path, state: dict[str, Any]) -> None:
    path = state_path(config_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- YAML 编辑补充
def remove_yaml_key(text: str, section: str, key: str) -> str:
    """删除顶层 section 下的一级 key 及其子块。"""
    lines = text.splitlines()
    sec = next((i for i, line in enumerate(lines) if re.match(rf"^{re.escape(section)}:\s*(#.*)?$", line)), None)
    if sec is None:
        return text
    end = sec + 1
    while end < len(lines) and (not lines[end].strip() or lines[end][:1] in (" ", "\t")):
        end += 1
    for i in range(sec + 1, end):
        m = re.match(rf"^( +)(\"?){re.escape(key)}\2:(\s|$)", lines[i])
        if not m:
            continue
        indent = len(m.group(1))
        j = i + 1
        while j < end and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip()) > indent):
            j += 1
        while j > i + 1 and not lines[j - 1].strip():
            j -= 1
        del lines[i:j]
        return "\n".join(lines) + "\n"
    return text


def is_sample_group_set(name: str, members: Any) -> bool:
    return name == SAMPLE_GROUP_SET[0] and list(members or []) in (SAMPLE_GROUP_SET[1], _LEGACY_SAMPLE_MEMBERS)


def real_group_sets(config: dict[str, Any]) -> dict[str, list[str]]:
    return {k: v for k, v in (config.get("group_sets") or {}).items() if not is_sample_group_set(k, v)}


def group_set_key(name: str) -> str:
    name = name.strip()
    if not name or any(ch in name for ch in ":#\"'[]{},\n"):
        raise WSError("setup_invalid", f"그룹 모음 이름 {name!r}에 콜론, #, 따옴표, 괄호 또는 쉼표를 사용할 수 없습니다.")
    return name


# ---------------------------------------------------------------- 选群
def resolve_for_set(config: dict[str, Any], queries: list[str]) -> list[dict[str, Any]]:
    from .selection import resolve_one
    from .sources import open_source

    with open_source(config) as source:
        chats = source.list_chats(include_private=False)
    resolved, errors = [], []
    for q in queries:
        try:
            c = resolve_one(q, chats)
        except WSError as exc:
            errors.append({"query": q, "code": exc.code, "message": exc.message, "candidates": exc.details})
            continue
        if c.id not in {r["id"] for r in resolved}:
            resolved.append({"id": c.id, "name": c.name, "remark": c.remark})
    if errors:
        raise WSError(errors[0]["code"], "；".join(e["message"] for e in errors), details=errors,
                      hint="이름이 같으면 list-chats에서 그룹 ID를 확인해 지정하세요.")
    return resolved


def group_candidates(config: dict[str, Any], limit: int = 15) -> list[dict[str, Any]]:
    from .sources import open_source

    with open_source(config) as source:
        chats = source.list_chats(include_private=False)
    chats = [c for c in chats if c.last_time]
    chats.sort(key=lambda c: -c.last_time.timestamp())
    out = []
    for c in chats[:limit]:
        d = c.to_dict()
        out.append({k: d.get(k) for k in ("id", "name", "remark", "member_count", "last_time")})
    return out


def chat_names(config: dict[str, Any], ids: list[str]) -> list[str]:
    from .sources import open_source

    try:
        with open_source(config) as source:
            chats = {c.id: c for c in source.list_chats(include_private=False)}
    except WSError:
        return list(ids)
    return [(chats[i].remark or chats[i].name) if i in chats else i for i in ids]


# ---------------------------------------------------------------- 风格
def check_render_prefs(themes: list[str], formats: list[str]) -> tuple[list[str], list[str]]:
    from .themes import resolve_theme_names

    names = resolve_theme_names(themes, ["newspaper"]) if themes else []
    fmts = [f.lower() for f in formats]
    bad = [f for f in fmts if f not in FORMATS]
    if bad:
        raise WSError("setup_invalid", f"지원하지 않는 형식: {', '.join(bad)}. md, html, png 중 선택하세요.")
    if "png" in fmts and "html" not in fmts:
        fmts.append("html")
    if fmts and "md" not in fmts:
        fmts.insert(0, "md")
    return names, fmts


# ---------------------------------------------------------------- 进度
def onboarding(config: dict[str, Any], state: dict[str, Any], *, with_candidates: bool = True) -> dict[str, Any]:
    """按固定顺序给出每项是否已决定，以及下一步该问用户什么。"""
    from .schedule import list_schedules

    sets = real_group_sets(config)
    render = config.get("render") or {}
    schedules = list_schedules()
    items = {
        "groups": {"done": bool(sets), "value": {k: chat_names(config, v) for k, v in sets.items()} if sets else {}},
        "theme": {"done": bool(state.get("theme_confirmed")),
                  "value": {"themes": render.get("themes") or ["newspaper"], "formats": render.get("formats") or ["md", "html"]}},
        "schedule": {"done": bool(schedules) or state.get("schedule") == "declined",
                     "value": [s["name"] for s in schedules] if schedules else state.get("schedule", "undecided")},
    }
    pending = [k for k in ORDER if not items[k]["done"]]
    nxt: dict[str, Any] | None = None
    if pending:
        step = pending[0]
        nxt = {"step": step, **QUESTIONS[step]}
        if step == "groups" and with_candidates:
            try:
                nxt["candidates"] = group_candidates(config)
            except WSError as exc:
                nxt["candidates_error"] = exc.message
    return {"complete": not pending, "items": items, "pending": pending, "next": nxt}


QUESTIONS: dict[str, dict[str, str]] = {
    "groups": {
        "ask": "어떤 그룹의 보고서를 만들까요? 여러 그룹을 고르고 업무용 같은 모음 이름을 지정할 수 있습니다.",
        "how": "setup --group-set <모음_이름> --chats \"그룹A,그룹B\" --json (이름이 중복되면 candidates의 id 사용)",
    },
    "theme": {
        "ask": "어떤 기본 테마를 사용할까요? previews에서 테마 8종을 보고 PNG 출력 여부도 선택할 수 있습니다.",
        "how": "previews --json 결과의 gallery를 확인한 뒤 setup --theme <테마> [--format md,html,png] --json을 실행하세요.",
    },
    "schedule": {
        "ask": "자동으로 보고서를 만들까요? 예를 들어 매일 9시에 전날 보고서를 만들거나 매주 월요일에 지난주 보고서를 만들 수 있습니다.",
        "how": "예약하려면 schedule add --name <이름> --group-set <모음> --period daily --time 09:00 --json을 실행하세요. 건너뛰려면 setup --schedule-skip --json을 실행하세요.",
    },
}
