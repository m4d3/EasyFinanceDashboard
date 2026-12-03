"""Every message the API shows carries a stable code and its parameters beside the English text.

One case per code in messages.MessageCode drives the real route that raises it and checks status, code,
params and that `detail` is still the English sentence rendered from the code's own template. A last
group of tests pins the module itself: each code has a template, each template's slots are exactly the
params its case sends, and each code is raised somewhere in backend/app."""
import base64
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
import string
import sqlite3
import sys

from fastapi.testclient import TestClient
import pytest

from backend.app import main, messages, paths, rules
from backend.app.csv_import import parse_csv
from backend.app.messages import TEMPLATES, MessageCode, render
from backend.app.paths import DATABASE_NAME
from backend.app.store import Conflict, NotADashboard, Store, check_dashboard
from backend.tests.sample_export import export

TEST_HOSTS = ("testserver",)
GIRO = "Buchungstag;Empfänger;Verwendungszweck;Betrag;Währung"


def upload(content: bytes, name: str = "Umsaetze.csv") -> dict:
    return {"file_name": name, "content_base64": base64.b64encode(content).decode()}


def giro(*rows: str) -> bytes:
    return ("\r\n".join([GIRO, *rows]) + "\r\n").encode()


@dataclass
class Env:
    tmp_path: Path
    monkeypatch: pytest.MonkeyPatch

    @property
    def default_folder(self) -> Path:
        folder = self.tmp_path / "default"
        self.monkeypatch.delenv(paths.ENVIRONMENT_OVERRIDE, raising=False)
        self.monkeypatch.setattr(main, "data_folder", lambda: folder)
        return folder

    def client(self) -> TestClient:
        """An app on a fresh default folder, with a few bookings so rules and categories have something to hold."""
        assert self.default_folder
        client = TestClient(main.create_app(allowed_hosts=TEST_HOSTS))
        assert client.post("/api/imports", json=upload(export(end=date(2024, 3, 31)))).status_code == 200
        return client


# --- one case per code: each returns (response, params the code must carry) ------------------------------

def session_missing(env):
    client = TestClient(main.create_app(env.tmp_path / "s", TEST_HOSTS, session_token="secret"))
    return client.get("/api/info"), {}


def host_refused(env):
    client = TestClient(main.create_app(env.tmp_path / "h", TEST_HOSTS))
    return client.get("/api/info", headers={"host": "evil.example"}), {}


def origin_refused(env):
    client = TestClient(main.create_app(env.tmp_path / "o", TEST_HOSTS))
    return client.post("/api/categories", headers={"origin": "http://evil.example"}, json={}), {}


def request_invalid(env):
    # Two fields wrong (an empty name, a colour that is not #rrggbb): each is named once.
    return env.client().post("/api/categories", json={"name": "", "color": "red"}), {"fields": "name, color"}


def request_failed(env):
    return env.client().get("/api/no-such-route"), {"status": 404}


def upload_unreadable(env):
    return env.client().post("/api/imports", json={"file_name": "x.csv", "content_base64": "%%"}), {}


def file_empty(env):
    return env.client().post("/api/imports", json=upload(b"")), {}


def header_missing(env):
    return env.client().post("/api/imports", json=upload(b"hello\nworld\n")), {}


def no_booked_transactions(env):
    return env.client().post("/api/imports", json=upload(giro())), {}


def only_pending_transactions(env):
    pending = giro("pending;Shop;Order;-6,00;EUR", "pending;Shop;Order;-7,00;EUR")
    assert parse_csv(pending).pending == 2
    return env.client().post("/api/imports", json=upload(pending)), {"pending": 2}


def skipped_example(env, row: str):
    """The preview of a file whose only unreadable line is `row`; its single skipped example."""
    preview = env.client().post("/api/imports/preview", json=upload(giro("01.03.2025;Shop;Order;-5,00;EUR", row)))
    assert preview.status_code == 200, preview.text
    return preview


def amount_unreadable(env):
    return skipped_example(env, "02.03.2025;Shop;Order;1,2,3;EUR"), {"text": "1,2,3"}


def date_unreadable(env):
    return skipped_example(env, "31.02.2025;Shop;Order;-5,00;EUR"), {"text": "31.02.2025"}


