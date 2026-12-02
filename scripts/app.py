"""Project entry points shared by the npm scripts and CI."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from urllib.parse import urlencode
import venv

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
WEB = ROOT / "frontend"
# Copies of backend/app/main.py's names: this script runs on the system Python, which cannot import
# FastAPI. backend/tests/test_session.py pins both copies to the originals.
SESSION_TOKEN_VARIABLE = "FINANCE_DASHBOARD_SESSION_TOKEN"
SESSION_PATH = "/api/session"
# The Vite dev server (frontend/vite.config.ts) forwards /api, cookie included, to `npm run api`, so
# the `api` link opens the page on Vite's port.
VITE_ORIGIN = "http://127.0.0.1:5173"


def run(*arguments, cwd=ROOT):
    subprocess.run(arguments, cwd=cwd, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["install", "serve", "api", "generate", "check", "browser"])
    parser.add_argument("--port", type=int, default=8120)
    args = parser.parse_args()
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if args.command == "install":
        if not PYTHON.exists():
            venv.EnvBuilder(with_pip=True).create(ROOT / ".venv")
        run(PYTHON, "-m", "pip", "install", "-r", "backend/requirements.txt")
        run(npm, "ci", "--prefix", "frontend")
        # Only a checkout that carries the contributor git hooks wires them; the public export does not.
        if (ROOT / "tools/setup_hooks.js").is_file():
            run(npm, "run", "setup")
        return
    if not PYTHON.exists():
        raise SystemExit("Install project dependencies first with npm run bootstrap.")
    if args.command in {"api", "serve"}:
        if args.command == "serve" and not (WEB / "dist/index.html").exists():
            raise SystemExit("Build the UI with npm run build.")
        # The environment carries the token: --reload re-imports the app in a fresh process.
        session_token = secrets.token_urlsafe(32)
        os.environ[SESSION_TOKEN_VARIABLE] = session_token
        page = f"http://127.0.0.1:{args.port}" if args.command == "serve" else VITE_ORIGIN
        print(f"Open {page}{SESSION_PATH}?{urlencode({'token': session_token})}", flush=True)
        run(PYTHON, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1",
            "--port", str(args.port), *(["--reload", "--reload-dir", "backend"] if args.command == "api" else []))
    elif args.command == "generate":
        run(PYTHON, "-m", "scripts.contract")
    elif args.command == "check":
        run(PYTHON, "-m", "pytest", "-q", "backend/tests")
        run(PYTHON, "-m", "scripts.contract", "--check")
        run(npm, "run", "test", cwd=WEB)
        run(npm, "run", "build", cwd=WEB)
    else:
        run(npm, "run", "build", cwd=WEB)
        run(PYTHON, "-m", "pytest", "-q", "tests/browser")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
