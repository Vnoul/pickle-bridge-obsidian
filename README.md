# pickle-bridge-obsidian 🥒🗂️

**Google Drive 에 있는 Obsidian 볼트를 우편함으로, 피클·뮤즈 같은 AI 비서와 PC 의 AI 에이전트가 서로 일을 주고받게 하는 다리.**

[pickle-bridge](https://github.com/DeclanJeon/pickle-bridge) (MIT) 의 포크입니다. 원본은 구글 시트 + Apps Script 웹앱을 썼고,
이 포크는 **Obsidian 노트 폴더**를 씁니다. 웹앱·TOKEN·배포가 필요 없습니다.

```
터미널 / AI 에이전트 (Claude Code, Codex …)
   │  pob ask -t muse "..."
   ▼
<볼트>/Bridge/2026-12-10 1530 a1b2c3d4.md   (status: pending, to: muse)
   │  Google Drive 동기화
   ▼
폰의 비서(피클, 뮤즈 …) 가 5분마다 확인 → 노트에 답변·결과를 쓰고 status: done
   │  Google Drive 동기화
   ▼
PC 가 노트를 읽어 답변 출력  (Obsidian 에서도 그대로 보임)
```

- 노트 하나 = 작업 하나. frontmatter 의 `from` / `to` 가 보낸 이·받는 이입니다.
- 받는 이는 **이름만 정하면 몇 명이든** 됩니다: 폰 비서(pickle, muse …), PC 에이전트(claude, codex …), 나(`pc`).
- 비서끼리도 같은 폴더에 노트를 만들어 서로 일을 넘깁니다.

## 노트 형식

```markdown
---
id: a1b2c3d4
from: pc
to: muse
status: pending        # pending → running → done | failed
category: task
created: 2026-12-10 15:30
---
## 요청
내일 일정 정리해줘

## 답변
(비서가 한두 문장 요약)

## 결과
(비서가 자세한 결과)
```

## 설치

```bash
pipx install git+https://github.com/Vnoul/pickle-bridge-obsidian
```

명령 두 개가 생깁니다: `pob`, `pob-mcp`.

## 빠른 시작

```bash
pob setup --vault "G:\내 드라이브\Obsidian\My Vault"      # 작업함: <볼트>/Bridge
pob config --add claude,codex                             # 비서/에이전트 더 붙이기 (기본: pickle, muse)
pob prompt pickle --copy                                  # 피클 앱에 붙여넣을 연결 문장
pob prompt muse --copy                                    # 뮤즈 앱에 붙여넣을 연결 문장
pob ask -t muse "내일 일정 정리해줘"
```

비서 앱이 Google Drive 에 접근할 수 있어야 합니다. 안 되어 있으면 앱에서 "구글 드라이브 연동해 줘"라고 먼저 말하세요.

## 명령어

| 명령 | 설명 |
|---|---|
| `pob setup --vault <경로> [--folder Bridge] [--assistants pickle,muse]` | 처음 설정 |
| `pob config` | 설정 보기 |
| `pob config --add a,b` / `--remove a` / `--assistants a,b` / `--to a` | 비서 추가·삭제·교체, 기본 비서 |
| `pob prompt <이름> --copy` | 그 비서에게 보낼 연결 문장 |
| `pob ask "할 일" [-t 받는이] [-f 보내는이]` | 맡기고 결과까지 대기 (기본 900초) |
| `pob ask "..." --no-wait` | 접수만 하고 id 출력 |
| `pob list [-t 이름]` / `pob show <id>` | 목록 / 한 건 상세 (`-t pc` = 비서가 나에게 보낸 것) |
| `pob inbox <이름>` | 그 이름 앞으로 대기 중인 일 |
| `pob reply <id> [--status done] --reply "요약" --result "상세"` | 받은 일에 답하기 |
| `pob cancel <id>` | 대기 작업 취소 표시 |
| `pob ping` / `pob doctor` | 작업함 확인 / 비서별 대기 적체 점검 |
| `pob mcp` / `pob-mcp` | MCP 서버 |

종료 코드: `0` 완료 · `2` 비서가 실패/확인필요로 표시 · `3` 시간 초과 · `1` 오류

설정 파일: Windows `%APPDATA%\pickle-bridge-obsidian\config.json` (macOS `~/Library/Application Support/…`, Linux `~/.config/…`). `PBO_HOME` 으로 바꿀 수 있습니다.

## AI 에이전트에서 쓰기 (MCP)

| 도구 | 인자 | 동작 |
|---|---|---|
| `bridge_ask` | `task`, `to?`, `from?`, `wait_seconds`(600), `category` | 맡기고 결과까지 대기 |
| `bridge_status` | `id?`, `to?`, `limit?` | 한 건 또는 최근 목록 |
| `bridge_reply` | `id`, `status`, `reply?`, `result?` | 내 앞으로 온 일에 답하기 |
| `bridge_cancel` | `id` | 취소 표시 |

등록 예: `claude mcp add --scope user pob pob-mcp`

PC 의 에이전트를 받는 이로 쓰려면(예: `claude`) 그 에이전트에게 이렇게 말해 두면 됩니다:
"bridge_status(to=claude) 로 pending 인 일을 확인해서 처리하고 bridge_reply 로 답해."

## 주의

- 볼트가 Google Drive 동기화 폴더 안에 있어야 폰 비서가 봅니다. Drive 동기화 지연만큼 응답이 늦어집니다.
- 노트에는 요청/응답이 그대로 남습니다. 비서 앱이 접근할 수 있는 범위를 생각해서 민감한 정보는 넣지 마세요.
- 비서가 노트 형식(`---` 줄, `## 답변`/`## 결과` 제목)을 망가뜨리면 PC 가 답을 못 읽습니다. `pob show <id>` 의 노트 경로를 열어 확인하세요.

## 개발

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -e . pytest
.venv/Scripts/python -m pytest -q
```

## 라이선스

MIT. 원본 pickle-bridge © Declan.
