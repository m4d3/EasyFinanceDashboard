# browser: drives the built UI in Edge (or bundled Chromium) against an isolated server
"""End-to-end check: import the synthetic export through the UI, use every page,
and prove the page never contacts anything but its own loopback server."""
import os
from pathlib import Path
import re
import socket
from threading import Thread
import time
from urllib.parse import urlsplit

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from backend.app import paths
from backend.app.main import create_app, session_url
from backend.tests.sample_export import export

SESSION_TOKEN = "synthetic-browser-session"


@pytest.fixture(scope="module")
def app_url(tmp_path_factory):
    data = tmp_path_factory.mktemp("data")
    # The test moves the database; the choice must not land in the checkout's own location file.
    with pytest.MonkeyPatch.context() as patch, socket.socket() as listener:
        patch.setattr(paths, "location_file", lambda: data.parent / "location.json")
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        app = create_app(data, session_token=SESSION_TOKEN)
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    pytest.fail("The isolated FastAPI server failed to start.")
                time.sleep(0.02)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive(), "The isolated server did not stop."


def capture(page, name):
    folder = os.environ.get("UI_SCREENSHOT_DIR")
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        page.wait_for_timeout(400)
        page.screenshot(path=Path(folder) / f"{name}.png", full_page=True)


def test_dashboard(app_url, tmp_path):
    sample = tmp_path / "Umsaetze_DE02120300000000202051_2026.01.01.csv"
    sample.write_bytes(export())
    original = sample.read_bytes()
    with sync_playwright() as driver:
        channel = os.environ.get("UI_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "chromium")
        browser = driver.chromium.launch(channel=channel)
        try:
            # Reduced motion exercises that path and makes screenshots show finished charts. The English
            # locale pins the "Like Windows" language: on a German Windows the UI would otherwise turn
            # German and the English link names this test clicks would not exist.
            page = browser.new_page(viewport={"width": 1440, "height": 950}, color_scheme="light",
                                    reduced_motion="reduce", locale="en-US")
            hosts, errors = set(), []
            page.on("request", lambda request: hosts.add(urlsplit(request.url).netloc))
            page.on("pageerror", lambda error: errors.append(str(error)))
            # Without the session link's cookie the API hands out nothing.
            assert page.request.get(f"{app_url}/api/info").status == 401
            page.goto(session_url(app_url, SESSION_TOKEN))
            assert page.url == f"{app_url}/", "The session link must take the token out of the address bar."
            assert page.request.get(f"{app_url}/api/info").status == 200
            expect(page.get_by_role("heading", name="Start with your bank export")).to_be_visible()

            page.goto(f"{app_url}/#/import")
            page.locator("input[type=file]").set_input_files(sample)
            expect(page.get_by_text("Atruvia (GLS Bank / Volksbank)")).to_be_visible()
            page.get_by_role("button", name="Import").filter(has_text="new bookings").click()
            expect(page.get_by_role("status").filter(has_text="Imported")).to_be_visible()
            assert sample.read_bytes() == original, "The import must never modify the source file."

            page.goto(f"{app_url}/#/")
            expect(page.locator(".kpi").filter(has_text="Fixed costs / month")).to_contain_text("€")
            expect(page.locator(".insight").first).to_be_visible()
            expect(page.locator(".chart svg").first).to_be_visible()
            capture(page, "overview")

            nav = page.get_by_role("navigation", name="Main")
            nav.get_by_role("link", name="Transactions").click()
            page.get_by_label("Search bookings").fill("netflix")
            expect(page.locator(".filter-summary")).to_contain_text("24 bookings")
            first = page.locator(".tx-row:not(.tx-head)").first
            first.get_by_role("button", name="Subscriptions").click()
            page.get_by_placeholder("Choose category…").fill("leisure")
            page.keyboard.press("Enter")
            expect(first.get_by_role("button", name="Leisure & travel")).to_be_visible()
            page.get_by_role("button", name="Apply to all as rule").click()
            expect(page.locator(".tx-row").filter(has_text="Subscriptions")).to_have_count(0)
            first.locator(".tx-payee").click()
            expect(page.get_by_role("complementary", name="Booking details")).to_contain_text("Recurring monthly")
            capture(page, "transactions")

            page.keyboard.press("Escape")
            page.get_by_label("Search bookings").fill("")
            rows = page.locator(".tx-row:not(.tx-head)")
            amount = page.get_by_role("columnheader", name="Amount")
            amount.get_by_role("button").click()  # first click: largest payment first (the 950 EUR rent)
            expect(rows.first).to_contain_text(re.compile(r"-950[.,]00"))
            amount.get_by_role("button").click()  # second click: largest income first (November salary with bonus)
            expect(rows.first).to_contain_text(re.compile(r"3[.,]350[.,]00"))
            expect(amount).to_have_attribute("aria-sort", "descending")
            page.get_by_role("columnheader", name="Payee").get_by_role("button").click()
            expect(rows.first).to_contain_text("ALDI SUED")

            for name, marker in [("Monthly", "Spending through the month"), ("Yearly", "Spending per category and month"),
                                 ("Recurring", "All recurring payments"), ("Categories & rules", "New category"),
                                 ("Settings", "Privacy")]:
                nav.get_by_role("link", name=name).click()
                expect(page.get_by_text(marker).first).to_be_visible()
                capture(page, name.split()[0].lower())
            nav.get_by_role("link", name="Recurring").click()
            expect(page.locator(".series").filter(has_text="Netflix International B.V.")).to_be_visible()

            # Key by key, as a person types: a field rebuilt from its parsed tags swallowed each "," and
            # trailing space as they were typed (fill() sets the whole value at once and cannot see that).
            page.goto(f"{app_url}/#/organize?tab=rules")
            page.get_by_label("Pattern").fill("funkfunk")
            tags = page.get_by_label("Add tags (comma separated)")
            tags.press_sequentially("phone, mobile plan")
            expect(tags).to_have_value("phone, mobile plan")
            page.get_by_role("button", name="Create rule").click()
            rule = page.locator("tr").filter(has_text="“funkfunk”")
            expect(rule.locator(".tag")).to_have_text(["phone", "mobile plan"])

            # Settings → Your data: the database moves to a typed-in folder, and both path rows follow at once.
            moved = tmp_path / "moved data"
            nav.get_by_role("link", name="Settings").click()
            page.get_by_role("button", name="Change folder…").click()
            page.get_by_label("New data folder").fill(str(moved))
            page.get_by_role("button", name="Move database here…").click()
            page.get_by_role("dialog").get_by_role("button", name="Move database").click()
            expect(page.locator(".details")).to_contain_text(str(moved / paths.DATABASE_NAME))
            assert (moved / paths.DATABASE_NAME).is_file()

            page.emulate_media(color_scheme="dark")
            nav.get_by_role("link", name="Overview").click()
            capture(page, "overview-dark")
            page.set_viewport_size({"width": 390, "height": 840})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

            assert hosts == {urlsplit(app_url).netloc}, f"The page contacted other hosts: {hosts}"
            assert not errors, errors
        finally:
            browser.close()
