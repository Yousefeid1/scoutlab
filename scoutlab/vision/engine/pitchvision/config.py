"""Shared configuration for the pitchvision video-analysis pipeline.

Everything that a user might reasonably want to change lives here so the
rest of the code has no magic numbers buried in it.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, asdict
from pathlib import Path

# ---------------------------------------------------------------- pitch geometry
# Real dimensions in metres (IFAB standard, as used by StatsBomb and FIFA).
PITCH_LENGTH_M = 105.0
PITCH_WIDTH_M = 68.0
PENALTY_AREA_DEPTH_M = 16.5
PENALTY_AREA_HALF_WIDTH_M = 20.16
GOAL_AREA_DEPTH_M = 5.5
GOAL_AREA_HALF_WIDTH_M = 9.16
CENTRE_CIRCLE_RADIUS_M = 9.15
PENALTY_SPOT_DISTANCE_M = 11.0
GOAL_HALF_WIDTH_M = 3.66

# StatsBomb / event-engine coordinate system: 120 x 80, origin bottom-left.
SB_LENGTH = 120.0
SB_WIDTH = 80.0


def m_to_sb(x_m: float, y_m: float) -> tuple[float, float]:
    """Metres in our centred frame -> StatsBomb 120x80 frame.

    Our frame: x in [-52.5, 52.5] left-to-right, y in [-34, 34] bottom-to-top,
    origin at the centre spot. StatsBomb: x in [0,120] towards the goal being
    attacked, y in [0,80] with y=0 on the touchline that StatsBomb draws at the
    bottom. We map y=+34 -> y_sb=0 so the two frames agree up to the 180-degree
    flip that the caller resolves per clip (see eval/README.md).
    """
    x_sb = (x_m + PITCH_LENGTH_M / 2.0) * SB_LENGTH / PITCH_LENGTH_M
    y_sb = (PITCH_WIDTH_M / 2.0 - y_m) * SB_WIDTH / PITCH_WIDTH_M
    return float(x_sb), float(y_sb)


def sb_to_m(x_sb: float, y_sb: float) -> tuple[float, float]:
    x_m = x_sb * PITCH_LENGTH_M / SB_LENGTH - PITCH_LENGTH_M / 2.0
    y_m = PITCH_WIDTH_M / 2.0 - y_sb * PITCH_WIDTH_M / SB_WIDTH
    return float(x_m), float(y_m)


# ---------------------------------------------------------------- runtime config
@dataclass
class PipelineConfig:
    """Knobs for one analysis run."""

    # frame sampling
    fps: float = 5.0                 # frames analysed per second of video
    max_seconds: float | None = None  # stop after N seconds of source video

    # detection
    weights: str = "yolov8n.pt"      # CPU baseline: COCO weights, no fine-tune
    imgsz: int = 960
    conf: float = 0.25
    iou: float = 0.5
    device: str = "cpu"
    # COCO class ids we keep
    person_class: int = 0
    ball_class: int = 32

    # frame filtering
    min_green_ratio: float = 0.32     # below this a frame is not a pitch view
    min_players_tactical: int = 7     # after detection: too few => close-up
    cut_hist_threshold: float = 0.55  # scene-cut detector

    # homography
    camera_height_m: float = 18.0     # broadcast gantry assumption
    anchor_every_s: float = 1.0       # re-fit the camera this often
    max_reproj_err_m: float = 1.6     # reject a homography above this error

    # tracking
    track_activation_threshold: float = 0.3
    lost_track_buffer: int = 30
    ball_max_gap_s: float = 1.2

    # teams
    n_team_clusters: int = 2

    # events
    possession_radius_m: float = 3.0
    pass_min_speed_mps: float = 4.0
    shot_min_speed_mps: float = 14.0

    # output
    out_dir: str = "outputs"
    draw_minimap: bool = True
    verbose: bool = True

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Paths:
    root: Path = field(default_factory=lambda: Path(__file__).resolve().parent.parent)
    samples: Path = field(init=False)
    cache: Path = field(init=False)

    def __post_init__(self):
        self.samples = self.root / "samples"
        self.cache = Path(os.environ.get("PITCHVISION_CACHE", "/tmp/pitchvision_cache"))
        self.cache.mkdir(parents=True, exist_ok=True)


# Team label colours used in the overlay (BGR).
COLOUR_TEAM_A = (60, 90, 240)
COLOUR_TEAM_B = (240, 170, 60)
COLOUR_REFEREE = (40, 220, 40)
COLOUR_BALL = (0, 235, 255)
COLOUR_UNKNOWN = (200, 200, 200)
