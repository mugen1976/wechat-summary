<div align="center">

[![wechat-summary](docs/images/logo.svg)](#프로젝트-소개)

<h1 align="center">wechat-summary</h1>

[![version](https://img.shields.io/badge/version-2.0.0-b8412c?style=flat-square&labelColor=2e4a62)](#프로젝트-소개)
[![license](https://img.shields.io/badge/license-MIT-b8412c?style=flat-square&labelColor=2e4a62)](#라이선스)
[![platform](https://img.shields.io/badge/platform-Windows-b8412c?style=flat-square&labelColor=2e4a62)](#설치)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)

**WeChat 대화를 근거가 있는 일간·주간·월간 보고서로 정리합니다.**

</div>

## 프로젝트 소개

`wechat-summary`는 지정한 WeChat 대화의 주요 논의, 의견, 후속 조치와 공유 링크를 정리하는 로컬 에이전트 스킬입니다. 기존 평문 SQLite 사본이나 메시지 JSON을 읽기 전용으로 열고 Markdown, 독립 HTML 및 선택적으로 PNG를 출력합니다.

데이터 소스는 여러 메시지 DB를 읽고, zstd로 압축한 메시지와 이미지, 인용 답장, 파일, 미니 프로그램 등의 유형을 구분합니다. 채팅방 별명을 우선 사용하고 동명이인은 ID 끝자리로 구분합니다. 프로그램이 메시지 수와 참여자, 링크를 집계합니다. 에이전트는 집계를 바탕으로 요약을 작성하며, 프로그램은 각 항목에 연결한 메시지 ID와 인용 원문을 검증합니다. 스크립트 자체는 모델 API를 호출하지 않습니다.

## 기능

- **보고 기간**은 일간, 주간, 월간 또는 사용자 지정 범위 중 하나를 선택합니다. 시작 시각을 포함하고 종료 시각을 제외합니다.
- **보고 대상**은 채팅방 하나 또는 여러 개입니다. 여러 대화를 한 파일로 통합하거나 각각 출력할 수 있습니다.
- **근거 확인**을 위해 메시지 ID로 출처를 연결합니다. 존재하지 않는 ID, 대화방이 다른 근거, 바뀐 인용문은 검증에서 확인합니다.
- **나와 관련된 내용**은 내 wxid와 별명을 바탕으로 멘션과 답장을 표시합니다.
- **예약 보고서**는 Windows 작업 스케줄러에서 실행합니다. Codex를 사용할 수 없으면 통계 보고서를 생성합니다.

## 보고서 구성

| 항목 | 내용 |
| --- | --- |
| 대화 개요 | 메시지 수, 참여자 수, 링크 수, 가장 활발한 시간대 |
| 주요 논의 | 기간 중 중요했던 일과 메시지 근거 |
| 의견과 이견 | 참여자의 의견과 토론에서 나온 차이 |
| 후속 조치 | 대화에서 나온 약속, 할 일, 미결 사항 |
| 공유 링크 | 공유한 사람과 참고할 맥락 |
| 나와 관련된 내용 | 나를 멘션하거나 내 메시지에 답장한 내용 |
| 일별 및 채팅방별 개요 | 여러 날짜 또는 채팅방의 활동 |
| 대화 활동 | 참여자별·시간대별 메시지 수 |

## 테마

신문 1면(`newspaper`), Claude 따뜻한 톤(`claude`), 낙서 다이어리(`doodle`), 어두운 터미널(`terminal`), 스위스 그리드(`swiss`), 편집형 대시보드(`bento`), 네오 브루탈리즘(`brutal`), 수묵화(`ink`)를 제공합니다.

로컬에서 예시 데이터를 렌더링해 테마를 비교할 수 있습니다. 출력 폴더는 새 경로를 사용하세요.

~~~powershell
python wechat_summary.py previews --out ./output/theme-previews --json
~~~

결과의 `gallery`가 비교 페이지입니다. Chrome 또는 Edge가 설치된 환경에서는 `--png`로 긴 이미지도 생성합니다.

## 설치

Windows 10/11과 Python 3.10 이상이 필요합니다. Windows 데스크톱 WeChat의 기존 4.x 평문 사본 또는 메시지 JSON으로 작업할 수 있습니다. [설치 안내](INSTALL.md)와 [Windows 데이터 소스 설정](docs/setup-windows.md)을 참고하세요.

이 체크아웃을 Codex에 등록하려면 다음 명령을 실행합니다. 지원하는 대상은 `codex`, `claude`, `with`, `all`, `auto`입니다.

~~~powershell
python wechat_summary.py install --agent codex --json
~~~

설치한 스킬은 Codex에서 `$wechat-summary`로 호출할 수 있습니다. 예를 들어 “제품팀의 지난주 대화를 신문 테마로 보고서로 만들어 줘”라고 요청하세요.

## 명령

| 명령 | 역할 |
| --- | --- |
| `install` | 실행 환경 확인, 의존성 설치, 에이전트 스킬 등록 |
| `setup` | 데이터 소스 및 기본 설정 관리, `--status`로 상태 확인 |
| `doctor` | 데이터 소스의 가독성, 날짜 범위, 설정 확인 |
| `refresh` | 설정된 외부 명령으로 평문 사본 갱신 |
| `list-chats` | 그룹 목록 조회, `--all-chats`로 개인 대화 포함 |
| `prepare` | 메시지와 통계를 수집해 작성 자료 생성 |
| `validate` | 요약과 근거를 검증하고 `report.json` 생성 |
| `render` | Markdown, HTML, PNG 출력 |
| `previews` | 예시 데이터로 테마 비교 페이지 생성 |
| `schedule` | 예약 작업 추가, 조회, 삭제 또는 실행 |
| `list-themes` | 사용 가능한 테마 표시 |

전체 옵션과 출력 구조는 [CLI 참고 문서](references/cli.md)에 있습니다.

## 빠른 체험

가상의 대화 JSON과 예시 요약으로 보고서를 만들 수 있습니다. 아래에서 `prepare`가 반환한 `run_dir`를 이후 명령의 `--run`에 입력하세요. 설정 파일은 예시 실행에만 사용합니다.

~~~powershell
New-Item -ItemType Directory -Path ./output/demo -Force | Out-Null
'{"me":{"ids":["wxid_demo_self"]}}' | Set-Content ./output/demo/config.json -Encoding ascii
python wechat_summary.py prepare --config ./output/demo/config.json --source-json examples/group-messages.json --chats "48001001@chatroom,48002002@chatroom" --period weekly --date 2026-10-21 --out-root ./output/demo --json
python wechat_summary.py validate --config ./output/demo/config.json --run "<run_dir>" --semantic examples/semantic.weekly.json --json
python wechat_summary.py render --config ./output/demo/config.json --run "<run_dir>" --theme all --format md,html --json
~~~

예시 설정의 `me.ids`는 사용자 관련 항목을 검증할 때 쓰입니다. `previews` 명령은 예시 설정을 자동으로 사용합니다.

## 예약과 데이터

예약 작업은 Windows 작업 스케줄러의 `\wechat-summary\` 아래에 등록됩니다. 오전 보고서는 직전의 완료된 기간을 대상으로 하며, 18시 이후 일간 보고서는 직전 마감부터 실행 시각까지 포함합니다. PC가 켜져 있고 Windows에 로그인되어 있어야 합니다. 놓친 보고서는 기본 설정에서 최대 3회까지 보충합니다.

원본 대화 사본, 키 파일, 개인 설정 및 생성된 보고서에는 민감한 정보가 들어갈 수 있습니다. 어시스턴트에는 접근 권한이 있는 자료만 제공하세요. 보고서는 로컬에 저장됩니다. 근거 검증은 인용과 형식을 검사하며, 대화에서 나온 주장의 사실 여부는 별도로 확인해야 합니다.

## 개발

Python 3.14 이상은 표준 라이브러리의 `compression.zstd`를 사용합니다. 3.10~3.13에서 zstd 메시지를 다루려면 `zstandard`가 필요합니다.

~~~powershell
python -m unittest discover -s tests
~~~

| 경로 | 역할 |
| --- | --- |
| `wechat_summary/` | 데이터 소스, 파싱, 집계, 보고서 작성과 렌더링 |
| `themes/` | 테마 8종 및 공유 템플릿 |
| `examples/` | 가상 메시지와 샘플 요약 |
| `references/` | 작성 지침과 CLI 참고 문서 |
| `tests/` | 파서, 설정, 예약 및 보고서 생성 테스트 |
| `SKILL.md` | 에이전트용 스킬 |
| `config.example.yaml` | 설정 예시 |

새 테마를 추가하려면 테마 폴더에 `theme.json`, `template.html`, `style.css`를 둡니다. 이슈와 PR로 기여할 수 있습니다.

## 라이선스

이 프로젝트는 [MIT 라이선스](LICENSE)를 사용합니다.
