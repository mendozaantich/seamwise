# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which panel extensions may load: a list of authorized fingerprints, held in a sealed audit log.

Installing a package already lets it run code in its environment; nothing here changes that. What
this decides is narrower and still matters: whether *seamwise* imports an extension and draws its
output on a sheet that is archived and signed. Per ADR 0013 that decision rests on a record, not on
the fact that something is installed:

* **Fingerprint before import.** An extension is identified by the SHA-256 of the files its
  distribution installed, recomputed from disk and listed by its ``RECORD``. Loading an entry point
  imports it, and importing runs it, so the fingerprint is taken without loading anything.
* **Authorization is an audit event inside the sealed prefix.** ``authorize`` appends an
  ``extension_authorized`` event with the fingerprint, and the data steward seals the log with
  their key: that signature is the ratification. An authorization appended after the seal does not
  count, because whoever can write the file could otherwise grant themselves one.
* **The trusted key is required.** Without it any key would do, and a self-signed seal verifies.
* **A changed fingerprint is refused until ratified again**, which is what an upgrade or a
  tampered file looks like from here.
* **A revocation counts wherever it is in a verifying log**, sealed or not: taking trust away never
  waits for a signature, for the same reason a step down the autonomy ladder never does.

This is not on the error path. An extension that fails while rendering raises `ExtensionError`;
whether it was allowed to load at all is decided here, before it runs."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from importlib.metadata import Distribution, EntryPoint, entry_points
from pathlib import Path
from typing import Any

from ..errors import ExtensionError, ValidationError

GROUP = "seamwise.panel_extensions"
AUTHORIZED = "extension_authorized"
REVOKED = "extension_revoked"
# Written by the installer, not by the package: they differ between two installs of the same wheel.
_VOLATILE = {"RECORD", "INSTALLER", "REQUESTED", "direct_url.json"}


def fingerprint(dist: Distribution) -> str:
    """SHA-256 over every file the distribution's ``RECORD`` lists with a hash, each one re-hashed
    from disk. The recorded hashes are not trusted: they are a list of what to read, and a file
    edited after install changes the result whether or not ``RECORD`` was edited too. Bytecode
    caches carry no hash in ``RECORD`` and are left out, since they are regenerated at will."""
    files = dist.files
    if not files:
        raise ValidationError("the distribution lists no installed files (no RECORD) and cannot be fingerprinted")
    lines = []
    for f in sorted(files, key=str):
        if f.hash is None or Path(str(f)).name in _VOLATILE:
            continue
        try:
            data = Path(str(dist.locate_file(f))).read_bytes()
        except OSError as exc:
            raise ValidationError(f"installed file {f} cannot be read: {exc}") from exc
        lines.append(f"{f}\0{hashlib.sha256(data).hexdigest()}\n")
    if not lines:
        raise ValidationError("the distribution lists no hashed files and cannot be fingerprinted")
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()


def installed() -> list[EntryPoint]:
    """The entry points registered under the extension group, read from metadata: nothing is imported."""
    return sorted(entry_points(group=GROUP), key=lambda ep: ep.name)


def describe(ep: EntryPoint) -> dict[str, Any]:
    """What an authorization records about an entry point, computed without importing it."""
    dist = ep.dist
    if dist is None:
        raise ValidationError(f"extension {ep.name!r} has no distribution metadata to fingerprint")
    return {
        "extension": ep.name,
        "value": ep.value,
        "distribution": dist.metadata["Name"],
        "version": dist.version,
        "fingerprint": fingerprint(dist),
    }


def _one(name: str) -> EntryPoint:
    found = [ep for ep in installed() if ep.name == name]
    if not found:
        raise ValidationError(f"no extension named {name!r} is installed under {GROUP}")
    if len(found) > 1:
        raise ValidationError(f"{len(found)} installed packages register an extension named {name!r}")
    return found[0]


def authorize(log: str | Path, name: str, *, actor: str = "data_steward") -> dict[str, Any]:
    """Append an authorization for the installed extension `name`. It counts only once the log is
    sealed again with the trusted key: see `load_trusted`."""
    from ..audit import AuditLog

    detail = describe(_one(name))
    return AuditLog(Path(log)).append(AUTHORIZED, actor=actor, detail=detail)


def revoke(log: str | Path, name: str, *, actor: str = "data_steward") -> dict[str, Any]:
    """Append a revocation. Unlike an authorization it takes effect without a new seal."""
    from ..audit import AuditLog

    return AuditLog(Path(log)).append(REVOKED, actor=actor, detail={"extension": name})


def _authorized(entries: list[dict[str, Any]], sealed: int) -> dict[str, dict[str, Any]]:
    granted: dict[str, dict[str, Any]] = {}
    for i, entry in enumerate(entries):
        event, detail = entry.get("event"), entry.get("detail")
        if not isinstance(detail, Mapping) or not isinstance(detail.get("extension"), str):
            continue
        if event == REVOKED:
            granted.pop(detail["extension"], None)
        elif event == AUTHORIZED and i < sealed:
            granted[detail["extension"]] = dict(detail)
    return granted


@dataclass
class TrustReport:
    loaded: list[Any] = field(default_factory=list)
    refused: dict[str, str] = field(default_factory=dict)


def load_trusted(log: str | Path, trusted: str | Path, seal_file: str | Path | None = None) -> TrustReport:
    """Load the installed extensions the sealed log authorizes, each at the fingerprint it was
    authorized at. Everything else is refused with a reason and never imported.

    Raises `ValidationError` when the trust record itself does not hold: a log that does not
    verify, no seal, a seal that does not verify or was not made with `trusted`. That fails closed:
    without a record, nothing loads."""
    from ..audit import read_entries
    from ..security import seal as seals
    from .extensions import PanelExtension

    log = Path(log)
    where = Path(seal_file) if seal_file is not None else seals.seal_path(log)
    if not where.is_file():
        raise ValidationError(f"the extension trust record has no seal at {where}: nothing is authorized")
    s = seals.load_seal(where)
    chk = seals.verify(log, s, trusted)
    if not chk.ok or not chk.trusted_key:
        raise ValidationError(f"the extension trust record does not hold: {chk.message}")
    granted = _authorized(read_entries(log), int(s["entries"]))

    report = TrustReport()
    eps = installed()
    names = [ep.name for ep in eps]
    for ep in eps:
        if names.count(ep.name) > 1:
            report.refused[ep.name] = "registered by more than one installed package"
            continue
        grant = granted.get(ep.name)
        if grant is None:
            report.refused[ep.name] = "not authorized in the sealed log"
            continue
        try:
            now = describe(ep)
        except ValidationError as exc:
            report.refused[ep.name] = str(exc)
            continue
        if now["fingerprint"] != grant.get("fingerprint") or now["value"] != grant.get("value"):
            report.refused[ep.name] = (
                f"changed since it was authorized ({grant.get('version')} -> {now['version']}): "
                "authorize it again and reseal"
            )
            continue
        try:
            obj = ep.load()
            inst = obj() if isinstance(obj, type) else obj
        except MemoryError:
            raise
        except Exception as exc:  # importing or constructing third-party code
            raise ExtensionError(ep.name, exc) from exc
        if not isinstance(inst, PanelExtension):
            report.refused[ep.name] = "does not implement PanelExtension"
            continue
        report.loaded.append(inst)
    return report
