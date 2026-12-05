# Seamwise™ — find the problems nobody owns

*Encuentra los problemas que nadie tiene.*

Seamwise is the executable reference implementation of:

> Mendoza A., J. R. (2026). *When Problems Collide: A Framework for Detecting, Sizing and Assigning
> Ownership of Hybrid Problems in Organizations under Concurrent Change* (Version 1.7) [Working paper].
> Zenodo. <https://doi.org/10.5281/zenodo.24806608>

> [!IMPORTANT]
> **Seamwise is not a standalone application.** It is written in Python, so running it needs the
> **Python language runtime, version 3.10 or newer, installed on the machine first** — it is not
> bundled, and no amount of downloading Seamwise supplies it. There is no installer, no `.exe`, no
> icon to double-click and no window of its own: it runs from a command line and writes its results
> as files you then open. See **[Install](#install)**.
>
> **To look rather than to run, nothing is needed at all:** start at
> **<https://mendozaantich.github.io/seamwise/>**, which explains the method in plain language and
> shows what the software draws. Every panel and figure is in
> **[`docs/GALLERY.md`](docs/GALLERY.md)** — all of it the software's own output, committed to this
> repository and rendered by the browser.

Both the paper and this software are archived together in the Zenodo community
[**when-problems-collide**](https://zenodo.org/communities/when-problems-collide), which is the one
link that shows what the framework is and what runs it, with no install and nothing to download.
What the software draws is at <https://mendozaantich.github.io/seamwise/> and, file by file, in
[`docs/GALLERY.md`](docs/GALLERY.md).

![Epicentre panel, stage 3 of 8 — the working surface Seamwise fills in](docs/gallery/panel-en-stage3.svg)

The code executes the document's rules exactly as written in v1.1–v1.7, and the text was corrected where
the code exposed gaps (see `docs/CONVENTIONS.md`). Every numeric value is an **illustrative default**;
the framework has not been validated on real incident data (document Section 13).

## Guarantees

| Property | How it is achieved | Verified by |
|---|---|---|
| Text and code agree | Running case reproduced exactly (A = 4, B = 4, C = 5); one test per v1.1 clarification | `tests/test_running_case.py`, `tests/test_rules.py` |
| The gate can say "no" — and can miss | Counterexamples D (co-occurrence, no hybrid) and E (unmapped dependency → missed hybrid, lowers recall) | `tests/test_counterexamples.py` |
| Rules hold for every input, not only examples | Property-based tests: bands in range, effective ≥ composite, criticality floors, determinism, **monotonicity** (a worse input never lowers the effective band) | `tests/test_properties.py` (Hypothesis) |
| No silent modification of the rules | All defaults live in a versioned JSON rule set pinned by SHA-256; a modified copy cannot load as canonical and is labelled `+modified` | `tests/test_integrity_and_interop.py` |
| Every result is auditable | Results carry a human-readable trace plus provenance: rule set id, rule set digest, canonical flag, input digest | same |
| Invalid data is rejected, never guessed | Immutable, self-validating value objects; unknown JSON fields refused; size limits on CLI and API | same |
| Interoperable | JSON Schema 2020-12 contracts (`schemas/`), stable CLI exit codes, optional REST API | same |
| Static quality | `mypy --strict`, `ruff` (incl. security rules `S`), 90 % branch-coverage gate | CI |

## Human–AI oversight and the governance dashboard (new in 1.3.0)

What people did and what the AI proposed are compared task by task against a double reference: the human decision
and the confirmed outcome. A fixed, unpredictable share of cases stays **blind** even in assisted mode, so human
accuracy and agreement are measured without the proposal in view, and the **automation-bias gap** (acceptance
when shown minus agreement when blind) exposes rubber-stamping. Levels of automation per task — off, shadow,
suggest, draft; never decide — have a structural ceiling and a ceiling set by **three validating instances**: the
governing body, the chief executive and the technology lead, who first consults the legal, operations and finance
representatives. The same decision caps how far data feeds may automate. A task moves at most one level per
review, with evidence. The governance dashboard reports every rate with n and a 95 % Wilson interval. `seamwise ai oversight-demo --format md` · SOP-13 · `docs/AI.md`.

## Data feeds (new in 1.3.0)

How observations reach the catalyst register, without giving Seamwise generic access to any system or to the
internet. Each catalyst has a **data contract** (`schemas/data-contract.v0.schema.json`): source, declared fields
with type, unit and data class, ecosystem layer, feed mode and channel. Three modes form an autonomy ladder:
**manual** (a person types or deposits a file), **semi-automatic** (the source exports into a controlled
**locker** that Seamwise only reads, open to named depositors for a set time) and **automatic** (a read-only
connector scoped to the declared fields, inside a reading window). A feed moves up only after reconciled cycles
and the sponsor's approval (plus the governance and security officer's for automatic) and moves down at the first
discrepancy. Contracts filter by field, never by value: undeclared columns are dropped and counted; rows that
fail a check go to **quarantine** with their reason; restricted fields must arrive encrypted. External input
comes only from an **allow-list**: declared series feed the macro layers; news items become **candidate
events** that trigger nothing until the sponsor declares them. A coverage report shows where monitoring is
blind. `seamwise feed demo` · `seamwise feed check --contract c.json file.csv` · SOP-01 · `docs/FEEDS.md`.

## Shared learning repositories (new in 1.2.0)

Histories can be pooled to improve the AI's learning at three scopes: departments of one institution, a
consortium of organizations, or a repository kept by the software owner. Each contribution needs a data-use
agreement approved by the contributor's governance officer and sponsor (purposes, licence, the host country's
jurisdiction, residency region, transfer basis, expiry, withdrawal). Restricted data and the hold-out set never
leave; records are pseudonymized; outside the institution, small groups are suppressed and free text travels
only if reviewed. A ledger shows each contributor what it gave and where it was used; withdrawal deletes the data
and flags every harness learned with it. Federated evaluation keeps the decision local: a common candidate is
adopted only if no participant is worse off on its own hold-out set. `seamwise ai repository-demo` · SOP-15.

