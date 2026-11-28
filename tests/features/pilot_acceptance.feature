Feature: Pilot acceptance targets (Table 13.1)
  The pilot is judged with the same statistics the software computes; these scenarios check the arithmetic.

  Scenario: Inter-analyst agreement meets the target
    Given two analysts rate ten cases with bands "4 4 5 3 2 4 5 3 3 4" and "4 3 5 3 2 4 5 4 3 4"
    Then the weighted kappa is at least 0.6

  Scenario: Collision detection precision and recall
    Given flagged collisions "A-B, B-E, A-D" and confirmed collisions "A-B, B-E"
    Then precision is 0.667 and recall is 1.0
