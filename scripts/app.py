"""Project entry points shared by the npm scripts and CI."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
WEB = ROOT / "frontend"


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
        return
    if not PYTHON.exists():
        raise SystemExit("Install project dependencies first with npm run bootstrap.")
    if args.command in {"api", "serve"}:
        if args.command == "serve" and not (WEB / "dist/index.html").exists():
            raise SystemExit("Build the UI with npm run build.")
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
