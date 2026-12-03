# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Field-level encryption for data classified as restricted (requires ``seamwise[security]``).

Restricted fields (people, reporters, incident detail; Section 12.1, data classification) are stored as
AES-256-GCM envelopes, so a copy of the history file, a backup or an export never carries them in clear.
Each envelope is bound to its record, its field and the kind of its plaintext (associated data), so it
cannot be moved to another record or field, and its plaintext cannot be reinterpreted, without failing
to decrypt. A restricted field is not always a string — `people` is a list, `notes` can be an object —
so the envelope records which it was and the value comes back as what went in. Keys come from a
`KeyProvider`: the environment for a pilot, the organization's key management service (KMS/HSM) in
production. Rotation: new envelopes use the provider's current key id; older ones keep theirs and
still decrypt while that key is available.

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
ALGORITHM = "AES-256-GCM"  # the only one this envelope has ever meant; see decrypt_value
# How the plaintext was written before it was sealed. A restricted field is not always a string —
# `people` is a list, `notes` can be an object — and the kind is what lets the value come back as
# what went in rather than as its JSON text. An envelope without it was written as text.
TEXT = "text"
JSON_DOC = "json"
PLAINTEXT_KINDS = (TEXT, JSON_DOC)
KEY_ENV = "SEAMWISE_FIELD_KEY"  # base64 of 32 random bytes
KEY_ID_ENV = "SEAMWISE_FIELD_KEY_ID"
PREVIOUS_KEYS_ENV = "SEAMWISE_FIELD_KEYS_PREVIOUS"  # JSON {"<kid>": "<base64 key>"} for rotation

# Fields that hold restricted data in a case record (Table 12.5: people, reporters, incident detail).
RESTRICTED_FIELDS = ("description", "reporter", "recorder", "owner", "reviewer", "people", "notes")


class KeyProvider(Protocol):
    def current(self) -> tuple[str, bytes]: ...
    def get(self, key_id: str) -> bytes: ...


def _key_from_b64(raw: str, where: str) -> bytes:
    try:
        key = base64.b64decode(raw, validate=True)
    except ValueError as exc:
        raise ValidationError(f"{where} is not valid base64") from exc
    if len(key) != 32:
        raise ValidationError(f"{where} must hold 32 bytes (AES-256), base64-encoded")
    return key


class EnvKeyProvider:
    """Keys from the environment. For pilots; use a KMS-backed provider in production.

    New envelopes take the key in `SEAMWISE_FIELD_KEY` under the id in `SEAMWISE_FIELD_KEY_ID`.
    `SEAMWISE_FIELD_KEYS_PREVIOUS` holds the keys retired by earlier rotations, as JSON mapping each
    id to its base64 key, and those still decrypt what was written under them. Without it, rotating
    the key would leave every record written before the rotation permanently unreadable — which is
    not a failure anyone notices until they need the data."""

    def __init__(self) -> None:
        self._kid = os.environ.get(KEY_ID_ENV, "env-1")
        self._key = _key_from_b64(os.environ.get(KEY_ENV, ""), KEY_ENV)
        self._previous: dict[str, bytes] = {}
        raw_previous = os.environ.get(PREVIOUS_KEYS_ENV, "").strip()
        if raw_previous:
            try:
                parsed = json.loads(raw_previous)
            except ValueError as exc:
                raise ValidationError(f"{PREVIOUS_KEYS_ENV} is not valid JSON") from exc
            if not isinstance(parsed, dict):
                raise ValidationError(f"{PREVIOUS_KEYS_ENV} maps a key id to a base64 key")
            self._previous = {
                str(kid): _key_from_b64(str(value), f"{PREVIOUS_KEYS_ENV}[{kid}]") for kid, value in parsed.items()
            }
            if self._kid in self._previous:
                raise ValidationError(f"{PREVIOUS_KEYS_ENV} must not contain the current key id {self._kid!r}")

    def current(self) -> tuple[str, bytes]:
        return self._kid, self._key

    def get(self, key_id: str) -> bytes:
        if key_id == self._kid:
            return self._key
        if key_id in self._previous:
            return self._previous[key_id]
        raise ValidationError(f"unknown key id {key_id!r}; add it to {PREVIOUS_KEYS_ENV} if it was rotated out")


