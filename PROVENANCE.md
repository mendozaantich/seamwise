# Provenance

This file records where this software and the framework it implements were deposited, published and
fingerprinted, so that a third party can verify the chain without having to ask the author. Every digest
below is SHA-256 of the file as deposited or published; recomputing it is the check.

This is a record of fact, not a legal opinion.

## 1. The framework document

Two editions of one framework, version 1.7, dated 15 November 2026. The Spanish edition is the original;
the English edition is the author's translation of it.

| Edition | Pages | SHA-256 |
|---|---|---|
| `Cuando los problemas colisionan … (Versión 1.7)` — ES | 173 | `d2eedf55f88ff03574ad530b29be189ccc3492793d78dd9be690faddd259b9b2` |
| `When Problems Collide … (Version 1.7)` — EN | 159 | `b8afe0f66b29bc61baed01710c313feec3091f368c6e03005ffeb14be6efe671` |

Licence: CC BY-NC-ND 4.0. The document is a separate work from this software, which is under AGPL-3.0-or-later.

The English edition is available as a preprint at <https://ssrn.com/abstract=7738839>, on the author's SSRN
page at <https://ssrn.com/author=14049168>. The file published there is the one fingerprinted above, byte
for byte: the same PDF was used for the preprint and for the copyright deposit, so one digest covers both.

## 2. Copyright deposits

Filed with the U.S. Copyright Office on 15 November 2026, three Standard Applications, each for an
unpublished work, each declaring the AI-assisted material as excluded (see NOTICE).

| Work | Service request | Deposit | Pages | SHA-256 of the deposit |
|---|---|---|---|---|
| Framework v1.7 — ES | 1-15304978541 | full text | 173 | `d2eedf55f88ff035…` (as above) |
| Framework v1.7 — EN | 1-15304979218 | full text | 159 | `b8afe0f66b29bc61…` (as above) |
| Seamwise 1.4.0 | 1-15305059131 | first and last 25 pages of the source listing | 50 | `9ccc6b3a432a16c1a4503567132f2e77a37d7c97732aa387f2fe15bf201be889` |

The complete 251-page source listing of 1.4.0 was retained and is available if the Office asks for it:
`75cf9d26d43f7dcd…`.

The application for the Spanish edition was submitted with all three deposit files attached to one form.
A change request has been filed asking the Office to limit that claim to the Spanish edition; the English
edition and the software have their own applications, listed above. This note can be removed once the
Office resolves it.

What a registration records is authorship and date for the version deposited. It does not record the licence,
and it does not extend to later versions. Each deposit header of 1.4.0 names PolyForm Noncommercial 1.0.0,
the licence in force on the day of the deposit.

## 3. From the registered 1.4.0 to this release

This release is 1.5.1. It descends from the deposited 1.4.0 by two changes, both made by the sole copyright
holder, and both recorded in CHANGELOG.md:

- **1.5.0 — relicensing.** PolyForm Noncommercial 1.0.0 to AGPL-3.0-or-later. This rewrote the SPDX header
  of every source file and nothing else.
- **1.5.1 — five fixes from a code audit.** 7 of the 69 source files changed, 67 lines in a tree of 14,590.

So 0.5% of the source differs in substance from the version on deposit; the rest is byte-identical to it
once the licence header is set aside. To check that claim against the deposit listing:

```sh
# substantive differences only, licence headers excluded
diff -r <1.4.0>/src/seamwise src/seamwise \
  -I 'SPDX-License-Identifier' -I 'PolyForm' -I 'AGPL'
```

Nothing was removed from 1.4.0: the five fixes tighten checks that were already there, and the two editions
of the framework document are unchanged since the deposit.

## 4. Archived publication

Each release is archived by Zenodo, which assigns a digital object identifier to the version and keeps
one for the software as a whole. v1.5.1 was published on 28 November 2026 and v1.6.0 on 1 December;
the release carries the built wheel and sdist, a CycloneDX SBOM, their SHA-256 sums and a signed
build-provenance attestation.

| DOI | Resolves to |
|---|---|
| `10.5281/zenodo.24637779` | the software across all versions — **cite this one** |
| `10.5281/zenodo.24717245` | release v1.6.0 specifically |
| `10.5281/zenodo.24637780` | release v1.5.1 specifically |

The archived record states AGPL-3.0-or-later as the licence and is indexed by OpenAIRE. Zenodo took its
metadata from `CITATION.cff`, so the author is recorded in the same form used on the framework document.

Citing the software:

> Mendoza A., J. R. (2026). *Seamwise: reference implementation of the When Problems Collide framework*
> [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.24637779

## 5. Controlled data packages

The framework document and this software run the same rules from the same fingerprinted packages, which is
what makes the procedure a reader studies and the one the software executes the same procedure.

| Package | Identifier | Version | SHA-256 |
|---|---|---|---|
| SOP pack | `seamwise-sop-1.2` | 1.7 | `c19dc5bf53ec61beffc96316ea010cae3c2f4cd6c410479ec495b3c8cbf4aff1` |
| Rule set | `wpc-1.1` | 1.1 | `ac29ea872de332f82e47971343dd8c12337f94b8a21d8f57af153d475804fadb` |

Both editions of the document cite the SOP pack by that identifier and that digest. The rule set identifier
dates from the project's first name and is pinned by its digest: renaming it would change the digest, break
`--require-canonical` and diverge from the registered deposit, so it stays as it is.

To verify both from a checkout:

```sh
seamwise ruleset                 # prints ruleset_id, sha256, canonical
python -c "from seamwise.sop import canonical_pack, PACK_SHA256; \
p=canonical_pack(); print(p.sha256 == PACK_SHA256, p.canonical)"
```

## 6. Author

Jorge R. Mendoza A. — ORCID [0009-0002-7380-9532](https://orcid.org/0009-0002-7380-9532) ·
SSRN author page [14049168](https://ssrn.com/author=14049168).
Sole author and sole copyright holder of both the framework document and this software.
