"""Input layer: every way a video can arrive, behind one interface.

Four input modes all produce the same thing - a stream of (timestamp, frame) -
so nothing downstream knows or cares where the pictures came from:

  file:<path>          a video file on disk
  youtube:<url>        a YouTube (or any yt-dlp supported) link
  sample:<name>        a bundled clip shipped with the repo
  screen               live screen share from the browser (see server.py)

`open_source()` accepts a bare path, a URL, or one of the prefixes above.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from .config import Paths


@dataclass
class Source:
    path: Path
    kind: str            # "file" | "youtube" | "sample"
    origin: str          # what the user gave us, for logging

    def probe(self) -> dict:
        cap = cv2.VideoCapture(str(self.path))
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        n = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        return {"fps": float(fps), "frames": int(n), "width": w, "height": h,
                "duration_s": float(n / fps) if fps else 0.0}

    def frames(self, fps: float = 5.0, max_seconds: float | None = None,
               start_s: float = 0.0) -> Iterator[tuple[float, np.ndarray]]:
        """Yield (video_time_s, frame) sampled at `fps`.

        Decoding with OpenCV means decoding every frame of the file even when we
        only want two per second, and on one CPU core that decode is a large
        share of the run time. ffmpeg decodes the same file several times faster,
        so it is used when present; OpenCV stays as the fallback.
        """
        if shutil.which("ffmpeg") is not None:
            yield from self._frames_ffmpeg(fps, max_seconds, start_s)
            return
        cap = cv2.VideoCapture(str(self.path))
        if not cap.isOpened():
            raise RuntimeError(f"cannot open video: {self.path}")
        src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        step = max(1, int(round(src_fps / max(fps, 0.1))))
        if start_s > 0:
            cap.set(cv2.CAP_PROP_POS_MSEC, start_s * 1000.0)
        idx = 0
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                if idx % step == 0:
                    t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
                    yield t, frame
                    if max_seconds is not None and t - start_s >= max_seconds:
                        break
                idx += 1
        finally:
            cap.release()


    def _frames_ffmpeg(self, fps: float, max_seconds: float | None,
                       start_s: float) -> Iterator[tuple[float, np.ndarray]]:
        info = self.probe()
        w, h = info["width"], info["height"]
        cmd = ["ffmpeg", "-v", "error", "-ss", f"{start_s:.3f}", "-i", str(self.path)]
        if max_seconds:
            cmd += ["-t", f"{max_seconds:.3f}"]
        cmd += ["-vf", f"fps={fps}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, bufsize=10 ** 8)
        frame_bytes = w * h * 3
        i = 0
        try:
            while True:
                buf = proc.stdout.read(frame_bytes)
                if not buf or len(buf) < frame_bytes:
                    break
                frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
                yield (start_s + i / max(fps, 1e-6), frame.copy())
                i += 1
        finally:
            proc.stdout.close()
            proc.kill()


def _download_youtube(url: str, cache: Path) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(url.encode()).hexdigest()[:12]
    existing = sorted(cache.glob(f"yt_{key}*.mp4"))
    if existing:
        return existing[0]
    out_tmpl = str(cache / f"yt_{key}.%(ext)s")
    # Prefer a maintainable python module, fall back to the CLI.
    try:
        import yt_dlp  # type: ignore
        opts = {"format": "bv*[height<=720]+ba/b[height<=720]/b",
                "outtmpl": out_tmpl, "quiet": True, "merge_output_format": "mp4"}
        with yt_dlp.YoutubeDL(opts) as ydl:  # type: ignore[attr-defined]
            ydl.download([url])
    except ImportError:
        if shutil.which("yt-dlp") is None:
            raise RuntimeError("yt-dlp is not installed; pip install yt-dlp")
        subprocess.run(["yt-dlp", "-f", "bv*[height<=720]+ba/b[height<=720]/b",
                        "--merge-output-format", "mp4", "-o", out_tmpl, url],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    found = sorted(cache.glob(f"yt_{key}*.mp4"))
    if not found:
        raise RuntimeError("download finished but no mp4 was produced")
    return found[0]


def open_source(spec: str | Path) -> Source:
    """Resolve any of the four input modes into a Source."""
    s = str(spec)
    paths = Paths()
    if s.startswith("sample:"):
        name = s.split(":", 1)[1]
        p = paths.samples / (name if name.endswith(".mp4") else name + ".mp4")
        if not p.exists():
            raise FileNotFoundError(f"no bundled sample {name!r} in {paths.samples}")
        return Source(p, "sample", s)
    if s.startswith("file:"):
        p = Path(s.split(":", 1)[1]).expanduser()
        if not p.exists():
            raise FileNotFoundError(p)
        return Source(p, "file", s)
    if s.startswith("youtube:"):
        url = s.split(":", 1)[1]
        return Source(_download_youtube(url, paths.cache), "youtube", s)
    if s.startswith("http://") or s.startswith("https://"):
        return Source(_download_youtube(s, paths.cache), "youtube", s)
    p = Path(s).expanduser()
    if p.exists():
        return Source(p, "file", s)
    raise FileNotFoundError(f"cannot resolve input {spec!r}")


def list_samples() -> list[Path]:
    paths = Paths()
    if not paths.samples.exists():
        return []
    return sorted(paths.samples.glob("*.mp4"))
