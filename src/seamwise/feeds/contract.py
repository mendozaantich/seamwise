# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Data contracts (framework v1.7, Section 12.7; SOP-01).

A data contract states, for one catalyst, everything a feed may bring: the source, the fields with their type,
unit and data class, the ecosystem layer that sets the cadence, the feed mode and, for automatic feeds, the hours
in which the source may be read. Seamwise never has generic access to a system: it receives or reads only what a
contract declares. Contracts filter by FIELD (what is watched), never by VALUE (no observation is dropped because
it is high, low or inconvenient)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

from ..errors import ValidationError
from ..selfaudit import LAYER_HOURS

KINDS = ("number", "date", "text", "category")
ORIGINS = ("measured", "estimated", "assumed")


class Mode(str, Enum):
    """Who starts the feed. The order is the autonomy ladder (`autonomy`)."""

    MANUAL = "manual"  # a person enters or deposits the data
    SEMIAUTOMATIC = "semiautomatic"  # the source exports on its own schedule; a person approves the batch
    AUTOMATIC = "automatic"  # a read-only connector reads the declared fields inside a time window


LADDER = (Mode.MANUAL, Mode.SEMIAUTOMATIC, Mode.AUTOMATIC)


class Channel(str, Enum):
    FORM = "form"  # typed by a person
    LOCKER = "locker"  # file deposited in a controlled folder (by a person or by the source system)
    CONNECTOR = "connector"  # read-only connector with a scoped credential
    EXTERNAL = "external"  # allow-listed public series (official statistics, regulatory bulletins)


@dataclass(frozen=True)
class FieldSpec:
    name: str
    kind: str  # number | date | text | category
    unit: str = ""
    required: bool = True
    restricted: bool = False  # restricted data class (Table 12.5): must arrive encrypted at source
    minimum: float | None = None  # physical validity only (e.g. a duration cannot be negative), never a filter
    categories: tuple[str, ...] = ()


@dataclass(frozen=True)
class DataContract:
    contract_id: str
    catalyst: str  # indicator of the catalyst register (2.3)
    source: str  # source system, or publisher for an external series
    owner: str  # person or role responsible for the feed
    layer: str  # ecosystem layer (Table 2.1): sets the cadence and the currentness check
    mode: Mode
    channel: Channel
    fields: tuple[FieldSpec, ...]
    origin: str = "measured"  # credibility of the values (Table 13.4)
    window_utc: tuple[int, int] | None = None  # automatic feeds: hours [start, end) in which reading is allowed
    series_id: str = ""  # external series identifier at the publisher
    version: int = 1
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.contract_id.strip() or not self.catalyst.strip() or not self.owner.strip():
            raise ValidationError("a contract names its id, its catalyst and its owner")
        if self.layer not in LAYER_HOURS:
            raise ValidationError(f"unknown ecosystem layer {self.layer!r} (Table 2.1)")
        if self.origin not in ORIGINS:
            raise ValidationError(f"origin must be one of {', '.join(ORIGINS)}")
        names = [f.name for f in self.fields]
        if len(names) != len(set(names)):
            raise ValidationError("field names must be unique")
        kinds = {f.name: f.kind for f in self.fields}
        if kinds.get("value") != "number" or kinds.get("observed_on") != "date":
            raise ValidationError("a contract declares at least 'value' (number) and 'observed_on' (date)")
        for f in self.fields:
            if f.kind not in KINDS:
                raise ValidationError(f"field {f.name}: kind must be one of {', '.join(KINDS)}")
            if f.kind == "category" and not f.categories:
                raise ValidationError(f"field {f.name}: a category field lists its categories")
        if self.channel is Channel.EXTERNAL:
            if not self.series_id.strip():
                raise ValidationError("an external contract names the publisher's series")
            if any(f.restricted for f in self.fields):
                raise ValidationError("an external series carries no restricted data")
        if self.mode is Mode.AUTOMATIC and self.channel in (Channel.FORM, Channel.LOCKER):
            raise ValidationError("an automatic feed reads through a connector or an allow-listed external series")
        if self.mode is Mode.AUTOMATIC and self.window_utc is None:
            raise ValidationError("an automatic feed declares the hours in which it may read the source")
        if self.window_utc is not None:
            a, b = self.window_utc
            if not (0 <= a < b <= 24):
                raise ValidationError("window_utc is [start, end) with 0 <= start < end <= 24")

    @property
    def max_age_hours(self) -> float:
        """Two cycles of the layer's cadence, as in the currentness check of Table 13.4."""
        return 2 * LAYER_HOURS[self.layer]

    def spec(self, name: str) -> FieldSpec | None:
        return next((f for f in self.fields if f.name == name), None)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["mode"], d["channel"] = self.mode.value, self.channel.value
        d["fields"] = [asdict(f) for f in self.fields]
        out: dict[str, Any] = json.loads(json.dumps(d, ensure_ascii=False))  # tuples become lists
        return out

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def with_mode(
        self, mode: Mode, channel: Channel | None = None, window_utc: tuple[int, int] | None = None
    ) -> DataContract:
        """A new version of the contract in another mode (the autonomy ladder changes the version)."""
        d = self.to_dict()
        d.update(mode=mode, channel=channel or self.channel, version=self.version + 1)
        if window_utc is not None:
            d["window_utc"] = window_utc
        return from_dict(d)


def from_dict(d: dict[str, Any]) -> DataContract:
    try:
        fields = tuple(
            FieldSpec(
                f["name"],
                f["kind"],
                f.get("unit", ""),
                bool(f.get("required", True)),
                bool(f.get("restricted", False)),
                f.get("minimum"),
                tuple(f.get("categories", ())),
            )
            for f in d["fields"]
        )
        window = d.get("window_utc")
        return DataContract(
            contract_id=str(d["contract_id"]),
            catalyst=str(d["catalyst"]),
            source=str(d["source"]),
            owner=str(d["owner"]),
            layer=str(d["layer"]),
            mode=Mode(d["mode"]),
            channel=Channel(d["channel"]),
            fields=fields,
            origin=str(d.get("origin", "measured")),
            window_utc=(int(window[0]), int(window[1])) if window else None,
            series_id=str(d.get("series_id", "")),
            version=int(d.get("version", 1)),
            notes=str(d.get("notes", "")),
        )
    except (KeyError, TypeError, ValueError) as e:
        if isinstance(e, ValidationError):
            raise
        raise ValidationError(f"invalid data contract: {e}") from e
