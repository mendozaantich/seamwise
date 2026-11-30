# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Collaborative environments and access control: reference model (framework v1.7, Section 12.1).

A reference model, not a deployed platform. It shows how the rules in Section 12.1 can be enforced:

* privileges are derived from the RACI of each SOP in the controlled pack, never designed by hand, so
  the procedure that is read, the one the software runs and what each person may do agree by
  construction;
* segregation of duties: nobody approves what they requested, nobody reviews their own intake, and the
  platform administrator never sees case content;
* tenant separation: each organization is an isolated tenant; a hybrid between two tenants is a shared
  record whose source problems stay with their owners;
* a signature policy for cross-organization hybrids (joint or designated), fixed before the case opens;
* data classification and a de-identified, aggregated export with a minimum group size.

Identity federation (SAML or OIDC), second factor and re-authentication at each signature belong to the
host platform; here a signature simply records that re-authentication took place."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from functools import lru_cache
from typing import Any

from .errors import OverrideNotAuthorized, ValidationError
from .sop import canonical_pack


class Privilege(str, Enum):
    EDIT = "edit"  # create and edit the record while it is at the SOP's stage
    SIGN = "sign"  # sign the stage exit, with re-authentication
    COMMENT = "comment"  # read the detail and comment; no edit
    READ_SUMMARY = "read_summary"  # panel sheet and card only, no detail


RACI_PRIVILEGES: dict[str, frozenset[Privilege]] = {
    "R": frozenset({Privilege.EDIT, Privilege.COMMENT, Privilege.READ_SUMMARY}),
    "A": frozenset({Privilege.SIGN, Privilege.COMMENT, Privilege.READ_SUMMARY}),
    "C": frozenset({Privilege.COMMENT, Privilege.READ_SUMMARY}),
    "I": frozenset({Privilege.READ_SUMMARY}),
}


class PlatformRole(str, Enum):
    """Roles that do not exist inside a single organization."""

    ADMINISTRATOR = "administrator"  # manages accounts and tenants; never sees cases
    EXTERNAL_AUDITOR = "external_auditor"  # read-only and hash verification; no edit
    RESEARCHER = "researcher"  # aggregated, de-identified data from the common repository only
    TENANT_SPONSOR = "tenant_sponsor"  # approves calibrations and proposed rules of their own tenant only


class Classification(str, Enum):
    RESTRICTED = "restricted"  # people, reporters, incident detail: R, A and C of the case
    INTERNAL = "internal"  # bands, root cause, decisions: the organization
    SHAREABLE = "shareable"  # de-identified and aggregated records: common repository, researchers


@lru_cache(maxsize=1)
def privileges_from_pack() -> dict[tuple[str, str], frozenset[Privilege]]:
    """(SOP id, framework role) -> privileges, derived from the RACI of the controlled SOP pack."""
    out: dict[tuple[str, str], frozenset[Privilege]] = {}
    for sop in canonical_pack().data["sops"]:
        for letter, roles in sop["raci"].items():
            for role in roles:
                key = (sop["id"], role)
                out[key] = out.get(key, frozenset()) | RACI_PRIVILEGES[letter]
    return out


@dataclass(frozen=True)
class Actor:
    user: str
    tenant: str
    role: str  # a framework role from the SOP pack (analyst, unit_owner, ...) or a PlatformRole value


def allowed(actor: Actor, sop_id: str, privilege: Privilege, record_tenants: frozenset[str]) -> bool:
    """Whether an actor may exercise a privilege on a record governed by an SOP."""
    if actor.role == PlatformRole.ADMINISTRATOR.value:
        return False  # the administrator never sees case content
    if actor.role == PlatformRole.RESEARCHER.value:
        return False  # researchers only receive the de-identified export
    if actor.role == PlatformRole.EXTERNAL_AUDITOR.value:
        return privilege is Privilege.READ_SUMMARY
    if actor.tenant not in record_tenants:
        return False  # tenant separation
    return privilege in privileges_from_pack().get((sop_id, actor.role), frozenset())


def _same(a: str, b: str) -> bool:
    """Two names are the same person for segregation purposes whatever the capitalization or padding."""
    return a.strip().casefold() == b.strip().casefold()


