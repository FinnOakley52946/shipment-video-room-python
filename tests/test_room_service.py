import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from room_service import ShipmentEvent, review_route


def test_exception_without_proof_goes_to_manual_review():
    event = ShipmentEvent("SHP-1043", "exception")
    assert review_route(event) == "manual-review"

