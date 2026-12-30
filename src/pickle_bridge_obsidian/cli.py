"""터미널 명령: pob setup / ask / list / show / cancel / prompt / ping / config / doctor / mcp."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional

from . import __version__, config
from .vault import DONE, Bridge, BridgeError, status_ko

TIMEOUT_EXIT = 3
FAILED_EXIT = 2
ASSETS = Path(__file__).resolve().parent / "assets"
DRIVE_ROOTS = ("내 드라이브", "My Drive")


def err(msg: str) -> None:
    print(msg, file=sys.stderr)


def drive_path(folder: Path) -> str:
    """'G:\\내 드라이브\\Obsidian\\Vault\\Bridge' → '내 드라이브/Obsidian/Vault/Bridge' (비서에게 알려줄 경로)."""
    parts = folder.parts
    for i, part in enumerate(parts):
        if part in DRIVE_ROOTS:
            return "/".join(parts[i:])
    return str(folder)


def render_prompt(name: str, folder: Path, assistants: List[str]) -> str:
    others = ", ".join(a for a in assistants if a != name) or "없음"
    text = (ASSETS / "prompt.txt").read_text(encoding="utf-8")
    return text.replace("{{NAME}}", name).replace("{{FOLDER}}", drive_path(folder)).replace("{{OTHERS}}", others)


def copy_to_clipboard(text: str) -> bool:
    """OS 별 클립보드 명령을 시도. 실패하면 False."""
    if os.name == "nt":
        candidates = [["clip"]]
    elif sys.platform == "darwin":
        candidates = [["pbcopy"]]
    else:
        candidates = [["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]]
    for cmd in candidates:
        if shutil.which(cmd[0]) is None:
            continue
        try:
            # Windows clip 은 UTF-16 이어야 한글이 안 깨진다
            data = text.encode("utf-16-le") if os.name == "nt" else text.encode("utf-8")
            subprocess.run(cmd, input=data, check=True, timeout=5)
            return True
        except (subprocess.SubprocessError, OSError):
            continue
    return False


def print_row(row: dict) -> None:
    print("id      : %s" % row.get("id"))
    print("보냄/받음: %s → %s" % (row.get("from"), row.get("to")))
    print("요청    : %s" % row.get("task"))
    print("상태    : %s" % status_ko(row.get("status")))
    print("등록    : %s" % row.get("created"))
    print("노트    : %s" % row.get("file"))
    if row.get("reply"):
        print("\n[답변]\n%s" % row.get("reply"))
    if row.get("result"):
        print("\n[상세 결과]\n%s" % row.get("result"))


# ---------------------------------------------------------------- commands
def cmd_setup(args) -> int:
    vault = Path(args.vault).expanduser().resolve()
    if not vault.is_dir():
        err("볼트 폴더가 없습니다: %s" % vault)
        return 1
    if not (vault / ".obsidian").is_dir():
        err("참고: %s 에 .obsidian 폴더가 없습니다(Obsidian 볼트가 아닐 수 있음). 그대로 진행합니다." % vault)
    assistants = _names(args.assistants)
    path = config.save(vault=str(vault), folder=args.folder, assistants=assistants, to=assistants[0])
    folder = Bridge().folder
    print("설정 저장: %s\n작업함    : %s" % (path, folder))
    print("\n다음: 비서마다 연결 문장을 보내세요.")
    for name in assistants:
        print("  pob prompt %s --copy" % name)
    return 0


def _names(text: str) -> List[str]:
    return [a.strip() for a in text.split(",") if a.strip()]


def cmd_config(args) -> int:
    cfg = config.load()
    names = list(cfg["assistants"])
    if args.assistants:
        names = _names(args.assistants)
    names += [n for n in _names(args.add or "") if n not in names]
    names = [n for n in names if n not in _names(args.remove or "")]
    if args.to or args.folder or names != cfg["assistants"]:
        if not names:
            err("비서가 최소 하나는 있어야 합니다.")
            return 1
        to = args.to or (cfg["to"] if cfg["to"] in names else names[0])
        print("저장했습니다: %s" % config.save(to=to, folder=args.folder, assistants=names))
    print(json.dumps(config.load(), indent=2, ensure_ascii=False))
    print("\n경로: %s" % config.config_path())
    return 0


def cmd_prompt(args) -> int:
    cfg = config.load()
    text = render_prompt(args.name or cfg["to"], config.mailbox(), cfg["assistants"])
    if args.copy and copy_to_clipboard(text):
        err("클립보드에 복사했습니다. %s 앱 대화창에 붙여넣으세요.\n" % (args.name or cfg["to"]))
    print(text)
    return 0


def cmd_ping(args) -> int:
    print("작업함 OK: %s" % Bridge().ping()["folder"])
    return 0


def cmd_ask(args) -> int:
    task = " ".join(args.task).strip()
    if not task:
        err('요청이 비어 있습니다. 예: pob ask "내일 회의록 정리해줘"')
        return 1
    to = args.to or config.load()["to"]
    bridge = Bridge()
    row = bridge.add(task, to=to, category=args.category, sender=args.sender)
    task_id = row["id"]
    err("접수됨 · %s 에게 · id=%s" % (to, task_id))
    if args.no_wait:
        print(task_id)
        return 0

    deadline = time.time() + args.wait
    last: Optional[str] = None
    while time.time() < deadline:
        time.sleep(args.interval)
        cur = bridge.get(task_id) or {}
        state = str(cur.get("status", "")).strip()
        if state != last:
            err("  … 상태=%s" % status_ko(state))
            last = state
        if state in DONE:
            if args.json:
                print(json.dumps(cur, ensure_ascii=False, indent=2))
            else:
                print_row(cur)
            return 0 if state in ("done", "완료") else FAILED_EXIT
    err("시간 초과(%ss). 진행중일 수 있습니다: pob show %s" % (args.wait, task_id))
    return TIMEOUT_EXIT


def cmd_list(args) -> int:
    rows = Bridge().rows(args.limit, to=args.to)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    if not rows:
        print("작업 없음")
        return 0
    for row in rows:
        reply = str(row.get("reply") or "").replace("\n", " ")[:60]
        route = "%s→%s" % (row.get("from"), row.get("to"))
        print("%s  %-4s  %-13s  %s  %s" % (row.get("id"), status_ko(row.get("status")), route,
                                          str(row.get("created"))[:16], str(row.get("task")).replace("\n", " ")[:40]))
        if reply:
            print("          ↳ %s" % reply)
    return 0


def cmd_show(args) -> int:
    row = Bridge().get(args.id)
    if not row:
        err("id 를 찾을 수 없습니다: %s" % args.id)
        return 1
    if args.json:
        print(json.dumps(row, ensure_ascii=False, indent=2))
    else:
        print_row(row)
    return 0


def cmd_cancel(args) -> int:
    row = Bridge().cancel(args.id)
    if not row:
        err("id 를 찾을 수 없습니다: %s" % args.id)
        return 1
    print("취소 표시됨 · id=%s · 상태=%s" % (args.id, status_ko(row.get("status"))))
    return 0


def cmd_inbox(args) -> int:
    rows = [r for r in Bridge().rows(200, to=args.name) if r.get("status") == "pending"]
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    if not rows:
        print("%s 앞으로 대기 중인 일 없음" % args.name)
    for row in reversed(rows):
        print("%s  %s → %s  %s\n    %s" % (row["id"], row.get("from"), row.get("to"), row.get("created"),
                                         str(row.get("task")).replace("\n", "\n    ")))
    return 0


def cmd_reply(args) -> int:
    row = Bridge().reply(args.id, args.status, args.reply, args.result)
    if not row:
        err("id 를 찾을 수 없습니다: %s" % args.id)
        return 1
    print("답변 기록 · id=%s · 상태=%s" % (args.id, status_ko(row.get("status"))))
    return 0


def cmd_doctor(args) -> int:
    cfg = config.load()
    print("설정 파일 : %s" % config.config_path())
    print("볼트      : %s" % cfg["vault"])
    bridge = Bridge()
    print("작업함    : %s (OK)" % bridge.folder)
    print("비서      : %s (기본: %s)" % (", ".join(cfg["assistants"]), cfg["to"]))
    rows = bridge.rows(200)
    ok = True
    for name in cfg["assistants"]:
        waiting = [r for r in rows if r.get("to") == name and r.get("status") == "pending"]
        if waiting:
            ok = False
            print("  ⚠ %s 대기 %d건 (가장 오래된 것: %s %s) — 그 비서가 5분 확인을 하고 있는지 보세요."
                  % (name, len(waiting), waiting[-1]["id"], waiting[-1].get("created")))
    unknown = sorted({r.get("to") for r in rows} - set(cfg["assistants"]) - {"pc"})
    if unknown:
        print("  ⚠ 등록되지 않은 받는 이: %s" % ", ".join(map(str, unknown)))
    print("\n결과: %s" % ("정상" if ok else "확인 필요"))
    return 0


def cmd_mcp(args) -> int:
    from .mcp import main as mcp_main

    return mcp_main()


# ---------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pob",
        description="Obsidian 볼트(Google Drive)를 우편함으로 피클·뮤즈 같은 AI 비서에게 일 맡기기",
        epilog='처음이면: pob setup --vault "G:\\내 드라이브\\Obsidian\\My Vault"',
    )
    parser.add_argument("--version", action="version", version="pickle-bridge-obsidian %s" % __version__)
    sub = parser.add_subparsers(dest="cmd")

    p = sub.add_parser("setup", help="볼트·작업함 폴더·비서 목록 저장")
    p.add_argument("--vault", required=True, help="Obsidian 볼트 경로 (Google Drive 안)")
    p.add_argument("--folder", default="Bridge", help="볼트 안 작업함 폴더 (기본 Bridge)")
    p.add_argument("--assistants", default="pickle,muse", help="비서 이름들, 첫 번째가 기본 (기본 pickle,muse)")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("config", help="설정 확인 / 비서 추가·삭제 / 기본 비서·폴더 변경")
    p.add_argument("--add", help="비서 추가 (쉼표로 여러 개: claude,codex)")
    p.add_argument("--remove", help="비서 빼기 (쉼표로 여러 개)")
    p.add_argument("--assistants", help="비서 목록 통째로 바꾸기 (쉼표)")
    p.add_argument("--to", help="기본으로 보낼 비서")
    p.add_argument("--folder")
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("prompt", help="비서 앱에 붙여넣을 연결 문장 출력")
    p.add_argument("name", nargs="?", help="비서 이름 (기본: 기본 비서)")
    p.add_argument("--copy", action="store_true", help="클립보드에도 복사")
    p.set_defaults(func=cmd_prompt)

    p = sub.add_parser("ping", help="작업함 폴더 확인")
    p.set_defaults(func=cmd_ping)

    p = sub.add_parser("ask", help="일 맡기고 결과 기다리기")
    p.add_argument("task", nargs="+")
    p.add_argument("-t", "--to", help="받을 비서 (기본: 설정의 to)")
    p.add_argument("-f", "--from", dest="sender", default="pc", help="보내는 이 (기본 pc, 에이전트면 자기 이름)")
    p.add_argument("--no-wait", action="store_true", help="접수만 하고 id 출력")
    p.add_argument("--wait", type=int, default=900, help="최대 대기 초 (기본 900)")
    p.add_argument("--interval", type=float, default=20.0, help="확인 주기 초 (기본 20)")
    p.add_argument("--category", default="task", choices=["task", "briefing", "idea", "quick_action"])
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("list", help="최근 작업 목록")
    p.add_argument("--limit", type=int, default=15)
    p.add_argument("-t", "--to", help="받는 이로 거르기 (pc = 비서가 나에게 보낸 것)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="작업 하나 보기")
    p.add_argument("id")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("inbox", help="어떤 비서/에이전트 앞으로 대기 중인 일 보기")
    p.add_argument("name", help="받는 이 이름 (예: claude, pc)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_inbox)

    p = sub.add_parser("reply", help="받은 일에 답하기 (PC 에이전트가 비서 역할을 할 때)")
    p.add_argument("id")
    p.add_argument("--status", default="done", choices=["running", "done", "failed"])
    p.add_argument("--reply", help="한두 문장 요약")
    p.add_argument("--result", help="자세한 결과")
    p.set_defaults(func=cmd_reply)

    p = sub.add_parser("cancel", help="대기 작업 취소 표시")
    p.add_argument("id")
    p.set_defaults(func=cmd_cancel)

    p = sub.add_parser("doctor", help="설정·작업함·대기 작업 점검")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("mcp", help="MCP 서버 실행(에이전트 연동)")
    p.set_defaults(func=cmd_mcp)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 1
    try:
        return args.func(args)
    except (config.ConfigError, BridgeError) as exc:
        err(str(exc))
        return 1
    except KeyboardInterrupt:
        err("\n중단했습니다.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
