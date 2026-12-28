import hashlib
import hmac
import json

from app.webhook import build_webhook_payload, encode_payload, sign_body


def test_webhook_signature_matches_hmac_sha256():
    payload = build_webhook_payload("abc", "hello tony", "2026-12-28T00:00:00Z")
    body = encode_payload(payload)
    signature = sign_body("super-secret", body)
    expected = hmac.new(b"super-secret", body, hashlib.sha256).hexdigest()
    assert signature == f"sha256={expected}"
    decoded = json.loads(body)
    assert decoded["request_id"] == "abc"
    assert decoded["transcript"] == "hello tony"
