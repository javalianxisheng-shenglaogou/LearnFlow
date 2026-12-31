"""在 UI 修复批次完成后，将摘要追加到项目记忆。"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
MEMORY_FILE = PROJECT_DIR / "docs" / "记忆.md"


def main() -> int:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        payload = json.loads(sys.stdin.read())
    except (ValueError, OSError):
        print(json.dumps({"ok": False, "error": "输入必须是 JSON"}, ensure_ascii=False))
        return 2

    if not isinstance(payload, dict):
        print(json.dumps({"ok": False, "error": "JSON 顶层必须是对象"}, ensure_ascii=False))
        return 2

    title = payload.get("title")
    record = payload.get("record")
    if not isinstance(title, str) or not title.strip() or not isinstance(record, str) or not record.strip():
        print(json.dumps({"ok": False, "error": "需要提供 title 和 record"}, ensure_ascii=False))
        return 2

    requested_dir = Path(str(payload.get("cwd", Path.cwd()))).resolve()
    if not requested_dir.is_relative_to(PROJECT_DIR):
        print(json.dumps({"ok": False, "error": "工作目录不属于当前项目"}, ensure_ascii=False))
        return 2

    entry = f"\n\n### {date.today().isoformat()} · {title.strip()}\n\n{record.strip()}\n"
    with MEMORY_FILE.open("a", encoding="utf-8", newline="\n") as memory_file:
        memory_file.write(entry)

    print(json.dumps({"ok": True, "memory_file": str(MEMORY_FILE)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
