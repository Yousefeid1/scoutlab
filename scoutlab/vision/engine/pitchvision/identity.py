"""Two-source identity: shirt number -> confirmed player name.

A verdict attached to the wrong player is worse than no verdict, so a name is
only produced when two independent records agree.

Source 1 (primary): the per-match lineup in the StatsBomb open data. It records
which shirt number each player wore in *that* match, which is the right question -
squad numbers differ between competitions and tournaments.

Source 2 (independent): a second record of the same match's line-ups, fetched
from Wikipedia and stored as JSON next to this module's data folder. It is a
different publisher, compiled separately, so agreement between the two is
evidence; disagreement is a signal to say "unresolved" rather than to pick one.

The gate: the OCR read must be confident, the number must map to exactly one
player in that team's lineup, and both sources must give the same name. Anything
else is reported as unresolved, with the reason, and the track keeps its number.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .jersey import Lineups


@dataclass
class IdentityDecision:
    track_id: int
    team: str
    number: int | None
    name: str | None
    status: str          # "confirmed" | "unresolved" | "no_read"
    reason: str
    sources: dict
    confidence: float

    def as_dict(self) -> dict:
        return {"track_id": self.track_id, "team": self.team,
                "number": self.number, "player": self.name, "status": self.status,
                "reason": self.reason, "sources": self.sources,
                "identity_confidence": round(self.confidence, 2),
                "label": (self.name if self.status == "confirmed"
                          else f"unidentified track {self.track_id}")}


def load_second_source(path: str | Path | None) -> dict[str, dict[int, str]]:
    """{team: {number: name}} from the independent record, if present."""
    if not path:
        return {}
    p = Path(path)
    if not p.exists():
        return {}
    raw = json.loads(p.read_text())
    out: dict[str, dict[int, str]] = {}
    for team, players in raw.get("teams", raw).items():
        if isinstance(players, dict):
            out[team] = {int(k): v for k, v in players.items()}
        else:                       # list of {number, name}
            out[team] = {int(p["number"]): p["name"] for p in players}
    return out


def _norm(name: str) -> str:
    """Compare names without accents, punctuation or case differences."""
    import unicodedata
    n = unicodedata.normalize("NFKD", name)
    n = "".join(c for c in n if not unicodedata.combining(c))
    n = re.sub(r"[^a-z ]", " ", n.lower())
    return " ".join(n.split())


def _same_person(a: str, b: str) -> bool:
    na, nb = _norm(a), _norm(b)
    if na == nb:
        return True
    # surnames matching is enough for a squad list vs a match sheet
    sa, sb = na.split(), nb.split()
    return bool(sa and sb and (sa[-1] == sb[-1]))


def confirm_identities(resolved: dict, lineups: Lineups | None,
                       second: dict[str, dict[int, str]]) -> dict:
    """Run every track through the two-source gate and rewrite its label.

    `resolved` is what the jersey OCR pass produced (number + read confidence per
    track). This keeps those fields, adds the verdict and its reason, and makes
    the label a name only when both records agree; otherwise the track stays
    unidentified, with the reason kept for the report.
    """
    out: dict = {}
    for tid, rec in resolved.items():
        if not isinstance(rec, dict):
            out[tid] = rec
            continue
        dec = resolve_identity(int(tid), rec.get("team", ""), rec.get("number"),
                              float(rec.get("identity_confidence") or 0.0),
                              lineups, second)
        merged = dict(rec)
        merged.update(dec.as_dict())
        merged["identified"] = dec.status == "confirmed"
        merged["reads"] = rec.get("reads", 0)
        merged["accepted_reads"] = rec.get("accepted_reads", 0)
        out[tid] = merged
    return out


def resolve_identity(track_id: int, team: str, number: int | None,
                     read_conf: float, lineups: Lineups | None,
                     second: dict[str, dict[int, str]],
                     min_read_confidence: float = 0.55,
                     min_votes: int = 3) -> IdentityDecision:
    sources: dict = {}
    if number is None:
        return IdentityDecision(track_id, team, None, None, "no_read",
                                "no jersey number read", sources, 0.0)

    # Source 1: this match's lineup
    primary = None
    if lineups is not None:
        team_numbers = lineups.by_team_number.get(team, {})
        hits = [n for n in team_numbers if n == int(number)]
        primary = team_numbers.get(int(number))
        sources["statsbomb_lineup"] = {"number": int(number), "player": primary,
                                      "entries_for_number": len(hits)}
        if len(hits) != 1:
            return IdentityDecision(track_id, team, number, None, "unresolved",
                                    "number does not map to exactly one player "
                                    "in this match's lineup", sources, 0.0)

    # Source 2: the independent record
    secondary = None
    team_second = second.get(team) or second.get(team.lower()) or {}
    if team_second:
        secondary = team_second.get(int(number))
        sources["second_source"] = {"number": int(number), "player": secondary}

    if read_conf < min_read_confidence:
        return IdentityDecision(track_id, team, number, None, "unresolved",
                                f"OCR confidence {read_conf:.2f} below the gate",
                                sources, read_conf)
    if primary is None and secondary is None:
        return IdentityDecision(track_id, team, number, None, "unresolved",
                                "number found in neither source", sources, read_conf)
    if primary and secondary and not _same_person(primary, secondary):
        sources["conflict"] = {"primary": primary, "secondary": secondary}
        return IdentityDecision(track_id, team, number, None, "unresolved",
                                "the two sources disagree; both shown", sources,
                                read_conf)
    if primary and secondary:
        return IdentityDecision(track_id, team, number, primary, "confirmed",
                                "both sources agree", sources, read_conf)
    if primary and not secondary:
        return IdentityDecision(track_id, team, number, None, "unresolved",
                                "no independent confirmation available", sources,
                                read_conf)
    return IdentityDecision(track_id, team, number, None, "unresolved",
                            "only the independent source has this number", sources,
                            read_conf)
