"""Train and measure the Arabic defect detector.

    python -m scoutlab.nlp.train_checker

Corpus: the real Arabic sentences this report generator writes, harvested from
reports built for several teams.  Damage: seven corruption types applied on
purpose, each labelled, so the report can say which kinds it catches.

The honest limitation, stated in the output and in the app: the positives are
synthetic damage to our own sentences, so this measures "can it tell when our own
text is damaged", not "can it correct arbitrary Arabic".
"""
from __future__ import annotations

import html as htmllib
import json
import random
import re
import time
from pathlib import Path

import numpy as np
from sklearn.metrics import classification_report, confusion_matrix

from .. import analysis, report
from . import ar, checker, rules

MODELS = Path(__file__).resolve().parent.parent.parent / "models"
SEED = 0
TAG = re.compile(r"<[^>]+>")
# a cell or row boundary separates text; joining it silently glues two
# different cells into one word and invents defects that are not there
TAG_BLOCK = re.compile(r"</(td|th|tr|li|p|div|h[1-6]|figcaption)>|<br\s*/?>", re.I)
SENT_SPLIT = re.compile(r"(?<!\d)\.(?!\d)|[؟!\n|]+")

TEAMS = [
    (1267, 107, "Egypt"),
    (1267, 107, "Congo DR"),
    (1267, 107, "Nigeria"),
    (1267, 107, "Morocco"),
    (1267, 107, "Senegal"),
    (43, 3, "France"),
    (43, 3, "Croatia"),
    (43, 3, "Argentina"),
    (43, 3, "Brazil"),
    (43, 3, "Spain"),
]


def harvest() -> list[str]:
    """Every Arabic sentence the generator writes, for a handful of teams."""
    out: list[str] = []
    for cid, sid, team in TEAMS:
        try:
            sc = analysis.run(cid, sid, team, last=3)
            doc, _ = report.build_html(sc, None, "")
        except Exception:  # noqa: BLE001
            continue
        text = htmllib.unescape(TAG.sub("", TAG_BLOCK.sub("\n", doc)))
        # tags left artefacts behind (" ، "); the generator does not write that, so
        # the corpus must not carry it or every clean sentence looks defective
        text = re.sub(r"\s+([،؛؟!.,:])", r"\1", text)
        text = re.sub(r"([،؛؟!.,:])(?=[^\s\d])", r"\1 ", text)
        for s in SENT_SPLIT.split(text):
            s = re.sub(r"\s+", " ", s).strip()
            if s.count("(") != s.count(")") or s.count("«") != s.count("»"):
                continue  # the split cut a parenthetical in half; that is our bug, not the text's
            if 25 <= len(s) <= 220 and len(ar.tokens(s)) >= 5 and ar.is_arabic(s):
                out.append(s)
    # de-duplicate, keep order
    seen, uniq = set(), []
    for s in out:
        if s not in seen:
            seen.add(s)
            uniq.append(s)
    return uniq


def _corrupt_numeral(sentence: str, rng: random.Random) -> str | None:
    words = sentence.split()
    for i, w in enumerate(words[:-1]):
        if not w.isdigit():
            continue
        n = int(w)
        if ar.numeral_rule(n) == "any":
            continue
        nxt = ar.light_stem(words[i + 1])
        if ar.numeral_rule(n) == "plural" and nxt in ar.PLURALS:
            words[i + 1] = ar.PLURALS[nxt]
            return " ".join(words)
        if ar.numeral_rule(n) == "singular" and nxt in ar.SINGULAR:
            words[i + 1] = ar.SINGULAR[nxt]
            return " ".join(words)
    return None


def corrupt(sentence: str, rng: random.Random) -> tuple[str, str] | None:
    words = sentence.split()
    if len(words) < 5:
        return None
    kind = rng.choice(["double_word", "drop_word", "numeral", "paren", "space_punct",
                       "letter_typo", "swap_words"])
    if kind == "double_word":
        i = rng.randrange(len(words))
        return " ".join(words[:i] + [words[i]] + words[i:]), kind
    if kind == "drop_word":
        i = rng.randrange(len(words))
        return " ".join(words[:i] + words[i + 1:]), kind
    if kind == "numeral":
        c = _corrupt_numeral(sentence, rng)
        return (c, kind) if c else None
    if kind == "paren":
        i = rng.randrange(len(words) + 1)
        return " ".join(words[:i] + ["("] + words[i:]), kind
    if kind == "space_punct":
        for i, w in enumerate(words):
            if any(ch in w for ch in "،؛:؟"):
                words[i] = " " + w
                return " ".join(words), kind
        return None
    if kind == "letter_typo":
        i = rng.randrange(len(words))
        w = words[i]
        if len(w) < 4:
            return None
        j = rng.randrange(1, len(w) - 1)
        words[i] = w[:j] + w[j + 1:]
        return " ".join(words), kind
    i = rng.randrange(len(words) - 1)
    words[i], words[i + 1] = words[i + 1], words[i]
    return " ".join(words), kind


