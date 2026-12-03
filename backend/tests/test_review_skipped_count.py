"""Review finding 23: the preview reports every rejected line, not just the examples it lists.
Pending bookings and balance footers are not rejected lines and stay out of the count."""
from fastapi.testclient import TestClient
import pytest

from backend.app.main import SKIPPED_EXAMPLES, create_app
from backend.tests.test_api import TEST_HOSTS, upload
from backend.tests.test_review_currency_identity import ATRUVIA_HEADER

ACCOUNT = "Girokonto;DE11430609671234567800;GENODEM1GLS;GLS Bank;"
VALID = ACCOUNT + "03.03.2026;03.03.2026;Shop;;;Lastschrift;Order;-12,00;EUR;;;;;;"
# A date with a digit that no format reads takes the parser's rejected-line path.
BROKEN = ACCOUNT + "31.13.2026;31.13.2026;Shop;;;Lastschrift;Order {};-1,00;EUR;;;;;;"
PENDING = ACCOUNT + "vorgemerkt;;Shop;;;Lastschrift;Later;-5,00;EUR;;;;;;"
FOOTER = "Kontostand;;;;;;;;;;;;;100,00;;;;;"


def export(broken: int) -> bytes:
    lines = [ATRUVIA_HEADER, VALID, *(BROKEN.format(index) for index in range(broken)), PENDING, FOOTER]
    return ("\r\n".join(lines) + "\r\n").encode()


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


@pytest.mark.parametrize("broken", [100, 5, 0])
def test_the_preview_counts_every_rejected_line(client, broken):
    preview = client.post("/api/imports/preview", json=upload(export(broken))).json()
    assert preview["skipped_count"] == broken
    assert len(preview["skipped"]) == min(broken, SKIPPED_EXAMPLES)
    assert all(example.startswith("Line ") for example in preview["skipped"])
    assert (preview["rows_new"], preview["pending"]) == (1, 1)
    assert client.post("/api/imports", json=upload(export(broken))).json()["rows_new"] == 1
