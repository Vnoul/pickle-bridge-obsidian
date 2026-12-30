"""Obsidian 볼트 폴더를 우편함으로 쓰는 브리지 (표준 라이브러리만).

작업 하나 = 노트 하나: <볼트>/<폴더>/<YYYY-MM-DD HHMM> <id>.md

---
id: a1b2c3d4
from: pc
to: pickle
status: pending
category: task
created: 2026-12-10 15:30
---
## 요청
...
## 답변
## 결과

볼트가 Google Drive 동기화 폴더 안에 있으면 폰의 AI 비서(피클, 뮤즈 …)가
Drive 에서 같은 노트를 읽고 고친다. PC 쪽에는 네트워크·토큰이 필요 없다.
"""
from __future__ import annotations

import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import config

DONE = {"done", "failed", "완료", "실패"}
STATUS_KO = {"pending": "대기", "running": "진행중", "done": "완료", "failed": "실패"}
FIELDS = ("id", "from", "to", "status", "category", "created")
SECTIONS = {"요청": "task", "답변": "reply", "결과": "result"}


class BridgeError(Exception):
    """볼트 폴더 접근/노트 형식 오류."""


def status_ko(value) -> str:
    text = str(value or "").strip()
    return STATUS_KO.get(text, text)


def parse_note(text: str) -> dict:
    """frontmatter(key: value) + '## 요청/답변/결과' 섹션을 dict 로."""
    row: dict = {"task": "", "reply": "", "result": ""}
    body = text.lstrip("﻿")
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n?", body, re.S)
    if m:
        for line in m.group(1).splitlines():
            key, sep, val = line.partition(":")
            if sep:
                row[key.strip().lower()] = val.strip().strip("'\"")
        body = body[m.end():]
    current = None
    for line in body.splitlines():
        h = re.match(r"#{1,6}\s*(.+?)\s*$", line)
        if h and h.group(1) in SECTIONS:
            current = SECTIONS[h.group(1)]
            continue
        if current:
            row[current] += line + "\n"
    for k in SECTIONS.values():
        row[k] = row[k].strip()
    return row


def render_note(row: dict) -> str:
    head = "\n".join("%s: %s" % (k, row.get(k, "")) for k in FIELDS)
    return "---\n%s\n---\n## 요청\n%s\n\n## 답변\n%s\n\n## 결과\n%s\n" % (
        head, row.get("task", ""), row.get("reply", ""), row.get("result", ""))


class Bridge:
    """볼트 우편함. 설정은 config 모듈에서 읽는다."""

    def __init__(self, folder: Optional[str] = None) -> None:
        self.folder = Path(folder) if folder else config.mailbox()
        if not self.folder.parent.is_dir():
            raise BridgeError("볼트 폴더가 없습니다: %s (Google Drive 가 실행 중인지 확인)" % self.folder.parent)
        self.folder.mkdir(exist_ok=True)

    def _path(self, task_id: str) -> Optional[Path]:
        task_id = task_id.strip()
        if not re.fullmatch(r"[0-9a-f]{8}", task_id):
            return None
        hits = sorted(self.folder.glob("* %s.md" % task_id))
        return hits[0] if hits else None

    def _read(self, path: Path) -> dict:
        row = parse_note(path.read_text(encoding="utf-8", errors="replace"))
        row["file"] = str(path)
        row.setdefault("createdAt", row.get("created", ""))
        return row

    def _write(self, path: Path, row: dict) -> None:
        # Drive 가 반쯤 쓴 파일을 올리지 않게 임시 파일 → 교체
        tmp = path.with_suffix(".md.tmp")
        tmp.write_text(render_note(row), encoding="utf-8")
        os.replace(tmp, path)

    # --- 공개 메서드 (원본 pickle-bridge 와 같은 모양) -------------------
    def ping(self) -> dict:
        return {"ok": True, "folder": str(self.folder)}

    def add(self, task: str, to: str = "pickle", category: str = "task", sender: str = "pc") -> dict:
        task = task.strip()
        if not task:
            raise BridgeError("task 가 비어 있습니다.")
        now = datetime.now()
        row = {
            "id": uuid.uuid4().hex[:8], "from": sender, "to": to, "status": "pending",
            "category": category, "created": now.strftime("%Y-%m-%d %H:%M"), "task": task,
        }
        path = self.folder / ("%s %s.md" % (now.strftime("%Y-%m-%d %H%M"), row["id"]))
        self._write(path, row)
        return self._read(path)

    def get(self, task_id: str) -> Optional[dict]:
        path = self._path(task_id)
        return self._read(path) if path else None

    def rows(self, limit: int = 15, to: Optional[str] = None) -> list:
        out = []
        for path in sorted(self.folder.glob("*.md"), reverse=True):
            row = self._read(path)
            if row.get("id") and (not to or row.get("to") == to):
                out.append(row)
            if len(out) >= limit:
                break
        return out

    def reply(self, task_id: str, status: str = "done", reply: Optional[str] = None,
              result: Optional[str] = None) -> Optional[dict]:
        """받은 작업에 답한다 (PC 쪽 에이전트가 비서 역할을 할 때)."""
        path = self._path(task_id)
        if not path:
            return None
        row = self._read(path)
        row["status"] = status
        if reply is not None:
            row["reply"] = reply
        if result is not None:
            row["result"] = result
        self._write(path, row)
        return self._read(path)

    def cancel(self, task_id: str) -> Optional[dict]:
        row = self.get(task_id)
        return row and self.reply(task_id, "failed", row.get("reply") or "PC에서 취소")
