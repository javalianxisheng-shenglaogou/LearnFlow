"""开发前读取记忆文档的钩子脚本。

被 WorkBuddy / CodeBuddy 的 SessionStart、PreCompact 钩子调用：
从 stdin 读取事件 JSON，把项目记忆文档作为 additionalContext 注入会话上下文。
仅在工作区（2026-12-28-20-47-58）或 D:\\Python 目录下生效，避免影响其它项目。

用法：
    python read_memory.py            # 钩子模式（读取 stdin，输出 JSON）
    python read_memory.py --print    # 手动模式：直接打印记忆文档内容
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

MEMORY_FILE = Path(r"D:\Python\docs\记忆.md")
PROJECT_DIR = Path(r"D:\Python")
WORKSPACE_MARKER = "2026-12-28-20-47-58"
MAX_CHARS = 20000


def _is_related(cwd: str) -> bool:
    """只在本项目工作区或 D:\\Python 目录下注入记忆。"""
    env_dir = os.environ.get("CLAUDE_PROJECT_DIR") or os.environ.get("CODEBUDDY_PROJECT_DIR") or ""
    haystacks = [cwd or "", env_dir]
    for item in haystacks:
        text = item.replace("/", "\\").lower()
        if not text:
            continue
        if WORKSPACE_MARKER in text or text.startswith(str(PROJECT_DIR).lower()):
            return True
    return False


def _read_memory() -> str:
    if not MEMORY_FILE.exists():
        return ""
    content = MEMORY_FILE.read_text(encoding="utf-8", errors="replace").strip()
    if len(content) > MAX_CHARS:
        notice = "\n\n…（中间历史已省略，完整内容见 docs/记忆.md）…\n\n"
        start_chars = (MAX_CHARS - len(notice)) // 2
        end_chars = MAX_CHARS - len(notice) - start_chars
        start = content[:start_chars].rsplit("\n", 1)[0]
        end = content[-end_chars:].split("\n", 1)[-1]
        content = start + notice + end
    return content


def main() -> int:
    # 手动模式：直接打印记忆内容，便于检查
    if "--print" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        print(_read_memory())
        return 0

    try:
        raw = sys.stdin.read()
        event = json.loads(raw) if raw.strip() else {}
    except Exception:
        event = {}

    event_name = str(event.get("hook_event_name") or "SessionStart")
    cwd = str(event.get("cwd") or "")

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not _is_related(cwd):
        print(json.dumps({"continue": True}, ensure_ascii=False))
        return 0

    memory = _read_memory()
    if not memory:
        print(
            json.dumps(
                {
                    "continue": True,
                    "systemMessage": "未找到项目记忆文档 D:\\Python\\docs\\记忆.md",
                },
                ensure_ascii=False,
            )
        )
        return 0

    context = (
        "【项目记忆】以下是「智能学习伙伴」项目的操作记忆文档（D:\\Python\\docs\\记忆.md）。"
        "开始开发前请先依据其中的当前状态与约定继续工作；完成操作后记得追加记录。\n\n"
        + memory
    )
    output = {
        "continue": True,
        "suppressOutput": False,
        "systemMessage": "已加载项目记忆文档（D:\\Python\\docs\\记忆.md）",
        "hookSpecificOutput": {
            "hookEventName": event_name,
            "additionalContext": context,
        },
    }
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
