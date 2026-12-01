# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""External sources under rules (framework v1.7, Section 12.7).

The open internet is not a feed. Two kinds of external input are allowed, both from an allow-list approved by
the sponsor and the governance and security officer:

* SERIES: declared statistical or regulatory series (for example a consumer price index or an interest rate),
  read at the cadence of their macro layer under a data contract; they become catalysts like any other.
* ITEMS: news, bulletins or notices from allow-listed publishers. They never trigger anything: they become
  CANDIDATE EVENTS that the sponsor may declare (rule d of Section 2.3) or dismiss, with the decision recorded.

This core package performs no network access; an installation fetches with its own client and passes the
result here, so the allow-list and the contracts decide what is consumed, not the client."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import urlparse

from ..errors import AccessDenied, ValidationError
from ..security.governance import Profile, Registry
from .contract import Channel, DataContract
from .etl import Batch, transform


@dataclass(frozen=True)
class ExternalSource:
    source_id: str
    publisher: str
    domain: str  # host the installation may read (exact host or a sub-domain of it)
    layer: str  # macro layer it informs (Table 2.1)
    series: tuple[str, ...] = ()  # declared series; empty for a source of items only
    approved_by_sponsor: str = ""
    approved_by_officer: str = ""


@dataclass
class AllowList:
    tenant: str
    registry: Registry
    sources: dict[str, ExternalSource] = field(default_factory=dict)

    def add(self, s: ExternalSource, at: datetime | None = None) -> None:
        t = at or datetime.now(timezone.utc)
        if s.approved_by_sponsor == s.approved_by_officer:
            raise AccessDenied("an external source needs two different signatories")
        if s.approved_by_sponsor not in self.registry.holders(self.tenant, Profile.SPONSOR, t):
            raise AccessDenied("the sponsor approves every external source")
        if s.approved_by_officer not in self.registry.holders(self.tenant, Profile.GOVERNANCE_OFFICER, t):
            raise AccessDenied("the governance and security officer approves every external source")
        if not s.domain or "/" in s.domain:
            raise ValidationError("domain is a host name, e.g. data.example.gov")
        self.sources[s.source_id] = s

    def allows_url(self, url: str) -> ExternalSource | None:
        """The source the URL comes from, or None. The scheme is checked first: an allow-list names the
        publishers an installation may read, and only over https does the host decide what is read.
        `file://data.example.gov/etc/passwd` parses with an allowed host and reads a local path, so a
        candidate built from it would carry the name of an approved publisher and the contents of this
        machine. `ftp` and `gopher` fail the same way; a URL with no scheme at all is ambiguous."""
        parsed = urlparse(url)
        if parsed.scheme.lower() != "https":
            return None
        host = (parsed.hostname or "").lower()
        for s in self.sources.values():
            d = s.domain.lower()
            if host == d or host.endswith("." + d):
                return s
        return None

    def ingest_series(
        self, contract: DataContract, rows: Iterable[Mapping[str, Any]], at: datetime | None = None
    ) -> Batch:
        if contract.channel is not Channel.EXTERNAL:
            raise ValidationError("series are ingested under an external contract")
        src = next((s for s in self.sources.values() if contract.series_id in s.series), None)
        if src is None:
            raise AccessDenied(f"series {contract.series_id} is not on the allow-list")
        return transform(rows, contract, recorded_by=f"feed:{src.source_id}", at=at)


@dataclass(frozen=True)
class CandidateEvent:
    candidate_id: str
    source_id: str
    url: str
    title: str
    published_on: date
    proposed_by: str  # "feed" or "ai" (summaries only under the governance of 12.3)
    status: str = "proposed"  # proposed | declared | dismissed
    decided_by: str = ""
    reason: str = ""


def propose(
    allow: AllowList, items: Iterable[Mapping[str, Any]], proposed_by: str = "feed"
) -> tuple[list[CandidateEvent], list[dict[str, str]]]:
    """Items from allow-listed publishers become candidates; the rest are rejected with the reason."""
    out, rejected = [], []
    for it in items:
        url, title = str(it.get("url", "")), str(it.get("title", "")).strip()
        src = allow.allows_url(url)
        if src is None:
            rejected.append({"url": url, "reason": "publisher not on the allow-list"})
            continue
        try:
            pub = date.fromisoformat(str(it.get("published_on", ""))[:10])
        except ValueError:
            rejected.append({"url": url, "reason": "no valid publication date"})
            continue
        cid = hashlib.sha256(f"{src.source_id}|{url}|{title}".encode()).hexdigest()[:12]
        out.append(CandidateEvent(cid, src.source_id, url, title, pub, proposed_by))
    return out, rejected


def decide(
    allow: AllowList, c: CandidateEvent, by: str, declare: bool, reason: str, at: datetime | None = None
) -> CandidateEvent:
    """Only the sponsor declares or dismisses a candidate; a declared event is what rule d accepts."""
    t = at or datetime.now(timezone.utc)
    if by not in allow.registry.holders(allow.tenant, Profile.SPONSOR, t):
        raise AccessDenied("only the sponsor declares or dismisses a candidate event")
    if not reason.strip():
        raise ValidationError("the decision on a candidate event records its reason")
    status = "declared" if declare else "dismissed"
    return CandidateEvent(
        c.candidate_id, c.source_id, c.url, c.title, c.published_on, c.proposed_by, status, by, reason
    )


def declared_event(c: CandidateEvent) -> str:
    """The text passed to `monitoring.trigger(declared_event=...)`. Refuses anything not declared."""
    if c.status != "declared":
        raise AccessDenied("a candidate event triggers nothing until the sponsor declares it")
    return f"{c.title} ({c.source_id}, {c.published_on.isoformat()})"