def currency_unknown(env):
    return skipped_example(env, "02.03.2025;Shop;Order;-5,00;??"), {"currency": "??"}


def mapping_incomplete(env):
    # A payee alone: no booking date and no amount to read the file by.
    unknown = b"When;Value;Who\r\n01.03.2025;-5,00;Shop\r\n"
    return env.client().post("/api/imports/preview", json={**upload(unknown), "mapping": {
        "columns": {"counterparty": "Who"}}}), {}


def mapping_stale(env):
    unknown = b"When;Value;Who\r\n01.03.2025;-5,00;Shop\r\n"
    return env.client().post("/api/imports/preview", json={**upload(unknown), "mapping": {
        "columns": {"booking_date": "When", "amount": "Sum"}}}), {"column": "Sum"}


def xml_doctype_refused(env):
    hostile = b'<?xml version="1.0"?>\n<!DOCTYPE Document [<!ENTITY x "x">]>\n<Document/>\n'
    return env.client().post("/api/imports", json=upload(hostile, "statement.xml")), {}


def xml_not_camt053(env):
    order = b'<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.001.001.03"><CstmrCdtTrfInitn/></Document>'
    return env.client().post("/api/imports", json=upload(order, "order.xml")), {}


def xml_damaged(env):
    cut = b'<?xml version="1.0"?>\n<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02">\n<BkToCstmrStmt>'
    return env.client().post("/api/imports", json=upload(cut, "statement.xml")), {"line": 3}


def import_not_found(env):
    return env.client().delete("/api/imports/9999"), {"import_id": 9999}


def account_not_found(env):
    return env.client().put("/api/accounts", json={"key": "nobody", "name": "x", "kind": "checking"}), {}


def bookings_not_found(env):
    return env.client().patch("/api/transactions", json={"ids": [999_999], "note": "x"}), {}


def bookings_partly_missing(env):
    client = env.client()
    ids = [booking["id"] for booking in client.get("/api/transactions").json()[:3]]
    # A stale id beside real ones: some of the selection exists, so this is not "none exist".
    return client.post("/api/export", json={"ids": [*ids, 999_999, 999_998]}), {"missing": 2}


def category_not_found(env):
    values = {"name": "Ghost", "group": "Other", "color": "#123456", "excluded": False}
    return env.client().put("/api/categories/9999", json=values), {"category_id": 9999}


def rule_not_found(env):
    return env.client().delete("/api/rules/9999"), {"rule_id": 9999}


def recurring_not_found(env):
    return env.client().put("/api/recurring/status", json={"key": "nothing", "status": "confirmed"}), {}


def category_name_taken(env):
    values = {"name": "salary", "group": "Other", "color": "#123456", "excluded": False}
    return env.client().post("/api/categories", json=values), {"name": "salary"}


def regex_invalid(env):
    return env.client().post("/api/rules", json={"pattern": "(", "match_type": "regex"}), \
        {"reason": "missing ) at position 1"}


def regex_too_slow(env):
    env.monkeypatch.setattr(rules, "RULE_BUDGET_S", 0.05)
    client = env.client()
    with closing(sqlite3.connect(env.default_folder / DATABASE_NAME)) as db:
        db.execute("UPDATE transactions SET purpose = ?", ("a" * 40 + "!",))
        db.commit()
    return client.post("/api/rules", json={"pattern": r"(a|aa)+$", "match_type": "regex"}), {"seconds": 0.05}


def split_sum_mismatch(env):
    client = env.client()
    booking = client.get("/api/transactions").json()[0]
    category = client.get("/api/categories").json()[0]["id"]
    cents = booking["amount_cents"]
    # One cent more than the booking; the message quotes amounts as "-89.99".
    parts = [{"category_id": category, "amount_cents": cents - 1}, {"category_id": category, "amount_cents": 2}]
    return client.put(f"/api/transactions/{booking['id']}/split", json={"parts": parts}), \
        {"parts": f"{(cents + 1) / 100:.2f}", "amount": f"{cents / 100:.2f}", "currency": booking["currency"]}


def folder_fixed_by_environment(env):
    fixed = env.tmp_path / "fixed"
    env.monkeypatch.setenv(paths.ENVIRONMENT_OVERRIDE, str(fixed))
    client = TestClient(main.create_app(allowed_hosts=TEST_HOSTS))
    return client.put("/api/data/folder", json={"folder": str(env.tmp_path / "chosen")}), \
        {"variable": paths.ENVIRONMENT_OVERRIDE}


