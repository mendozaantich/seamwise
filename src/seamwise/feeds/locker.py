# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Data lockers and read-only connectors (framework v1.7, Section 12.7).

A LOCKER is a controlled folder (on a server, a share or a cloud bucket) bound to one data contract. Named
depositors (people, or the source system's export job) may write into it only while it is open; Seamwise may
read only that folder, never anything above it. This is how the manual and semi-automatic modes close the
exposure gap: the source system never opens itself to Seamwise, it hands over the declared fields.

A CONNECTOR (automatic mode) is described, not shipped: it reads the declared fields through a credential
scoped to them, only inside the contract's time window. `ConnectorScope` checks a proposed configuration
against the contract so that an over-broad scope is refused before anything runs."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ..errors import AccessDenied, ValidationError
from .contract import Channel, DataContract, Mode
from .etl import Batch, read_file, transform

SUFFIXES = (".csv", ".json")


@dataclass(frozen=True)
class Locker:
    path: Path
    contract: DataContract
    depositors: frozenset[str]  # who may write: people or the source system's export job
    open_from: datetime
    open_until: datetime

    def __post_init__(self) -> None:
        if self.contract.channel is not Channel.LOCKER:
            raise ValidationError("a locker serves a contract whose channel is 'locker'")
        if not self.depositors:
            raise ValidationError("a locker names its depositors")
        if self.open_until <= self.open_from:
            raise ValidationError("a locker opens before it closes")

    def may_deposit(self, who: str, at: datetime | None = None) -> None:
        t = at or datetime.now(timezone.utc)
        if who not in self.depositors:
            raise AccessDenied(f"{who} may not deposit in this locker")
        if not (self.open_from <= t < self.open_until):
            raise AccessDenied("the locker is closed at this time")

    def deposit(self, who: str, name: str, data: bytes, at: datetime | None = None) -> Path:
        self.may_deposit(who, at)
        if Path(name).name != name or not name.lower().endswith(SUFFIXES):
            raise ValidationError("a deposit is a plain .csv or .json file name, without folders")
        target = self.path / name
        if target.exists():
            raise ValidationError(f"{name} already exists: deposits are append-only")
        self.path.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def files(self) -> list[Path]:
        root = self.path.resolve()
        out = []
        for p in sorted(self.path.iterdir()) if self.path.exists() else []:
            r = p.resolve()
            if r.parent != root or not p.is_file() or p.is_symlink():
                continue  # nothing outside the locker, no links, no sub-folders
            if p.suffix.lower() in SUFFIXES:
                out.append(p)
        return out

    def read(self, recorded_by: str, at: datetime | None = None, skip: Iterable[str] = ()) -> list[Batch]:
        """One batch per file not yet read (`skip` holds the names already loaded)."""
        done = set(skip)
        return [
            transform(rows, self.contract, recorded_by=recorded_by, file_digest_hex=digest, at=at)
            for p in self.files()
            if p.name not in done
            for rows, digest in [read_file(p)]
        ]


@dataclass(frozen=True)
class ConnectorScope:
    """What a read-only connector is configured to read."""

    contract: DataContract
    fields: frozenset[str]
    read_only: bool
    credential_scope: str  # e.g. a database view or an API scope limited to the declared fields

    def check(self, at: datetime | None = None) -> None:
        c = self.contract
        if c.mode is not Mode.AUTOMATIC or c.channel is not Channel.CONNECTOR:
            raise ValidationError("a connector serves an automatic contract whose channel is 'connector'")
        if not self.read_only:
            raise AccessDenied("connectors are read-only")
        extra = self.fields - {f.name for f in c.fields}
        if extra:
            raise AccessDenied(f"the connector reads fields the contract does not declare: {', '.join(sorted(extra))}")
        if not self.credential_scope.strip():
            raise AccessDenied("the connector's credential is scoped to the declared fields")
        if at is not None and c.window_utc is not None:
            a, b = c.window_utc
            if not (a <= at.astimezone(timezone.utc).hour < b):
                raise AccessDenied("outside the contract's reading window")
