# wechat-summary 설치

Windows PowerShell에서 이 저장소를 기준으로 설치 또는 업데이트합니다. Python 3.10 이상이 필요합니다.

~~~powershell
python wechat_summary.py install --agent codex --json
~~~

공식 설치 스크립트로 사용자 홈에 소스를 내려받아 설치하는 방법도 있습니다.

~~~powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Andrew-liu/wechat-summary/main/install.ps1))) -Agent codex
~~~

로컬 저장소 또는 ZIP이 이미 있으면 `install.ps1 -Source <폴더_또는_ZIP>`을 사용할 수 있습니다. `-Agent`의 기본값 `auto`는 Codex와 이 PC에 감지된 에이전트를 대상으로 합니다. `codex`, `claude`, `with`, `all`을 명시할 수도 있습니다.

## 설치 결과

- `ready`이면 JSON의 `links` 및 `skill_md`에서 등록 위치를 확인합니다.
- `needs_user`이면 `preflight`에서 필수 항목과 해결 방법을 확인합니다.
- `error`이면 `code`와 `fix`를 확인합니다. 폴더를 교체하거나 기존 작업을 임시 저장해야 하면 먼저 그 내용을 확인합니다.

기본 설치 위치는 `~/.wechat-report/skill`이며 설정은 `~/.wechat-report/config.yaml`에 있습니다. 설치 후 Codex에서 `$wechat-summary`로 호출할 수 있습니다.

## 데이터 소스 설정

접근 권한이 있는 평문 SQLite 사본이나 메시지 JSON을 지정하세요. 기존에 연결해 둔 소스는 `doctor --json`으로 확인할 수 있습니다. 메인 보고서 출력 경로의 기본값은 `~/Documents/wechat-summary`입니다. [Windows 설정 안내](docs/setup-windows.md)
