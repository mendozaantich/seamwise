Feature: Organizational learning from closed cases
  What a closed case taught becomes an approved lesson that is found again when a similar case appears.

  Scenario: The lesson of hybrid C is found for a similar new case
    Given the lessons of cases C, D and E reviewed by the data steward and approved by the sponsor
    When a new case with a process root cause, a constructive collision and a removed approval role is opened
    Then the most similar lesson is the one from hybrid C
    And the match explains that the approval role is a shared dependency

  Scenario: A lesson is not approved by its own author
    Given the lessons of cases C, D and E reviewed by the data steward and approved by the sponsor
    When the data steward captures a new lesson and tries to review it
    Then the review is refused