def data_folder_unavailable(env):
    """A notice of /api/info, not an error: the saved folder is gone, so the app starts on the default."""
    assert env.default_folder
    gone = env.tmp_path / "unplugged drive"
    paths.save_folder(gone)
    return TestClient(main.create_app(allowed_hosts=TEST_HOSTS)).get("/api/info"), {"folder": str(gone)}


def folder_not_absolute(env):
    return env.client().put("/api/data/folder", json={"folder": "Finance"}), {}


def folder_in_program(env):
    unpacked = env.tmp_path / "_MEI1234"
    unpacked.mkdir(parents=True)
    env.monkeypatch.setattr(sys, "_MEIPASS", str(unpacked), raising=False)
    return env.client().put("/api/data/folder", json={"folder": str(unpacked / "data")}), {}


def folder_unchanged(env):
    client = env.client()
    return client.put("/api/data/folder", json={"folder": str(env.default_folder)}), {}


def folder_not_writable(env):
    client = env.client()
    env.monkeypatch.setattr(paths, "writable", lambda folder: False)
    target = (env.tmp_path / "chosen").resolve()
    return client.put("/api/data/folder", json={"folder": str(target)}), {"folder": str(target)}


def folder_has_database(env):
    client = env.client()
    taken = env.tmp_path / "taken"
    Store(taken / DATABASE_NAME).close()
    return client.put("/api/data/folder", json={"folder": str(taken)}), {"folder": str(taken.resolve())}


def folder_has_no_database(env):
    client = env.client()
    empty = env.tmp_path / "empty"
    empty.mkdir(parents=True)
    return client.put("/api/data/folder", json={"folder": str(empty), "mode": "use"}), {"folder": str(empty.resolve())}


def database_move_failed(env):
    client = env.client()

    def unsaved(_folder):
        raise PermissionError("location file is read-only")

    env.monkeypatch.setattr(main, "save_folder", unsaved)
    return client.put("/api/data/folder", json={"folder": str(env.tmp_path / "chosen")}), \
        {"reason": "location file is read-only", "path": str(env.default_folder / DATABASE_NAME)}


def database_open_failed(env):
    client = env.client()
    photos = env.tmp_path / "photos"
    photos.mkdir(parents=True)
    with closing(sqlite3.connect(photos / DATABASE_NAME)) as db:
        db.execute("CREATE TABLE photos (id INTEGER PRIMARY KEY)")
    unrelated = photos / DATABASE_NAME
    reason = render(MessageCode.DATABASE_NOT_DASHBOARD, {"path": str(unrelated.resolve()), "name": DATABASE_NAME})
    return client.put("/api/data/folder", json={"folder": str(photos), "mode": "use"}), \
        {"reason": reason, "path": str(env.default_folder / DATABASE_NAME)}


# Raised below the API (a refused database is wrapped into database_open_failed), or unreachable through it
# (the model strips a blank tag before the store sees it): checked on the store instead.
def database_not_dashboard(env):
    env.tmp_path.mkdir(parents=True, exist_ok=True)
    unrelated = env.tmp_path / DATABASE_NAME
    with closing(sqlite3.connect(unrelated)) as db:
        db.execute("CREATE TABLE photos (id INTEGER PRIMARY KEY)")
    with pytest.raises(NotADashboard) as raised:
        check_dashboard(unrelated)
    return raised.value, {"path": str(unrelated), "name": DATABASE_NAME}


def tag_empty(env):
    env.tmp_path.mkdir(parents=True, exist_ok=True)
    store = Store(env.tmp_path / DATABASE_NAME)
    with pytest.raises(Conflict) as raised:
        store.rename_tag("a", "   ")
    store.close()
    return raised.value, {}


CASES = {MessageCode(function.__name__): function for function in (
    session_missing, host_refused, origin_refused, request_invalid, request_failed, upload_unreadable,
    file_empty, header_missing, no_booked_transactions, only_pending_transactions, amount_unreadable,
    date_unreadable, currency_unknown, import_not_found, account_not_found, bookings_not_found,
    bookings_partly_missing, xml_doctype_refused, xml_not_camt053, xml_damaged, mapping_incomplete, mapping_stale,
    category_not_found, rule_not_found, recurring_not_found, category_name_taken, regex_invalid,
    regex_too_slow, split_sum_mismatch, folder_fixed_by_environment, data_folder_unavailable, folder_not_absolute, folder_in_program, folder_unchanged,
    folder_not_writable, folder_has_database, folder_has_no_database, database_move_failed,
    database_open_failed, database_not_dashboard, tag_empty)}
