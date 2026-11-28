# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""External anchoring with an RFC 3161 time-stamp authority (standard library only).

A seal proves who closed the chain; an RFC 3161 token from an independent time-stamp authority (TSA)
proves *when* the head existed, so not even the key holder can back-date a rewritten chain. This is the
anchoring that a blockchain would offer, without putting case data on an immutable public ledger
(ADR 0005).

Flow: `request` writes a DER TimeStampReq for the sealed head; send it to any RFC 3161 TSA, for example
``curl -H 'Content-Type: application/timestamp-query' --data-binary @head.tsq <tsa-url> -o head.tsr``;
`record` then checks the reply against the request and lists it in the seal. Full cryptographic
verification of the token uses OpenSSL and the TSA's certificates (command stored in the seal)."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..errors import ValidationError

SHA256_OID = bytes.fromhex("0609608648016503040201")  # 2.16.840.1.101.3.4.2.1
PKI_STATUS = {
    0: "granted",
    1: "grantedWithMods",
    2: "rejection",
    3: "waiting",
    4: "revocationWarning",
    5: "revocationNotification",
}


def _len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    body = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(body)]) + body


def _tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + _len(len(body)) + body


def _int(v: int) -> bytes:
    body = v.to_bytes(max(1, (v.bit_length() + 8) // 8), "big", signed=False)
    return _tlv(0x02, body)


def build_request(head_hex: str, nonce: int | None = None) -> tuple[bytes, int]:
    """DER TimeStampReq (RFC 3161 §2.4.1) whose message imprint is the chain head (a SHA-256 value)."""
    try:
        digest = bytes.fromhex(head_hex)
    except ValueError as exc:
        raise ValidationError("head must be a hex SHA-256 value") from exc
    if len(digest) != 32:
        raise ValidationError("head must be a SHA-256 value (32 bytes)")
    nonce = secrets.randbits(63) if nonce is None else nonce
    algo = _tlv(0x30, SHA256_OID + b"\x05\x00")
    imprint = _tlv(0x30, algo + _tlv(0x04, digest))
    req = _tlv(0x30, _int(1) + imprint + _int(nonce) + b"\x01\x01\xff")  # certReq TRUE
    return req, nonce


def _read_tlv(data: bytes, pos: int) -> tuple[int, int, int]:
    """(tag, start of value, end of value) of the element at `pos`."""
    if pos + 2 > len(data):
        raise ValidationError("truncated DER")
    tag, first = data[pos], data[pos + 1]
    pos += 2
    if first < 0x80:
        length = first
    else:
        k = first & 0x7F
        if k == 0 or k > 4 or pos + k > len(data):
            raise ValidationError("unsupported DER length")
        length = int.from_bytes(data[pos : pos + k], "big")
        pos += k
    if pos + length > len(data):
        raise ValidationError("truncated DER")
    return tag, pos, pos + length


def response_status(tsr: bytes) -> str:
    """PKIStatus of a TimeStampResp (RFC 3161 §2.4.2)."""
    tag, start, _ = _read_tlv(tsr, 0)
    if tag != 0x30:
        raise ValidationError("not a TimeStampResp")
    tag, s_start, _ = _read_tlv(tsr, start)  # PKIStatusInfo
    if tag != 0x30:
        raise ValidationError("not a TimeStampResp")
    tag, v_start, v_end = _read_tlv(tsr, s_start)
    if tag != 0x02:
        raise ValidationError("not a TimeStampResp")
    return PKI_STATUS.get(int.from_bytes(tsr[v_start:v_end], "big"), "unknown")


def request(seal: dict[str, Any], out: str | Path) -> dict[str, Any]:
    """Write the .tsq for the seal's head; returns a pending anchor description."""
    der, nonce = build_request(str(seal["head"]))
    path = Path(out)
    path.write_bytes(der)
    return {"tsq_file": path.name, "tsq_sha256": hashlib.sha256(der).hexdigest(), "nonce": nonce}


def record(seal: dict[str, Any], tsq: str | Path, tsr: str | Path, tsa: str = "") -> dict[str, Any]:
    """Check a TSA reply against its request and the seal, then add it to the seal's anchors.
    Checks done here: the request carries the sealed head, the reply is granted and contains that head.
    The token's signature and the TSA certificate chain are checked with OpenSSL (command recorded)."""
    q, r = Path(tsq).read_bytes(), Path(tsr).read_bytes()
    head = bytes.fromhex(str(seal["head"]))
    if head not in q:
        raise ValidationError("the time-stamp request is not for this seal's head")
    status = response_status(r)
    if status not in ("granted", "grantedWithMods"):
        raise ValidationError(f"the time-stamp authority did not grant the request ({status})")
    if head not in r:
        raise ValidationError("the time-stamp token does not carry this seal's head")
    anchor = {
        "type": "rfc3161",
        "tsa": tsa,
        "head": seal["head"],
        "tsq_file": Path(tsq).name,
        "tsq_sha256": hashlib.sha256(q).hexdigest(),
        "tsr_file": Path(tsr).name,
        "tsr_sha256": hashlib.sha256(r).hexdigest(),
        "status": status,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "verify_with": (
            f"openssl ts -verify -in {Path(tsr).name} -queryfile {Path(tsq).name} "
            "-CAfile <tsa-root-ca.pem> -untrusted <tsa-cert.pem>"
        ),
    }
    seal.setdefault("anchors", []).append(anchor)
    return anchor
