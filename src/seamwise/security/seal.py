# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ed25519 seals for the audit log and the panel archive (requires ``seamwise[security]``).

The hash chain already makes tampering evident, but whoever controls the files could rewrite the whole
chain. A seal closes that gap: it signs the chain's length and head with a private key held by the data
steward, so a rewritten chain no longer matches a seal issued earlier. A seal over a prefix stays valid
while the chain grows; new entries are reported, not rejected.

Identity comes from the key, not from the seal: verify against the public key you trust (``trusted``);
the public key embedded in the seal only proves that the seal was not altered after signing."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..errors import ValidationError
from .chain import read_chain

SEAL_FORMAT = "seamwise-seal-1"
PASSPHRASE_ENV = "SEAMWISE_KEY_PASSPHRASE"  # noqa: S105 - name of an environment variable, not a secret


def _crypto() -> Any:
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise ValidationError("sealing needs the optional extra: pip install seamwise[security]") from exc
    return serialization, ed25519


def _canon(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def key_id(public_raw: bytes) -> str:
    return hashlib.sha256(public_raw).hexdigest()[:16]


def generate_keys(out_dir: str | Path, name: str = "seamwise-seal") -> tuple[Path, Path]:
    """Write <name>.key (PKCS#8 PEM, mode 0600, encrypted when SEAMWISE_KEY_PASSPHRASE is set) and
    <name>.pub (PEM). Refuses to overwrite an existing key."""
    serialization, ed25519 = _crypto()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    priv_path, pub_path = out / f"{name}.key", out / f"{name}.pub"
    if priv_path.exists():
        raise ValidationError(f"{priv_path} already exists; refusing to overwrite a key")
    passphrase = _passphrase()
    key = ed25519.Ed25519PrivateKey.generate()
    enc = serialization.BestAvailableEncryption(passphrase) if passphrase else serialization.NoEncryption()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, enc)
    fd = os.open(priv_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(pem)
    pub_path.write_bytes(
        key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    )
    return priv_path, pub_path


def _passphrase() -> bytes | None:
    passphrase = os.environ.get(PASSPHRASE_ENV)
    if not passphrase:
        return None
    try:
        return passphrase.encode("utf-8")
    except UnicodeEncodeError as exc:
        # An environment variable holding bytes that are not valid in the locale reaches Python as
        # lone surrogates, which UTF-8 refuses. The value is a secret, so it is not echoed.
        raise ValidationError(f"{PASSPHRASE_ENV} is not valid text and cannot be used as a passphrase") from exc


def _read_pem(path: str | Path, what: str, parse: Any) -> Any:
    """Parse a key file somebody handed over, so that every way it can be wrong is one error.

    `cryptography` answers a malformed key with three unrelated exceptions -- `ValueError` for bytes
    that are not PEM or a wrong passphrase, `TypeError` for a passphrase that is missing or not
    needed, and `UnsupportedAlgorithm`, which subclasses neither, for a key type it does not know.
    A caller could not tell any of them from a fault in this module. A missing file and a directory
    stay `OSError`, which the command line already maps to its io exit code; a path holding a NUL
    byte raises a bare `ValueError` instead, so it is caught here with the rest."""
    from cryptography.exceptions import UnsupportedAlgorithm

    try:
        raw = Path(path).read_bytes()
    except ValueError as exc:
        raise ValidationError(f"not a usable {what} path: {exc}") from exc
    try:
        return parse(raw)
    except (ValueError, TypeError, UnsupportedAlgorithm) as exc:
        raise ValidationError(f"{path}: not a usable {what} ({exc})") from exc


def _load_private(path: str | Path) -> Any:
    serialization, ed25519 = _crypto()
    passphrase = _passphrase()
    key = _read_pem(path, "private key", lambda raw: serialization.load_pem_private_key(raw, password=passphrase))
    if not isinstance(key, ed25519.Ed25519PrivateKey):
        raise ValidationError("seal keys must be Ed25519")
    return key


def _public_raw(public_key: Any) -> bytes:
    serialization, _ = _crypto()
    raw: bytes = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return raw


def _load_public(path: str | Path) -> Any:
    serialization, ed25519 = _crypto()
    key = _read_pem(path, "public key", serialization.load_pem_public_key)
    if not isinstance(key, ed25519.Ed25519PublicKey):
        raise ValidationError("seal keys must be Ed25519")
    return key


def _signed_part(seal: dict[str, Any]) -> bytes:
    return _canon({k: v for k, v in seal.items() if k not in ("signature", "anchors")})


def sign(target: str | Path, private_key: str | Path, *, signer_role: str = "data_steward") -> dict[str, Any]:
    """Seal the current head of `target`. Returns the seal; `write_seal` stores it next to the target."""
    chain = read_chain(target)
    key = _load_private(private_key)
    pub_raw = _public_raw(key.public_key())
    seal: dict[str, Any] = {
        "format": SEAL_FORMAT,
        "target": chain.kind,
        "target_name": Path(target).name,
        "entries": chain.entries,
        "head": chain.head,
        "sealed_at": datetime.now(timezone.utc).isoformat(),
        "signer_role": signer_role,
        "key_id": key_id(pub_raw),
        "public_key": _b64(pub_raw),
    }
    seal["signature"] = _b64(key.sign(_signed_part(seal)))
    seal["anchors"] = []
    return seal


def seal_path(target: str | Path) -> Path:
    p = Path(target)
    return (p / "seal.json") if p.is_dir() else p.with_name(p.name + ".seal.json")


def write_seal(target: str | Path, seal: dict[str, Any]) -> Path:
    path = seal_path(target)
    path.write_text(json.dumps(seal, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load_seal(path: str | Path) -> dict[str, Any]:
    """Read a seal file, which is something somebody sends: every way it can fail to parse is a
    `ValidationError` naming it. Bytes that are not UTF-8, broken JSON and an integer literal past
    CPython's 4300-digit limit are `ValueError` subclasses; nesting that exhausts the parser's stack
    is a `RecursionError`, which is not; and a path holding a NUL byte is a bare `ValueError` from
    the read. A missing file stays `OSError`, which the command line maps to its io exit code."""
    try:
        raw = Path(path).read_bytes()
    except ValueError as exc:
        raise ValidationError(f"not a usable seal path: {exc}") from exc
    try:
        data = json.loads(raw.decode("utf-8"))
    except RecursionError as exc:
        raise ValidationError(f"{path}: seal is nested too deeply to read") from exc
    except ValueError as exc:
        raise ValidationError(f"{path}: not readable as a seal ({type(exc).__name__})") from exc
    if not isinstance(data, dict) or data.get("format") != SEAL_FORMAT:
        raise ValidationError("not a Seamwise seal")
    if not isinstance(data.get("anchors", []), list):
        # Anchors sit outside the signed part, so anybody holding the file can change them without
        # touching the signature. A number or null made `seal verify` raise on `len`; a string or an
        # object was counted by its length; `record-tsr` appends to it.
        raise ValidationError(f"{path}: a seal's anchors must be a list")
    return data


@dataclass(frozen=True)
class SealCheck:
    ok: bool
    message: str
    new_entries: int = 0
    trusted_key: bool = False


def verify(target: str | Path, seal: dict[str, Any], trusted: str | Path | None = None) -> SealCheck:
    """Check the signature, that the chain still verifies and that it still contains the sealed head at
    the sealed position. With `trusted`, the seal must also come from that public key."""
    _, ed25519 = _crypto()
    try:
        chain = read_chain(target)
    except ValidationError as exc:
        return SealCheck(False, str(exc))
    try:
        pub_raw = base64.b64decode(seal["public_key"], validate=True)
        signature = base64.b64decode(seal["signature"], validate=True)
        ed25519.Ed25519PublicKey.from_public_bytes(pub_raw).verify(signature, _signed_part(seal))
    except Exception:  # invalid key, encoding or signature: all mean the seal cannot be trusted
        return SealCheck(False, "seal signature is invalid or the seal was altered")
    if key_id(pub_raw) != seal.get("key_id"):
        return SealCheck(False, "seal key id does not match its public key")
    trusted_ok = False
    if trusted is not None:
        if _public_raw(_load_public(trusted)) != pub_raw:
            return SealCheck(False, "seal was not issued with the trusted public key")
        trusted_ok = True
    if seal.get("target") != chain.kind:
        return SealCheck(False, f"seal is for a {seal.get('target')}, target is a {chain.kind}")
    n = seal.get("entries")
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        # `sign` only ever writes a positive int. The count used to go through `int()`, which raised
        # on a missing, null, non-numeric or NaN count and quietly coerced "2", True and 2.9; and a
        # count of 0 or below indexed the chain from its end, so a seal over "0 entries" whose head
        # was the chain's last one verified as valid.
        return SealCheck(False, "seal does not name a positive entry count")
    if n > chain.entries or chain.heads[n - 1] != seal.get("head"):
        return SealCheck(False, "chain no longer contains the sealed head: it was rewritten or truncated")
    extra = chain.entries - n
    msg = f"seal valid: {n} entries sealed by key {seal['key_id']}"
    if extra:
        msg += f"; {extra} newer entries are not covered by this seal"
    if not trusted_ok:
        msg += "; signer identity not checked (pass the trusted public key)"
    return SealCheck(True, msg, extra, trusted_ok)
