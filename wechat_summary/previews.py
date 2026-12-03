"""previews：用虚构示例数据把全部主题各渲染一份，生成一个可以并排对比的预览页，供用户挑选默认风格。"""
from __future__ import annotations

import html
import json
import shutil
from pathlib import Path
from typing import Any

from .errors import EXIT_OK, EXIT_PARTIAL, WSError

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = REPO_ROOT / "examples"
DEFAULT_OUT = Path("~/.wechat-report/previews")
DEMO_CHATS = ["48001001@chatroom", "48002002@chatroom"]


def build_previews(config: dict[str, Any], args: Any) -> tuple[dict[str, Any], int]:
    from .config import DEFAULTS, deep_merge
    from .prepare import prepare
    from .render import render_run
    from .semantic import validate_run
    from .themes import list_themes

    out = Path(args.out or DEFAULT_OUT).expanduser().resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    demo_cfg = deep_merge(DEFAULTS, {"me": {"ids": ["wxid_demo_self"], "names": ["阿栀"]}})
    demo_cfg["_path"] = None

    prep = prepare(demo_cfg, chats=DEMO_CHATS, group_set=None, period="weekly", date="2026-10-21", since=None,
                   until=None, mode="merged", out_root=str(out / "_run"), now="2026-10-26T09:00:00+08:00",
                   source_overrides={"source_json": str(EXAMPLES / "group-messages.json")})
    run_dir = Path(prep["run_dir"])
    shutil.copyfile(EXAMPLES / "semantic.weekly.json", run_dir / "report" / "semantic.json")
    checked, code = validate_run(str(run_dir))
    if code != EXIT_OK and not checked.get("ok", False):
        raise WSError("preview_failed", "예시 요약을 검증하지 못했습니다.", details=checked.get("errors"))
    themes = [t for t in list_themes()]
    formats = ["md", "html"] + (["png"] if args.png else [])
    status, rcode = render_run(demo_cfg, str(run_dir), themes=["all"], formats=formats, stats_only=False)

    items = []
    for t in themes:
        src = run_dir / "report" / f"report.{t['name']}.html"
        dst = out / f"{t['name']}.html"
        shutil.copyfile(src, dst)
        item = {"name": t["name"], "label": t.get("label", t["name"]), "description": t.get("description", ""),
                "html": str(dst)}
        png = run_dir / "report" / f"report.{t['name']}.png"
        if png.is_file():
            shutil.copyfile(png, out / f"{t['name']}.png")
            item["png"] = str(out / f"{t['name']}.png")
        items.append(item)
    shutil.copyfile(run_dir / "report" / "report.md", out / "report.md")
    shutil.rmtree(out / "_run", ignore_errors=True)
    current = (config.get("render") or {}).get("themes") or ["newspaper"]
    gallery = out / "gallery.html"
    gallery.write_text(_gallery(items, current), encoding="utf-8")
    result = {"ok": True, "gallery": str(gallery), "themes": items, "current_default": current,
              "warnings": status.get("warnings", []),
              "next": "미리보기에서 테마를 고른 뒤 setup --theme <테마> [--format md,html,png] --json을 실행하세요."}
    return result, (EXIT_PARTIAL if rcode == EXIT_PARTIAL else EXIT_OK)


def _gallery(items: list[dict[str, Any]], current: list[str]) -> str:
    cards = []
    for i, t in enumerate(items, 1):
        mark = '<span class="cur">현재 기본 테마</span>' if t["name"] in current else ""
        cards.append(
            f'<section class="card"><header><b>{i:02d} {html.escape(t["label"])}</b> <code>{html.escape(t["name"])}</code>{mark}'
            f'<p>{html.escape(t["description"])}</p><a href="{html.escape(t["name"])}.html" target="_blank">테마 열기</a></header>'
            f'<iframe src="{html.escape(t["name"])}.html" loading="lazy" title="{html.escape(t["name"])}"></iframe></section>')
    data = json.dumps([t["name"] for t in items])
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>보고서 테마 미리보기</title>
<style>
body{{margin:0;font:15px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:#f3f1ec;color:#222}}
h1{{text-align:center;margin:28px 0 4px}} .tip{{text-align:center;color:#666;margin:0 0 24px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:22px;padding:0 24px 40px}}
.card{{background:#fff;border-radius:12px;box-shadow:0 2px 10px rgba(0,0,0,.08);overflow:hidden;display:flex;flex-direction:column}}
.card header{{padding:12px 16px;border-bottom:1px solid #eee}} .card header p{{margin:2px 0;color:#666;font-size:13px}}
.card code{{background:#f0eee8;padding:1px 6px;border-radius:4px;margin-left:6px}}
.cur{{background:#c96442;color:#fff;font-size:12px;padding:1px 8px;border-radius:10px;margin-left:8px}}
.card a{{font-size:13px;color:#c96442}} iframe{{border:0;width:100%;height:760px;background:#fff}}
</style></head><body><h1>보고서 테마 미리보기</h1>
<p class="tip">가상의 채팅방 두 곳에서 나눈 일주일 대화입니다. 원하는 테마를 하나 이상 지정할 수 있습니다. 예: newspaper.</p>
<div class="grid">{''.join(cards)}</div><script>window.WS_THEMES={data}</script></body></html>"""
