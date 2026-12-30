"""pob MCP 서버 (stdio JSON-RPC 2.0) — 에이전트가 피클·뮤즈 같은 AI 비서에게 일을 맡길 수 있게 한다.

실행: `pob-mcp` 또는 `pob mcp`
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any, Dict, List, Optional

from . import __version__, config
from .vault import DONE, Bridge, BridgeError

PROTOCOL = "2024-11-05"
SERVER_INFO = {"name": "pickle-bridge-obsidian", "version": __version__}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "bridge_ask",
        "description": (
            "폰의 AI 비서(피클, 뮤즈 등)에게 작업을 맡긴다(전화·예약·조사·요약·정리 등). "
            "Google Drive 의 Obsidian 노트를 경유하므로 보통 5~10분 걸리고, 결과가 올 때까지 기다렸다가 답변과 상세 결과를 반환한다."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "비서에게 시킬 일을 자연스러운 한국어 한 문단으로."},
                "to": {"type": "string", "description": "받을 비서/에이전트 이름(pickle, muse, claude …). 비우면 기본 비서."},
                "from": {"type": "string", "default": "pc", "description": "보내는 이 이름. 에이전트라면 자기 이름."},
                "wait_seconds": {"type": "integer", "default": 600, "description": "결과를 기다릴 최대 초."},
                "category": {"type": "string", "enum": ["task", "briefing", "idea", "quick_action"], "default": "task"},
            },
            "required": ["task"],
        },
    },
    {
        "name": "bridge_status",
        "description": "맡긴 작업의 상태/답변을 조회한다. id 를 주면 그 작업, 없으면 최근 목록(to 로 거르기, to=pc 는 비서가 나에게 보낸 것).",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}, "to": {"type": "string"}, "limit": {"type": "integer", "default": 10}},
        },
    },
    {
        "name": "bridge_reply",
        "description": (
            "나(에이전트) 앞으로 온 작업에 답한다. bridge_status(to=<내 이름>) 에서 status=pending 인 일을 처리한 뒤 "
            "status=done 과 reply(요약)/result(상세)를 적는다. 시작할 때 status=running 으로 먼저 표시해도 된다."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "status": {"type": "string", "enum": ["running", "done", "failed"], "default": "done"},
                "reply": {"type": "string"},
                "result": {"type": "string"},
            },
            "required": ["id"],
        },
    },
    {
        "name": "bridge_cancel",
        "description": "아직 처리되지 않은 작업을 취소 표시한다.",
        "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
    },
]


def _text(payload: Any) -> Dict[str, Any]:
    body = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, indent=2)
    return {"content": [{"type": "text", "text": body}]}


def call_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    bridge = Bridge()
    if name == "bridge_ask":
        task = str(args.get("task", "")).strip()
        if not task:
            return {"isError": True, **_text("task 가 비어 있습니다.")}
        to = str(args.get("to") or config.load()["to"])
        row = bridge.add(task, to=to, category=args.get("category", "task"), sender=str(args.get("from") or "pc"))
        task_id = row["id"]
        deadline = time.time() + int(args.get("wait_seconds", 600))
        while time.time() < deadline:
            time.sleep(15)
            cur = bridge.get(task_id) or {}
            state = str(cur.get("status", "")).strip()
            if state in DONE:
                ok = state in ("done", "완료")
                return {
                    "isError": not ok,
                    **_text({
                        "id": task_id,
                        "to": to,
                        "status": cur.get("status"),
                        "task": cur.get("task"),
                        "reply": cur.get("reply"),
                        "result": cur.get("result"),
                    }),
                }
        return {
            "isError": False,
            **_text({
                "id": task_id,
                "status": "pending",
                "task": task,
                "note": "아직 처리 전입니다. 나중에 bridge_status(id) 로 확인하세요.",
            }),
        }
    if name == "bridge_status":
        if args.get("id"):
            return _text(bridge.get(str(args["id"])))
        return _text(bridge.rows(int(args.get("limit", 10)), to=args.get("to")))
    if name == "bridge_reply":
        return _text(bridge.reply(str(args["id"]), str(args.get("status") or "done"), args.get("reply"), args.get("result")))
    if name == "bridge_cancel":
        return _text(bridge.cancel(str(args["id"])))
    return {"isError": True, **_text("unknown tool: %s" % name)}


def handle(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    mid = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    def ok(result: Any) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if method == "initialize":
        return ok({"protocolVersion": PROTOCOL, "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO})
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        try:
            return ok(call_tool(str(params.get("name", "")), params.get("arguments") or {}))
        except (BridgeError, Exception) as exc:  # noqa: BLE001 — 도구 오류는 응답으로 돌려준다
            return ok({"isError": True, **_text("%s: %s" % (type(exc).__name__, exc))})
    if mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found: %s" % method}}


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
