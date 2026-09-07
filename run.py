"""Start the whole thing with one command.

    python run.py            build the UI if needed, serve everything on :8000
    python run.py --dev      hot-reloading UI on :5173, API on :8000
    python run.py --no-open  don't open a browser

Default mode serves the built frontend from the API process, so there is one
command, one port and one thing to stop. Use --dev while changing the UI, which
runs Vite alongside for hot reload.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "web")
DIST = os.path.join(WEB, "dist")
API_PORT = 8000
UI_PORT = 5173


def _npm() -> str:
    """npm is a .cmd shim on Windows, which subprocess will not find bare."""
    for name in ("npm.cmd", "npm"):
        found = shutil.which(name)
        if found:
            return found
    sys.exit("npm not found on PATH. Install Node, then run: cd web && npm install")


def _needs_build() -> bool:
    index = os.path.join(DIST, "index.html")
    if not os.path.exists(index):
        return True
    built = os.path.getmtime(index)
    for folder in (os.path.join(WEB, "src"), WEB):
        for entry in os.scandir(folder):
            if entry.is_file() and entry.stat().st_mtime > built:
                return True
            if entry.is_dir() and entry.name == "src":
                for f in os.scandir(entry.path):
                    if f.is_file() and f.stat().st_mtime > built:
                        return True
    return False


def _ensure_deps(npm: str) -> None:
    if not os.path.isdir(os.path.join(WEB, "node_modules")):
        print("installing UI dependencies (first run only)...", flush=True)
        subprocess.run([npm, "install"], cwd=WEB, check=True)


def _build(npm: str) -> None:
    print("building the UI...", flush=True)
    subprocess.run([npm, "run", "build"], cwd=WEB, check=True)


def _open_later(url: str) -> None:
    def go() -> None:
        time.sleep(1.5)
        webbrowser.open(url)
    threading.Thread(target=go, daemon=True).start()


def main() -> None:
    dev = "--dev" in sys.argv
    should_open = "--no-open" not in sys.argv
    npm = _npm()

    if dev:
        _ensure_deps(npm)
        ui = subprocess.Popen([npm, "run", "dev"], cwd=WEB)
        url = f"http://localhost:{UI_PORT}"
        print(f"\n  UI   {url}  (hot reload)\n  API  http://localhost:{API_PORT}\n",
              flush=True)
        if should_open:
            _open_later(url)
        try:
            _serve(reload=True)
        finally:
            ui.terminate()
        return

    _ensure_deps(npm)
    if _needs_build():
        _build(npm)

    url = f"http://localhost:{API_PORT}"
    print(f"\n  Poker Trainer  {url}\n", flush=True)
    if should_open:
        _open_later(url)
    _serve(reload=False)


def _serve(reload: bool) -> None:
    import uvicorn
    sys.path.insert(0, ROOT)
    uvicorn.run("api.main:app", host="127.0.0.1", port=API_PORT, reload=reload,
                log_level="warning")


if __name__ == "__main__":
    main()