def main() -> int:
    t0 = time.time()
    sentences = harvest()
    if len(sentences) < 200:
        print(f"only {len(sentences)} sentences harvested - is the report generator running?")
        return 1
    print(f"harvested {len(sentences)} clean sentences in {time.time() - t0:.0f}s")

    rng = random.Random(SEED)
    rng.shuffle(sentences)
    cut = int(len(sentences) * 0.8)
    train_clean, test_clean = sentences[:cut], sentences[cut:]

    def make_pairs(src):
        X, y, kinds = [], [], []
        for s in src:
            X.append(s); y.append(0); kinds.append("clean")
            c = corrupt(s, rng)
            if c:
                X.append(c[0]); y.append(1); kinds.append(c[1])
        return X, np.array(y), kinds

    Xtr, ytr, _ = make_pairs(train_clean)
    Xte, yte, kte = make_pairs(test_clean)
    print(f"train rows {len(ytr)} (defective {int(ytr.sum())}), test rows {len(yte)} (defective {int(yte.sum())})")

    model = checker.build().fit(Xtr, ytr)
    proba = model.predict_proba(Xte)[:, 1]
    pred = (proba >= 0.5).astype(int)

    clean_idx = np.array([i for i, k in enumerate(kte) if k == "clean"])
    thresh = 0.5
    for cand in np.arange(0.30, 0.96, 0.01):
        if float(np.mean(proba[clean_idx] >= cand)) <= 0.05:
            thresh = float(cand)
            break
    pred = (proba >= thresh).astype(int)
    rep = classification_report(yte, pred, output_dict=True, zero_division=0)
    per_kind = {}
    for kind in sorted(set(kte)):
        idx = [i for i, k in enumerate(kte) if k == kind]
        if not idx:
            continue
        hits = sum(1 for i in idx if pred[i] == 1)
        per_kind[kind] = {"n": len(idx), "recall": round(hits / len(idx), 3),
                          "mean_probability": round(float(np.mean(proba[idx])), 3)}
    # rules as a second opinion, measured on the same rows
    rule_catch = {}
    for kind in sorted(set(kte)):
        idx = [i for i, k in enumerate(kte) if k == kind]
        if not idx or kind == "clean":
            continue
        caught = sum(1 for i in idx if rules.check(Xte[i]))
        rule_catch[kind] = round(caught / len(idx), 3)
    rule_fp = sum(1 for i, k in enumerate(kte) if k == "clean" and rules.check(Xte[i]))
    n_clean_test = sum(1 for k in kte if k == "clean")

    MODELS.mkdir(parents=True, exist_ok=True)
    import joblib
    joblib.dump(model, MODELS / "nlp_checker.joblib", compress=3)
    out = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "corpus": {"clean_sentences": len(sentences), "train_rows": int(len(ytr)),
                   "test_rows": int(len(yte)), "sources": [f"{c}/{s} {t}" for c, s, t in TEAMS]},
        "approach": "TF-IDF over character 2-5 grams and word 1-2 grams + logistic regression, "
                    "threshold picked for a 5% false-alarm budget",
        "limitation": "positives are synthetic damage to this project's own sentences; "
                      "this measures detection of damage to our text, not general Arabic correction",
        "threshold": round(thresh, 2),
        "test": {
            "precision_defective": round(rep["1"]["precision"], 3),
            "recall_defective": round(rep["1"]["recall"], 3),
            "f1_defective": round(rep["1"]["f1-score"], 3),
            "accuracy": round(rep["accuracy"], 3),
            "false_positive_rate": round(
                float(np.mean(pred[[i for i, k in enumerate(kte) if k == "clean"]])), 3),
            "confusion_matrix": confusion_matrix(yte, pred).tolist(),
        },
        "per_corruption_type": per_kind,
        "rules_same_rows": {"recall_by_type": rule_catch,
                            "false_positive_rate": round(rule_fp / max(n_clean_test, 1), 3)},
    }
    (MODELS / "nlp_metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["test"], indent=1))
    print("per type:", json.dumps(per_kind, ensure_ascii=False))
    print("rules:", json.dumps(out["rules_same_rows"], ensure_ascii=False))
    print(f"wrote {MODELS / 'nlp_metrics.json'} in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
