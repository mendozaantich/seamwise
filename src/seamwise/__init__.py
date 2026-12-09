# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Seamwise™ — find the problems nobody owns.

Reference implementation of

    Mendoza A., J. R. (2026). When Problems Collide: A Framework for Detecting, Sizing and
    Assigning Ownership of Hybrid Problems in Organizations under Concurrent Change (v1.7).

Public API is everything listed in ``__all__``; anything else is internal and may change without
notice. Semantic Versioning 2.0.0 applies to the public API, the JSON schemas and the CLI.
"""

from __future__ import annotations

from .audit import verify as verify_audit_log
from .calibration import CalibratedTable, calibrate
from .collision import CollisionAssessment, Interference, Outcome, Wave, assess_all, assess_pair, find_clusters
from .errors import (
    ExtensionError,
    OverrideNotAuthorized,
    RulesetIntegrityError,
    RuleViolation,
    SeamwiseError,
    ValidationError,
)
from .hybrid import HybridRecord, PreventionAnswer, open_hybrid, reclassify
from .matrices import cause_effect_rank, impact_decays, wave_state
from .model import (
    BAND_LABELS,
    PRIMARY,
    SECONDARY,
    Archetype,
    Criticality,
    Measure,
    Mode,
    RootCause,
    SizingInput,
    SizingResult,
    traffic_light,
)
from .monitoring import Catalyst, TriggerResult, rhythm, trigger
from .pilot import precision_recall, weighted_kappa, within_one_band
from .response import Congruence, OverrideEntry, congruence, light_summary, override, select_mode
from .ruleset import Ruleset, canonical
from .serialization import input_from_dict, input_to_dict, result_to_dict
from .sizing import band_from_boundaries, reach_band, size
from .sop import SopPack, canonical_pack, export_markdown, load_pack, render_markdown

__version__ = "1.6.0"
FRAMEWORK_VERSION = "1.7"

__all__ = [
    "BAND_LABELS",
    "FRAMEWORK_VERSION",
    "PRIMARY",
    "SECONDARY",
    "Archetype",
    "CalibratedTable",
    "Catalyst",
    "CollisionAssessment",
    "Congruence",
    "Criticality",
    "ExtensionError",
    "HybridRecord",
    "Interference",
    "Measure",
    "Mode",
    "Outcome",
    "OverrideEntry",
    "OverrideNotAuthorized",
    "PreventionAnswer",
    "RootCause",
    "RuleViolation",
    "Ruleset",
    "RulesetIntegrityError",
    "SeamwiseError",
    "SizingInput",
    "SizingResult",
    "SopPack",
    "TriggerResult",
    "ValidationError",
    "Wave",
    "__version__",
    "assess_all",
    "assess_pair",
    "band_from_boundaries",
    "calibrate",
    "canonical",
    "canonical_pack",
    "cause_effect_rank",
    "congruence",
    "export_markdown",
    "find_clusters",
    "impact_decays",
    "input_from_dict",
    "input_to_dict",
    "light_summary",
    "load_pack",
    "open_hybrid",
    "override",
    "precision_recall",
    "reach_band",
    "reclassify",
    "render_markdown",
    "result_to_dict",
    "rhythm",
    "select_mode",
    "size",
    "traffic_light",
    "trigger",
    "verify_audit_log",
    "wave_state",
    "weighted_kappa",
    "within_one_band",
]