## AI learning from the history (new in 1.1.0)

Even with AI off, every closed case is an example decided by people and checked against the realized band.
`seamwise.ai.learning` turns that history into a governed learning cycle for the harness (instructions,
constraints and examples), never for the model's weights or the rules: a fixed hold-out set as the accompanying
variable; forced simulation (cases as given, with missing data, with injected instructions); candidates with new
parameters chosen on the development set; adoption only if, on the hold-out set, no measure is worse (accuracy,
dependency recall, unsupported claims, attempted decisions, abstention, calibration, bias gap) and one is better;
and a learning card in plain language that people can object to before approval. `seamwise ai learn-demo` ·
SOP-14 · details in `docs/AI.md`.

## Knowledge management (new in 1.0.0)

What each closed case taught becomes a lesson: captured by the analyst, reviewed by the data steward, approved
by the sponsor, versioned, strengthened by confirmed recurrence and retired when no longer valid. When a similar
case opens, Seamwise returns the approved lessons with the reasons for each match, and the phone views can
carry them. `seamwise knowledge demo` · `seamwise knowledge search` · details in `docs/KNOWLEDGE.md`.

## Verified against its design (new in 0.9.0)

Quality-attribute scenarios with measured values (`docs/QUALITY-SCENARIOS.md`), 4+1 architecture views
(`docs/ARCHITECTURE-VIEWS.md`), load and stress measurement (`tools/loadtest.py`), architecture fitness
functions, performance budgets, API fuzzing, acceptance criteria in Gherkin (`tests/features/`), and CI
gates for SAST, dependency audit and DAST. Validation with users remains the pilot (document Section 13).

## Optional AI assistance under governance (new in 0.8.0)

Off by default. Only the governance and security officer, with the sponsor's approval, enables it for named
stages and at most 90 days; either can switch it off at once. **Shadow** mode runs the AI hidden from the case
team to compare its patterns with human control; **assisted** mode shows proposals to the analyst. The AI
never assigns a band, declares a collision, confirms a root cause or approves anything. Any model can be
plugged in through one function. `seamwise ai policy` · `seamwise ai demo` · details in `docs/AI.md`.

## Security, governed access and phone views (new in 0.7.0)

`pip install ".[security]"` adds the security layer; the core engine still has no runtime dependencies.

