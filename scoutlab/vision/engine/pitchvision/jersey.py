"""Jersey-number OCR and the number -> player lookup.

Why this exists
---------------
The tracker gives every player a track id. A track id is not a person. StatsBomb's
open data ships the lineups for the match - names and shirt numbers - so the
shortest honest path from a track to a real player is: read the number on the
shirt, look it up. That is a lookup, not a guess, but it only holds if the number
was read correctly, so every read carries its own confidence and every track
keeps a vote history rather than trusting one frame.

The hard part is the picture. At 576p broadcast, a player in a wide shot is
30-60 pixels tall, which makes the digits on the shirt 4-8 pixels tall. That is
below what any OCR engine can read, and the honest thing is to measure it rather
than assume. `OCRResult.accepted` is therefore deliberately conservative: a read
is only accepted when the engine is confident, the crop is large enough for the
digits to be more than a few pixels, and the number exists in that team's lineup.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np


# ------------------------------------------------------------------- lineups
@dataclass
class Lineups:
    by_team_number: dict[str, dict[int, str]] = field(default_factory=dict)
    by_team_name: dict[str, str] = field(default_factory=dict)

    def player(self, team_name: str, number: int | None) -> str | None:
        if number is None:
            return None
        return self.by_team_number.get(team_name, {}).get(int(number))

    def has_number(self, team_name: str, number: int) -> bool:
        return int(number) in self.by_team_number.get(team_name, {})

    def describe(self) -> dict:
        return {t: len(v) for t, v in self.by_team_number.items()}


def load_lineups(path: str | Path) -> Lineups:
    raw = json.loads(Path(path).read_text())
    out = Lineups()
    for team in raw:
        name = team["team_name"]
        out.by_team_name[name.lower()] = name
        out.by_team_number[name] = {int(p["jersey_number"]): p["player_name"]
                                    for p in team["lineup"]}
    return out


# ----------------------------------------------------------------------- OCR
@dataclass
class OCRResult:
    number: int | None
    raw_text: str
    confidence: float
    crop_height: int
    accepted: bool
    reason: str = ""


class JerseyOCR:
    """Reads a shirt number from a player crop, with a minimum-size gate.

    The gate is the point. Below about 24 pixels of player height the digits are
    a few pixels tall and every engine produces garbage that looks like a number,
    so those crops are rejected outright instead of feeding noise into the vote.
    """

    MIN_CROP_HEIGHT = 24

    def __init__(self, min_confidence: float = 0.55, upscale: int = 4):
        self.min_confidence = min_confidence
        self.upscale = upscale
        self._engine = None
        self._available = True

    def _load(self):
        if self._engine is not None or not self._available:
            return self._engine
        try:
            from rapidocr_onnxruntime import RapidOCR
            self._engine = RapidOCR()
        except Exception:
            self._available = False
        return self._engine

    @staticmethod
    def _shirt_crop(frame: np.ndarray, xyxy) -> np.ndarray | None:
        x1, y1, x2, y2 = [int(v) for v in xyxy]
        h = y2 - y1
        w = x2 - x1
        if h < 6 or w < 4:
            return None
        # the number sits on the back, upper-middle of the box
        cy1 = y1 + int(0.18 * h)
        cy2 = y1 + int(0.62 * h)
        cx1 = x1 + int(0.15 * w)
        cx2 = x1 + int(0.85 * w)
        crop = frame[max(0, cy1):cy2, max(0, cx1):cx2]
        return crop if crop.size else None

    def read(self, frame: np.ndarray, xyxy, team_name: str,
             lineups: Lineups | None = None) -> OCRResult:
        h = float(xyxy[3] - xyxy[1])
        crop = self._shirt_crop(frame, xyxy)
        if crop is None:
            return OCRResult(None, "", 0.0, int(h), False, "crop too small")
        if crop.shape[0] < self.MIN_CROP_HEIGHT:
            return OCRResult(None, "", 0.0, int(h), False,
                             "player too small for the digits to be legible")
        engine = self._load()
        if engine is None:
            return OCRResult(None, "", 0.0, int(h), False, "ocr engine unavailable")
        best_text, best_conf = "", 0.0
        # try a few preprocessings and keep the most confident digit read: a
        # single threshold is a lottery on a 10-pixel-tall number
        for scale, variant in ((self.upscale, "eq"), (self.upscale, "otsu"),
                               (self.upscale * 2, "eq")):
            big = cv2.resize(crop, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_CUBIC)
            gray = cv2.cvtColor(big, cv2.COLOR_BGR2GRAY)
            if variant == "eq":
                gray = cv2.equalizeHist(gray)
            else:
                gray = cv2.threshold(gray, 0, 255,
                                     cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
            try:
                result, _ = engine(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR))
            except Exception:
                continue
            if not result:
                continue
            for _box, text, conf in result:
                digits = "".join(ch for ch in str(text) if ch.isdigit())
                if digits and float(conf) > best_conf:
                    best_text, best_conf = digits, float(conf)
        if not best_text:
            return OCRResult(None, "", best_conf, int(h), False, "no text found")
        if not best_text:
            return OCRResult(None, "", best_conf, int(h), False, "no digits")
        number = int(best_text)
        if not (1 <= number <= 99):
            return OCRResult(None, best_text, best_conf, int(h), False, "out of range")
        if best_conf < self.min_confidence:
            return OCRResult(number, best_text, best_conf, int(h), False, "low confidence")
        if lineups is not None and team_name and not lineups.has_number(team_name, number):
            return OCRResult(number, best_text, best_conf, int(h), False,
                             "number not in that team's lineup")
        return OCRResult(number, best_text, best_conf, int(h), True, "accepted")


@dataclass
class TrackIdentity:
    track_id: int
    votes: Counter = field(default_factory=Counter)
    best_conf: dict = field(default_factory=dict)
    reads: int = 0
    accepted_reads: int = 0

    def add(self, res: OCRResult):
        self.reads += 1
        if res.accepted and res.number is not None:
            self.accepted_reads += 1
            self.votes[res.number] += 1
            self.best_conf[res.number] = max(self.best_conf.get(res.number, 0.0),
                                             res.confidence)

    def resolve(self, min_votes: int = 3, min_share: float = 0.6):
        """(number, confidence, name) when the votes agree, else (None, 0, None)."""
        if self.accepted_reads < min_votes or not self.votes:
            return None, 0.0, None
        number, count = self.votes.most_common(1)[0]
        share = count / self.accepted_reads
        if share < min_share:
            return None, 0.0, None
        conf = share * self.best_conf.get(number, 0.0)
        return number, float(conf), None


class IdentityBook:
    """Votes per track, then a name through the lineup lookup."""

    def __init__(self, lineups: Lineups | None = None, ocr: JerseyOCR | None = None):
        self.lineups = lineups
        self.ocr = ocr or JerseyOCR()
        self.tracks: dict[int, TrackIdentity] = {}
        self.team_of: dict[int, str] = {}

    def observe(self, frame: np.ndarray, track_id: int, xyxy, team_name: str):
        ident = self.tracks.setdefault(track_id, TrackIdentity(track_id))
        self.team_of[track_id] = team_name
        res = self.ocr.read(frame, xyxy, team_name, self.lineups)
        ident.add(res)

    def resolve_all(self, min_votes: int = 3, min_share: float = 0.6) -> dict[int, dict]:
        out: dict[int, dict] = {}
        for tid, ident in self.tracks.items():
            number, conf, _ = ident.resolve(min_votes, min_share)
            team = self.team_of.get(tid, "")
            name = self.lineups.player(team, number) if (self.lineups and number) else None
            out[tid] = {
                "track_id": tid,
                "team": team,
                "number": number,
                "player": name,
                "identity_confidence": round(conf, 2),
                "reads": ident.reads,
                "accepted_reads": ident.accepted_reads,
                "identified": bool(name and conf >= 0.5),
                "label": (name if (name and conf >= 0.5) else f"unidentified track {tid}"),
            }
        return out
