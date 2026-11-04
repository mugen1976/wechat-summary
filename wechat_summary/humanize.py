"""把各子命令的结果转成人类可读文本。"""
from __future__ import annotations

from typing import Any


def _kv(label: str, value: Any) -> str:
    return f"{label}：{value}"


def format_human(command: str, p: dict[str, Any]) -> str:
    fn = globals().get("_fmt_" + command.replace("-", "_"))
    if fn:
        return fn(p)
    import json

    return json.dumps(p, ensure_ascii=False, indent=2, default=str)


def _fmt_setup(p):
    title = {"ready": "接入完成", "needs_user": "接入暂停，需要你配合"}.get(p.get("status"), str(p.get("status")))
    lines = [title]
    for s in p.get("steps", []):
        lines.append(f"- {s['name']}：{s['status']}" + (f"（{s['detail']}）" if s.get("detail") else ""))
    for n in p.get("needs", []):
        lines.append(f"需要：{n['message']}")
        lines.append(f"  做法：{n['how']}")
    if p.get("extract_tail"):
        lines.append("取钥输出末尾：\n" + p["extract_tail"])
    if p.get("decrypt_tail"):
        lines.append("解密输出末尾：\n" + p["decrypt_tail"])
    me = p.get("me")
    if me:
        lines.append(_kv("我的身份", f"wxid {', '.join(me['ids']) or '无'}；昵称 {', '.join(me['names']) or '无'}"))
    for s in p.get("suggestions", []):
        lines.append("建议：" + s)
    lines.extend(_onboarding_lines(p.get("onboarding")))
    return "\n".join(lines)


ONBOARD_LABELS = {"groups": "出报告的群", "theme": "报告风格", "schedule": "定时任务"}


def _onboarding_lines(o):
    if not o:
        return []
    head = "全部完成" if o.get("complete") else "还差 " + "、".join(ONBOARD_LABELS[k] for k in o["pending"])
    lines = ["首次接入进度：" + head]
    for k, item in o["items"].items():
        mark = "x" if item["done"] else " "
        lines.append(f"  [{mark}] {ONBOARD_LABELS[k]}：{item['value']}")
    n = o.get("next")
    if n:
        lines.append("下一步问用户：" + n["ask"])
        lines.append("  做法：" + n["how"])
        for c in n.get("candidates") or []:
            lines.append(f"  - {c.get('remark') or c['name']}（{c['id']}，{c.get('member_count') or '?'} 人，最近 {c.get('last_time')}）")
    return lines


def _fmt_install(p):
    lines = ["安装完成" if p.get("status") == "ready" else "安装暂停：环境缺少必要组件"]
    for c in p.get("preflight", []):
        mark = "ok" if c["ok"] else ("缺少" if c["required"] else "可选，未就绪")
        fix = f" 处理：{c['fix']}" if not c["ok"] and c.get("fix") else ""
        lines.append(f"- {c['name']}：{mark}（{c['detail']}）{fix}")
    for agent, info in p.get("links", {}).items():
        lines.append(f"- {agent}：{info['status']} {info['skill_md']}")
    for agent, why in (p.get("skipped") or {}).items():
        lines.append(f"- {agent}：跳过（{why}）")
    if p.get("next"):
        lines.append("下一步：" + p["next"])
    return "\n".join(lines)


def _fmt_previews(p):
    lines = ["预览页：" + p["gallery"]]
    for t in p["themes"]:
        lines.append(f"- {t['name']}：{t['label']}  {t['description']}")
    lines.append("当前默认：" + ", ".join(p.get("current_default") or []))
    return "\n".join(lines)


def _fmt_schedule(p):
    import json

    if "schedules" in p:
        if not p["schedules"]:
            return "还没有定时任务"
        out = []
        for s in p["schedules"]:
            last = s.get("last_run") or {}
            nxt = (s.get("task") or {}).get("next", "?")
            out.append(f"- {s['name']}：{s['summary']}；下次 {nxt}；上次 {last.get('status', '未运行')}")
        return "\n".join(out)
    if "schedule" in p:
        return f"已创建：{p['schedule']['summary']}\n{p.get('note', '')}"
    return json.dumps(p, ensure_ascii=False, indent=2, default=str)


def _fmt_doctor(p):
    s = p.get("source", {})
    lines = ["数据源检查通过" if s.get("ok", True) else "数据源存在问题"]
    lines.append(_kv("配置文件", p.get("config_path") or "未找到（使用默认值）"))
    lines.append(_kv("数据源类型", s.get("type")))
    if s.get("layout"):
        lines.append(_kv("目录布局", s.get("layout")))
    if s.get("root"):
        lines.append(_kv("目录", s.get("root")))
    if "message_dbs" in s:
        lines.append(_kv("消息分片", f"{s.get('message_dbs')} 个，可读 {s.get('readable_message_dbs')} 个"))
    lines.append(_kv("联系人 / 群", f"{s.get('contacts', '?')} / {s.get('groups', '?')}"))
    if s.get("earliest") or s.get("latest"):
        lines.append(_kv("消息覆盖", f"{s.get('earliest')} 至 {s.get('latest')}"))
    for w in s.get("warnings", []):
        lines.append("注意：" + w)
    lines.append(_kv("可用主题", "、".join(p.get("themes", []))))
    lines.append(_kv("我的身份", "已配置" if p.get("me_configured") else "未配置（不会生成个人提醒）"))
    lines.extend(_onboarding_lines(p.get("onboarding")))
    return "\n".join(lines)


def _fmt_refresh(p):
    return f"刷新完成，用时 {p.get('elapsed_seconds')} 秒，退出码 {p.get('returncode')}"


def _fmt_list_chats(p):
    rows = [f"共 {p['total']} 个，显示 {len(p['chats'])} 个"]
    for c in p["chats"]:
        count = c.get("member_count")
        rows.append(f"- {c['name']}  [{c['id']}]  成员 {count if count is not None else '?'}  最近 {c.get('last_time') or '无'}")
    return "\n".join(rows)


def _fmt_prepare(p):
    lines = [f"素材已生成：{p['run_dir']}"]
    for r in p.get("reports", []):
        lines.append(f"- {r['title']}：{r['message_count']} 条消息，素材 {r['material_count']} 条 -> {r['dir']}")
    lines.append("下一步：阅读 material.md，按其中的写作说明写 semantic.json，然后运行 validate。")
    return "\n".join(lines)


def _fmt_validate(p):
    if p.get("ok"):
        lines = [f"校验通过，已生成 {len(p.get('reports', []))} 份 report.json"]
        for w in p.get("warnings", []):
            lines.append("提示：" + w)
        return "\n".join(lines)
    lines = ["校验未通过："]
    for e in p.get("errors", []):
        lines.append(f"- {e}")
    return "\n".join(lines)


def _fmt_render(p):
    lines = [f"渲染状态：{p.get('status')}"]
    for f in p.get("files", []):
        lines.append(f"- {f}")
    for w in p.get("warnings", []):
        lines.append("注意：" + w)
    return "\n".join(lines)


def _fmt_list_themes(p):
    return "\n".join(f"- {t['name']}：{t.get('label', '')}  {t.get('description', '')}" for t in p["themes"])
