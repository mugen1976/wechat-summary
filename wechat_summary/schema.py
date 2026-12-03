"""semantic.json 的结构定义：写作说明、校验、渲染共用这一份。

约定：
- 每条结论通过 evidence: ["m1a2b3c4d5", ...] 绑定 material.json 里的 msg_id，至少 1 个。
- chat_id 可选；多群合并报告中建议填写，校验会确认证据确实来自该群。
- quotes 是"关键原话"，必须逐字来自证据消息（校验会做包含检查）。
"""
from __future__ import annotations

from typing import Any

SEMANTIC_VERSION = 1

# 字段规格：(字段名, 类型, 是否必填, 说明)
ITEM_SPECS: dict[str, dict[str, Any]] = {
    "topics": {
        "label": "주요 논의",
        "min": 1,
        "max": 8,
        "evidence": True,
        "fields": {
            "title": ("str", True, "무슨 일이 있었고 어떤 결론을 냈는지 보여 주는 제목"),
            "summary": ("str", True, "제안한 사람, 이견, 최종 결론을 2~4문장으로 정리"),
            "points": ("list[str]", False, "요점 2~5개를 각각 한 문장으로 작성"),
            "quotes": ("list[quote]", False, "중요 인용 1~3개. quote={msg_id, text}의 text는 원문 일부"),
            "people": ("list[str]", False, "주요 참여자의 표시 이름"),
            "chat_id": ("str", False, "여러 채팅방이면 논의의 출처 지정"),
            "tags": ("list[str]", False, "짧은 태그 1~3개"),
        },
    },
    "insights": {
        "label": "의견과 이견",
        "min": 0,
        "max": 6,
        "evidence": True,
        "fields": {
            "claim": ("str", True, "한 문장으로 정리한 의견 또는 판단"),
            "stance": ("str", False, "consensus 합의 | debate 이견 | insight 관찰 | warning 위험"),
            "detail": ("str", False, "반대 의견 등 추가 설명"),
            "chat_id": ("str", False, "여러 채팅방이면 출처 지정"),
        },
    },
    "follow_ups": {
        "label": "후속 조치",
        "min": 0,
        "max": 8,
        "evidence": True,
        "fields": {
            "title": ("str", True, "후속 조치 항목"),
            "owner": ("str", False, "담당자 또는 제안자"),
            "due": ("str", False, "메시지에서 확인한 기한"),
            "why": ("str", False, "후속 조치가 필요한 이유"),
            "chat_id": ("str", False, "여러 채팅방이면 출처 지정"),
        },
    },
    "for_me": {
        "label": "나와 관련된 내용",
        "min": 0,
        "max": 8,
        "evidence": True,
        "fields": {
            "title": ("str", True, "내가 확인하거나 처리할 일"),
            "action": ("str", False, "제안하는 행동 (답장, 확인, 읽기 등)"),
            "chat_id": ("str", False, "여러 채팅방이면 출처 지정"),
        },
    },
    "links": {
        "label": "공유 링크",
        "min": 0,
        "max": 10,
        "evidence": True,
        "fields": {
            "url": ("str", True, "material.stats.links에 있는 URL"),
            "title": ("str", False, "링크 제목"),
            "note": ("str", True, "참고할 이유를 한 문장으로 설명"),
        },
    },
    "daily": {
        "label": "일별 요약",
        "min": 0,
        "max": 31,
        "evidence": True,
        "fields": {
            "date": ("str", True, "보고 기간에 포함된 날짜 (YYYY-MM-DD)"),
            "headline": ("str", True, "하루를 요약하는 한 문장"),
            "points": ("list[str]", False, "그날의 요점 1~4개"),
        },
    },
}

TOP_FIELDS: dict[str, tuple[str, bool, str]] = {
    "version": ("int", True, f"고정값 {SEMANTIC_VERSION}"),
    "title": ("str", False, "보고서 제목 (생략 시 채팅방 이름과 기간 사용)"),
    "one_liner": ("str", True, "기간 전체를 한 문장으로 구체적으로 요약"),
    "mood": ("str", False, "대화 분위기를 짧게 설명"),
    "editor_note": ("str", False, "보고서 해석이나 데이터 한계를 1~3문장으로 설명"),
}

STANCE_VALUES = {"consensus", "debate", "insight", "warning"}
STANCE_LABELS = {"consensus": "합의", "debate": "이견", "insight": "관찰", "warning": "위험"}


def schema_for_period(period: str) -> dict[str, Any]:
    specs = {k: dict(v) for k, v in ITEM_SPECS.items()}
    if period in ("weekly", "monthly", "custom"):
        specs["daily"]["min"] = 1
    else:
        specs["daily"]["max"] = 0
    return specs


def example_semantic(period: str, sample_ids: list[str], sample_url: str | None, sample_date: str | None) -> dict[str, Any]:
    ev = sample_ids[:2] or ["<msg_id>"]
    example: dict[str, Any] = {
        "version": SEMANTIC_VERSION,
        "one_liner": "해당 기간의 주요 결론을 한 문장으로 요약합니다.",
        "mood": "실무 중심",
        "topics": [
            {
                "title": "주요 결정 사항을 드러내는 제목",
                "summary": "제안과 이견, 최종 결론을 요약합니다.",
                "points": ["첫 번째 요점", "두 번째 요점"],
                "quotes": [{"msg_id": ev[0], "text": "메시지 원문에서 그대로 가져온 문장"}],
                "people": ["참여자 A", "참여자 B"],
                "evidence": ev,
            }
        ],
        "insights": [{"claim": "의견을 한 문장으로 요약", "stance": "debate", "detail": "양쪽 의견의 근거", "evidence": ev[:1]}],
        "follow_ups": [{"title": "후속 조치 항목", "owner": "담당자", "evidence": ev[:1]}],
        "for_me": [],
        "links": ([{"url": sample_url, "note": "링크를 참고할 이유", "evidence": ev[:1]}] if sample_url else []),
    }
    if period in ("weekly", "monthly", "custom"):
        example["daily"] = [{"date": sample_date or "YYYY-MM-DD", "headline": "하루를 요약하는 한 문장", "points": ["요점"], "evidence": ev[:1]}]
    return example
