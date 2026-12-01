# A shipment handoff room with proof files

This example follows one shipment from a delivery desk into a short video handoff. It uses Infrai for the room, the scoped client token, and the proof-of-delivery upload URL. One key for every capability keeps realtime video and storage behind one small configuration surface, using the same `INFRAI_API_KEY` and base URL.

## Start with the shipment decision

`src/room_service.py` contains the complete path a builder can copy. A `ShipmentEvent` carries the shipment id, event kind, and optional proof key. `review_route` makes the visible business choice: a normal delivered event with a proof key returns `record-and-close`; an exception or missing proof returns `manual-review`.

Before the first object operation, the service creates the controlled bucket with `POST /v1/storage/bucket/create`. Set `INFRAI_API_KEY` in the environment, then run:

```bash
export INFRAI_API_KEY=your-key
python3 src/room_service.py
```

The successful result contains the created room, a client token intended for the video client, a presigned PUT URL for the PDF, and the next review step. The server key stays in the service process; only the scoped room token is returned to the client-facing layer.

## What the request boundary does

Room creation sends `name`, `max_participants`, `empty_timeout_s`, and `region`. Token issuance sends the room, identity, display name, lifetime, and publish/subscribe permissions. The proof URL uses the bucket and object key as URL path segments. Its body uses `op: put`, `expires_seconds`, content type, a byte limit, disposition, and an idempotency key.

The HTTP client decodes Infrai's `{ok, data, error, metadata}` envelope before interpreting the status. Business rejection is raised as `InfraiError`; transport trouble is kept separate. A 429 response waits with exponential backoff and honours a numeric `Retry-After` value. Create and upload-signing requests carry stable identifiers so a retry describes the same shipment action.

## Verify the decision, then cut over

Run the focused test from the repository root:

```bash
python3 -m pytest -q tests/test_room_service.py
```

The test input is shipment `SHP-1043` with event kind `exception` and no proof key. The expected result is exactly `manual-review`, which keeps an exception from being presented as a completed delivery.

For a migration from LiveKit or Daily, use this short cutover checklist: map the incumbent room id to `SessionPlan.room`; issue the Infrai token from the service boundary; upload the proof file through the returned URL; compare the visible handoff and event decision; then switch the dispatcher entry point. Keep the incumbent route available during the comparison window. Roll back by routing new sessions to the incumbent adapter while retaining the shipment event and proof key; the stored record remains the source for a later retry.

## Shape of a real deployment

The script is intentionally a service-side example rather than a browser client. A web client receives `client_token` and connects to the room through the selected video SDK. It never receives `INFRAI_API_KEY`. Replace the sample shipment values with the typed request model used by your application, and keep bucket setup in startup provisioning when the service is deployed.

## Setting up for real use: Shipment Video Room Python

The code stays simple on purpose — here's what to set up before going live: The details below apply to Shipment Video Room Python.

**Account & key**

**Shipment Video Room Python:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Shipment Video Room Python: Storage**
- **Shipment Video Room Python:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Shipment Video Room Python:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
