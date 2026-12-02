"""The notices file that ships beside the exe names every bundled package with its license text."""
from scripts.third_party_notices import BACKEND_ROOTS, collect, render


def backend_and_ui():
    # The desktop window and PyInstaller are installed only for a Windows build, not for the tests.
    return {item.name.lower(): item for item in collect(BACKEND_ROOTS, bootloader=False)}


def test_the_backend_packages_and_their_requirements_are_listed_with_their_texts():
    components = backend_and_ui()
    for name in ("fastapi", "starlette", "pydantic", "uvicorn", "regex", "python"):
        assert name in components, name
        assert len(components[name].text) > 200, f"{name} has no license text"
    assert "Apache" in components["regex"].text


def test_the_ui_bundle_packages_are_listed_and_the_dev_tools_are_not():
    components = backend_and_ui()
    for name in ("react", "react-dom", "echarts", "zrender", "lucide-react", "@fontsource-variable/dm-sans"):
        assert name in components, name
    assert "SIL Open Font License" in components["@fontsource-variable/dm-sans"].text
    for tool in ("vite", "vitest", "typescript", "@hey-api/openapi-ts", "pytest", "playwright"):
        assert tool not in components, tool


def test_the_file_states_the_program_license_first():
    text = render(list(backend_and_ui().values()))
    assert text.startswith("EasyFinanceDashboard is licensed under the GNU General Public License, version 3 or later")
    assert "License: MIT" in text
