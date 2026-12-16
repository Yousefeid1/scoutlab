# Arabic NLP layer — what is a rule, what is a model

`scoutlab/nlp/` checks the Arabic copy before it ships. It has two parts and they
are not the same kind of thing, so they are named separately everywhere: in the
code, in `models/nlp_metrics.json`, and on the app page.

## Part 1 — rules (deterministic)

`rules.py`. Each rule states what Arabic grammar requires and returns the offending
span, so a finding can be argued with.

| Rule | What it enforces |
|---|---|
| `numeral_agreement` | 3–10 takes a plural noun, 11+ takes a singular (`8 ثغرة` → `8 ثغرات`, `18 تغييرات` → `18 تغيير`) |
| `doubled_word` | a word repeated twice in a row |
| `unbalanced_parens` | `(`, `[`, `{` without a closing partner |
| `space_before_punct` | a space before `، ؛ ؟ ! . , :` |
| `missing_space_after_punct` | punctuation glued to the following word |

Plural detection is surface-based (sound plural endings) plus a listed set of
broken plurals in `ar.PLURALS`, because a broken plural cannot be derived by rule.
This is a rule engine, not a model, and it is described that way.

## Part 2 — trained defect detector

`checker.py` + `train_checker.py`. TF-IDF over character 2–5 grams and word 1–2
grams, then logistic regression, with the threshold picked for a 5% false-alarm
budget.

Corpus: 1,196 Arabic sentences harvested from ten generated reports, plus seven
labelled corruption types applied to each (doubled word, dropped word, wrong
numeral agreement, stray parenthesis, spacing, letter typo, swapped words).

Held-out results (`models/nlp_metrics.json`):

| Metric | Value |
|---|---|
| precision (defective) | 0.773 |
| recall (defective) | 0.211 |
| F1 (defective) | 0.332 |
| false-alarm rate on clean sentences | 4.2% |
| recall, stray parenthesis | 0.767 |
| recall, dropped word | 0.133 |
| recall, swapped words | 0.097 |
| recall, doubled word | 0.065 |
| recall, letter typo | 0.000 |

**This model is weak and the numbers say so.** Bag-of-n-grams cannot see a missing
word; it catches structural damage and almost nothing else. It is included because
it is measured honestly, not because it is impressive. The rule layer is what
actually earns its place.

## The quality gate

`gate.py` runs the rule layer over every string the report renderer produces, and in
strict mode a finding stops the build:

```
فحص العربي وقف التقرير: 1 مخالفة في 353 نص.
• [numeral_agreement] «8 ثغرة» — العدد 8 بياخد جمع مش مفرد
  في: 8 ثغرة معروفة: 6 ليها حل من نفس الداتا...
```

Three modes, set by `SCOUTLAB_ARABIC_GATE`:

| Mode | Behaviour |
|---|---|
| `strict` (default) | a finding raises `ArabicQualityError`, the web layer answers 422 with the rule, the span and the sentence |
| `warn` | the finding is reported in the quality line and the page still renders |
| `off` | nothing runs |

The gate checks the strings the renderer emitted, not the rendered HTML: parsing
HTML invents defects at tag boundaries (a closing `</td>` between two cells glued
"6 ثواني" and "نقاط" into one word and produced a finding that did not exist in the
copy). Checking source strings removes that whole class of false alarm, which is
what lets the gate stay strict.

Escape hatch for a genuine false positive: `docs/arabic_allowlist.txt`, one
`rule|span` per line. The count of allowlisted findings is printed in the quality
line on the page, so an entry cannot quietly swallow a real defect.

A report that has already been generated is served from the report cache and is not
re-checked, so an unchanged page never fails a rebuild. The gate runs when a report
is built.

The quality line at the foot of every report says how many strings were checked and
how many findings there were, so the gate is visible rather than invisible.

## What the audit found in the shipped copy

`python -m scoutlab.nlp.audit --team Egypt` over the current report found real
defects: `3 تغيير` where Arabic needs `3 تغييرات`, `6 ثوانينقاط` where two words are
glued together, and `8 ثغرة` where the plural is required. Those are the class of
error the coach complained about, and they were found by running the checker, not
by reading the file.

## Limitations

- The trained detector learned this generator's Arabic. It is not a general Arabic
  grammar corrector and must not be presented as one.
- The numeral rule depends on a curated lexicon of football nouns. A noun outside
  it produces a missed finding, not a false accusation, except where the surface
  plural ending is ambiguous.
- Rule findings on table rows and date strings are noise. The audit reports the
  rule name with each finding so noise is visible.

## Artifacts

`models/nlp_checker.joblib` (332 KB) must be in the checkout for the learned half
to run. If it is absent the code says so in the log and the app marks the Arabic
block unavailable rather than showing metrics for a model that cannot run. The
rule layer needs no artifact at all.

## CI

`.github/workflows/tests.yml` has two jobs. The first runs the unit tests, which
include the gate tests. The second, `arabic-gate`, builds one real report (Egypt,
AFCON 2023) through the gate in strict mode and fails the build if the gate
refuses:

```
python -m scoutlab.nlp.audit --competition 1267 --season 107 --team Egypt --gate
```

It needs no network: the analysis cache shipped in `precomputed/` covers that
sample, so the job takes seconds and cannot flake on a download.

## Reproduce

```
python -m scoutlab.nlp.train_checker      # rebuild corpus, fit, evaluate, write metrics
python -m scoutlab.nlp.audit --team Egypt # run both layers over a generated report
python -m pytest tests/test_ml.py         # leakage, split and Arabic checks
```