def check_segregation(requester: str, approver: str, *, intake_author: str = "", reviewer: str = "") -> None:
    """Nobody approves what they requested; nobody reviews their own intake (SOP-03)."""
    if requester.strip() and _same(requester, approver):
        raise OverrideNotAuthorized("segregation of duties: the requester cannot approve")
    if intake_author.strip() and _same(intake_author, reviewer):
        raise OverrideNotAuthorized("segregation of duties: the root-cause reviewer cannot be the intake author")


class SignaturePolicy(str, Enum):
    JOINT = "joint"  # one sponsor per organization whose source problem takes part in the hybrid
    DESIGNATED = "designated"  # one or more designees per organization, with documented delegation


@dataclass(frozen=True)
class Signature:
    user: str
    tenant: str
    reauthenticated: bool
    designee_of: str = ""  # who delegated, when signing as a designee


@dataclass(frozen=True)
class HybridSignOff:
    """Sign-off of the hybrid owner's designation (stage 6) when the source problems belong to more than one
    tenant. The policy and its version are fixed before the case opens and recorded in the hybrid record."""

    policy: SignaturePolicy
    policy_version: str
    source_tenants: frozenset[str]

    def validate(self, requester: str, signatures: list[Signature], registry: Any, at: datetime | None = None) -> None:
        """`registry` decides which tenant a signer speaks for. The tenant on a `Signature` is a claim:
        taking it at face value would let one organization approve on behalf of another, which is the
        whole thing this sign-off exists to prevent. Every claim is resolved against the grants on
        record, and under the joint policy the signer has to be a sponsor of that tenant, as the policy
        itself says. A designee's delegator is checked the same way, or `designee_of` would be as
        self-asserted as the tenant was."""
        # Imported here: security.governance imports this module, so a module-level import would be a cycle.
        from .security.governance import Profile

        if not signatures:
            raise ValidationError("no signatures")
        for s in signatures:
            if not s.reauthenticated:
                raise OverrideNotAuthorized(f"{s.user}: each signature needs re-authentication")
            check_segregation(requester, s.user)
            profiles = registry.profiles_of(s.user, s.tenant, at)
            if not profiles:
                raise OverrideNotAuthorized(
                    f"{s.user}: no active grant in {s.tenant}; the tenant of a signature is resolved "
                    f"against the registry, not taken from the signature"
                )
            if self.policy is SignaturePolicy.JOINT and Profile.SPONSOR not in profiles:
                raise OverrideNotAuthorized(f"{s.user}: the joint policy needs a sponsor of {s.tenant}")
            if self.policy is SignaturePolicy.DESIGNATED:
                if not s.designee_of.strip():
                    raise OverrideNotAuthorized(f"{s.user}: a designee must record who delegated")
                if Profile.SPONSOR not in registry.profiles_of(s.designee_of, s.tenant, at):
                    raise OverrideNotAuthorized(f"{s.designee_of} cannot delegate for {s.tenant}: not a sponsor there")
        signed = {s.tenant for s in signatures}
        missing = self.source_tenants - signed
        if missing:
            raise OverrideNotAuthorized(f"missing signature from: {', '.join(sorted(missing))}")


def deidentify(records: list[dict[str, object]], by: tuple[str, ...], min_group: int = 5) -> list[dict[str, object]]:
    """Aggregated export for the common repository: counts by the given fields only, and groups smaller than
    `min_group` are suppressed so that no organization can be recognized. Free text and people never leave."""
    if min_group < 2:
        raise ValidationError("min_group must be at least 2")
    allowed_fields = {"archetype", "root_cause", "effective_band", "hybrid", "sector", "stage"}
    bad = set(by) - allowed_fields
    if bad:
        raise ValidationError(f"not shareable: {', '.join(sorted(bad))}")
    counts = Counter(tuple(r.get(f) for f in by) for r in records)
    return [{**dict(zip(by, k, strict=True)), "count": n} for k, n in sorted(counts.items(), key=str) if n >= min_group]


__all__ = [
    "RACI_PRIVILEGES",
    "Actor",
    "Classification",
    "HybridSignOff",
    "PlatformRole",
    "Privilege",
    "Signature",
    "SignaturePolicy",
    "allowed",
    "check_segregation",
    "deidentify",
    "privileges_from_pack",
]
