# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Governed access: predefined user profiles, granted by the governance authority with dual control and a
second factor; shared projects across organizations; deployment baselines (framework v1.7, 12.1).

* Profiles are fixed: nobody composes privileges by hand. Each profile maps to a framework role (whose
  privileges come from the RACI of the SOP pack, `access.py`) or to a platform role, and carries its own
  limits: maximum grant length, highest data class it may see, competence evidence required (Table P.2).
* A grant is proposed by the tenant's Governance and security officer and approved by its Sponsor; neither
  may grant to themselves, and every grant expires. Revocation needs one signature and applies at once.
* Every access needs a second factor (``amr`` contains ``mfa`` in the identity provider's token) and an
  active grant for that tenant and project.
* Shared projects: organizations collaborate on one project or scenario under a sharing agreement that
  every participating tenant's governance officer approves. Restricted data is never shared; concurrent
  edits use optimistic versioning, so simultaneous work never overwrites silently.
* Deployment baselines list the controls each hosting mode must provide (SaaS, private cloud, on-premises
  physical or virtual, air-gapped)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any

from ..access import Actor, Classification, PlatformRole, check_segregation
from ..errors import AccessDenied, EditConflict, ValidationError

_RANK = {Classification.SHAREABLE: 0, Classification.INTERNAL: 1, Classification.RESTRICTED: 2}


class Profile(str, Enum):
    REPORTER = "reporter"
    LIGHT_OPERATOR = "light_operator"
    DEEP_ANALYST = "deep_analyst"
    INDEPENDENT_REVIEWER = "independent_reviewer"
    UNIT_OWNER = "unit_owner"
    SPONSOR = "sponsor"
    DATA_STEWARD = "data_steward"
    GOVERNANCE_OFFICER = "governance_officer"
    PLATFORM_ADMINISTRATOR = "platform_administrator"
    EXTERNAL_AUDITOR = "external_auditor"
    RESEARCHER = "researcher"


@dataclass(frozen=True)
class ProfileSpec:
    role: str  # framework role (SOP pack) or PlatformRole value used by access.allowed
    max_days: int  # longest grant
    ceiling: Classification  # highest data class the profile may see
    evidence: bool  # competence evidence required to grant it (Table P.2)
    case_work: bool  # works on case content (excluded for governance and platform profiles)
    mode: str = ""  # "light" or "deep" for analysts


PROFILES: dict[Profile, ProfileSpec] = {
    Profile.REPORTER: ProfileSpec("reporter", 365, Classification.INTERNAL, False, True),
    Profile.LIGHT_OPERATOR: ProfileSpec("analyst", 365, Classification.RESTRICTED, True, True, "light"),
    Profile.DEEP_ANALYST: ProfileSpec("analyst", 365, Classification.RESTRICTED, True, True, "deep"),
    Profile.INDEPENDENT_REVIEWER: ProfileSpec("reviewer", 365, Classification.RESTRICTED, True, True),
    Profile.UNIT_OWNER: ProfileSpec("unit_owner", 365, Classification.RESTRICTED, False, True),
    Profile.SPONSOR: ProfileSpec("sponsor", 365, Classification.RESTRICTED, False, True),
    Profile.DATA_STEWARD: ProfileSpec("data_steward", 365, Classification.INTERNAL, False, True),
    Profile.GOVERNANCE_OFFICER: ProfileSpec("governance_officer", 180, Classification.INTERNAL, True, False),
    Profile.PLATFORM_ADMINISTRATOR: ProfileSpec(
        PlatformRole.ADMINISTRATOR.value, 180, Classification.SHAREABLE, True, False
    ),
    Profile.EXTERNAL_AUDITOR: ProfileSpec(
        PlatformRole.EXTERNAL_AUDITOR.value, 90, Classification.INTERNAL, True, False
    ),
    Profile.RESEARCHER: ProfileSpec(PlatformRole.RESEARCHER.value, 90, Classification.SHAREABLE, True, False),
}

# Profiles one person may not hold together in the same tenant (segregation of duties).
INCOMPATIBLE: tuple[frozenset[Profile], ...] = (
    frozenset({Profile.GOVERNANCE_OFFICER, Profile.LIGHT_OPERATOR}),
    frozenset({Profile.GOVERNANCE_OFFICER, Profile.DEEP_ANALYST}),
    frozenset({Profile.GOVERNANCE_OFFICER, Profile.INDEPENDENT_REVIEWER}),
    frozenset({Profile.GOVERNANCE_OFFICER, Profile.SPONSOR}),  # proposer and approver of grants must differ
    frozenset({Profile.EXTERNAL_AUDITOR, Profile.DEEP_ANALYST}),
    frozenset({Profile.EXTERNAL_AUDITOR, Profile.LIGHT_OPERATOR}),
)
_PLATFORM_ONLY = {Profile.PLATFORM_ADMINISTRATOR}  # holds no other profile anywhere


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Grant:
    user: str
    tenant: str
    profile: Profile
    projects: frozenset[str]  # {"*"} = every project of the tenant
    proposed_by: str  # governance officer of the tenant
    approved_by: str  # sponsor of the tenant
    valid_from: datetime
    valid_until: datetime
    mfa_enrolled: bool
    evidence: str = ""  # reference to the competence evidence (Table P.2)
    revoked_at: datetime | None = None

    def active(self, at: datetime | None = None) -> bool:
        t = at or _now()
        return self.revoked_at is None and self.valid_from <= t < self.valid_until

    def covers(self, project: str) -> bool:
        return "*" in self.projects or project in self.projects

    def to_record(self) -> dict[str, Any]:
        """Audit-log form: identities are kept, as the log is restricted to governance and auditors."""
        return {
            "user": self.user,
            "tenant": self.tenant,
            "profile": self.profile.value,
            "projects": sorted(self.projects),
            "proposed_by": self.proposed_by,
            "approved_by": self.approved_by,
            "valid_from": self.valid_from.isoformat(),
            "valid_until": self.valid_until.isoformat(),
            "evidence": self.evidence,
            "revoked_at": self.revoked_at.isoformat() if self.revoked_at else None,
        }


@dataclass
class Registry:
    """The tenant's grants. The first governance officer and sponsor of a tenant are bootstrapped by the
    platform administrator together with the organization's legal representative (`bootstrap`); every
    later grant follows the dual-control rule."""

    grants: list[Grant] = field(default_factory=list)

    def holders(self, tenant: str, profile: Profile, at: datetime | None = None) -> set[str]:
        return {g.user for g in self.grants if g.tenant == tenant and g.profile is profile and g.active(at)}

    def profiles_of(self, user: str, tenant: str, at: datetime | None = None) -> set[Profile]:
        return {g.profile for g in self.grants if g.user == user and g.tenant == tenant and g.active(at)}

    def bootstrap(self, grant: Grant) -> Grant:
        if grant.profile not in (Profile.GOVERNANCE_OFFICER, Profile.SPONSOR):
            raise ValidationError("bootstrap is only for the first governance officer and sponsor")
        if self.holders(grant.tenant, grant.profile):
            raise ValidationError("tenant already bootstrapped: use the dual-control grant")
        self._check_shape(grant)
        self.grants.append(grant)
        return grant

    def _check_shape(self, g: Grant) -> None:
        spec = PROFILES[g.profile]
        if not g.mfa_enrolled:
            raise ValidationError("every profile requires a second authentication factor (MFA)")
        if g.valid_until <= g.valid_from:
            raise ValidationError("a grant must end after it starts")
        if g.valid_until - g.valid_from > timedelta(days=spec.max_days):
            raise ValidationError(f"{g.profile.value}: grants last at most {spec.max_days} days")
        if spec.evidence and not g.evidence.strip():
            raise ValidationError(f"{g.profile.value}: competence evidence is required (Table P.2)")
        if not g.projects:
            raise ValidationError("a grant names at least one project, or '*'")
        held = self.profiles_of(g.user, g.tenant, g.valid_from) | {g.profile}
        for pair in INCOMPATIBLE:
            if pair <= held:
                names = " + ".join(sorted(p.value for p in pair))
                raise ValidationError(f"segregation of duties: {names} cannot be held together")
        if (held & _PLATFORM_ONLY and len(held) > 1) or (
            g.profile in _PLATFORM_ONLY and any(x.user == g.user and x.active() for x in self.grants)
        ):
            raise ValidationError("the platform administrator holds no other profile")

    def grant(self, g: Grant) -> Grant:
        """Dual control: proposed by an active governance officer, approved by an active sponsor of the
        same tenant; nobody grants to themselves or approves their own proposal."""
        if g.proposed_by not in self.holders(g.tenant, Profile.GOVERNANCE_OFFICER, g.valid_from):
            raise AccessDenied("grants are proposed by the tenant's governance officer")
        if g.approved_by not in self.holders(g.tenant, Profile.SPONSOR, g.valid_from):
            raise AccessDenied("grants are approved by the tenant's sponsor")
        check_segregation(g.proposed_by, g.approved_by)
        if g.user in (g.proposed_by, g.approved_by):
            raise AccessDenied("nobody grants a profile to themselves")
        self._check_shape(g)
        self.grants.append(g)
        return g

    def revoke(self, user: str, tenant: str, profile: Profile, by: str, at: datetime | None = None) -> int:
        """One signature suffices to revoke (governance officer or sponsor of the tenant); effective at once."""
        t = at or _now()
        if by not in self.holders(tenant, Profile.GOVERNANCE_OFFICER, t) | self.holders(tenant, Profile.SPONSOR, t):
            raise AccessDenied("revocation needs the tenant's governance officer or sponsor")
        n = 0
        for i, g in enumerate(self.grants):
            if g.user == user and g.tenant == tenant and g.profile is profile and g.active(t):
                self.grants[i] = Grant(**{**g.__dict__, "revoked_at": t})
                n += 1
        return n

    def authorize(
        self, user: str, tenant: str, project: str, claims: Mapping[str, Any], at: datetime | None = None
    ) -> list[Actor]:
        """Actors a signed-in user may act as on a project, after the second-factor check.
        `claims` are the validated OIDC token claims (security.oidc)."""
        if "mfa" not in (claims.get("amr") or []):
            raise AccessDenied("second factor required: sign in with MFA")
        if claims.get("sub") and claims["sub"] != user:
            raise AccessDenied("token subject does not match the user")
        out = [
            Actor(user, tenant, PROFILES[g.profile].role)
            for g in self.grants
            if g.user == user and g.tenant == tenant and g.active(at) and g.covers(project)
        ]
        if not out:
            raise AccessDenied("no active profile grant for this tenant and project")
        return out

    def ceiling(self, user: str, tenant: str, at: datetime | None = None) -> Classification:
        ranks = [_RANK[PROFILES[p].ceiling] for p in self.profiles_of(user, tenant, at)]
        if not ranks:
            raise AccessDenied("no active profile")
        return next(c for c, r in _RANK.items() if r == max(ranks))


# ---------------------------------------------------------------------------------------- shared projects
class ShareAccess(str, Enum):
    READ = "read"
    COMMENT = "comment"
    CONTRIBUTE = "contribute"  # edits with optimistic versioning; hybrids follow the signature policy


@dataclass(frozen=True)
class ShareAgreement:
    """A project or scenario shared between organizations, on any hosting mode."""

    project: str
    owner_tenant: str
    partner_tenants: frozenset[str]
    access: ShareAccess
    ceiling: Classification  # internal or shareable; restricted data never leaves its tenant
    approvals: Mapping[str, str]  # tenant -> governance officer who approved
    valid_until: datetime
    signature_policy: str = ""  # "joint" or "designated" (access.SignaturePolicy) when contributing

    def validate(self, registry: Registry, at: datetime | None = None) -> None:
        if self.ceiling is Classification.RESTRICTED:
            raise ValidationError("restricted data is never shared across organizations")
        if not self.partner_tenants or self.owner_tenant in self.partner_tenants:
            raise ValidationError("a sharing agreement names partner tenants other than the owner")
        for tenant in {self.owner_tenant} | set(self.partner_tenants):
            officer = self.approvals.get(tenant, "")
            if officer not in registry.holders(tenant, Profile.GOVERNANCE_OFFICER, at):
                raise AccessDenied(f"{tenant}: the governance officer must approve the agreement")
        if self.access is ShareAccess.CONTRIBUTE and self.signature_policy not in ("joint", "designated"):
            raise ValidationError("contributing partners need a signature policy fixed before the case opens")
        if (at or _now()) >= self.valid_until:
            raise ValidationError("the agreement has expired")

    def permits(self, tenant: str, classification: Classification, wants: ShareAccess) -> bool:
        if tenant == self.owner_tenant:
            return True
        if tenant not in self.partner_tenants or _RANK[classification] > _RANK[self.ceiling]:
            return False
        order = [ShareAccess.READ, ShareAccess.COMMENT, ShareAccess.CONTRIBUTE]
        return order.index(wants) <= order.index(self.access)


def check_version(expected: int, current: int) -> int:
    """Optimistic concurrency for shared records: an edit names the version it read; if another participant
    saved first, the edit is refused and must be reapplied on the new version. Returns the next version."""
    if expected != current:
        raise EditConflict(f"record changed (read version {expected}, current {current}): reload and reapply")
    return current + 1


# ------------------------------------------------------------------------------------ deployment baselines
class Deployment(str, Enum):
    SAAS = "saas_multitenant"
    PRIVATE_CLOUD = "private_cloud"
    ON_PREM_PHYSICAL = "on_premises_physical"
    ON_PREM_VIRTUAL = "on_premises_virtual"
    AIR_GAPPED = "air_gapped"


_COMMON = (
    "tls_1_3",
    "idp_mfa",
    "profile_grants_dual_control",
    "field_encryption_restricted",
    "encrypted_storage_and_backups",
    "sealed_audit_log",
    "json_logs_shipped",
    "patching_and_sbom",
)
BASELINES: dict[Deployment, tuple[str, ...]] = {
    Deployment.SAAS: (*_COMMON, "tenant_isolation", "kms_keys", "rfc3161_anchor", "data_residency"),
    Deployment.PRIVATE_CLOUD: (*_COMMON, "kms_keys", "rfc3161_anchor", "network_segmentation"),
    Deployment.ON_PREM_PHYSICAL: (
        *_COMMON,
        "hsm_or_offline_keys",
        "rfc3161_anchor",
        "network_segmentation",
        "physical_access_control",
    ),
    Deployment.ON_PREM_VIRTUAL: (
        *_COMMON,
        "hsm_or_offline_keys",
        "rfc3161_anchor",
        "network_segmentation",
        "hypervisor_hardening",
    ),
    Deployment.AIR_GAPPED: (
        *_COMMON,
        "hsm_or_offline_keys",
        "internal_tsa",
        "removable_media_control",
        "physical_access_control",
    ),
}


def deployment_gaps(mode: Deployment, controls_in_place: Iterable[str]) -> list[str]:
    """Controls the baseline of a hosting mode requires that the installation does not report."""
    have = set(controls_in_place)
    return [c for c in BASELINES[mode] if c not in have]
