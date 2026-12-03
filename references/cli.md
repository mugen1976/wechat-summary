# CLI 참고 문서

`python wechat_summary.py <하위 명령>` 또는 `python -m wechat_summary <하위 명령>`을 사용합니다. 모든 하위 명령은 `--config PATH`와 `--json`을 지원합니다.

## 종료 코드

| 코드 | 의미 |
| --- | --- |
| 0 | 성공 |
| 1 | 실패. JSON 오류에는 `code`, `message`와 선택적으로 `hint`, `details`가 포함됩니다. |
| 2 | 부분 성공 또는 사용자 확인 필요. 예를 들어 브라우저를 찾지 못해 PNG를 건너뛴 경우입니다. |

## 하위 명령

| 명령 | 역할 | 주요 옵션 |
| --- | --- | --- |
| `install` | 환경을 확인하고 스킬 등록 | `--agent`, `--force` |
| `setup` | 데이터 소스 및 기본 설정 관리 | `--status`, `--me-name`, `--me-id`, `--group-set`, `--chats`, `--remove-group-set`, `--theme`, `--format`, `--schedule-skip` |
| `previews` | 예시 데이터로 `gallery.html` 생성 | `--out`, `--png` |
| `schedule add` | Windows 예약 작업 등록 | `--name`, `--group-set` 또는 `--chats`, `--period`, `--time`, `--weekday`, `--monthday`, `--mode`, `--runner`, `--theme`, `--format`, `--dry-run` |
| `schedule list`, `remove`, `run` | 목록과 최근 실행 조회, 삭제 또는 즉시 실행 | `--name`, `run`은 `--force`와 `--dry-run`도 지원 |
| `doctor` | 데이터 소스의 가독성, 구조, 범위와 설정 상태 확인 | `--source-dir`, `--source-json`, `--account` |
| `refresh` | 설정된 외부 명령으로 사본 갱신 | — |
| `list-chats` | 채팅방 이름, ID, 참여자 수와 최근 메시지 시각 조회 | `--filter`, `--limit`, `--all-chats` |
| `prepare` | 메시지·통계를 수집하고 작성 자료 생성 | `--chats`, `--group-set`, `--period`, `--date`, `--since`, `--until`, `--mode`, `--out-root` |
| `validate` | `semantic.json`을 검증하고 `report.json` 생성 | `--run`, `--semantic` |
| `render` | Markdown, HTML, PNG 출력 | `--run`, `--theme`, `--format`, `--stats-only` |
| `list-themes` | 사용 가능한 테마 표시 | — |

`--chats`, `--theme`, `--format`은 반복하거나 쉼표로 구분할 수 있습니다. `--theme all`은 전체 테마를 출력합니다. 각 명령에 `--help`를 추가하면 전체 옵션을 볼 수 있습니다.

설치 대상 경로는 Codex가 `~/.agents/skills`, Claude Code가 `~/.claude/skills`, With가 `~/.bg-agent/config-with-app/skills`입니다.

## 날짜 범위

시작을 포함하고 종료를 제외하는 `[since, until)` 범위를 사용합니다. 날짜는 설정의 `timezone`을 기준으로 계산합니다. 기본 시간대는 `Asia/Shanghai`이며 한국 시간을 쓰려면 `Asia/Seoul`을 지정하세요.

| 주기 | 기본값 | `--date D` 사용 시 |
| --- | --- | --- |
| `daily` | 어제 | D 날짜 |
| `weekly` | 지난주 전체 | D가 속한 주 |
| `monthly` | 지난달 전체 | D가 속한 달 |
| `custom` | `--since`와 `--until` 지정 | — |

주 시작은 `week_start`로 지정하며 기본값은 월요일입니다. `--since`와 `--until`을 입력하면 사용자 지정 기간으로 처리합니다.

## 출력 폴더

실행할 때마다 새 폴더를 만듭니다.

~~~text
<output.root>/<period>/<slug>_<모음_이름>_<HHMMSS>/
  run.json                 실행 정보
  status.json              렌더링 및 동기화 상태
  index.html               separate 모드의 목차
  <report_key>/            merged는 report/, separate는 채팅방별 폴더
    material.json          통계, 메시지, 작성 지침
    material.md            위 자료의 Markdown 버전
    material.part-N.json   분할한 메시지 자료
    evidence.json          근거 메시지 원문 인덱스
    semantic.json          작성한 요약
    report.json            검증한 렌더링 입력
    report.md              Markdown 보고서
    report.<theme>.html    독립 HTML
    report.<theme>.png     선택 사항인 PNG 긴 이미지
~~~

## 데이터 소스

`decrypted_dir`는 읽기 전용 평문 SQLite 사본, `json`은 메시지 JSON입니다. SQLite 연결에는 `mode=ro`와 `PRAGMA query_only`를 사용합니다. 파일 구조 및 사용자 설정은 [Windows 데이터 소스 설정](../docs/setup-windows.md)을 참고하세요.

## 테마 추가

`themes/<이름>/`에 다음 파일을 둡니다.

- `theme.json`에 `name`, `label`, `description`, `order`, `chart_style`, `palette`를 정의합니다. `chart_style`은 `clean` 또는 `sketch`입니다.
- `template.html`은 공유 레이아웃과 머리말, 각주, 근거 메시지 템플릿을 포함할 수 있습니다.
- `style.css`는 공유 스타일과 함께 HTML 안에 들어갑니다.

템플릿은 `{{ x.y | filter }}`, `{% if %}`, `{% for %}`, `{% include %}`를 지원합니다. HTML 이스케이프가 기본이고 `raw` 필터는 이를 생략합니다. 주요 필터는 `pct`, `hm`, `md`, `date`, `num`, `pad2`, `join`, `length`입니다. 사용할 데이터는 `wechat_summary/render.py`의 `build_view`를 참고하세요. 렌더링 결과는 외부 리소스를 불러오지 않는 독립 HTML이어야 합니다.
