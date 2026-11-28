Feature: Running case of the framework document (Sections 1.4 to 10)
  The software reproduces the document exactly: the acceptance criteria are written in the document's words.

  Scenario Outline: Sizing the problems of the depot
    Given problem <record> of the running case
    When it is sized with the canonical rule set
    Then its composite base band is <composite>
    And its effective band is <effective>

    Examples:
      | record | composite | effective |
      | A      | 3         | 4         |
      | B      | 3         | 4         |
      | C      | 4         | 5         |

  Scenario: The two changes collide and open hybrid C
    Given the waves of changes A and B
    When the collision gate assesses the pair
    Then all four criteria are met
    And the outcome is a collision

  Scenario: A shared office is not a collision (counterexample D)
    Given the waves of A and of counterexample D
    When the collision gate assesses the pair
    Then criterion 4 is not met
    And the outcome is co-occurrence

  Scenario: An omitted dependency hides a real hybrid until the map is corrected (counterexample E)
    Given the wave of B mapped without the contract-labor pool and the wave of E
    When the collision gate assesses the pair
    Then the outcome is no collision
    When the wave of B is corrected with the contract-labor pool
    And the collision gate assesses the pair
    Then the outcome is a collision

  Scenario: Hybrid C moves to Deep Mode automatically
    Given hybrid C sized with effective band 5
    When the mode is selected after a detected collision
    Then the mode is Deep
