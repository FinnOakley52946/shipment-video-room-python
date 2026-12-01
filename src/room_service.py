"""Logistics room workflow using Infrai's HTTP interface."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    def __init__(self, key: str, base_url: str = "https://api.infrai.cc"):
        self.key = key
        self.base_url = base_url.rstrip("/")

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        for attempt in range(4):
            request = Request(self.base_url + path, data=payload, headers=headers, method=method)
            try:
                with urlopen(request, timeout=20) as response:
                    status = response.status
                    raw = response.read()
                    retry_after = None
            except HTTPError as error:
                status = error.code
                raw = error.read()
                retry_after = error.headers.get("Retry-After")
            except URLError as error:
                if attempt == 3:
                    raise RuntimeError(f"network request failed: {error.reason}") from error
                time.sleep(2**attempt)
                continue

            envelope = json.loads(raw.decode("utf-8"))
            if status == 429 and attempt < 3:
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
                time.sleep(delay)
                continue
            if envelope.get("ok") is not True:
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            return envelope
        raise RuntimeError("request retry budget exhausted")


@dataclass(frozen=True)
class ShipmentEvent:
    shipment_id: str
    kind: str
    proof_key: str | None = None


@dataclass(frozen=True)
class SessionPlan:
    room: str
    identity: str
    display_name: str
    event: ShipmentEvent


def review_route(event: ShipmentEvent) -> str:
    """Choose the creator-facing handoff for a shipment event."""
    if event.kind == "exception" or not event.proof_key:
        return "manual-review"
    return "record-and-close"


def start_session(client: InfraiClient, plan: SessionPlan, bucket: str) -> dict[str, Any]:
    """Create a room, issue a client token, and sign the proof file upload."""
    client.request("POST", "/v1/storage/bucket/create", {"name": bucket})
    room = client.request(
        "POST",
        "/v1/rtc/room/create",
        {"name": plan.room, "max_participants": 6, "empty_timeout_s": 900, "region": "us-east"},
    )
    token = client.request(
        "POST",
        "/v1/rtc/token/issue",
        {"room": plan.room, "identity": plan.identity, "display_name": plan.display_name, "ttl_s": 3600, "can_publish": True, "can_subscribe": True},
    )
    proof_url = None
    if plan.event.proof_key:
        key = quote(plan.event.proof_key, safe="")
        signed = client.request(
            "POST",
            f"/v1/storage/object/presign/{quote(bucket, safe='')}/{key}",
            {"op": "put", "expires_seconds": 900, "content_type": "application/pdf", "max_bytes": 10_000_000, "response_disposition": "inline", "idempotency_key": f"proof-{plan.event.shipment_id}"},
        )
        proof_url = signed["data"]["url"]
    return {"room": room["data"], "client_token": token["data"], "proof_upload_url": proof_url, "next_step": review_route(plan.event)}


def main() -> None:
    key = os.environ["INFRAI_API_KEY"]
    shipment = ShipmentEvent("SHP-1042", "delivered", "proof/SHP-1042.pdf")
    plan = SessionPlan("shipment-SHP-1042", "dispatcher-7", "Dispatch desk", shipment)
    result = start_session(InfraiClient(key), plan, "logistics-proof")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
