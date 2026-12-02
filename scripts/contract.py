"""Export FastAPI's contract and reproduce the frontend SDK without a running API."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from backend.app.main import app

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "contracts/openapi.json"
WEB = ROOT / "frontend"
SDK = WEB / "src/api/generated"


def sources(folder):
    return {p.relative_to(folder): p.read_text(encoding="utf-8") for p in folder.rglob("*") if p.is_file()}


def generate(schema, sdk):
    schema.parent.mkdir(parents=True, exist_ok=True)
    schema.write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    generator = WEB / "node_modules/@hey-api/openapi-ts/bin/run.js"
    subprocess.run(["node", generator, "-i", schema, "-o", sdk], cwd=WEB, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if not parser.parse_args().check:
        generate(SCHEMA, SDK)
        return
    with TemporaryDirectory() as directory:
        schema = Path(directory) / "openapi.json"
        sdk = Path(directory) / "generated"
        generate(schema, sdk)
        if schema.read_text(encoding="utf-8") != SCHEMA.read_text(encoding="utf-8") or sources(sdk) != sources(SDK):
            raise SystemExit("The checked-in API contract or SDK is stale. Run npm run generate.")
    print("API schema and TypeScript SDK match the Python application.")


if __name__ == "__main__":
    main()
