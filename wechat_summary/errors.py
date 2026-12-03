"""统一错误码与退出码。"""
from __future__ import annotations

from typing import Any

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_PARTIAL = 2

HINTS: dict[str, str] = {
    "config_invalid": "설정 파일 문법을 확인하세요. config.example.yaml을 참고할 수 있습니다.",
    "source_not_configured": "config.example.yaml을 ~/.wechat-report/config.yaml에 복사해 source.path를 지정하거나, --source-dir 또는 --source-json을 사용하세요.",
    "source_not_found": "평문 사본 폴더나 JSON 파일의 위치를 확인하세요. docs/setup-windows.md를 참고할 수 있습니다.",
    "layout_ambiguous": "계정이 여러 개 있습니다. source.account에 계정 폴더 이름의 일부를 입력하세요.",
    "database_unreadable": "파일이 평문 SQLite 데이터베이스인지 확인하세요. 헤더는 'SQLite format 3'이어야 합니다.",
    "schema_unrecognized": "WeChat 4.x의 표 구조와 다릅니다. source.paths에서 contact, session, message 파일을 직접 지정할 수 있습니다.",
    "zstd_unavailable": "이 Python에는 compression.zstd가 없습니다. Python 3.14 이상을 사용하거나 pip install zstandard를 실행하세요.",
    "chat_not_found": "list-chats --filter <검색어>로 정확한 채팅방 이름이나 ID를 확인하세요.",
    "chat_ambiguous": "이름이 중복됩니다. 채팅방 ID로 선택하세요.",
    "group_set_unknown": "group_sets에 모음을 정의하거나 --chats로 채팅방을 지정하세요.",
    "window_invalid": "--date, --since, --until의 형식을 확인하세요. 예: 2026-10-26 또는 2026-10-26T08:00.",
    "run_not_found": "--run에 prepare가 만든 출력 폴더를 지정하세요.",
    "material_invalid": "작성 자료가 손상됐거나 버전이 맞지 않습니다. prepare를 다시 실행하세요.",
    "semantic_missing": "material.md를 읽고 같은 폴더에 semantic.json을 작성하세요. --stats-only를 사용하면 통계 보고서를 만들 수 있습니다.",
    "semantic_invalid": "errors에 나온 문제를 semantic.json에서 수정한 뒤 validate를 다시 실행하세요.",
    "report_missing": "validate 또는 render --stats-only로 report.json을 생성하세요.",
    "theme_not_found": "list-themes로 사용 가능한 테마를 확인하세요.",
    "render_failed": "테마 템플릿 문법을 확인하거나 다른 테마로 시도하세요.",
    "refresh_not_configured": "설정에서 refresh.command를 확인하세요.",
    "refresh_failed": "WeChat 업데이트나 계정 변경 이후 데이터 소스 설정을 확인하세요.",
    "setup_unsupported": "이 운영 체제에서는 자동 연결을 지원하지 않습니다.",
    "setup_conflict": "충돌하는 폴더를 확인한 뒤 setup을 다시 실행하세요.",
    "setup_failed": "details에 나온 로그를 확인하세요. 네트워크 오류는 다시 시도하고, 의존성 설치에 실패하면 Python 3.10~3.13을 사용할 수 있습니다.",
}


class WSError(Exception):
    """带错误码和修复提示的业务异常。"""

    def __init__(self, code: str, message: str, hint: str | None = None, details: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint if hint is not None else HINTS.get(code)
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        error: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.hint:
            error["hint"] = self.hint
        if self.details is not None:
            error["details"] = self.details
        return {"ok": False, "error": error}

    def __str__(self) -> str:
        text = f"[{self.code}] {self.message}"
        if self.hint:
            text += f"\n안내　{self.hint}"
        return text