# Codes of a skipped import line: the preview answers 200, and the code sits in skipped_details.
SKIPPED_CODES = {MessageCode.AMOUNT_UNREADABLE, MessageCode.DATE_UNREADABLE, MessageCode.CURRENCY_UNKNOWN}
# Codes of a notice in the answer of /api/info (a 200), not of an error response.
NOTICE_CODES = {MessageCode.DATA_FOLDER_UNAVAILABLE}
# The English `detail` of these stays another library's own text, so it is not the template's.
OWN_DETAIL = {MessageCode.REQUEST_INVALID, MessageCode.REQUEST_FAILED}


@pytest.mark.parametrize("code", sorted(CASES, key=str))
def test_each_code_reaches_the_caller_with_its_params_and_english_text(code, tmp_path, monkeypatch):
    outcome, params = CASES[code](Env(tmp_path, monkeypatch))
    slots = {name for _, name, _, _ in string.Formatter().parse(TEMPLATES[code]) if name}
    assert slots == set(params), f"template slots {slots} against the params the case sends"
    if isinstance(outcome, messages.AppError):
        assert (outcome.code, outcome.params) == (code, params)
        assert str(outcome) == render(code, params)
        return
    body = outcome.json()
    if code in SKIPPED_CODES:
        assert outcome.status_code == 200
        assert body["skipped_count"] == 1
        (detail,), (text,) = body["skipped_details"], body["skipped"]
        assert (detail["code"], detail["params"], detail["line"]) == (code, params, 3)
        assert text == messages.render_line(3, code, params)  # the English example is the old text, unchanged
        return
    if code in NOTICE_CODES:
        assert outcome.status_code == 200
        assert (body["data_folder_problem_code"], body["data_folder_problem_params"]) == (code, params)
        assert body["data_folder_problem"] == render(code, params)
        return
    assert outcome.status_code in (400, 401, 403, 404, 409, 422), outcome.text
    assert (body["code"], body["params"]) == (code, params)
    if code not in OWN_DETAIL:
        assert body["detail"] == render(code, params)


def test_the_english_texts_are_the_ones_the_app_always_showed(tmp_path, monkeypatch):
    """The detail strings are part of the contract for one release: spot-check the three shapes of text."""
    env = Env(tmp_path, monkeypatch)
    assert case_text(env, no_booked_transactions) == \
        "The file contains no booked transactions. Export a time range that has transactions."
    assert case_text(env, only_pending_transactions) == ("The file contains no booked transactions. It holds 2 "
                                                         "pending bookings; import it again once the bank has "
                                                         "booked them.")
    assert case_text(env, category_not_found) == \
        "Category 9999 does not exist. Reload the page to see current categories."


def case_text(env, case) -> str:
    return case(env)[0].json()["detail"]


def test_a_skipped_example_carries_line_code_and_params_beside_its_text(tmp_path, monkeypatch):
    preview = amount_unreadable(Env(tmp_path, monkeypatch))[0].json()
    assert preview["skipped"] == ["Line 3: Cannot read the amount '1,2,3'. Expected a number such as -12,34."]
    assert preview["skipped_details"] == [{"line": 3, "code": "amount_unreadable", "params": {"text": "1,2,3"}}]


# --- the module itself ----------------------------------------------------------------------------------

def test_every_code_has_a_template_and_a_case():
    assert set(TEMPLATES) == set(MessageCode)
    assert set(CASES) == set(MessageCode), "a new code needs a case above that raises it through the API"


def test_every_code_is_raised_somewhere_in_the_app():
    source = "\n".join(path.read_text(encoding="utf-8") for path in Path(main.__file__).parent.glob("*.py")
                       if path.name != "messages.py")
    unused = [code.name for code in MessageCode if not re.search(rf"MessageCode\.{code.name}\b", source)]
    assert not unused, f"codes no module raises: {unused}"
