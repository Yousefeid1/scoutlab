"""Run the Arabic checks over a generated report.

    python -m scoutlab.nlp.audit --competition 1267 --season 107 --team Egypt

Prints the rule findings and the learned detector's flags.  Used before shipping a
change to the Arabic copy, so a wrong phrase is caught here instead of by the coach.
"""
from __future__ import annotations

import argparse
import html as htmllib
import json
import re

from .. import analysis, report
from . import checker, rules

TAG = re.compile(r"<[^>]+>")
SENT_SPLIT = re.compile(r"(?<!\d)\.(?!\d)|[؟!\n|]+")


def sentences(doc: str) -> list[str]:
    text = htmllib.unescape(TAG.sub("", doc))
    out = []
    for s in SENT_SPLIT.split(text):
        s = re.sub(r"\s+", " ", s).strip()
        if len(s) >= 25 and re.search(r"[\u0600-\u06FF]", s):
            out.append(s)
    return out


def audit(doc: str) -> dict:
    sents = sentences(doc)
    rule_hits = []
    for s in sents:
        for h in rules.check(s):
            rule_hits.append({**h, "sentence": s[:160]})
    flagged = checker.flag(sents)
    return {
        "sentences": len(sents),
        "rule_findings": len(rule_hits),
        "sentences_with_rule_findings": len({h["sentence"] for h in rule_hits}),
        "by_rule": {r: sum(1 for h in rule_hits if h["rule"] == r) for r in {h["rule"] for h in rule_hits}},
        "examples": rule_hits[:10],
        "detector": {"threshold": checker.threshold(), "flagged": len(flagged),
                     "examples": [sents[i][:160] for i in flagged[:5]]},
        "detector_metrics": checker.metrics().get("test", {}),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--competition", type=int, default=1267)
    ap.add_argument("--season", type=int, default=107)
    ap.add_argument("--team", default="Egypt")
    ap.add_argument("--last", type=int, default=3)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    sc = analysis.run(args.competition, args.season, args.team, last=args.last)
    doc, _ = report.build_html(sc, None, "")
    res = audit(doc)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(f"sentences {res['sentences']} | rule findings {res['rule_findings']} "
              f"on {res['sentences_with_rule_findings']} sentences | {res['by_rule']}")
        for h in res["examples"][:6]:
            print(f"  [{h['rule']}] {h['span']} — {h['why']}")
        print(f"detector: {res['detector']['flagged']} flagged at threshold {res['detector']['threshold']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
