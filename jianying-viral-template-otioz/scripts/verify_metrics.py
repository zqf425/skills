#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化自检：节奏（ffmpeg 场景检测）与照片占屏（逐帧可见面积）。

用法：
    python3 verify_metrics.py scene 成片.mp4 --thresh 0.06 --dedupe 0.09
    python3 verify_metrics.py area --zoom 0.70,0.77,1.0
    python3 verify_metrics.py area --cards "195,310,330,0;885,310,330,0;540,960,352,0"
    python3 verify_metrics.py area --selftest
"""
import argparse
import json
import math
import re
import statistics
import subprocess
import sys

W, H = 1080, 1920
OVERSCAN = 1.30
CARD_RATIO = 16.0 / 9.0      # 9:16 竖卡的高度/宽度


# ---------------- 节奏 ----------------
def probe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        raise SystemExit("ffprobe failed: " + (out.stderr.strip() or "no duration"))


def scene_times(path, thresh=0.06):
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", path,
           "-vf", "select='gt(scene,%.3f)',showinfo" % thresh,
           "-an", "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    return [float(x) for x in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", p.stderr)]


def scene_report(path, thresh=0.06, dedupe=0.09):
    dur = probe_duration(path)
    raw = sorted(t for t in scene_times(path, thresh) if t > 1e-3)
    cuts = []
    for t in raw:
        if not cuts or t - cuts[-1] > dedupe:
            cuts.append(t)
    marks = [0.0] + cuts + [dur]
    gaps = [round(b - a, 4) for a, b in zip(marks, marks[1:]) if b - a > 1e-4]
    if not gaps:
        gaps = [dur]
    return {
        "file": path,
        "threshold": thresh,
        "dedupe": dedupe,
        "duration": round(dur, 3),
        "cuts": len(cuts),
        "cut_rate_per_min": round(len(cuts) / dur * 60.0, 1),
        "min": min(gaps),
        "median": round(statistics.median(gaps), 3),
        "max": max(gaps),
        "std": round(statistics.pstdev(gaps), 3) if len(gaps) > 1 else 0.0,
        "max_div_min": round(max(gaps) / min(gaps), 1) if min(gaps) > 0 else None,
        "burst_le_015": sum(1 for g in gaps if g <= 0.15),
        "breath_ge_10": sum(1 for g in gaps if g >= 1.0),
        "longest_interval": max(gaps),
        "gaps": gaps,
    }


# ---------------- 占屏 ----------------
def single_coverage(zoom, overscan=OVERSCAN):
    m = min(1.0, overscan * zoom)
    return m * m


def _hit(px, py, cx, cy, w, h, rot):
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    dx, dy = px - cx, py - cy
    x = dx * ca + dy * sa
    y = -dx * sa + dy * ca
    return abs(x) <= w / 2.0 and abs(y) <= h / 2.0


def card_coverage(cards, step=4):
    """cards: [(cx, cy, w, rot)]，painter 顺序。返回 (每卡可见占比, 总覆盖)。"""
    gw, gh = W // step, H // step
    labels = [0] * (gw * gh)
    for idx, (cx, cy, w, rot) in enumerate(cards, 1):
        h = w * CARD_RATIO
        x0 = max(0, int((cx - w) / step))
        x1 = min(gw, int((cx + w) / step) + 2)
        y0 = max(0, int((cy - h) / step))
        y1 = min(gh, int((cy + h) / step) + 2)
        for gy in range(y0, y1):
            py = gy * step + step / 2.0
            base = gy * gw
            for gx in range(x0, x1):
                if _hit(gx * step + step / 2.0, py, cx, cy, w, h, rot):
                    labels[base + gx] = idx
    total = float(gw * gh)
    counts = [0] * (len(cards) + 1)
    for v in labels:
        counts[v] += 1
    per = [counts[i] / total for i in range(1, len(cards) + 1)]
    return per, sum(per)


def area_selftest():
    ok = True

    def check(cond, msg):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + msg)
        ok = ok and bool(cond)

    c070 = single_coverage(0.70)
    check(0.82 <= c070 <= 0.84, "zoom 0.70 coverage %.4f in 0.82-0.84" % c070)
    check(abs(single_coverage(1.0) - 1.0) < 1e-9, "zoom 1.00 coverage == 1")
    check(abs(c070 - 0.91 ** 2) < 1e-9, "coverage == (overscan*zoom)^2")

    five = [(195, 310, 330, 0), (885, 310, 330, 0), (540, 960, 352, 0),
            (195, 1610, 330, 0), (885, 1610, 330, 0)]
    per, cov = card_coverage(five, step=4)
    print("INFO five per-card:", ["%.1f%%" % (p * 100) for p in per],
          "coverage %.1f%%" % (cov * 100))
    check(0.090 <= min(per) <= 0.100, "five min card %.4f in 0.090-0.100" % min(per))
    check(0.100 <= per[2] <= 0.110, "five center card %.4f in 0.100-0.110" % per[2])
    check(0.44 <= cov <= 0.50, "five total coverage %.4f in 0.44-0.50" % cov)

    print("SELFTEST", "OK" if ok else "FAILED")
    return 0 if ok else 1


def parse_cards(s):
    out = []
    for part in s.split(";"):
        part = part.strip()
        if not part:
            continue
        v = [float(x) for x in part.split(",")]
        cx, cy, w = v[0], v[1], v[2]
        rot = v[3] if len(v) > 3 else 0.0
        out.append((cx, cy, w, rot))
    return out


def main():
    ap = argparse.ArgumentParser(description="rhythm and coverage self-check")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("scene")
    sp.add_argument("video")
    sp.add_argument("--thresh", type=float, default=0.06)
    sp.add_argument("--dedupe", type=float, default=0.09)

    aa = sub.add_parser("area")
    aa.add_argument("--zoom", default="")
    aa.add_argument("--cards", default="")
    aa.add_argument("--step", type=int, default=4)
    aa.add_argument("--selftest", action="store_true")

    args = ap.parse_args()
    if args.cmd == "scene":
        rep = scene_report(args.video, args.thresh, args.dedupe)
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        return 0

    if args.selftest or not (args.zoom or args.cards):
        return area_selftest()
    out = {}
    if args.zoom:
        out["zoom"] = {z: round(single_coverage(float(z)), 4)
                       for z in args.zoom.split(",") if z.strip()}
    if args.cards:
        per, cov = card_coverage(parse_cards(args.cards), max(1, args.step))
        out["cards"] = len(per)
        out["per_card"] = [round(p, 4) for p in per]
        out["min_card"] = round(min(per), 4)
        out["coverage"] = round(cov, 4)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
