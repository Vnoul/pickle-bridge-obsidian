# Changelog

## [0.1.0] - 2026-12-10

pickle-bridge 0.1.0 에서 포크.

### 바뀜
- 우편함: 구글 시트 + Apps Script 웹앱 → Google Drive 의 Obsidian 볼트 폴더 (노트 하나 = 작업 하나). 웹앱·TOKEN 제거.
- 명령: `pickle` → `pob`, `pickle-mcp` → `pob-mcp`. MCP 도구 `pickle_*` → `bridge_*`.

### 추가
- 여러 비서·에이전트: `from`/`to` 필드, `pob config --add/--remove/--assistants`, `pob ask -t/-f`.
- PC 에이전트가 일을 받는 쪽도 될 수 있게 `pob inbox`, `pob reply`, MCP `bridge_reply`.
- 비서별 연결 문장 `pob prompt <이름>`, 비서별 적체 점검 `pob doctor`.
