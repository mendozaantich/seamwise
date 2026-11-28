Feature: Human control and governed access
  Acceptance criteria for the controls of Section 12.1 and the optional AI assistance (draft SOP-13).

  Scenario: AI assistance is off unless governance enables it
    Given an organization with a governance officer and a sponsor
    Then AI assistance is off at every stage
    When the governance officer enables shadow mode for intake with the sponsor's approval
    Then AI assistance is in shadow mode at intake
    And AI assistance is off at the collision test
    When the sponsor switches AI assistance off
    Then AI assistance is off at every stage

  Scenario: A profile without a second factor is refused
    Given an organization with a governance officer and a sponsor
    When a Deep analyst profile is granted without multi-factor authentication
    Then the grant is refused

  Scenario: Restricted data never reaches a phone view
    Given the staff view of the running case
    Then the view contains no restricted field
    And the view is read only
