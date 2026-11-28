# Text ↔ code conventions (document v1.1)

Each row was an ambiguity in document v1.0 (found while implementing v0.1). Document v1.1 resolves it
in the text; the code implements the same rule; a named test enforces it.

| # | Document v1.1 | Rule | Code | Test |
|---|---|---|---|---|
| A1 | 3.2, Notes on the tables | Boundaries are lower-inclusive: a value equal to a boundary takes the higher band | `sizing.band_from_boundaries` | `test_a1_lower_inclusive_archetype_boundaries` |
| A2 | Table 3.8; 3.3 Upper tail | Calibrated bands use the same lower-inclusive convention (`< 0.5`, `0.5 to < 1` …) | `CalibratedTable.band` | `test_a2_calibrated_bands_lower_inclusive_in_z` |
| A3 | 3.3 Baseline | Observations at Band 4+ are excluded **on the archetype table** | `calibration.calibrate` | `test_a3_exclusion_uses_archetype_table_and_a4_zeros` |
| A4 | 3.3 Robust location | Zero values are excluded from calibration and are always Band 1 | `calibration.calibrate`, `CalibratedTable.band` | same |
| A5 | 3.3 Drift guard | Compare the **lower** boundary of Band 3 | `calibration.calibrate` | `test_a5_drift_guard_on_lower_b3_boundary` |
| A6 | Table 3.5 | Reach Band 5 = two or more external parties, or enterprise-wide | `sizing.reach_band` | `test_a6_reach_table` |
| A7 | Table 5.1, criterion 1 | Both waves active at the same time, and that common period inside the window | `collision.assess_pair` | `test_a7_waves_must_overlap_each_other_inside_window` |
| A8 | Table 5.1, criterion 3 | Magnitude is judged on base bands (before escalation) | `sizing.magnitude_ok` | `test_a8_magnitude_on_base_bands` |
| A9 | 2.3, rule (c) | A value equal to the median breaks the run | `monitoring.trigger` | `test_trigger_rules_and_a9_equal_to_median_breaks_run` |
| A10 | 5.3, variability | Fewer than six occurrences: no rhythm classification | `monitoring.rhythm` | `test_a10_rhythm_minimum_sample` |
| A11 | 3.4, Deferral and convergence | Secondary-only deferral with two Primaries at B4 cannot change the effective band (composite is already 5) | `sizing.size` | `test_a11_deferral_with_convergence_is_moot` |

Changing any rule requires, in the same pull request: the document text, the rule set (if a numeric
default changes, which also changes the canonical digest), this table, the test, and a CHANGELOG entry.
