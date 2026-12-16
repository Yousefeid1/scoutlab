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

## Reproduce

```
python -m scoutlab.nlp.train_checker      # rebuild corpus, fit, evaluate, write metrics
python -m scoutlab.nlp.audit --team Egypt # run both layers over a generated report
python -m pytest tests/test_ml.py         # leakage, split and Arabic checks
```