| Need | Command or module |
|---|---|
| Masked JSON logs | `seamwise --log-json <command>`; `security.logs` |
| Profiles granted by governance (dual control, MFA, expiry) | `security.governance` |
| Shared projects between organizations; simultaneous edits | `ShareAgreement`, `check_version` |
| Hosting baselines (SaaS, private cloud, own physical or virtual servers, air-gapped) | `deployment_gaps` |
| Historical storage on own servers, rented cloud or an external provider | `security.storage` |
| Encrypt restricted fields (AES-256-GCM) | `seamwise fields encrypt` / `decrypt` |
| Seal and time-stamp the audit log or panel archive | `seamwise keys`, `seamwise seal sign` / `verify` / `tsq` / `record-tsr` |
| OIDC bearer tokens in the API | `SEAMWISE_OIDC_ISSUER`, `SEAMWISE_OIDC_AUDIENCE` |
| Read-only phone views (executives, departments, consultants, staff) | `seamwise view --audience … --format html` (or `json`) |
| Paged exports | `seamwise portfolio` / `board` with `--limit N --offset M` |

Controls, evidence and their mapping to NIST SSDF, OWASP ASVS and ISO/IEC 25010: `docs/COMPLIANCE.md`.

## Epicenter Panel (new in 0.5.0)
One printable sheet that shows the case and the use of the method at the same time, filled stage by stage and
archived as a hash-chained visual history. See `docs/PANEL.md`.

```bash
seamwise panel render --stage all --lang es --out panels/
seamwise panel archive history/      # once per archive: a chain cannot start over an existing one
seamwise panel verify history/       # exit 5 if any sheet or its data changed
```

## Guided SOPs (new in 0.3.0)

The fifteen Standard Operating Procedures of the document's Annex A ship as a controlled, bilingual
pack (`src/seamwise/sops/`). The same pack prints the Annex and drives guided runs on a **fictional
training scenario**, *Harbor Point Rail Depot*, so users can rehearse every step before touching real data.

```bash
seamwise sop list --lang es                 # the 15 SOPs with their roles (RACI)
seamwise sop show SOP-06                    # one procedure, formatted
seamwise sop run all --session training     # guided run: narration, results, sign-offs, deadlines
seamwise sop run SOP-06 --lang es           # one procedure, in Spanish; type p to pause, rerun to resume
seamwise sop verify training                # check the hash-chained audit log (exit 5 if altered)
```

Each step shows what to do, runs the rule it refers to, stops for the required sign-off and logs who,
when and what to `audit.jsonl`. See `docs/SOP-GUIDE.md`.

## Install

**Seamwise is not on PyPI, so `pip install seamwise` does not work.** It is a Python library with a
command-line interface — there is no installer, no `.exe` and no window of its own. Installing it needs
**Python 3.10 or newer** already on the machine; on Windows, tick *Add python.exe to PATH* in the first
screen of the python.org installer, or `pip` will not be found afterwards and the error will look like
the package's fault.

