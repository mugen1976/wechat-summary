"""把任意数据源导出为统一消息 JSON（用于生成 examples/group-messages.json，也可用于备份/调试）。

用法：python -m wechat_summary.export_json --source-dir <镜像> --chats 群A,群B --since 2026-10-19 --until 2026-10-26 --out x.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import load_config
from .selection import resolve_chats
from .sources import open_source
from .window import parse_point


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--config")
    p.add_argument("--source-dir")
    p.add_argument("--source-json")
    p.add_argument("--chats", required=True)
    p.add_argument("--since", required=True)
    p.add_argument("--until", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    config = load_config(a.config)
    tz = ZoneInfo(config["timezone"])
    since, until = parse_point(a.since, tz), parse_point(a.until, tz)
    with open_source(config, source_dir=a.source_dir, source_json=a.source_json) as src:
        chats, _ = resolve_chats(src.list_chats(include_private=True), names=[c.strip() for c in a.chats.split(",")], group_set=None, group_sets={})
        out_chats, out_msgs = [], []
        for c in chats:
            members = src.members(c.id)
            out_chats.append({"id": c.id, "name": c.name, "member_count": c.member_count,
                              "members": [{"username": m.username, "nick_name": m.nick_name, "remark": m.remark, "group_nick": m.group_nick}
                                          for m in members.values()]})
            for m in src.messages(c, since, until):
                d = m.to_dict()
                d.pop("chat_name", None)
                out_msgs.append(d)
    Path(a.out).write_text(json.dumps({"chats": out_chats, "messages": out_msgs}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"메시지 {len(out_msgs)}건을 {a.out}에 저장했습니다.")


if __name__ == "__main__":
    main()
