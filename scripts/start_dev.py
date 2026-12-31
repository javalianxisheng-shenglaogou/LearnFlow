"""一键启动本地开发环境：后端 FastAPI（8000）+ 前端 Vite（5173）。

用法：
    D:/Python/.venv/Scripts/python.exe D:/Python/scripts/start_dev.py
    D:/Python/.venv/Scripts/python.exe D:/Python/scripts/start_dev.py --no-open

说明：
    - 后端使用 D:/Python/.venv 虚拟环境启动 uvicorn；
    - 前端在 D:/Python/frontend 下执行 npm run dev；
    - 如果某个端口已有服务在运行，会自动跳过启动该服务并复用；
    - 按 Ctrl+C 同时停止本次启动的前后端进程。
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"

BACKEND_PORT = 8000
FRONTEND_PORT = 5173
HEALTH_URL = f"http://127.0.0.1:{BACKEND_PORT}/api/v1/health"
DOCS_URL = f"http://127.0.0.1:{BACKEND_PORT}/docs"
FRONTEND_URL = f"http://127.0.0.1:{FRONTEND_PORT}/"


def pick_python() -> str:
    if VENV_PYTHON.exists():
        return str(VENV_PYTHON)
    return sys.executable


def http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return 200 <= resp.status < 400
    except (urllib.error.URLError, OSError, ValueError):
        return False


def wait_for(url: str, label: str, timeout: float = 45.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if http_ok(url):
            print(f"[OK] {label} 已就绪：{url}")
            return True
        time.sleep(0.8)
    print(f"[WARN] 等待 {label} 超时：{url}")
    return False


def npm_command(args: list[str]) -> list[str]:
    npm = shutil.which("npm.cmd") if os.name == "nt" else shutil.which("npm")
    if npm is None:
        raise RuntimeError("未找到 npm，请先安装 Node.js 并确保 npm 在 PATH 中")
    if os.name == "nt":
        return ["cmd", "/c", npm, *args]
    return [npm, *args]


def start_process(
    cmd: list[str], cwd: Path, name: str, env: dict[str, str] | None = None
) -> subprocess.Popen:
    creationflags = 0
    if os.name == "nt":
        # 独立进程组，便于退出时用 taskkill /T 结束整棵进程树
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    print(f"[START] {name}：{' '.join(cmd)}")
    return subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        creationflags=creationflags,
    )


def stop_process(proc: subprocess.Popen | None, name: str) -> None:
    if proc is None or proc.poll() is not None:
        return
    print(f"[STOP] 正在停止{name}…")
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True,
            check=False,
        )
    else:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description="一键启动智能学习伙伴本地开发环境")
    parser.add_argument("--no-open", action="store_true", help="启动后不自动打开浏览器")
    args = parser.parse_args()

    if not BACKEND_DIR.exists() or not FRONTEND_DIR.exists():
        print(f"[ERROR] 项目目录不完整：{ROOT}")
        return 1

    python = pick_python()
    backend_env = os.environ.copy()
    backend_env.setdefault("PYTHONUTF8", "1")

    backend_proc: subprocess.Popen | None = None
    frontend_proc: subprocess.Popen | None = None

    if http_ok(HEALTH_URL):
        print(f"[SKIP] 后端已在运行，复用现有服务：{HEALTH_URL}")
    else:
        backend_proc = start_process(
            [
                python,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(BACKEND_PORT),
            ],
            BACKEND_DIR,
            "后端 FastAPI",
            env=backend_env,
        )

    if http_ok(FRONTEND_URL):
        print(f"[SKIP] 前端已在运行，复用现有服务：{FRONTEND_URL}")
    else:
        try:
            frontend_proc = start_process(
                npm_command(
                    ["run", "dev", "--", "--host", "127.0.0.1", "--port", str(FRONTEND_PORT)]
                ),
                FRONTEND_DIR,
                "前端 Vite",
            )
        except RuntimeError as exc:
            print(f"[ERROR] {exc}")
            stop_process(backend_proc, "后端")
            return 1

    try:
        backend_ready = wait_for(HEALTH_URL, "后端服务")
        frontend_ready = wait_for(FRONTEND_URL, "前端服务")
        if backend_ready and frontend_ready:
            if backend_proc is None and frontend_proc is None:
                print("\n前后端服务均已由其他进程运行，无需重复启动。")
                return 0
            print("\n开发环境已就绪：")
            print(f"  前端页面：{FRONTEND_URL}")
            print(f"  接口文档：{DOCS_URL}")
            print("按 Ctrl+C 停止本次启动的服务。\n")
            if not args.no_open:
                webbrowser.open(FRONTEND_URL)
        else:
            print("\n部分服务未就绪，请查看上方日志；按 Ctrl+C 退出。\n")

        reported: set[str] = set()
        while True:
            running: list[subprocess.Popen] = []
            for proc, name in ((backend_proc, "后端"), (frontend_proc, "前端")):
                if proc is None:
                    continue
                if proc.poll() is not None:
                    if name not in reported:
                        reported.add(name)
                        print(f"[WARN] {name}进程已退出（退出码 {proc.returncode}）")
                else:
                    running.append(proc)
            if not running:
                break
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\n收到 Ctrl+C，正在停止服务…")
    finally:
        stop_process(frontend_proc, "前端")
        stop_process(backend_proc, "后端")
        print("已退出。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
