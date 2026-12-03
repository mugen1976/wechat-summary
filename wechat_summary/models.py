"""标准化数据结构。所有数据源都必须产出这些对象。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

# 标准消息类型
MESSAGE_TYPES = (
    "text", "image", "voice", "video", "emoji", "link", "file", "quote", "forward",
    "miniprogram", "channels", "location", "card", "pat", "revoke", "redpacket",
    "transfer", "call", "system", "unknown",
)

# 不进入 Agent 素材的类型（仍参与统计）
NON_MATERIAL_TYPES = frozenset({"system", "revoke", "pat", "emoji", "call", "unknown"})

TYPE_LABELS = {
    "text": "텍스트", "image": "이미지", "voice": "음성", "video": "동영상", "emoji": "이모티콘",
    "link": "링크", "file": "파일", "quote": "인용 답장", "forward": "묶음 전달",
    "miniprogram": "미니 프로그램", "channels": "채널", "location": "위치", "card": "연락처 카드",
    "pat": "톡톡", "revoke": "메시지 회수", "redpacket": "홍바오", "transfer": "송금",
    "call": "통화", "system": "시스템 메시지", "unknown": "기타",
}


@dataclass
class Member:
    username: str
    nick_name: str = ""
    remark: str = ""
    alias: str = ""
    group_nick: str = ""

    def display(self) -> str:
        """群昵称 > 备注 > 微信昵称 > ID。"""
        return self.group_nick or self.remark or self.nick_name or self.username


@dataclass
class Chat:
    id: str
    name: str
    remark: str = ""
    member_count: int | None = None
    last_time: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "remark": self.remark,
            "member_count": self.member_count,
            "last_time": self.last_time.isoformat(timespec="seconds") if self.last_time else None,
        }


@dataclass
class Message:
    msg_id: str
    chat_id: str
    chat_name: str
    sender_id: str
    sender_name: str
    timestamp: datetime
    type: str
    text: str
    extra: dict[str, Any] = field(default_factory=dict)
    raw_type: int | None = None
    server_id: str | None = None
    is_self: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "msg_id": self.msg_id,
            "chat_id": self.chat_id,
            "chat_name": self.chat_name,
            "sender_id": self.sender_id,
            "sender_name": self.sender_name,
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "type": self.type,
            "text": self.text,
            "extra": self.extra,
            "raw_type": self.raw_type,
            "server_id": self.server_id,
            "is_self": self.is_self,
        }
