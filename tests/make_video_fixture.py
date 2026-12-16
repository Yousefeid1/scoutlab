"""يولّد مصدر فيديو صناعي (للاختبار فقط) علشان نتأكد إن صفحة الفيديو بتشتغل لما المصدر يتوصّل.
مش مباراة حقيقية: الفيديو testsrc، التتبع حركة عشوائية، والأحداث نسخة من أحداث StatsBomb لدقيقة 10 لـ 10:40
بثقة عشوائية ثابتة. manifest فيه synthetic=true والصفحة بتعرض تنبيه.
usage: python tests/make_video_fixture.py OUT_DIR   ثم  SCOUTLAB_VIDEO_DIR=OUT_DIR python -m scoutlab serve"""
import json
import math
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scoutlab import data, metrics  # noqa: E402

out = Path(sys.argv[1]) / "demo"
out.mkdir(parents=True, exist_ok=True)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=40",
                "-c:v", "libvpx", "-b:v", "400k", "-an", str(out / "match.webm")], check=True)
MID, G0 = 3922240, 600
ev = data.events(MID)
rnd = random.Random(7)
sel = [e for e in ev if e["type"]["name"] == "Starting XI" or (G0 <= metrics.tsec(e) <= G0 + 40 and e["period"] == 1)]
for e in sel:
    e["confidence"] = 1.0 if e["type"]["name"] == "Starting XI" else round(rnd.uniform(0.45, 0.99), 2)
    e["source"] = "video"
(out / "events.json").write_text(json.dumps(sel))
frames = []
pl = [{"id": i, "team": "home" if i < 11 else "away", "x": rnd.uniform(.1, .9), "y": rnd.uniform(.3, .9),
       "vx": rnd.uniform(-.01, .01), "vy": rnd.uniform(-.005, .005)} for i in range(22)]
bx, by, bpx, bpy = 0.5, 0.6, 60.0, 40.0
for k in range(0, 1000):
    t = k / 25
    ps = []
    for p in pl:
        p["x"] = min(.95, max(.05, p["x"] + p["vx"] * .04 * 25 / 25)); p["y"] = min(.95, max(.3, p["y"] + p["vy"] * .04))
        ps.append({"id": p["id"], "jersey": p["id"] + 1, "team": p["team"], "x": round(p["x"], 4), "y": round(p["y"], 4),
                   "w": 0.025, "h": 0.07, "conf": round(0.5 + 0.5 * abs(math.sin(p["id"] + t / 3)), 2)})
    bx = .5 + .3 * math.sin(t / 2); by = .62 + .1 * math.cos(t / 2)
    bpx = 60 + 25 * math.sin(t / 2); bpy = 40 + 12 * math.cos(t / 2)
    frames.append({"t": round(t, 3), "players": ps,
                   "ball": {"x": round(bx, 4), "y": round(by, 4), "conf": 0.9, "pitch": {"x": round(bpx, 2), "y": round(bpy, 2)}}})
(out / "tracking.json").write_text(json.dumps({"frames": frames}))
(out / "manifest.json").write_text(json.dumps({
    "match_id": MID, "competition": 1267, "season": 107, "home": "Egypt", "away": "Congo DR", "video": "match.webm",
    "events": "events.json", "tracking": "tracking.json", "sync": {"anchors": [{"video_s": 0, "game_s": G0}]},
    "synthetic": True}))
print("تم:", out)
