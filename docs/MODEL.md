# Model card — scoutlab

Everything in the report is deterministic arithmetic on event counts. This card
covers the part that is fitted on data: `scoutlab/ml/`. The two are kept apart on
purpose, and the app says which is which.

## What is trained

| Model | Question it answers | Type |
|---|---|---|
| `shot_xg` | Will this shot be a goal? | binary classification |
| `pass_completion` | Will this pass reach a teammate? | binary classification |
| `possession_threat` | Does this possession produce a shot within 10 seconds of this action? | binary classification |
| `player_role` | What position group does this player's event profile describe? | 8-class classification |

All four are `HistGradientBoostingClassifier`. They are small (180 KB – 1.5 MB),
CPU-only, and score a whole match in milliseconds, because the app has to run on a
free tier with one worker.

## Data

StatsBomb open data (CC-BY-NC-SA). The pipeline downloads event files, extracts
one row per shot / pass / action / player-match, and caches each match to disk so a
rebuild is resumable.

| Split | Matches | Shots | Passes | Actions | Profiles |
|---|---|---|---|---|---|
| train (PL, Serie A, La Liga, Ligue 1 2015/16) | 1,517 | 37,888 | 1,481,813 | 2,651,330 | 33,154 |
| valid (La Liga 2016/17 + 2017/18) | 70 | 1,853 | 73,484 | 136,783 | 1,540 |
| test_temporal (La Liga 2018/19–2020/21, Ligue 1 2021/22–2022/23) | 160 | 4,010 | 180,817 | 336,852 | 3,509 |
| test_ood (WC 2022, Euro 2024, AFCON 2023, Women's WC 2023) | 231 | 5,756 | 226,605 | 412,769 | 5,082 |

The split is by match and by season. No match, and no player-match row, appears in
two splits. `tests/test_ml.py` asserts the season-level disjointness.

## Features

Shot (25): location, distance, goal-mouth angle, centrality, body part, technique,
shot type, play pattern, first-time, under pressure, deflected, open goal,
possession clock, and freeze-frame geometry (defenders in the shooting cone,
nearest defender, defenders within five yards, defenders in the box, teammates in
the box, goalkeeper distance / angle / how far off the line).

Pass (23): start and end location, length, angle, progress toward goal, into-box
flag, height, body part, pass type, technique, cross flag, under pressure,
possession clock, nearest defender at the moment of the pass.

Action (18) and player profile (19): location, type, length, pressure, possession
clock; per-90 counts, thirds share, average position.

## Leakage guards

`statsbomb_xg` is never a feature and never a label. `shot.end_location` and the
shot outcome are never read when building a shot row. `tests/test_ml.py` fails if
any of those names appear in the shot feature spec, and asserts that flipping a
shot's outcome leaves its feature row unchanged. StatsBomb's own xG is used only as
an external reference printed next to the model's score on the same rows.

## Results (held-out)

### Shot model

| Test set | AUC (95% CI) | Log loss | Brier | ECE | Constant baseline | Distance+angle baseline | StatsBomb xG on the same rows |
|---|---|---|---|---|---|---|---|
| temporal | 0.814 (0.785–0.834) | 0.298 | 0.087 | 0.017 | AUC 0.500 | AUC 0.731 | AUC 0.815 |
| tournaments | 0.856 (0.839–0.872) | 0.245 | 0.069 | 0.008 | AUC 0.500 | AUC 0.742 | AUC 0.842 |

Top features by permutation importance: goal-mouth angle, goalkeeper distance,
defenders in the cone, nearest defender, body part.

The model ties a commercial xG built by StatsBomb on the same matches, without
ever seeing their xG column. It is not better than theirs, and the app says
"at the same level, not better".

### Pass model

| Test set | AUC | Log loss | Accuracy at 0.5 | Constant baseline | Length+distance baseline |
|---|---|---|---|---|---|
| temporal | 0.930 | 0.214 | 91.3% | 0.500 / 86.0% | 0.636 |
| tournaments | 0.935 | 0.251 | 89.1% | 0.500 / 80.1% | 0.648 |

### Possession threat

| Test set | AUC | Log loss | Baseline |
|---|---|---|---|
| temporal | 0.856 | 0.161 | 0.500 (base rate 5.5%) |
| tournaments | 0.876 | 0.149 | 0.500 (base rate 5.2%) |

### Player role

| Test set | Accuracy | Macro-F1 | Majority baseline | Unseen players only |
|---|---|---|---|---|
| temporal | 75.9% | 0.702 | see `baseline_majority` in metrics.json | 76.7% acc, 0.704 macro-F1 |
| tournaments | 76.0% | 0.700 | — | 75.9% acc, 0.696 macro-F1 |

The confusion is concentrated between attacking midfielders and wingers, which is
structural: the features are event profiles, not positions.

## Limitations, stated plainly

- Training is one era (2015/16 club football). The temporal test is a real holdout,
  but StatsBomb ships La Liga as 33–36 match samples per season, so those test sets
  are smaller than the row counts suggest.
- The pass and threat models are capped at 500,000 training rows for memory, with
  the positive rate preserved. `models/metrics.json` records the caps.
- Freeze-frame features are missing in older competitions. The models handle NaN
  natively, but their accuracy on those matches is not measured separately.
- Penalty shootouts (period 5) are excluded from match scoring.
- The role classifier is the weakest of the four. Do not present it as a scouting
  recommendation on its own.

## Artifacts: what ships, what is rebuilt

In the repository (`models/`):

| File | Size | Needed at runtime |
|---|---|---|
| `shot_xg.joblib` | 180 KB | yes, report section 9 |
| `pass_completion.joblib` | 648 KB | yes, report section 9 |
| `possession_threat.joblib` | 392 KB | yes, report section 9 |
| `player_role.joblib` | 1.5 MB | yes, report section 9 |
| `nlp_checker.joblib` | 332 KB | yes, the learned Arabic checker |
| `metrics.json`, `nlp_metrics.json` | 27 KB / 2 KB | yes, the model page |
| `calibration_*.png` | 93 KB | yes, the model page |

Not in the repository, rebuilt on demand:

| Path | Why it is not committed |
|---|---|
| `models/*_bundle.joblib` | the fitted estimator plus its baseline models and training-player list, used by `python -m scoutlab.ml.train --reuse` to re-evaluate without refitting. Rebuild-only; nothing at runtime reads it. |
| `models/splits/` | consolidated memory-mapped feature tables per split, hundreds of megabytes |
| `models/dataset/` | the per-match feature cache |
| `data_cache/` | raw StatsBomb event JSON |

The model page shows the training row count each model actually used, and when the
pass or threat model was capped for memory it shows both numbers ("500,000 من
1,481,813"). `metrics.json` carries `n_train`, `n_train_available` and
`n_train_capped` so the page cannot display a default zero for a model that trained.

A missing runtime artifact is loud, not silent: the app logs a warning and the
model page shows the Arabic block as unavailable with the rebuild command instead
of printing metrics for a model that cannot run. The same rule applies to the four
ML models: without them the report falls back to the deterministic engine and says
so.

## Reproduce

```
python -m scoutlab.ml.train          # build data, fit, evaluate, write models/metrics.json
python -m scoutlab.ml.train --quick 40   # smoke test
```

`models/metrics.json` records the seed, sklearn version, git commit, split
membership and row counts next to every number the app displays.
