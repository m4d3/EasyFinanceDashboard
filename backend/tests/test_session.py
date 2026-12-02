"""The API answers only a client that opened the app through its session link.

Host and Origin checks stop web pages, but another program on this PC -- run by another Windows
user, say -- sends neither header. Without the session cookie it must get no bookings and must not
be able to delete them."""
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
import pytest

from backend.app import main

TEST_HOSTS = ("testserver",)
TOKEN = "synthetic-session-token"


@pytest.fixture
def guarded(tmp_path):
    with TestClient(main.create_app(tmp_path, TEST_HOSTS, session_token=TOKEN)) as client:
        yield client


def open_session(client, token=TOKEN):
    return client.get(main.SESSION_PATH, params={"token": token}, follow_redirects=False)


def test_without_the_cookie_reads_exports_and_deletes_are_refused(guarded):
    for method, path in (("GET", "/api/transactions"), ("GET", "/api/export"), ("DELETE", "/api/data")):
        refused = guarded.request(method, path)
        assert refused.status_code == 401, path
        assert refused.json()["detail"] == main.SESSION_MISSING
    guarded.cookies.set(main.SESSION_COOKIE, "guessed")
    assert guarded.get("/api/info").status_code == 401


def test_the_session_link_sets_the_cookie_and_leaves_the_address_bar(guarded):
    opened = open_session(guarded)
    assert opened.status_code == 303
    assert opened.headers["location"] == "/"
    cookie = opened.headers["set-cookie"]
    assert cookie.startswith(f"{main.SESSION_COOKIE}={TOKEN};")
    for attribute in ("HttpOnly", "Path=/", "SameSite=strict"):
        assert attribute.lower() in cookie.lower()
    # A session cookie: it ends when the window closes.
    assert "expires" not in cookie.lower() and "max-age" not in cookie.lower()
    assert guarded.get("/api/transactions").status_code == 200
    assert guarded.get("/api/export").status_code == 200
    assert guarded.delete("/api/data").status_code == 204


def test_a_wrong_token_opens_nothing(guarded):
    for token in ("wrong", "", "ü"):
        refused = open_session(guarded, token)
        assert refused.status_code == 401
        assert "set-cookie" not in refused.headers
    assert guarded.get("/api/info").status_code == 401


def test_without_a_token_the_app_stays_open_for_tests(tmp_path):
    with TestClient(main.create_app(tmp_path, TEST_HOSTS)) as client:
        assert client.get("/api/info").status_code == 200
        assert client.get(main.SESSION_PATH).status_code == 404


def test_api_answers_are_never_cached(guarded):
    open_session(guarded)
    for path in ("/api/transactions", "/api/info", "/api/export"):
        assert guarded.get(path).headers["cache-control"] == "no-store", path
    # The refusal and the link carry no bookings, but the rule is per path, not per answer.
    guarded.cookies.clear()
    assert guarded.get("/api/info").headers["cache-control"] == "no-store"
    assert open_session(guarded).headers["cache-control"] == "no-store"


def test_the_served_app_takes_its_token_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("FINANCE_DASHBOARD_DATA", str(tmp_path))
    monkeypatch.setenv(main.SESSION_TOKEN_VARIABLE, TOKEN)
    with TestClient(main.app_from_environment(), base_url="http://127.0.0.1") as client:
        assert client.get("/api/info").status_code == 401
        assert open_session(client).status_code == 303
        assert client.get("/api/info").status_code == 200


def test_the_launcher_names_the_same_variable_and_link():
    # scripts/app.py runs on the system Python and cannot import main, so it keeps copies.
    from scripts import app as launcher
    assert (launcher.SESSION_TOKEN_VARIABLE, launcher.SESSION_PATH) == (main.SESSION_TOKEN_VARIABLE, main.SESSION_PATH)


def test_the_served_app_without_a_token_makes_one_and_prints_its_link(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FINANCE_DASHBOARD_DATA", str(tmp_path))
    monkeypatch.delenv(main.SESSION_TOKEN_VARIABLE, raising=False)
    served = main.app_from_environment()
    link = capsys.readouterr().err.split()[1]
    token = parse_qs(urlsplit(link).query)["token"][0]
    assert len(token) >= 32
    with TestClient(served, base_url="http://127.0.0.1") as client:
        assert client.get("/api/info").status_code == 401
        assert open_session(client, token).status_code == 303
        assert client.get("/api/info").status_code == 200
