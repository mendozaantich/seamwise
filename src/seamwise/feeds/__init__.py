# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Data feeds (v1.3.0; framework v1.7, Section 12.7; SOP-01): how observations reach the catalyst register.

Three modes (manual, semi-automatic, automatic) and one rule for all of them: Seamwise never has generic access
to a system or to the internet. Each catalyst has a data contract; data arrive by a form, a controlled locker,
a read-only connector scoped to the declared fields, or an allow-listed external series. Rows that fail a check
go to quarantine with their reason; external news only proposes candidate events for the sponsor; autonomy is
earned with reconciled cycles and lost at the first discrepancy."""

from .autonomy import PROMOTE_AFTER, FeedState, Reconciliation, reconcile
from .contract import LADDER, Channel, DataContract, FieldSpec, Mode, from_dict
from .etl import Batch, Observation, Quarantined, coverage, load_rows, transform, values_in_order
from .external import AllowList, CandidateEvent, ExternalSource, decide, declared_event, propose
from .locker import ConnectorScope, Locker

__all__ = [
    "LADDER",
    "PROMOTE_AFTER",
    "AllowList",
    "Batch",
    "CandidateEvent",
    "Channel",
    "ConnectorScope",
    "DataContract",
    "ExternalSource",
    "FeedState",
    "FieldSpec",
    "Locker",
    "Mode",
    "Observation",
    "Quarantined",
    "Reconciliation",
    "coverage",
    "decide",
    "declared_event",
    "from_dict",
    "load_rows",
    "propose",
    "reconcile",
    "transform",
    "values_in_order",
]
