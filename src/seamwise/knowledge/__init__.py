# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Knowledge management (v1.0.0; framework v1.7, Section 12.4): from a tool that runs cases to a system that
learns from them.

The cycle follows the SECI model (Nonaka & Takeuchi, 1995) and the structure of ISO 30401:2018 (knowledge
management systems), with the framework's own vocabulary:

* capture (externalization): at closure, the analyst turns what the case taught into a lesson — pattern,
  context, what worked, predicted against realized band, evidence (`base.capture`);
* structure (combination): lessons are tagged with a controlled taxonomy (archetype, root cause,
  interference, stage, measure, layer) and linked to the records they came from (`base.TAXONOMY`);
* distribute (internalization): at intake and wave mapping, similar approved lessons are retrieved with the
  reasons for the match (`retrieve.similar`), shown in the phone views, and shared de-identified across
  organizations (`base.KnowledgeBase.shareable`);
* evolve: lessons are versioned, gain confidence with each confirmed recurrence, are flagged when contradicted,
  reviewed on a cycle and retired when no longer valid. A lesson is approved by a reviewer and a sponsor
  other than its author; nothing is approved or changed automatically (`base.KnowledgeBase`);
* measure: coverage, reuse, confirmation and review backlog (`base.KnowledgeBase.metrics`).

Socialization stays with people (reviews, communities of practice); the system records its outcome."""