def new_key() -> str:
    """A fresh 256-bit key, base64-encoded, for SEAMWISE_FIELD_KEY."""
    return base64.b64encode(os.urandom(32)).decode("ascii")


def _aesgcm(key: bytes) -> Any:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise ValidationError("field encryption needs the optional extra: pip install seamwise[security]") from exc
    return AESGCM(key)


def _aad(record_id: str, field: str, kind: str = TEXT) -> bytes:
    # The kind decides how the plaintext is read back, so it is bound to the ciphertext and not merely
    # carried beside it: changing `pt` on a stored envelope fails authentication instead of changing
    # the value that comes out. Text keeps the original associated data byte for byte, so envelopes
    # written before the kind was recorded still decrypt.
    base = f"seamwise|{record_id}|{field}"
    return base.encode() if kind == TEXT else f"{base}|{kind}".encode()


def is_envelope(value: Any) -> bool:
    return isinstance(value, dict) and value.get("enc") == ENVELOPE


def encrypt_value(value: Any, record_id: str, field: str, provider: KeyProvider) -> dict[str, str]:
    """Seal `value` — a string, or anything JSON can represent — into an envelope bound to this field."""
    if isinstance(value, str):
        kind, text = TEXT, value
    else:
        kind = JSON_DOC
        try:
            text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"cannot encrypt {field} of {record_id}: value will not serialize to JSON") from exc
    try:
        raw = text.encode("utf-8")
    except UnicodeEncodeError as exc:
        # `json.loads` accepts a lone surrogate escape, so a record ingested from JSON can hold a
        # string that cannot be encoded. Without this the encoder's error surfaces from the crypto
        # layer naming neither the record nor the field.
        raise ValidationError(
            f"cannot encrypt {field} of {record_id}: text holds an unpaired surrogate and is not valid UTF-8"
        ) from exc
    kid, key = provider.current()
    nonce = os.urandom(12)
    ct = _aesgcm(key).encrypt(nonce, raw, _aad(record_id, field, kind))
    return {
        "enc": ENVELOPE,
        "alg": ALGORITHM,
        "pt": kind,
        "kid": kid,
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ct": base64.b64encode(ct).decode("ascii"),
    }


def decrypt_value(envelope: dict[str, Any], record_id: str, field: str, provider: KeyProvider) -> Any:
    """The value that was sealed: a string, or the object a JSON-encoded plaintext stood for."""
    if not is_envelope(envelope):
        raise ValidationError("not an encrypted field")
    alg = str(envelope.get("alg", ""))
    if alg != ALGORITHM:
        # The envelope travels with the data, so this field is whatever whoever holds the file wrote.
        # Honouring it is how algorithm-confusion bugs start; it is checked and never obeyed.
        raise ValidationError(f"unsupported envelope algorithm {alg!r}")
    kind = str(envelope.get("pt", TEXT))  # absent: written before the kind was recorded
    if kind not in PLAINTEXT_KINDS:
        raise ValidationError(f"unsupported envelope plaintext kind {kind!r}")
    try:
        key = provider.get(str(envelope["kid"]))
        nonce = base64.b64decode(envelope["nonce"], validate=True)
        ct = base64.b64decode(envelope["ct"], validate=True)
        plain: bytes = _aesgcm(key).decrypt(nonce, ct, _aad(record_id, field, kind))
    except ValidationError:
        raise
    except Exception as exc:  # wrong key, altered ciphertext or moved envelope
        raise ValidationError(f"cannot decrypt {field} of {record_id}: altered, moved or wrong key") from exc
    try:
        text = plain.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError(f"cannot decrypt {field} of {record_id}: plaintext is not valid UTF-8") from exc
    if kind == TEXT:
        return text
    try:
        return json.loads(text)
    except ValueError as exc:
        raise ValidationError(f"cannot decrypt {field} of {record_id}: plaintext is not the JSON it claims") from exc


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
            out[f] = encrypt_value(v, rid, f, provider)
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
