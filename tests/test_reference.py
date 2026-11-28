# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import date, timedelta

import pytest

from seamwise.errors import ValidationError
from seamwise.reference import (
    Agreement,
    Direction,
    Kind,
    Level,
    ReferenceLine,
    Statistic,
    chart_lines,
    crossings,
)

AGR = Agreement("Sponsor", date(2026, 1, 5), "planning minutes 2026-01")


def tol_closure(**kw):
    base = {
        "line_id": "RL-PLAN-01",
        "unit": "planning",
        "level": Level.RAW,
        "target": "work-order closure median",
        "kind": Kind.TOLERANCE,
        "direction": Direction.ABOVE,
        "agreement": AGR,
        "notify": ("Unit owner", "Analyst"),
        "action": "review the approval queue the same day",
        "effective_from": date(2026, 1, 5),
        "value": 24.0,
    }
    base.update(kw)
    return ReferenceLine(**base)


def test_running_case_tolerance_warns_one_week_before_the_trigger_rule():
    # catalyst: 12, 12, 48, 48 h weekly; rule (b) fires on the 4th observation (two consecutive B3)
    weeks = [date(2026, 3, 2) + timedelta(weeks=i) for i in range(4)]
    series = list(zip(weeks, [12.0, 12.0, 48.0, 48.0], strict=True))
    out = crossings(tol_closure(), series)
    assert [c.observed_on for c in out] == [weeks[2]]  # notice at week 3; nothing decided
    assert out[0].notify == ("Unit owner", "Analyst")


def test_line_without_action_or_roles_is_rejected():
    with pytest.raises(ValidationError):
        tol_closure(notify=())
    with pytest.raises(ValidationError):
        tol_closure(action=" ")


def test_band_level_allows_only_whole_band_tolerances():
    ok = tol_closure(level=Level.BAND, target="reach", value=2)
    assert ok.resolve() == 2
    with pytest.raises(ValidationError):
        tol_closure(level=Level.BAND, target="reach", kind=Kind.TARGET, value=2)
    with pytest.raises(ValidationError):
        tol_closure(level=Level.BAND, target="reach", value=2.5)
    with pytest.raises(ValidationError):
        tol_closure(level=Level.BAND, target="reach", value=2, sigma_level=6.0)


def test_mean_only_for_symmetric_indicators_and_control_limit_is_robust():
    with pytest.raises(ValidationError):
        tol_closure(kind=Kind.STATISTICAL, statistic=Statistic.MEAN, value=None)
    sym = tol_closure(kind=Kind.STATISTICAL, statistic=Statistic.MEAN, symmetric_indicator=True, value=None)
    assert sym.resolve([1.0, 2.0, 3.0]) == 2.0
    cl = tol_closure(kind=Kind.STATISTICAL, statistic=Statistic.CONTROL_LIMIT, k=3.0, value=None)
    hist = [10.0, 11.0, 12.0, 12.0, 13.0, 60.0]  # one outlier barely moves a MAD-based limit
    assert 12.0 < cl.resolve(hist) < 30.0


def test_history_uses_the_version_in_force_and_charts_hold_at_most_three_lines():
    v1 = tol_closure(effective_to=date(2026, 3, 15))
    v2 = tol_closure(version=2, value=36.0, effective_from=date(2026, 3, 16))
    weeks = [date(2026, 3, 9), date(2026, 3, 23)]
    assert [c.version for c in crossings(v1, [(weeks[0], 30.0), (weeks[1], 30.0)])] == [1]
    assert crossings(v2, [(weeks[0], 30.0), (weeks[1], 30.0)]) == []
    four = [tol_closure(line_id=f"L{i}") for i in range(4)]
    with pytest.raises(ValidationError):
        chart_lines(four, "work-order closure median", date(2026, 3, 9))
