"""Run the bundled frontend in a native WebView2 window backed by a loopback API."""
import argparse
import ctypes
from http.client import HTTPConnection
import json
import logging
import multiprocessing
import os
from pathlib import Path
import re
import secrets
import socket
import sys
import threading
import time
import winreg

import uvicorn

from backend.app.main import create_app, session_url


def check_runtime():
    component = r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive, component, access=winreg.KEY_READ | view) as key:
                    version = winreg.QueryValueEx(key, "pv")[0]
                    if version and version != "0.0.0.0":
                        return
            except OSError:
                continue
    raise RuntimeError("Install Microsoft Edge WebView2 Evergreen Runtime, then reopen the application.")


def smoke_test(port):
    client = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        client.request("GET", "/")
        page = client.getresponse()
        html = page.read().decode()
        assert page.status == 200 and 'id="root"' in html
        for path in re.findall(r'(?:src|href)="(/assets/[^"]+)"', html) + ["/openapi.json"]:
            client.request("GET", path)
            response = client.getresponse()
            assert response.status == 200 and response.read(), path
        # Without the window's session cookie the API must hand out nothing.
        client.request("GET", "/api/info")
        response = client.getresponse()
        response.read()
        assert response.status == 401, "/api/info answered without the session cookie"

    finally:
        client.close()


class WindowApi:
    """What the page may ask the window for, as window.pywebview.api: only a folder dialog for
    Settings → Your data. It returns a path and opens nothing; the API checks the choice."""

    def __init__(self):
        # Underscored: pywebview hands the page every public attribute, nested objects' methods
        # included, and the window's own (evaluate_js, load_url) must stay out of its reach.
        self._window = None

    def choose_folder(self):
        import webview

        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return chosen[0] if chosen else None


def run_window(title, url, profile):
    check_runtime()
    import webview

    profile.mkdir(parents=True, exist_ok=True)
    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.settings["ALLOW_FILE_URLS"] = False
    api = WindowApi()
    api._window = webview.create_window(title, url, width=1200, height=820,
                                       min_size=(560, 440), text_select=True, js_api=api)

    webview.start(gui="edgechromium", private_mode=False, storage_path=str(profile))


def main():
    resources = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    config = json.loads((resources / "desktop.json").read_text(encoding="utf-8"))
    title = config.get("title", config["name"])
    parser = argparse.ArgumentParser(description=title)
    parser.add_argument("--port", type=int, default=config.get("port", 0))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--no-browser", action="store_true", help="Run the API without an application window.")
    mode.add_argument("--smoke-test", action="store_true", help="Verify packaged assets and exit.")
    args = parser.parse_args()
    folder = Path(os.environ["LOCALAPPDATA"]) / config["name"]
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / "desktop.log"
    logging.basicConfig(filename=log, filemode="w", encoding="utf-8", level=logging.WARNING, force=True)
    try:
        with socket.socket() as listener:
            # Refuse to share the port: no other local program can bind it beside us.
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                listener.bind(("127.0.0.1", 0 if args.smoke_test else args.port))
            except OSError:
                # The fixed port keeps the page's address, and with it the saved view
                # settings, the same across starts; when another program holds it, run anyway.
                logging.warning("Port %s is busy; using a free port, so view settings start fresh.", args.port)
                listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            # A new token each start, never logged: only this window's cookie can read the bookings.
            session_token = secrets.token_urlsafe(32)
            app = create_app(session_token=session_token)
            server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", loop="asyncio",
                                                   http="h11", ws="none", log_config=None, access_log=False))
            if args.no_browser:
                # The exe is built --windowed, so there is no console to print the link to. The
                # per-user folder is readable by this Windows account only, like the window's profile.
                link = folder / "session-link.txt"
                link.write_text(session_url(f"http://127.0.0.1:{port}", session_token) + "\n", encoding="utf-8")
                try:
                    server.run(sockets=[listener])
                finally:
                    link.unlink(missing_ok=True)
                return 0
            worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            worker.start()
            try:
                deadline = time.monotonic() + 15
                while not server.started:
                    if not worker.is_alive() or time.monotonic() >= deadline:
                        raise RuntimeError("The local application server could not start.")
                    time.sleep(.025)
                if args.smoke_test:
                    smoke_test(port)
                else:
                    run_window(title, session_url(f"http://127.0.0.1:{port}", session_token), folder / "WebView2")
            finally:
                server.should_exit = True
                worker.join(timeout=10)
            return 0
    except Exception as error:
        logging.exception("Desktop startup failed")
        if not (args.smoke_test or args.no_browser):
            ctypes.windll.user32.MessageBoxW(None, f"{error}\n\nDetails: {log}", title, 0x10)
        return 1


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
