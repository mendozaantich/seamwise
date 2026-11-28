# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The running case end to end (document Figure 3):  seamwise demo"""

from __future__ import annotations

import json

from . import running_case as rc
from .collision import Interference, assess_pair
from .hybrid import PreventionAnswer, open_hybrid
from .matrices import cause_effect_rank, wave_state
from .monitoring import trigger
from .response import congruence, light_summary, select_mode


def main() -> None:
    t = trigger(rc.CATALYST, rc.CATALYST_OBS, rc.ARCH)
    print(f"1 MONITOR   fired={t.fired}  rule={t.rule}")
    wa, wb = rc.waves()
    for w in (wa, wb):
        print(f"\n2-3 SIZE {w.id}\n   " + "\n   ".join(w.sizing.trace))
    c = assess_pair(wa, wb, rc.WINDOW)
    print("\n5 COLLISION TEST (Table 5.4)")
    for name, verdict in c.table():
        print(f"   {name:<14} {verdict}")
    h = open_hybrid(
        "C",
        c,
        Interference.CONSTRUCTIVE,
        "Planning supervisor (interim)",
        PreventionAnswer.NO_OWNER_HANDOFF_SEQUENCING_OR_RULE,
        rc.C,
    )
    print(f"\n6 HYBRID {h.record_id}: parents {h.parents}, root cause {h.root_cause.value}, owner {h.owner}")
    print("   " + "\n   ".join(h.sizing.trace))
    mode, why = select_mode(h.sizing, collision_detected=True)
    g = congruence(h.sizing, actual_tier=2)
    print(f"\n7 MODE {mode.value} ({'; '.join(why)})")
    print(f"  CONGRUENCE {g.verdict}: tier {g.actual_tier} vs required {g.required_tier} -> {g.required_response}")
    print("  PROPAGATION", wave_state(rc.IMPACT_MATRIX_C, new_unit_or_external_joined=True))
    for cause, total in cause_effect_rank(rc.CAUSE_EFFECT_C):
        print(f"  {total:>4.0f}  {cause}")
    print("\nLIGHT MODE DASHBOARD (C)")
    print(json.dumps(light_summary(h.sizing, collision_detected=True), indent=2))
    print(
        f"\nPROVENANCE ruleset={h.sizing.ruleset_id} canonical={h.sizing.ruleset_canonical} "
        f"sha256={h.sizing.ruleset_sha256[:16]}… input={h.sizing.input_sha256[:16]}…"
    )


if __name__ == "__main__":
    main()