Two ways in. From the published wheel, which is what the release archives and what a citation refers to:
download `seamwise-<version>-py3-none-any.whl` from the
[latest release](https://github.com/mendozaantich/seamwise/releases/latest) and install that file.

```bash
pip install "seamwise-<version>-py3-none-any.whl[api,security]"   # the file you downloaded; quotes matter
```

Or from a clone, if you want the source and the tests:

```bash
git clone https://github.com/mendozaantich/seamwise.git && cd seamwise
pip install ".[api,security]"
```

On Windows, use `py -m pip` wherever these say `pip`. To check it worked: `seamwise demo`.

Commands that read a file take one from `examples/`, which holds a sizing input, a data contract and a
feed to go with it. Each is the shape its schema in `schemas/` describes, and a test runs the documented
commands against them, so an example that stopped working would fail CI rather than wait for a reader.

**Nothing to install?** Every panel and figure below is generated by this code and committed to the
repository, so they can be read in a browser with no Python and no download: see
[`docs/GALLERY.md`](docs/GALLERY.md).

## Use

```bash
pip install .                 # core engine: Python >= 3.10, zero runtime dependencies
pip install ".[api]"          # optional REST adapter (FastAPI)
pip install -e ".[dev]"       # tests and tooling

seamwise demo                      # the document's running case, step by step
seamwise size examples/sizing-input.json   # JSON object or array in, JSON out (exit 0/2/3/4)
seamwise ruleset --require-canonical
seamwise board --format csv         # Kanban cards (Section 11.4), read-only
seamwise portfolio --lang es       # recommended order of open records (Section 11.5)
seamwise audit --demo              # self-audit: integrity, data quality, calibration (Section 13.5)
seamwise feed demo                 # data feeds: contracts, locker, quarantine, allow-list, autonomy (12.7)
seamwise figures --lang es         # the document's figures as SVG
seamwise export --input examples/sizing-input.json --out ./pkg   # flat CSV + JSON Lines + datapackage.json (12.6)
```

```python
from seamwise import size, SizingInput, Archetype, RootCause

r = size(
    SizingInput(
        "P-17",
        Archetype.STEADY_STATE,
        RootCause.PROCESS,
        time_hours=30,
        cost_pct=0.8,
        impact_pct=12,
        additional_units=2,
        reversibility_band=2,
        escalation_test_met=True,
    )
)
r.effective_band, r.escalation_deferred  # (4, True): Time drives the composite alone -> 48 h deferral
```

REST (stateless, horizontally scalable): `uvicorn --factory seamwise.api:create_app` →
`GET /healthz`, `GET /v1/ruleset`, `POST /v1/size`. Authentication, TLS and rate limiting are the
gateway's job; see `docs/ARCHITECTURE.md`.

## Integrating with other software

Depend on the JSON contracts (`schemas/`, including the case-history record of Section 13.5), not on Python internals. Inputs and outputs are versioned
(`schema_version`); breaking changes bump the MAJOR version (Semantic Versioning 2.0.0, `CHANGELOG.md`).
Only names in `seamwise.__all__` are public API.

**Data in.** A `DataContract` says which fields, types and provenance a feed must carry, and the locker
is the boundary: the source system's export job deposits a CSV or JSON file, Seamwise reads only the
locker. Whatever brings the data to that point — Power Query, SSIS, dbt, Airflow, a scheduled query —
stays the organization's own, as does the credential it uses.

**Data out.** `seamwise export` writes one row per fact, every column scalar, ISO-8601 dates, a dot for
the decimal mark and `true`/`false` for booleans: the form Power BI, Excel, R, pandas, Tableau and a
SQL bulk load open with no transformation in between. Each table also comes as JSON Lines, which keeps
what the flat form leaves out, and a Frictionless `datapackage.json` types every column. Every sizing
row carries the rule set id, its digest and the input digest, so a result stays attributable after it
leaves; every audit row keeps `hash` and `prev`, so the chain can still be verified from the CSV.

**No database driver ships here**, by design. Every organization that would run this already owns an
ETL stack, and bundling drivers would duplicate it while costing the zero runtime dependencies and the
small attack surface that let the package be installed without an argument (`SECURITY.md`). The
contract is published and the schemas are in `schemas/`: an adapter to any store is a short script on
your side, written once, in your own stack.

## License and ownership

Copyright © 2026 Jorge R. Mendoza A. Free software under the **GNU Affero General Public License
v3.0 or later** (`LICENSE`, `NOTICE`). Anyone may use, study, modify and redistribute it under that
licence. Section 13 applies: users who interact with a modified version over a network must be able
to obtain its source. A separate written licence is available for closed-source use
(`COMMERCIAL-LICENSE.md`). Contributions are accepted only under the Contributor License Agreement
(`CLA.md`). "Seamwise" is the author's trademark; the AGPL grants no rights in the name.
The framework document is a separate work, licensed under CC BY-NC-ND 4.0. Cite with `CITATION.cff`.

Version 1.4.0 of this software and both editions of the framework document were deposited with the
U.S. Copyright Office on 15 November 2026. Each release is archived on Zenodo; cite the
software by its concept DOI [10.5281/zenodo.24637779](https://doi.org/10.5281/zenodo.24637779),
which always resolves to the latest version. `PROVENANCE.md` carries the case numbers, the
SHA-256 of every deposited file and the two changes that separate this release from the deposited
version, so the chain can be verified without asking the author.
