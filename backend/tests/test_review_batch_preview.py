"""Review finding 22: a batch of overlapping files predicts what the import adds, counting a booking
that two of its files hold once. Each preview is read on its own against the stored data; the
batch total is the union of their new_fingerprints, which is what ImportPage shows."""
from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.tests.test_api import TEST_HOSTS, upload
from backend.tests.test_review_currency_identity import atruvia

A = ("02.03.2026", "Bakery", "Bread", "-3,50", "EUR")
B = ("03.03.2026", "Shop", "Order 1", "-12,00", "EUR")
C = ("04.03.2026", "Cafe", "Coffee", "-4,00", "EUR")


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


def predicted(client: TestClient, files: list[bytes]) -> int:
    union: set[str] = set()
    for index, content in enumerate(files):
        preview = client.post("/api/imports/preview", json=upload(content, f"file{index}.csv")).json()
        assert len(preview["new_fingerprints"]) == preview["rows_new"]
        union.update(preview["new_fingerprints"])
    return len(union)


def committed(client: TestClient, files: list[bytes]) -> int:
    return sum(client.post("/api/imports", json=upload(content, f"file{index}.csv")).json()["rows_new"]
               for index, content in enumerate(files))


@pytest.mark.parametrize("files, stored, added", [
    ([atruvia(A, B), atruvia(B, C)], [], 3),
    ([atruvia(B, C), atruvia(A, B)], [], 3),
    ([atruvia(A, B), atruvia(B, C)], [atruvia(B)], 2),
    ([atruvia(B, C), atruvia(A, B)], [atruvia(B)], 2),
    # Two genuine occurrences of A stay two, whether one file or both hold the pair.
    ([atruvia(A, A), atruvia(A)], [], 2),
    ([atruvia(A), atruvia(A, A, C)], [], 3),
], ids=["ab-bc", "bc-ab", "ab-bc-b-stored", "bc-ab-b-stored", "repeat-first", "repeat-second"])
def test_a_batch_predicts_what_its_import_adds(client, files, stored, added):
    committed(client, stored)
    assert predicted(client, files) == added
    assert committed(client, files) == added
    assert predicted(client, files) == 0
