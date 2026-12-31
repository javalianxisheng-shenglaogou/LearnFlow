"""本地受限子进程 Python 运行器（非安全沙箱，仅限本机开发/学习使用）。

隔离要点：
- 每次执行写入独立临时目录，作为子进程工作目录，结束后自动清理；
- 子进程仅保留最小环境变量（PATH / SYSTEMROOT 等），清空敏感变量；
- 使用 ``python -I`` 隔离模式，忽略用户 site 与 PYTHON* 环境变量；
- 单次执行超时强制终止进程树；stdout / stderr 超过上限时截断丢弃后续内容；
- 全局并发信号量限制同时运行的任务数。
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings

MAX_CODE_CHARS = 20000
_SAFE_ENV_KEYS = (
    "PATH",
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "TEMP",
    "TMP",
    "HOME",
    "LANG",
)

_SEMAPHORE = threading.BoundedSemaphore(max(1, settings.sandbox_max_concurrency))


@dataclass
class RunResult:
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    timed_out: bool = False
    runtime_ms: int = 0
    truncated: bool = False

    def to_dict(self) -> dict:
        return {
            "stdout": self.stdout,
            "stderr": self.stderr,
            "exit_code": self.exit_code,
            "timed_out": self.timed_out,
            "runtime_ms": self.runtime_ms,
            "truncated": self.truncated,
        }


def _minimal_env() -> dict[str, str]:
    env = {key: os.environ[key] for key in _SAFE_ENV_KEYS if key in os.environ}
    env.update(
        {
            "PYTHONIOENCODING": "utf-8",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
        }
    )
    return env


def _kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
        except Exception:  # noqa: BLE001 终止失败时退化为直接 kill
            pass
    try:
        proc.kill()
    except Exception:  # noqa: BLE001
        pass


def _pump_stdin(stream, data: bytes) -> None:
    try:
        if data:
            stream.write(data)
        stream.flush()
    except Exception:  # noqa: BLE001 子进程提前退出时管道已关闭
        pass
    finally:
        try:
            stream.close()
        except Exception:  # noqa: BLE001
            pass


def _pump_output(stream, limit: int, bucket: dict, key: str) -> None:
    chunks: list[bytes] = []
    total = 0
    truncated = False
    try:
        while True:
            chunk = stream.read(4096)
            if not chunk:
                break
            if total < limit:
                remaining = limit - total
                kept = chunk[:remaining]
                chunks.append(kept)
                total += len(kept)
                if len(chunk) > remaining:
                    truncated = True
            else:
                truncated = True
    except Exception:  # noqa: BLE001
        pass
    finally:
        bucket[key] = b"".join(chunks).decode("utf-8", errors="replace")
        bucket[f"{key}_truncated"] = truncated
        try:
            stream.close()
        except Exception:  # noqa: BLE001
            pass


def run_python(
    code: str,
    stdin_data: str = "",
    timeout_seconds: float | None = None,
) -> RunResult:
    """在受限子进程中执行 Python 代码，返回 stdout / stderr / 退出码 / 耗时。"""
    if not code or not code.strip():
        raise ValueError("代码不能为空")
    if len(code) > MAX_CODE_CHARS:
        raise ValueError(f"代码长度不能超过 {MAX_CODE_CHARS} 个字符")

    timeout = float(timeout_seconds or settings.sandbox_timeout_seconds)
    limit = max(256, int(settings.sandbox_max_output_bytes))
    env = _minimal_env()

    with tempfile.TemporaryDirectory(prefix="lc_sandbox_") as tmp:
        script = Path(tmp) / "main.py"
        script.write_text(code, encoding="utf-8")
        # -I 隔离模式会忽略 PYTHON* 环境变量，因此用 -X utf8 显式开启 UTF-8 模式
        cmd = [sys.executable, "-I", "-X", "utf8", str(script)]
        started = time.perf_counter()
        with _SEMAPHORE:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=tmp,
                env=env,
            )
            bucket: dict = {}
            stdin_thread = threading.Thread(
                target=_pump_stdin,
                args=(proc.stdin, stdin_data.encode("utf-8")),
                daemon=True,
            )
            stdout_thread = threading.Thread(
                target=_pump_output, args=(proc.stdout, limit, bucket, "stdout"), daemon=True
            )
            stderr_thread = threading.Thread(
                target=_pump_output, args=(proc.stderr, limit, bucket, "stderr"), daemon=True
            )
            stdin_thread.start()
            stdout_thread.start()
            stderr_thread.start()
            timed_out = False
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_tree(proc)
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
            stdin_thread.join(timeout=1)
            stdout_thread.join(timeout=2)
            stderr_thread.join(timeout=2)
        runtime_ms = int((time.perf_counter() - started) * 1000)

    stdout = bucket.get("stdout", "")
    stderr = bucket.get("stderr", "")
    truncated = bool(bucket.get("stdout_truncated") or bucket.get("stderr_truncated"))
    if truncated:
        stdout = f"{stdout}\n...[输出超过 {limit} 字节，已截断]"
    if timed_out:
        stderr = (stderr + "\n" if stderr else "") + f"执行超时（超过 {timeout:g} 秒），已终止进程。"
    return RunResult(
        stdout=stdout,
        stderr=stderr,
        exit_code=None if timed_out else proc.returncode,
        timed_out=timed_out,
        runtime_ms=runtime_ms,
        truncated=truncated,
    )
