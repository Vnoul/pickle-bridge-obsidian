"""pickle-bridge-obsidian 동작 테스트 (임시 폴더를 볼트로, 비서 역할은 테스트가 노트를 직접 고쳐서)."""
from __future__ import annotations

import json
import threading
import time

import pytest

from pickle_bridge_obsidian import cli, config, mcp
from pickle_bridge_obsidian.vault import Bridge, parse_note, render_note, status_ko


@pytest.fixture()
def vault(tmp_path, monkeypatch):
    monkeypatch.setenv("PBO_HOME", str(tmp_path / "cfg"))
    v = tmp_path / "내 드라이브" / "Obsidian" / "My Vault"
    (v / ".obsidian").mkdir(parents=True)
    assert cli.main(["setup", "--vault", str(v)]) == 0
    return v


def assistant_answers(bridge: Bridge, task_id: str, status="done", reply="처리했어요.", result="자세한 결과"):
    """폰 비서가 Drive 에서 노트를 고치는 것을 흉내낸다 (텍스트 편집)."""
    path = bridge._path(task_id)
    text = path.read_text(encoding="utf-8").replace("status: pending", "status: " + status)
    text = text.replace("## 답변\n", "## 답변\n" + reply + "\n").replace("## 결과\n", "## 결과\n" + result + "\n")
    path.write_text(text, encoding="utf-8")


def test_note_roundtrip():
    row = {"id": "a1b2c3d4", "from": "pc", "to": "muse", "status": "pending", "category": "task",
           "created": "2026-12-10 15:30", "task": "두 줄\n요청", "reply": "", "result": ""}
    back = parse_note(render_note(row))
    assert {k: back[k] for k in row} == row


def test_parse_tolerates_quotes_and_bom():
    row = parse_note('﻿---\nid: "a1b2c3d4"\nStatus: done\n---\n# 답변\n좋아요\n')
    assert row["id"] == "a1b2c3d4" and row["status"] == "done" and row["reply"] == "좋아요"


def test_add_get_list_cancel(vault):
    b = Bridge()
    assert b.folder == vault / "Bridge" and b.folder.is_dir()
    row = b.add("회의록 정리", to="muse")
    assert row["status"] == "pending" and row["to"] == "muse" and row["from"] == "pc"
    assert b.get(row["id"])["task"] == "회의록 정리"
    assert [r["id"] for r in b.rows(5, to="muse")] == [row["id"]]
    assert b.rows(5, to="pickle") == []
    assert b.cancel(row["id"])["status"] == "failed"
    assert b.get("../../x") is None and b.get("zzzzzzzz") is None


def test_cli_ask_waits_for_assistant(vault, capsys):
    b = Bridge()

    def phone():
        for _ in range(100):
            rows = b.rows(1)
            if rows:
                assistant_answers(b, rows[0]["id"])
                return
            time.sleep(0.02)

    threading.Thread(target=phone).start()
    code = cli.main(["ask", "오늘 날씨", "--wait", "10", "--interval", "0.05", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["to"] == "pickle" and out["reply"] == "처리했어요." and out["result"] == "자세한 결과"


def test_cli_failed_exit_and_timeout(vault, capsys):
    b = Bridge()
    assert cli.main(["ask", "x", "--wait", "0"]) == cli.TIMEOUT_EXIT
    task_id = b.rows(1)[0]["id"]
    assistant_answers(b, task_id, status="failed", reply="확인 필요")
    assert cli.main(["show", task_id]) == 0
    assert "확인 필요" in capsys.readouterr().out


def test_prompt_uses_drive_path_and_others(vault, capsys):
    assert cli.main(["prompt", "muse"]) == 0
    out = capsys.readouterr().out
    assert '"muse"' in out and "내 드라이브/Obsidian/My Vault/Bridge" in out and "다른 비서(pickle)" in out


def test_mcp_tools(vault):
    resp = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert [t["name"] for t in resp["result"]["tools"]] == ["bridge_ask", "bridge_status", "bridge_reply", "bridge_cancel"]
    b = Bridge()
    row = b.add("요약해줘", to="muse")
    resp = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                       "params": {"name": "bridge_status", "arguments": {"to": "muse"}}})
    assert row["id"] in resp["result"]["content"][0]["text"]


def test_missing_config(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PBO_HOME", str(tmp_path / "none"))
    assert cli.main(["list"]) == 1
    assert "pob setup" in capsys.readouterr().err


def test_status_ko():
    assert status_ko("pending") == "대기" and status_ko("기타") == "기타"


def test_config_add_remove_assistants(vault, capsys):
    assert cli.main(["config", "--add", "claude,codex,gemini"]) == 0
    assert config.load()["assistants"] == ["pickle", "muse", "claude", "codex", "gemini"]
    assert cli.main(["config", "--remove", "pickle", "--to", "muse"]) == 0
    cfg = config.load()
    assert cfg["assistants"] == ["muse", "claude", "codex", "gemini"] and cfg["to"] == "muse"
    assert cli.main(["config", "--assistants", "codex"]) == 0
    assert config.load()["to"] == "codex"  # 기본 비서가 빠지면 첫 번째로


def test_agent_to_agent_inbox_and_reply(vault, capsys):
    """뮤즈가 claude 에이전트에게 일을 넘기고, claude 가 PC 에서 답한다."""
    assert cli.main(["ask", "-f", "muse", "-t", "claude", "코드 리뷰해줘", "--no-wait"]) == 0
    task_id = capsys.readouterr().out.strip()
    assert cli.main(["inbox", "claude", "--json"]) == 0
    assert [r["id"] for r in json.loads(capsys.readouterr().out)] == [task_id]
    assert cli.main(["reply", task_id, "--reply", "문제 없음", "--result", "세부 내용"]) == 0
    assert "완료" in capsys.readouterr().out
    row = Bridge().get(task_id)
    assert (row["from"], row["to"], row["status"], row["reply"]) == ("muse", "claude", "done", "문제 없음")
    assert cli.main(["inbox", "claude", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == []


def test_mcp_reply(vault):
    row = Bridge().add("정리", to="codex", sender="pickle")
    resp = mcp.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                       "params": {"name": "bridge_reply", "arguments": {"id": row["id"], "reply": "끝"}}})
    assert not resp["result"].get("isError")
    assert Bridge().get(row["id"])["reply"] == "끝"
