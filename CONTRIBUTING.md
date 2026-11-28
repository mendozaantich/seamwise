# Contributing

Contributions are welcome under the conditions below. The owner reviews and approves every change.

1. **Agree to the CLA** (`CLA.md`) in your first pull request. Pull requests without it are not merged.
2. **Branching.** `main` is protected: no direct pushes, signed commits required, one owner approval
   (`.github/CODEOWNERS`), all CI checks green.
3. **Quality gates** (run locally before pushing):
   ```bash
   ruff check src tests && ruff format --check src tests
   mypy src
   pytest --cov
   seamwise ruleset --require-canonical
   ```
4. **Rules change = document change.** A change to any framework rule must update, in the same pull
   request: the document text, the rule set (and its pinned digest), `docs/CONVENTIONS.md`, a test and
   `CHANGELOG.md`. Code and text must never disagree.
5. **Compatibility.** Semantic Versioning 2.0.0 applies to `seamwise.__all__`, the JSON schemas and the CLI
   exit codes. Breaking changes need a MAJOR bump and a migration note.
6. **Headers.** Every source file keeps its `SPDX-FileCopyrightText` and `SPDX-License-Identifier` lines.
7. **No secrets, no personal data** in code, tests, fixtures or issues.
