# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Where the historical database lives: own servers, rented cloud storage or an external provider.

The engine does not depend on any storage vendor. A `Store` is anything that can put and get bytes by key:
a directory on the organization's own server (`DirectoryStore`), or any object store (S3-compatible, Azure
Blob, Google Cloud Storage, an external hosting provider) wrapped with two functions (`ObjectStore`).
Whatever the location, `save_history` protects the data before it leaves the engine:

* restricted fields are encrypted client-side (AES-256-GCM, `fields`), so the host never sees them in clear;
* every object is written with a SHA-256 manifest, and `load_history` refuses an object that changed;
* the location type sets the minimum controls (`LOCATION_CONTROLS`), checked with `location_gaps`."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Protocol

from ..errors import ValidationError
from . import fields

KEY_PATTERN = "abcdefghijklmnopqrstuvwxyz0123456789-_./"

# Windows resolves these to devices, not files, whatever the extension: `CON` and `con.json` both
# reach the console. A key that names one would write nowhere and read back nothing, with no error to
# explain it, so it is refused on every platform — a store written on Linux is read on Windows.
RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}
)


class Store(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...


def _check_key(key: str) -> str:
    if not key or key.startswith("/") or ".." in key or any(c not in KEY_PATTERN for c in key.lower()):
        raise ValidationError(f"invalid storage key {key!r}")
    for segment in key.lower().split("/"):
        if segment.split(".")[0] in RESERVED_NAMES:
            raise ValidationError(f"invalid storage key {key!r}: {segment!r} is a reserved device name on Windows")
    return key


@dataclass
class DirectoryStore:
    """Own server (physical or virtual): a directory, ideally on an encrypted volume."""

    root: Path

    def put(self, key: str, data: bytes) -> None:
        path = Path(self.root) / _check_key(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)  # atomic on the same file system: no half-written history

    def get(self, key: str) -> bytes:
        return (Path(self.root) / _check_key(key)).read_bytes()


@dataclass
class ObjectStore:
    """Rented cloud or external provider: wrap the provider SDK's put and get, e.g.
    ``ObjectStore(lambda k, b: s3.put_object(Bucket=bkt, Key=k, Body=b, ServerSideEncryption="aws:kms"),
    lambda k: s3.get_object(Bucket=bkt, Key=k)["Body"].read())``."""

    put_fn: Callable[[str, bytes], Any]
    get_fn: Callable[[str], bytes]
    prefix: str = ""

    def put(self, key: str, data: bytes) -> None:
        self.put_fn(self.prefix + _check_key(key), data)

    def get(self, key: str) -> bytes:
        return self.get_fn(self.prefix + _check_key(key))


class Location(str, Enum):
    OWN_SERVER = "own_server"
    RENTED_CLOUD = "rented_cloud"
    EXTERNAL_PROVIDER = "external_provider"


_BASE = ("client_side_field_encryption", "sha256_manifest", "encrypted_backups", "sealed_audit_log")
LOCATION_CONTROLS: dict[Location, tuple[str, ...]] = {
    Location.OWN_SERVER: (*_BASE, "encrypted_volume", "physical_or_hypervisor_access_control", "offsite_backup"),
    Location.RENTED_CLOUD: (*_BASE, "provider_kms_or_byok", "private_bucket_no_public_access", "data_residency_region"),
    Location.EXTERNAL_PROVIDER: (
        *_BASE,
        "data_processing_agreement",
        "provider_security_attestation",  # e.g. ISO/IEC 27001 certificate or SOC 2 Type II report
        "exit_and_deletion_clause",
        "data_residency_region",
    ),
}


HISTORY_FORMAT = "seamwise-history-1"


def _read(store: Store, key: str) -> bytes:
    try:
        return store.get(key)
    except (OSError, KeyError, ValueError) as exc:  # missing object or unreachable store
        raise ValidationError(f"{key}: not readable from the store ({type(exc).__name__})") from exc


def _parse_json(raw: bytes, key: str) -> Any:
    """Every way a stored object can fail to parse, named after the object it came from.

    A history object is read back from storage somebody else runs, so it arrives as whatever is
    there: a file written in the machine's local encoding rather than UTF-8, truncated or broken
    JSON, an integer literal CPython refuses to convert (its mitigation for CVE-2020-10735), or
    nesting deep enough to exhaust the parser's stack. The first three are `ValueError` subclasses;
    `RecursionError` is not one, so it needs naming of its own."""
    try:
        return json.loads(raw)
    except RecursionError as exc:
        raise ValidationError(f"{key}: JSON nested too deeply to parse") from exc
    except ValueError as exc:
        raise ValidationError(f"{key}: not readable as JSON ({type(exc).__name__})") from exc


def location_gaps(location: Location, controls_in_place: Iterable[str]) -> list[str]:
    have = set(controls_in_place)
    return [c for c in LOCATION_CONTROLS[location] if c not in have]


def save_history(
    store: Store, name: str, records: list[dict[str, Any]], provider: fields.KeyProvider
) -> dict[str, Any]:
    """Encrypt restricted fields, write `<name>.json` and `<name>.manifest.json`; returns the manifest."""
    protected = [fields.encrypt_record(r, provider) for r in records]
    body = json.dumps(protected, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8")
    manifest = {
        "object": f"{name}.json",
        "sha256": hashlib.sha256(body).hexdigest(),
        "records": len(protected),
        "encrypted_fields": list(fields.RESTRICTED_FIELDS),
        "format": HISTORY_FORMAT,
    }
    store.put(f"{name}.json", body)
    store.put(f"{name}.manifest.json", json.dumps(manifest, indent=2).encode("utf-8"))
    return manifest


def load_history(store: Store, name: str, provider: fields.KeyProvider | None = None) -> list[dict[str, Any]]:
    """Read and integrity-check a history object; decrypt restricted fields when a key provider is given
    (without one, restricted fields stay encrypted, which is what auditors and researchers receive)."""
    manifest_key, body_key = f"{name}.manifest.json", f"{name}.json"
    manifest = _parse_json(_read(store, manifest_key), manifest_key)
    if not isinstance(manifest, dict):
        # A manifest that parses to an array, a string or a number is not a manifest, and reading a
        # field off it raised `AttributeError` — a bug in this module, as far as a caller can tell.
        raise ValidationError(f"{manifest_key}: manifest is not a JSON object")
    digest = manifest.get("sha256")
    if not isinstance(digest, str):
        raise ValidationError(f"{manifest_key}: manifest declares no sha256 digest")
    body = _read(store, body_key)
    if hashlib.sha256(body).hexdigest() != digest:
        raise ValidationError(f"{name}: stored history does not match its manifest (altered or incomplete)")
    # The manifest declares the format the object was written in, and the declaration is worth nothing
    # unless it is read back: an object written under a later format would otherwise be parsed under
    # this one's rules, which is how a field silently changes meaning across versions (ADR 0013).
    declared = manifest.get("format")
    if declared != HISTORY_FORMAT:
        raise ValidationError(f"{manifest_key}: history format {declared!r} is not the {HISTORY_FORMAT!r} this reads")
    records = _parse_json(body, body_key)
    # The digest says the object is the one the manifest was written for, not that it holds records.
    # Whoever holds the two files can rewrite both, and the shape is what the caller is handed: an
    # object, a string or a list of numbers used to be returned as-is when no key provider was given,
    # which is the path this function's own docstring hands to auditors and researchers.
    if not isinstance(records, list):
        raise ValidationError(f"{body_key}: history is not a JSON array of records")
    for i, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValidationError(f"{body_key}: record {i} is not a JSON object")
    count = manifest.get("records")
    if count != len(records):
        raise ValidationError(f"{body_key}: manifest declares {count!r} records and the object holds {len(records)}")
    return [fields.decrypt_record(r, provider) for r in records] if provider else records
