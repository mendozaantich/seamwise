# Epicenter Panel — user guide · Panel de epicentro — guía de uso

The Epicenter Panel is the visual instrument of the framework (document v1.7, Section 1.5 and Annex B).
It is one printable sheet with fixed regions, filled stage by stage as a case advances, so that sheets from
different stages, cases or periods can be compared side by side like successive readings of one instrument.

| # | Region | Shows | Filled from stage |
|---|---|---|---|
| — | Stage track (top) | the eight stations of the cycle and the current one | 1 |
| 1 | Catalyst and trigger | observations on the band scale, baseline, the rule that fired | 1 |
| 2 | Sizing gauges | five base bands per problem, composite (max), effective band as whole-category steps, cap and floor | 2 (provisional) · 3 |
| 3 | Wave map | direct / adjacent / peripheral zones and their overlap; hybrid marker | 4 |
| 4 | Collision gate | four criterion lamps and the outcome | 5 |
| 5 | Mode and response | Light/Deep with reasons; required vs actual response tier | 7 |
| 6 | Projection and learning | scenarios with their bands; linked records | 8 |
| 7 | Extensions | read-only readings from plug-ins, outside the rule set | any |

## Rules of the instrument
* **The panel decides nothing.** Every band, lamp and verdict is copied from a rule-set result
  (`seamwise.panel.build`). The renderer only draws.
* **Configurable:** language (en/es), paper (letter/A4), colours, monochrome printing, extensions.
  **Locked:** bands, criteria, escalation, verdicts — they come from the pinned rule set.
* **Print-safe:** band = position on the 1–5 scale + lightness + printed number; Secondary measures are
  hatched; lamps use fill and a check or cross; attention uses the accent colour *and* a diamond or ring.
* **Traceable:** each sheet prints its digest (SHA-256 of its data, including the previous digest).

## Commands
```bash
seamwise panel render --stage all --lang es --paper a4 --out panels/   # printable SVG sheets
seamwise panel render --stage 8 --mono                                  # black-and-white printing
seamwise panel archive history/                                         # hash-chained visual history
seamwise panel verify history/                                          # exit 5 if any sheet or data changed
seamwise figures --lang es --out figures/                               # the document's figures
```

## Visual history
`panels.jsonl` keeps, for each snapshot, the data, its digest, the previous digest and the SHA-256 of the
drawing. `verify` recomputes all three. Store the last digest in the case record: whoever controls the files
could rewrite the whole chain, so tampering is evident, not impossible.

## Extensions
An extension implements `name` and `render(data, width, height) -> str` and is registered under the
entry-point group `seamwise.panel_extensions`. It receives a deep-copied, read-only view of the panel data,
never the rule set; its SVG is reduced to an allow-list of drawing elements and placed only in region 7,
labelled "outside the rule set". Its output is part of the snapshot digest.

An installed extension does not load because it is installed. The data steward authorizes it at its
current fingerprint, which appends an event to an audit log and seals that log with their key; the
panel then loads only what the sealed log authorizes, checked against the trusted public key:

```
seamwise extensions list                                            # fingerprints, nothing imported
seamwise extensions authorize chip --trust-log trust.jsonl --key steward.key
seamwise panel render --extensions-log trust.jsonl --trusted steward.pub
seamwise extensions revoke chip --trust-log trust.jsonl                   # no new seal needed
```

An upgrade changes the fingerprint and the extension is refused, with a reason on stderr, until it is
authorized again. An exception raised while it renders is an `ExtensionError` (exit 6), which is a
separate matter from whether it was allowed to load.

## Two views (0.5.1)

- **Sheet** (`render_panel`, default): every region in a fixed place, letter/A4. This is the format that is
  printed, archived (`seamwise panel archive`) and compared stage against stage. Regions carry square badges
  R1–R7; the stage track keeps the circled numbers 1–8.
- **Focus** (`render_focus`, `seamwise panel render --view focus`): for figures in running text. The region
  worked at the current stage is enlarged; completed regions and upcoming regions (with the stage that fills
  them) are summarized in one line each. Same snapshot, same digest — the focus view is never archived as a
  separate record.

## Phase strip and Kanban (0.6.0)

- The stage track carries a labelled colour segment per macro-phase (1.2). Stage 7 is split in half: mode
  selection belongs to Phase 3 and the response to Phase 4. Colour is never the only signal (labels).
- Visual grammar: phase = colour strip; stage = numbered circle with a ring in its phase colour (split at
  stage 7); region = R badge with a border in the colour of the phase that first fills it (R7 grey). Fills stay
  ink for contrast; the printed label remains the main signal.
- `seamwise board` exports the cards of a case as CSV or JSON. Columns are stages; the exit policy of each
  column is the rule or sign-off of the SOP that governs it; the people on a card come from that SOP's RACI.
  The export is read-only: a host system (Jira, Planner, Trello, a CRM or ERP) displays it but cannot change
  the rule set.
- `seamwise portfolio` lists the records in the recommended order (Section 11.5): priority class P1–P4, then a
  fixed order of keys, with the key that placed each record above the next. The rule recommends; a person
  decides, and every reorder is logged with its reason.
