"""Build the current checkout's UI and freeze its production backend into one exe."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    if os.name != "nt":
        raise SystemExit("Build the Windows executable on Windows.")
    python = ROOT / ".venv/Scripts/python.exe"
    if not python.is_file():
        raise SystemExit("Run npm run bootstrap first.")
    config = json.loads((ROOT / "desktop.json").read_text(encoding="utf-8"))
    subprocess.run([python, "-m", "pip", "install", "-r", "scripts/windows-build.txt"], cwd=ROOT, check=True)
    subprocess.run([shutil.which("npm.cmd"), "run", "build"], cwd=ROOT, check=True)
    build = ROOT / "build/windows"
    build.mkdir(parents=True, exist_ok=True)
    cmd = [python, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed", "--noupx",
           "--name", config["name"], "--icon", str(ROOT / "desktop.ico"),
           "--paths", str(ROOT), "--specpath", str(build),
           "--workpath", str(build / "work"), "--distpath", str(ROOT / "dist")]
    for source, destination in [["frontend/dist", "frontend/dist"], ["desktop.json", "."],
                                *config.get("resources", [])]:
        cmd.extend(["--add-data", f"{ROOT / source};{destination}"])
    subprocess.run([*cmd, str(ROOT / "scripts/windows_entry.py")], cwd=ROOT, check=True)
    exe = ROOT / "dist" / (config["name"] + ".exe")
    # The PE optional header records which Windows subsystem launches the app.
    with exe.open("rb") as binary:
        binary.seek(0x3C)
        pe_offset = int.from_bytes(binary.read(4), "little")
        binary.seek(pe_offset + 24 + 68)
        if int.from_bytes(binary.read(2), "little") != 2:
            raise SystemExit("Packaged executable must use the Windows GUI subsystem.")
    subprocess.run([exe, "--smoke-test"], cwd=build, timeout=120, check=True)
    print(f"Verified {exe}")
    # The bundled packages' licenses require their texts beside every binary copy.
    subprocess.run([python, "-m", "scripts.third_party_notices", str(exe.parent / "THIRD_PARTY_NOTICES.txt")],
                   cwd=ROOT, check=True)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
