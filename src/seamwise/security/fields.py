# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Field-level encryption for data classified as restricted (requires ``seamwise[security]``).

Restricted fields (people, reporters, incident detail; Section 12.1, data classification) are stored as
AES-256-GCM envelopes, so a copy of the history file, a backup or an export never carries them in clear.
Each envelope is bound to its record and field (associated data), so it cannot be moved to another
record or field without failing to decrypt. Keys come from a `KeyProvider`: the environment for a
pilot, the organization's key management service (KMS/HSM) in production. Rotation: new envelopes use
the provider's current key id; older ones keep theirs and still decrypt while that key is available.

Transport (TLS 1.3) and disk encryption remain the platform's job; this layer protects the data where
those two do not: inside files, exports and backups."""

from __future__ import annotations

import base64
import json
import os
from collections.abc import Iterable
from typing import Any, Protocol

from ..errors import ValidationError

ENVELOPE = "seamwise-enc-1"
KEY_ENV = "SEAMWISE_FIELD_KEY"  # base64 of 32 random bytes
KEY_ID_ENV = "SEAMWISE_FIELD_KEY_ID"

# Fields that hold restricted data in a case record (Table 12.5: people, reporters, incident detail).
RESTRICTED_FIELDS = ("description", "reporter", "recorder", "owner", "reviewer", "people", "notes")


class KeyProvider(Protocol):
    def current(self) -> tuple[str, bytes]: ...
    def get(self, key_id: str) -> bytes: ...


class EnvKeyProvider:
    """One 256-bit key from the environment. For pilots; use a KMS-backed provider in production."""

    def __init__(self) -> None:
        raw = os.environ.get(KEY_ENV, "")
        try:
            key = base64.b64decode(raw, validate=True)
        except ValueError as exc:
            raise ValidationError(f"{KEY_ENV} is not valid base64") from exc
        if len(key) != 32:
            raise ValidationError(f"{KEY_ENV} must hold 32 bytes (AES-256), base64-encoded")
        self._kid = os.environ.get(KEY_ID_ENV, "env-1")
        self._key = key

    def current(self) -> tuple[str, bytes]:
        return self._kid, self._key

    def get(self, key_id: str) -> bytes:
        if key_id != self._kid:
            raise ValidationError(f"unknown key id {key_id!r}")
        return self._key


def new_key() -> str:
    """A fresh 256-bit key, base64-encoded, for SEAMWISE_FIELD_KEY."""
    return base64.b64encode(os.urandom(32)).decode("ascii")


def _aesgcm(key: bytes) -> Any:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise ValidationError("field encryption needs the optional extra: pip install seamwise[security]") from exc
    return AESGCM(key)


def _aad(record_id: str, field: str) -> bytes:
    return f"seamwise|{record_id}|{field}".encode()


def is_envelope(value: Any) -> bool:
    return isinstance(value, dict) and value.get("enc") == ENVELOPE


def encrypt_value(value: str, record_id: str, field: str, provider: KeyProvider) -> dict[str, str]:
    kid, key = provider.current()
    nonce = os.urandom(12)
    ct = _aesgcm(key).encrypt(nonce, value.encode("utf-8"), _aad(record_id, field))
    return {
        "enc": ENVELOPE,
        "alg": "AES-256-GCM",
        "kid": kid,
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ct": base64.b64encode(ct).decode("ascii"),
    }


def decrypt_value(envelope: dict[str, Any], record_id: str, field: str, provider: KeyProvider) -> str:
    if not is_envelope(envelope):
        raise ValidationError("not an encrypted field")
    try:
        key = provider.get(str(envelope["kid"]))
        nonce = base64.b64decode(envelope["nonce"], validate=True)
        ct = base64.b64decode(envelope["ct"], validate=True)
        plain: bytes = _aesgcm(key).decrypt(nonce, ct, _aad(record_id, field))
    except ValidationError:
        raise
    except Exception as exc:  # wrong key, altered ciphertext or moved envelope
        raise ValidationError(f"cannot decrypt {field} of {record_id}: altered, moved or wrong key") from exc
    return plain.decode("utf-8")


def encrypt_record(
    record: dict[str, Any], provider: KeyProvider, fields: Iterable[str] = RESTRICTED_FIELDS
) -> dict[str, Any]:
    """Copy of `record` with every present, non-empty restricted field encrypted. Needs a record `id`."""
    rid = str(record.get("id") or "")
    if not rid:
        raise ValidationError("record needs an id to bind its encrypted fields")
    out = dict(record)
    for f in fields:
        v = out.get(f)
        if v not in (None, "") and not is_envelope(v):
            out[f] = encrypt_value(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False), rid, f, provider)
    return out


def decrypt_record(
    record: dict[str, Any], provider: KeyProvider, fields: Iterable[str] = RESTRICTED_FIELDS
) -> dict[str, Any]:
    rid = str(record.get("id") or "")
    out = dict(record)
    for f in fields:
        if is_envelope(out.get(f)):
            out[f] = decrypt_value(out[f], rid, f, provider)
    return out
