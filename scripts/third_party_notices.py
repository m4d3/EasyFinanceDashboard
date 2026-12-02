"""Collect the license texts of everything the Windows program bundles into one notices file.

The exe carries Python, the backend's runtime packages, the PyInstaller bootloader and the built UI
with its npm production packages. Their MIT, BSD, Apache and OFL licenses require the license text
with every binary copy, so the build writes this file next to the exe.

    python -m scripts.third_party_notices dist/THIRD_PARTY_NOTICES.txt
"""
from __future__ import annotations

from dataclasses import dataclass
from importlib import metadata
import json
from pathlib import Path
import re
import sys

from packaging.markers import default_environment
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]
# What the app imports at run time (backend/requirements.in minus the test tools) plus the
# desktop window from scripts/windows-build.txt. Their own requirements are followed from here.
BACKEND_ROOTS = ("fastapi", "pydantic", "uvicorn", "regex")
DESKTOP_ROOTS = ("pywebview",)
# PyInstaller bundles only its bootloader, under its GPL-2.0-or-later "bootloader exception";
# its own Python dependencies stay on the build machine.
BOOTLOADER = "pyinstaller"
LICENSE_FILE = re.compile(r"(^|/)(LICEN[CS]E|COPYING|NOTICE)[^/]*$", re.IGNORECASE)


@dataclass(frozen=True)
class Component:
    name: str
    version: str
    license: str
    text: str


def license_name(dist: metadata.Distribution) -> str:
    meta = dist.metadata
    expression = meta.get("License-Expression")
    if expression:
        return expression
    classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    short = (meta.get("License") or "").strip().splitlines()
    return classifiers[0] if classifiers else (short[0] if short and len(short[0]) < 80 else "see text")


def license_text(files) -> str:
    texts = [file.read_text(encoding="utf-8", errors="replace").strip()
             for file in sorted(files, key=str) if file.is_file()]
    return "\n\n".join(texts)


def python_component(dist: metadata.Distribution) -> Component:
    files = [Path(dist.locate_file(path)) for path in dist.files or [] if LICENSE_FILE.search(str(path))]
    return Component(dist.metadata["Name"], dist.version, license_name(dist), license_text(files))


def python_packages(roots: tuple[str, ...]) -> list[Component]:
    """The roots and every requirement they pull in on this platform, without extras."""
    environment = default_environment()
    seen: dict[str, metadata.Distribution] = {}
    pending = list(roots)
    while pending:
        name = pending.pop()
        key = name.lower().replace("_", "-")
        if key in seen:
            continue
        dist = metadata.distribution(name)
        seen[key] = dist
        for line in dist.requires or []:
            requirement = Requirement(line)
            if requirement.marker and not requirement.marker.evaluate({**environment, "extra": ""}):
                continue
            pending.append(requirement.name)
    return [python_component(dist) for dist in seen.values()]


def python_runtime() -> Component:
    text = license_text([Path(sys.base_prefix) / "LICENSE.txt"])
    return Component("Python", sys.version.split()[0], "PSF-2.0", text)


def npm_packages(frontend: Path = ROOT / "frontend") -> list[Component]:
    """The production packages of the UI bundle, from package-lock.json (dev tools excluded)."""
    lock = json.loads((frontend / "package-lock.json").read_text(encoding="utf-8"))
    found = []
    for path, entry in lock["packages"].items():
        if not path.startswith("node_modules/") or entry.get("dev") or entry.get("link"):
            continue
        folder = frontend / path
        if not folder.is_dir():
            continue  # an optional package for another platform
        files = [file for file in folder.iterdir() if LICENSE_FILE.search(file.name)]
        name = path.rsplit("node_modules/", 1)[1]
        found.append(Component(name, entry.get("version", ""), entry.get("license", "see text"), license_text(files)))
    return found


def collect(python_roots: tuple[str, ...] = BACKEND_ROOTS + DESKTOP_ROOTS, bootloader: bool = True) -> list[Component]:
    components = [python_runtime(), *python_packages(python_roots), *npm_packages()]
    if bootloader:
        components.append(python_component(metadata.distribution(BOOTLOADER)))
    return sorted(components, key=lambda item: item.name.lower())


def render(components: list[Component]) -> str:
    rule = "=" * 78
    head = ("EasyFinanceDashboard is licensed under the GNU General Public License, version 3 or later\n"
            "(see LICENSE). The program bundles the following components under their own licenses.\n")
    parts = [head]
    for item in components:
        parts.append(f"{rule}\n{item.name} {item.version}\nLicense: {item.license}\n{rule}\n\n"
                     f"{item.text or '(The package ships no license file; see its license identifier above.)'}\n")
    return "\n".join(parts)


def main():
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "THIRD_PARTY_NOTICES.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    components = collect()
    target.write_text(render(components), encoding="utf-8")
    print(f"Wrote {len(components)} components to {target}")


if __name__ == "__main__":
    main()
