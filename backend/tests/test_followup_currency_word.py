"""A currency cell that spells out Euro is a euro booking, as it was
before currency cells were checked; a symbol that names several currencies still skips its line.

fixtures/pre_currency_word.sql was written by the parser at b0c2c26 by importing WORDS below and
giving the Shop E booking a note; fixtures/v1_currency_word.sql is that database after the first
version of the currency identity step (204ca5f)."""
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.tests.test_api import TEST_HOSTS, upload
from backend.tests.test_followup_currency_text import giro
from backend.tests.test_review_currency_identity import bookings, imported, previewed, restore

FIXTURES = Path(__file__).parent / "fixtures"
WORDS = giro(("06.03.2025", "Shop E", "Order 5", "-8,00", "Euro"), ("07.03.2025", "Shop F", "Order 6", "-6,00", "EURO"))


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


@pytest.fixture(params=["pre_currency_word.sql", "v1_currency_word.sql"], ids=["legacy", "first-version"])
def upgraded(request, tmp_path):
    restore((FIXTURES / request.param).read_text(encoding="utf-8"), tmp_path)
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


def test_the_word_euro_is_a_euro_booking(client):
    content = giro(("06.03.2025", "Shop E", "Order 5", "-8,00", "Euro"), ("07.03.2025", "Shop F", "Order 6", "-6,00", "euro"),
                   ("08.03.2025", "Shop G", "Order 7", "-4,00", " EURO "))
    preview = client.post("/api/imports/preview", json=upload(content, "words.csv")).json()
    assert (preview["rows_new"], preview["skipped_count"]) == (3, 0)
    assert imported(client, content, "words.csv") == 3
    assert {item[4] for item in bookings(client)} == {"EUR"}


@pytest.mark.parametrize("cell", ["$", "US", "Dollar"])
def test_a_currency_cell_naming_no_one_currency_skips_its_line(client, cell):
    content = giro(("06.03.2025", "Shop E", "Order 5", "-8,00", cell), ("07.03.2025", "Shop F", "Order 6", "-6,00", "EUR"))
    preview = client.post("/api/imports/preview", json=upload(content, "mixed.csv")).json()
    assert (preview["rows_new"], preview["skipped_count"]) == (1, 1)
    assert preview["skipped"] == [f"Line 2: Unknown currency '{cell}'. Use a three-letter code such as EUR."]


def test_a_euro_word_booking_stored_before_is_found_again(upgraded):
    before = bookings(upgraded)
    assert [item[2:6] for item in before] == [("Shop E", -800, "EUR", "receipt kept"), ("Shop F", -600, "EUR", "")]
    assert previewed(upgraded, WORDS, "word.csv") == 0
    assert imported(upgraded, WORDS, "word.csv") == 0
    assert bookings(upgraded) == before
