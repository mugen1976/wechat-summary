# Windows 데이터 소스 설정

`wechat-summary`는 기존 WeChat 4.x 평문 SQLite 사본 또는 메시지 JSON을 읽습니다. Windows 10/11과 Python 3.10 이상이 필요합니다. 출력에 PNG를 포함하려면 Chrome이나 Edge가 필요합니다.

## 기존 연결 확인

~~~powershell
python wechat_summary.py doctor --json
python wechat_summary.py list-chats --json
~~~

첫 명령은 데이터가 읽히는지, 사본에 어떤 날짜가 포함됐는지, 사용자 별명이 설정됐는지 보여 줍니다. 두 번째 명령은 기본적으로 그룹 채팅을 나열합니다. 1:1 대화도 보려면 `--all-chats`를 추가하세요.

## 평문 SQLite 사본 사용

이미 준비한 사본이 있다면 명령마다 `--source-dir`을 사용하거나 [설정 예시](../config.example.yaml)를 `~/.wechat-report/config.yaml`에 복사한 뒤 `source.path`를 지정합니다. 설정 파일에 사용자 폴더 경로를 쓸 때는 `D:/data/wechat/decrypted`처럼 슬래시를 쓸 수 있습니다.

~~~powershell
python wechat_summary.py doctor --source-dir "D:/data/wechat/decrypted" --json
python wechat_summary.py list-chats --source-dir "D:/data/wechat/decrypted" --json
~~~

지원하는 구조는 `<계정>/db_storage/{contact,session,message}/`와 `contact.db`, `message_N.db`가 같은 폴더에 있는 구조입니다. 계정이 여러 개면 `--account` 또는 `source.account`에 계정 폴더 이름의 일부를 지정합니다. 사본의 구조가 다르면 `source.paths.contact`, `source.paths.session`, `source.paths.message_dir` 또는 `source.paths.messages`를 지정할 수 있습니다. SQLite 연결은 읽기 전용입니다.

## 메시지 JSON 사용

`--source-json`으로 입력 파일을 한 번 지정하거나, 자주 사용하는 파일은 `source.type: json`과 `source.path`로 저장하세요. 입력 형식은 [예시 파일](../examples/group-messages.json)에 있습니다.

~~~powershell
python wechat_summary.py doctor --source-json "D:/data/wechat/messages.json" --json
~~~

## 시간대와 기본 설정

한국 시간 기준으로 날짜를 나누려면 설정의 `timezone`을 `Asia/Seoul`로 지정합니다. 설정한 데이터 소스를 사용할 수 있으면 다음 명령으로 그룹, 테마와 내 별명을 저장할 수 있습니다.

~~~powershell
python wechat_summary.py setup --group-set "업무용" --chats "제품팀,디자인팀" --json
python wechat_summary.py setup --theme newspaper --format md,html --json
python wechat_summary.py setup --me-name "내 별명" --json
~~~

`setup --status --json`은 설정 상태를 표시합니다. 자동 보고서는 `schedule`에서 별도로 설정합니다. [CLI 참고 문서](../references/cli.md)

## 자주 묻는 문제

- **사본을 열 수 없습니다.** 파일 경로, 읽기 권한과 SQLite 형식을 확인하세요. 평문 SQLite 파일 헤더는 `SQLite format 3`입니다.
- **대화가 일부 빠져 있습니다.** `doctor`의 최신 메시지 시각을 확인하세요. 사본은 작성 당시 기록만 포함합니다.
- **그룹 이름이 중복됩니다.** `list-chats --filter <검색어> --json`의 ID를 `--chats`에 전달하세요.
- **PNG만 생성되지 않습니다.** Chrome 또는 Edge가 설치되어 있는지 확인하세요. Markdown과 HTML을 먼저 볼 수 있습니다.

채팅 사본, 키 파일 및 개인 정보가 있는 설정이나 보고서를 Git에 올리지 마세요.
