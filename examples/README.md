# 예시 데이터

| 파일 | 내용 |
| --- | --- |
| `group-messages.json` | 가상의 채팅방 두 곳에서 나눈 메시지. 인용, 링크, 파일, 압축 메시지, 시스템 메시지 등 파서 검증 사례를 포함합니다. |
| `semantic.weekly.json` | 위 데이터를 바탕으로 작성한 한국어 주간 보고서 요약. 원문 인용과 채팅 이름은 예시 메시지와 같습니다. |

같은 예시의 SQLite 사본도 생성할 수 있습니다.

~~~powershell
python -m wechat_summary.demo_data ./output/demo-mirror
~~~

테마 비교 페이지는 다음 명령으로 만듭니다. `--out`에는 새 폴더를 지정하세요.

~~~powershell
python wechat_summary.py previews --out ./output/example-themes --json
~~~

예시 요약을 직접 검증할 경우 `me.ids`에 `wxid_demo_self`를 지정해야 `for_me` 항목이 검증됩니다.
